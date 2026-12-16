from contextlib import ExitStack
from hashlib import sha256
from json import dumps
from logging import getLogger
from secrets import token_urlsafe
from urllib.parse import quote, urlencode
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import RedirectResponse, Response, StreamingResponse
from starlette.background import BackgroundTask

from app.application.audit import FILTER_CHOICES, audit_filters
from app.application.maxtool import (
    UPDATE_PATH, UPLOAD_PATH, MaxToolNotFound, MaxToolUnavailable, delete_tool, get_tool,
    list_tools, open_download, publish_tool, update_tool,
)
from app.application.catalog import catalog_tree, change_node, create_node, move_node
from app.application.groups import accounts, assign_groups, groups, save_group
from app.application.user_admin import change_user
from app.application.permissions import ACCOUNT, ASSIGNMENTS, AUDIT, CATALOG, DASHBOARD, EOFFICE, MAXTOOL, MAXTOOL_UPLOAD, ROLES, SYSTEM_LOGS, Section, allowed
from app.application.remote_browser import RemoteBrowserUnavailable, open_eoffice
from app.core.security import csrf_valid

router = APIRouter()
log = getLogger("uvicorn.error")


def redirect(path, status=303):
    return RedirectResponse(path, status_code=status)


def csrf_token(request):
    name = request.app.state.settings.cookie("csrf")
    value = request.cookies.get(name, "")
    return value if len(value) == 43 and value.isascii() else token_urlsafe(32)


def set_cookie(request, response, name, value, max_age=None):
    settings = request.app.state.settings
    response.set_cookie(settings.cookie(name), value, max_age=max_age,
                        secure=settings.secure, httponly=True, samesite="strict", path="/")


def session_token(request):
    return request.cookies.get(request.app.state.settings.cookie("session"), "")


def render(request, template, status=200, **context):
    csrf = csrf_token(request)
    account = context.get("account")
    if account:
        rows = request.app.state.repository.menu_rows()
        granted = ({row["id"] for row in rows} if "super_admin" in account.roles else set(account.menu_ids))
        context["menu"] = catalog_tree(rows, granted)
        context["menu_revision"] = menu_revision(context["menu"])
    response = request.app.state.templates.TemplateResponse(
        request=request, name=template, status_code=status,
        context={"csrf": csrf, "allowed": allowed, **context},
    )
    if csrf != request.cookies.get(request.app.state.settings.cookie("csrf")):
        set_cookie(request, response, "csrf", csrf)
    return response


def menu_revision(tree):
    return sha256(dumps(tree, sort_keys=True, default=str).encode()).hexdigest()


def check_csrf(request: Request, csrf: str = Form(...)):
    settings = request.app.state.settings
    if request.headers.get("origin") not in (None, settings.base_url) or not csrf_valid(
        request.cookies.get(settings.cookie("csrf"), ""), csrf
    ):
        request.app.state.audit.record(request.state.request_id, "system", "denied",
                                       result="failure", severity="warning")
        raise HTTPException(403, "Yêu cầu không hợp lệ. Hãy tải lại trang.")


def current_account(request):
    return request.app.state.auth.account(session_token(request))


def require(permission=None):
    def guard(request: Request):
        account = (getattr(request.state, "maxtool_uploader", None)
                   if permission == MAXTOOL_UPLOAD else None) or current_account(request)
        if account is None or (permission and not allowed(account, permission)):
            request.app.state.audit.record(request.state.request_id, "system", "denied", account,
                                           result="failure", severity="warning")
            if account is None:
                raise HTTPException(303, headers={"Location": "/login?notice=expired"})
            raise HTTPException(403, "Bạn không có quyền truy cập.")
        return account
    return guard


@router.get("/login")
def login_page(request: Request):
    account = current_account(request)
    if account:
        return redirect("/" if allowed(account, DASHBOARD.permission) else "/session/home")
    messages = {
        "expired": "Phiên đã hết hạn. Vui lòng đăng nhập.",
        "changed": "Đã đổi mật khẩu. Vui lòng đăng nhập lại.",
        "logout": "Bạn đã đăng xuất.",
    }
    return render(request, "login.html", notice=messages.get(request.query_params.get("notice")))


@router.post("/login", dependencies=[Depends(check_csrf)])
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    client = request.client.host if request.client else "unknown"
    token, status = request.app.state.auth.login(
        username, password, client, request.state.request_id, session_token(request),
    )
    if not token:
        message = ("Bạn đã thử quá nhiều lần. Vui lòng thử lại sau 15 phút." if status == 429
                   else "Tên đăng nhập hoặc mật khẩu không đúng.")
        response = render(request, "login.html", status, error=message)
        if status == 429:
            response.headers["Retry-After"] = "900"
        return response
    account = request.app.state.auth.account(token)
    response = redirect("/" if allowed(account, DASHBOARD.permission) else "/session/home")
    set_cookie(request, response, "session", token, 28800)
    set_cookie(request, response, "csrf", token_urlsafe(32))
    return response


@router.post("/logout", dependencies=[Depends(check_csrf)])
def logout(request: Request, account=Depends(require())):
    request.app.state.auth.logout(account, session_token(request), request.state.request_id)
    response = redirect("/login?notice=logout")
    set_cookie(request, response, "session", "", 0)
    set_cookie(request, response, "csrf", "", 0)
    return response


@router.get("/")
def dashboard(request: Request, account=Depends(require(DASHBOARD.permission))):
    overview = request.app.state.dashboard.overview(account)
    request.app.state.audit.record(request.state.request_id, "dashboard", "access", account)
    return render(request, "dashboard.html", section=DASHBOARD, account=account, **overview)


def filter_context(request):
    raw = request.query_params
    try:
        filters = audit_filters(raw)
    except (ValueError, OverflowError) as error:
        raise HTTPException(400, "Khoảng thời gian lọc không hợp lệ.") from error
    selected = {key: raw[key][:120] for key in filters}
    return filters, selected


@router.get("/audit")
def audit_list(request: Request, page: int = 1, account=Depends(require(AUDIT.permission))):
    return audit_view(request, page, account, AUDIT)


@router.get(SYSTEM_LOGS.path)
def system_logs(request: Request, page: int = 1, account=Depends(require(SYSTEM_LOGS.permission))):
    return audit_view(request, page, account, SYSTEM_LOGS)


def audit_view(request, page, account, section):
    if not 1 <= page <= 5000:
        raise HTTPException(400, "Số trang không hợp lệ.")
    filters, selected = filter_context(request)
    if page == 1 and not filters:
        request.app.state.audit.record(request.state.request_id, "audit", "access", account)
    rows, has_more = request.app.state.audit.page(filters, page)
    return render(
        request, "audit.html", section=section, account=account, rows=rows, page=page,
        previous=urlencode({**selected, "page": page - 1}) if page > 1 else "",
        next_page=urlencode({**selected, "page": page + 1}) if has_more and page < 5000 else "",
        query=urlencode(selected), selected=selected, filter_choices=FILTER_CHOICES,
    )


@router.get("/audit/export")
def audit_export(request: Request, account=Depends(require("audit.export"))):
    filters, _ = filter_context(request)
    try:
        csv = request.app.state.audit.export(filters)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    request.app.state.audit.record(request.state.request_id, "audit", "export", account)
    return Response(csv, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="nhat-ky.csv"'})


@router.get("/audit/{event_id}")
def audit_detail(request: Request, event_id: int, account=Depends(require(AUDIT.permission))):
    return audit_event_view(request, event_id, account, AUDIT)


@router.get("/system/logs/{event_id}")
def system_log_detail(request: Request, event_id: int, account=Depends(require(SYSTEM_LOGS.permission))):
    return audit_event_view(request, event_id, account, SYSTEM_LOGS)


def audit_event_view(request, event_id, account, section):
    if not 1 <= event_id <= 9223372036854775807:
        raise HTTPException(404, "Không tìm thấy bản ghi.")
    row = request.app.state.audit.detail(event_id)
    if row is None:
        raise HTTPException(404, "Không tìm thấy bản ghi.")
    return render(request, "audit_detail.html", section=section, account=account, row=row)


@router.get("/account/manage")
def account_management(request: Request, q: str = "", status: str = "",
                       account=Depends(require("account.admin"))):
    with request.app.state.repository.transaction() as db:
        users = accounts(db)
    query = q.strip().casefold()[:120]
    users = [user for user in users if query in (user["username"] + " " + user["full_name"]).casefold()
             and (status not in {"active", "locked"} or user["active"] == (status == "active"))]
    return render(request, "account_management.html", section=ACCOUNT, account=account,
                  users=users, query=q[:120], status_filter=status)


@router.post("/account/manage", dependencies=[Depends(check_csrf)])
def manage_user(request: Request, operation: str = Form(...), user_id: UUID | None = Form(None),
                username: str = Form("", max_length=64), name: str = Form("", max_length=120),
                password: str = Form("", max_length=128), confirmed: bool = Form(False),
                account=Depends(require("account.admin"))):
    try:
        if operation in {"delete", "lock", "reset", "revoke"} and not confirmed:
            raise ValueError("Cần xác nhận thao tác.")
        with request.app.state.repository.transaction() as db:
            action, target, before, after = change_user(db, user_id, operation, username, name, password)
            request.app.state.audit.record(request.state.request_id, "account", action, account, db=db,
                                          target=target, before=before, after=after)
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    return redirect("/account/manage")


@router.get("/account")
def account_page(request: Request, account=Depends(require(ACCOUNT.permission))):
    request.app.state.audit.record(request.state.request_id, "account", "access", account)
    notice = "Đã cập nhật thông tin tài khoản." if request.query_params.get("saved") == "1" else None
    return render(request, "account.html", section=ACCOUNT, account=account, notice=notice)


@router.post("/account/profile", dependencies=[Depends(check_csrf)])
def profile(request: Request, full_name: str = Form(...), account=Depends(require(ACCOUNT.permission))):
    error = request.app.state.accounts.update_name(account, full_name, request.state.request_id)
    if error:
        return render(request, "account.html", 400, section=ACCOUNT, account=account, error=error)
    return redirect("/account?saved=1")


@router.post("/account/password", dependencies=[Depends(check_csrf)])
def change_password(request: Request, current: str = Form(...), new: str = Form(...),
                    confirmation: str = Form(...), account=Depends(require(ACCOUNT.permission))):
    error = request.app.state.accounts.change_password(account, current, new, confirmation,
                                                        request.state.request_id)
    if error:
        return render(request, "account.html", 400, section=ACCOUNT, account=account, error=error)
    response = redirect("/login?notice=changed")
    set_cookie(request, response, "session", "", 0)
    set_cookie(request, response, "csrf", "", 0)
    return response


@router.get(EOFFICE.path)
def eoffice_page(request: Request, account=Depends(require(EOFFICE.permission))):
    return render(request, "eoffice.html", section=EOFFICE, account=account,
                  configured=bool(request.app.state.settings.browserless_token))


@router.post(EOFFICE.path, dependencies=[Depends(check_csrf)])
def eoffice_session(request: Request, account=Depends(require(EOFFICE.permission))):
    token = request.app.state.settings.browserless_token
    try:
        if not token:
            raise RemoteBrowserUnavailable("configuration")
        viewer = open_eoffice(token)
    except RemoteBrowserUnavailable as error:
        log.warning("eoffice_session_unavailable request_id=%s stage=%s",
                    request.state.request_id, error)
        request.app.state.audit.record(request.state.request_id, "browser", "access", account,
                                       result="failure", severity="warning")
        return render(request, "eoffice.html", status=503, section=EOFFICE, account=account,
                      configured=bool(token), error="Không thể mở phiên trình duyệt từ xa. Vui lòng thử lại.")
    request.app.state.audit.record(request.state.request_id, "browser", "access", account)
    return render(request, "eoffice.html", section=EOFFICE, account=account, viewer=viewer)


@router.get(MAXTOOL.path)
def maxtool_page(request: Request, page: int = Query(1, ge=1), account=Depends(require("maxtool"))):
    token = request.app.state.settings.maxtool_token
    try:
        tools, has_more = list_tools(token, page)
    except MaxToolUnavailable as exc:
        return render(request, "maxtool.html", 503, section=MAXTOOL, account=account, error=str(exc))
    notices = {"updated": "Đã cập nhật tool.", "deleted": "Đã xóa tool."}
    notice = ("Đã thêm tool." if request.query_params.get("added") == "1"
              else notices.get(request.query_params.get("status")))
    return render(request, "maxtool.html", section=MAXTOOL, account=account, tools=tools, page=page,
                  has_more=has_more, can_upload=allowed(account, MAXTOOL_UPLOAD), notice=notice)


@router.post(UPLOAD_PATH, dependencies=[Depends(check_csrf)])
def maxtool_upload(request: Request, title: str = Form(..., max_length=120),
                   description: str = Form("", max_length=500), file: UploadFile = File(...),
                   account=Depends(require(MAXTOOL_UPLOAD))):
    try:
        if not title.strip():
            raise ValueError("Nhập tên tool.")
        publish_tool(request.app.state.settings.maxtool_token, title.strip(), description.strip(), file)
    except (ValueError, MaxToolUnavailable) as exc:
        return render(request, "maxtool.html", 503 if isinstance(exc, MaxToolUnavailable) else 400,
                      section=MAXTOOL, account=account, can_upload=True, error=str(exc))
    request.app.state.audit.record(request.state.request_id, "maxtool", "create", account)
    return redirect("/maxtool?added=1")


@router.get("/maxtool/{release_id}/edit")
def maxtool_edit(request: Request, release_id: int, account=Depends(require(MAXTOOL_UPLOAD))):
    try:
        tool = get_tool(request.app.state.settings.maxtool_token, release_id)
    except MaxToolNotFound:
        raise HTTPException(404, "Không tìm thấy tool.") from None
    except MaxToolUnavailable as exc:
        return render(request, "maxtool_edit.html", 503, section=MAXTOOL, account=account, error=str(exc))
    return render(request, "maxtool_edit.html", section=MAXTOOL, account=account, tool=tool)


@router.post(UPDATE_PATH, dependencies=[Depends(check_csrf)])
def maxtool_update(request: Request, release_id: int = Form(..., gt=0),
                   title: str = Form(..., max_length=120), description: str = Form("", max_length=500),
                   version: str = Form("", max_length=40), file: UploadFile | None = File(None),
                   account=Depends(require(MAXTOOL_UPLOAD))):
    title, description, version = title.strip(), description.strip(), version.strip()
    try:
        if not title:
            raise ValueError("Nhập tên tool.")
        update_tool(request.app.state.settings.maxtool_token, release_id, title, description, version,
                    file if file and file.filename else None)
    except MaxToolNotFound:
        raise HTTPException(404, "Không tìm thấy tool.") from None
    except (MaxToolUnavailable, ValueError) as exc:
        tool = {"id": release_id, "name": title, "description": description, "version": version}
        return render(request, "maxtool_edit.html", 503 if isinstance(exc, MaxToolUnavailable) else 400,
                      section=MAXTOOL, account=account, tool=tool, error=str(exc))
    request.app.state.audit.record(request.state.request_id, "maxtool", "update", account)
    return redirect("/maxtool?status=updated")


@router.post("/maxtool/{release_id}/delete", dependencies=[Depends(check_csrf)])
def maxtool_delete(request: Request, release_id: int, confirm: str = Form(...),
                   account=Depends(require(MAXTOOL_UPLOAD))):
    if confirm != "yes":
        raise HTTPException(400, "Cần xác nhận xóa tool.")
    try:
        delete_tool(request.app.state.settings.maxtool_token, release_id)
    except MaxToolNotFound:
        raise HTTPException(404, "Không tìm thấy tool.") from None
    except MaxToolUnavailable as exc:
        return render(request, "maxtool_edit.html", 503, section=MAXTOOL, account=account, error=str(exc))
    request.app.state.audit.record(request.state.request_id, "maxtool", "delete", account)
    return redirect("/maxtool?status=deleted")


@router.get("/maxtool/{release_id}/download/{asset_id}")
def maxtool_download(request: Request, release_id: int, asset_id: int, account=Depends(require("maxtool"))):
    resources = ExitStack()
    try:
        download = open_download(request.app.state.settings.maxtool_token, release_id, asset_id, resources)
        if download is None:
            raise HTTPException(404, "Không tìm thấy tệp.")
        name, upstream = download
        request.app.state.audit.record(request.state.request_id, "maxtool", "download", account)
        return StreamingResponse(upstream.iter_bytes(), media_type="application/octet-stream",
                                 headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"},
                                 background=BackgroundTask(resources.close))
    except (httpx.HTTPError, MaxToolUnavailable):
        resources.close()
        return render(request, "maxtool.html", 503, section=MAXTOOL, account=account,
                      error="Không thể tải tệp từ kho Max tool.")
    except Exception:
        resources.close()
        raise


@router.get(CATALOG.path)
def system_catalog(request: Request, account=Depends(require(CATALOG.permission))):
    rows = request.app.state.repository.menu_rows()
    return render(request, "system_catalog.html", account=account, section=CATALOG,
                  rows=rows, tree=catalog_tree(rows))


@router.post(CATALOG.path, dependencies=[Depends(check_csrf)])
def add_catalog_node(request: Request, name: str = Form(..., max_length=120),
                     kind: str = Form(...), parent: int = Form(0, ge=0),
                     path: str = Form("", max_length=127), icon: str = Form("audit"),
                     order: int = Form(0, ge=0, le=100000), active: bool = Form(False),
                     account=Depends(require(CATALOG.permission))):
    try:
        with request.app.state.repository.transaction() as db:
            node_id = create_node(db, name, kind, parent, path.strip(), icon, order, active)
            after = catalog_snapshot(request, db, node_id)
            request.app.state.audit.record(request.state.request_id, "system", "create", account, db=db,
                                          target=f"menu:{node_id}", after=after)
    except ValueError as error:
        rows = request.app.state.repository.menu_rows()
        return render(request, "system_catalog.html", 400, account=account, section=CATALOG,
                      rows=rows, tree=catalog_tree(rows), error=str(error))
    return redirect(CATALOG.path)


@router.post("/system/catalog/{node_id}", dependencies=[Depends(check_csrf)])
def edit_catalog_node(request: Request, node_id: int, operation: str = Form(...),
                      name: str = Form("", max_length=120), parent: int = Form(0, ge=0),
                      path: str = Form("", max_length=127), icon: str = Form("audit"),
                      order: int = Form(0, ge=0, le=100000), active: bool = Form(False),
                      confirm: bool = Form(False), account=Depends(require(CATALOG.permission))):
    try:
        if operation in {"branch", "promote"} and not confirm:
            raise ValueError("Cần xác nhận trước khi xóa.")
        with request.app.state.repository.transaction() as db:
            db.execute("select pg_advisory_xact_lock(601632)")
            before = catalog_snapshot(request, db, node_id)
            action = change_node(db, node_id, operation, name, parent, path.strip(), icon, order, active)
            after = catalog_snapshot(request, db, node_id)
            request.app.state.audit.record(request.state.request_id, "system", action, account, db=db,
                                          target=f"menu:{node_id}", before=before, after=after)
    except ValueError as error:
        rows = request.app.state.repository.menu_rows()
        return render(request, "system_catalog.html", 400, account=account, section=CATALOG,
                      rows=rows, tree=catalog_tree(rows), error=str(error))
    return redirect(CATALOG.path)


def catalog_snapshot(request, db, node_id):
    row = next((item for item in request.app.state.repository.menu_rows(db) if item["id"] == node_id), None)
    keys = ("code", "name", "parent_id", "path", "icon", "node_type", "sort_order", "is_active", "role_codes")
    return {key: row[key] for key in keys} if row else None


@router.post("/system/catalog/move/node", dependencies=[Depends(check_csrf)])
def move_catalog_node(request: Request, node: int = Form(..., gt=0),
                      destination: int = Form(0, ge=0), placement: str = Form(...),
                      account=Depends(require(CATALOG.permission))):
    try:
        with request.app.state.repository.transaction() as db:
            before, after = move_node(db, node, destination, placement)
            request.app.state.audit.record(request.state.request_id, "system", "menu_move", account, db=db,
                                          target=f"menu:{node}", before=before, after=after)
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    return redirect(CATALOG.path)


@router.get(ROLES.path)
def system_roles(request: Request, code: str = "", copy: bool = False,
                 q: str = Query("", max_length=120), status: str = "",
                 page: int = Query(1, ge=1, le=5000), account=Depends(require(ROLES.permission))):
    with request.app.state.repository.transaction() as db:
        roles = groups(db)
        tree = catalog_tree(request.app.state.repository.menu_rows(db))
    selected = next((role for role in roles if role["code"] == code and code != "super_admin"), None)
    if copy and selected:
        selected = {**selected, "source_code": selected["code"], "code": "",
                    "name": selected["name"] + " Bản sao", "members": []}
    matched = [role for role in roles if q.casefold() in
               f"{role['code']} {role['name']} {role['description']}".casefold()
               and (status not in {"active", "inactive"} or role["is_active"] == (status == "active"))]
    offset = (page - 1) * 25
    return render(request, "system_roles.html", section=ROLES, account=account,
                  roles=matched[offset:offset + 25], tree=tree, selected=selected,
                  q=q, status_filter=status, page=page, has_more=len(matched) > offset + 25)


@router.post(ROLES.path, dependencies=[Depends(check_csrf)])
def change_system_roles(request: Request, code: str = Form("", max_length=64),
                        name: str = Form("", max_length=120), description: str = Form("", max_length=500),
                        source_code: str = Form("", max_length=64),
                        active: bool = Form(False), menus: list[int] = Form(default=[]),
                        confirm_delete: bool = Form(False), account=Depends(require(ROLES.permission))):
    try:
        with request.app.state.repository.transaction() as db:
            db.execute("select pg_advisory_xact_lock(601632)")
            before = role_snapshot(db, code)
            if source_code and (code or confirm_delete or source_code == "super_admin" or not role_snapshot(db, source_code)):
                raise ValueError("Nhóm quyền nguồn không hợp lệ.")
            saved_code = save_group(db, code, name, description, active, menus, confirm_delete)
            after = role_snapshot(db, saved_code)
            action = "role_copy" if source_code else "delete" if confirm_delete else "update" if code else "create"
            request.app.state.audit.record(request.state.request_id, "system", action, account, db=db,
                                          target=f"role:{saved_code}", before=before, after=after)
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    return redirect(ROLES.path)


def role_snapshot(db, code):
    row = next((role for role in groups(db) if role["code"] == code), None)
    return {key: row[key] for key in ("name", "is_active", "menus", "members")} if row else None


@router.get(ASSIGNMENTS.path)
def system_assignments(request: Request, q: str = Query("", max_length=120), status: str = "",
                       role: str = "", user: UUID | None = None,
                       account=Depends(require(ASSIGNMENTS.permission))):
    with request.app.state.repository.transaction() as db:
        users, roles = accounts(db), groups(db)
        rows = request.app.state.repository.menu_rows(db)
    selected = next((item for item in users if item["id"] == user), None)
    matched = [item for item in users if q.casefold() in f"{item['username']} {item['full_name']}".casefold()
               and (not role or role in item["groups"])
               and (status not in {"active", "inactive"} or item["active"] == (status == "active"))]
    preview = []
    if selected:
        assigned = {menu for group in roles if group["is_active"] and group["code"] in selected["groups"]
                    for menu in group["menus"]}
        if "super_admin" in selected["groups"]:
            assigned = {row["id"] for row in rows}
        preview = catalog_tree(rows, assigned if selected["active"] else set())
    return render(request, "system_assignments.html", section=ASSIGNMENTS, account=account,
                  users=matched, roles=roles, selected=selected, preview=preview, q=q, status_filter=status, role_filter=role)


@router.post(ASSIGNMENTS.path, dependencies=[Depends(check_csrf)])
def change_assignments(request: Request, users: list[UUID] = Form(default=[]),
                       groups_selected: list[str] = Form(default=[]), mode: str = Form(...),
                       confirmed: bool = Form(False), account=Depends(require(ASSIGNMENTS.permission))):
    if not confirmed:
        raise HTTPException(400, "Cần xác nhận thay đổi phân quyền.")
    try:
        with request.app.state.repository.transaction() as db:
            db.execute("select pg_advisory_xact_lock(601632)")
            before = {str(row["id"]): row["groups"] for row in accounts(db) if row["id"] in users}
            assign_groups(db, users, groups_selected, mode)
            after = {str(row["id"]): row["groups"] for row in accounts(db) if row["id"] in users}
            action = {"add": "role_assign", "remove": "role_revoke", "replace": "role_replace"}[mode]
            request.app.state.audit.record(request.state.request_id, "system", action, account, db=db,
                                          target=f"user_roles:{mode}", before=before, after=after)
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    return redirect(ASSIGNMENTS.path)


@router.get("/pages/{slug}")
def catalog_page(request: Request, slug: str, account=Depends(require())):
    path = f"/pages/{slug}"
    rows = request.app.state.repository.menu_rows()
    node = next((row for row in rows if row["path"] == path), None)
    if not node:
        raise HTTPException(404)
    by_id = {row["id"]: row for row in rows}
    ancestor = node
    while ancestor and ancestor["is_active"]:
        ancestor = by_id.get(ancestor["parent_id"])
    if ancestor or (node["id"] not in account.menu_ids and "super_admin" not in account.roles):
        raise HTTPException(403, "Bạn không có quyền truy cập.")
    return render(request, "catalog_page.html", account=account,
                  section=Section(path, node["name"], node["icon"], node["code"]))


@router.get("/session/home")
def session_home(request: Request, account=Depends(require())):
    notice = ("Quyền truy cập của bạn đã thay đổi." if request.query_params.get("notice") == "revoked" else None)
    return render(request, "catalog_page.html", account=account, notice=notice,
                  section=Section("/session/home", "Trang điều hướng", "dashboard", ""))


@router.get("/session/menu-revision")
def session_menu_revision(request: Request, path: str = Query("", max_length=300)):
    account = current_account(request)
    if not account:
        raise HTTPException(401, "Phiên không còn hiệu lực.")
    rows = request.app.state.repository.menu_rows()
    granted = ({row["id"] for row in rows} if "super_admin" in account.roles else set(account.menu_ids))
    tree = catalog_tree(rows, granted)
    pending = list(tree)
    if path != "/session/home":
        while pending:
            node = pending.pop()
            if node["link"] and node["path"] == path:
                break
            pending.extend(node["children"])
        else:
            raise HTTPException(403, "Quyền truy cập đã thay đổi.")
    return {"revision": menu_revision(tree)}


@router.get("/health")
def health(request: Request):
    request.app.state.repository.healthy()
    return {"status": "ok"}
