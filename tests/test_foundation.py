from dataclasses import replace
from datetime import UTC

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.application.audit import audit_filters, safe_cell
from app.application.maxtool import published, tag_from_title
from app.application.remote_browser import RemoteBrowserUnavailable
from app.core.security import hasher
from app.main import create_app
from app.settings import Settings


def sign_in(client, password="admin"):
    client.get("/login")
    return client.post("/login", data={"username": "admin", "password": password,
                                        "csrf": client.cookies["csrf"]}, follow_redirects=False)


def events(database):
    with psycopg.connect(database[0]) as db:
        return db.execute("select action, result from admin_core.audit_logs order by id").fetchall()


def test_catalog_dynamic_page_persists_and_requires_permission(client, database):
    assert sign_in(client).status_code == 303
    assert client.get("/system/catalog").status_code == 200
    csrf = client.cookies["csrf"]
    form = {"csrf": csrf, "name": "Trang kiểm thử", "kind": "page", "active": "true"}
    response = client.post("/system/catalog", data=form, follow_redirects=False)
    assert response.status_code == 303
    path = "/pages/trang-kiem-thu"
    assert "Trang kiểm thử" in client.get(path).text
    assert path in client.get("/system/catalog").text
    with psycopg.connect(database[0]) as db:
        db.execute("delete from admin_core.user_roles")
    assert client.get(path).status_code == 403
    with psycopg.connect(database[0]) as db:
        db.execute("delete from admin_core.menus where path = %s", (path,))


def test_group_assignment_changes_dynamic_url_access_for_existing_session(client, database):
    assert sign_in(client).status_code == 303
    csrf = client.cookies["csrf"]
    assert client.post("/account/manage", data={
        "csrf": csrf, "operation": "create", "username": "catalog_test",
        "name": "Tài khoản kiểm thử", "password": "Valid-test-pass-2026",
    }, follow_redirects=False).status_code == 303
    assert client.post("/system/catalog", data={
        "csrf": csrf, "name": "Phân quyền kiểm thử", "kind": "page", "active": "true",
    }, follow_redirects=False).status_code == 303
    path = "/pages/phan-quyen-kiem-thu"
    with psycopg.connect(database[0]) as db:
        user_id = db.execute("select id from admin_core.users where username='catalog_test'").fetchone()[0]
        menu_id = db.execute("select id from admin_core.menus where path=%s", (path,)).fetchone()[0]
    assert client.post("/system/roles", data={
        "csrf": csrf, "name": "Nhóm kiểm thử", "active": "true", "menus": menu_id,
    }, follow_redirects=False).status_code == 303
    with psycopg.connect(database[0]) as db:
        code = db.execute("select code from admin_core.roles where name='Nhóm kiểm thử'").fetchone()[0]
    reader = TestClient(client.app)
    reader.get("/login")
    assert reader.post("/login", data={
        "csrf": reader.cookies["csrf"], "username": "catalog_test", "password": "Valid-test-pass-2026",
    }, follow_redirects=False).status_code == 303
    assert reader.get(path).status_code == 403
    assert reader.get("/system/roles").status_code == 403
    fields = {"csrf": csrf, "users": str(user_id), "groups_selected": code, "confirmed": "true"}
    assert client.post("/system/assignments", data={**fields, "mode": "add"}, follow_redirects=False).status_code == 303
    assert reader.get(path).status_code == 200
    assert path in reader.get("/session/home").text
    assert client.post(f"/system/catalog/{menu_id}", data={
        "csrf": csrf, "operation": "save", "name": "Đã đổi tên", "path": path, "active": "true",
    }, follow_redirects=False).status_code == 303
    assert "Đã đổi tên" in reader.get(path).text
    assert client.post("/system/catalog", data={
        "csrf": csrf, "name": "Trang mới không mặc định", "kind": "page", "active": "true",
    }, follow_redirects=False).status_code == 303
    assert reader.get("/pages/trang-moi-khong-mac-dinh").status_code == 403
    assert "Nhóm kiểm thử Bản sao" in client.get(f"/system/roles?code={code}&copy=true").text
    assert client.post("/system/roles", data={
        "csrf": csrf, "name": "Nhóm kiểm thử Bản sao", "active": "true", "menus": menu_id, "source_code": code,
    }, follow_redirects=False).status_code == 303
    with psycopg.connect(database[0]) as db:
        copy_code = db.execute("select code from admin_core.roles where name='Nhóm kiểm thử Bản sao'").fetchone()[0]
        assert db.execute("select count(*) from admin_core.user_roles where role_code=%s", (copy_code,)).fetchone()[0] == 0
    assert client.post("/system/assignments", data={
        **fields, "groups_selected": copy_code, "mode": "add",
    }, follow_redirects=False).status_code == 303
    assert client.post("/system/catalog/move/node", data={
        "csrf": csrf, "node": menu_id, "placement": "root",
    }, follow_redirects=False).status_code == 303
    assert reader.get(path).status_code == 200
    assert client.post("/system/assignments", data={**fields, "mode": "remove"}, follow_redirects=False).status_code == 303
    assert reader.get(path).status_code == 200
    assert client.post("/system/assignments", data={
        **fields, "groups_selected": copy_code, "mode": "remove",
    }, follow_redirects=False).status_code == 303
    assert reader.get(path).status_code == 403
    assert reader.get("/session/menu-revision", params={"path": path}).status_code == 403
    assert client.post("/system/roles", data={
        "csrf": csrf, "code": code, "confirm_delete": "true",
    }, follow_redirects=False).status_code == 303
    assert client.post(f"/system/catalog/{menu_id}", data={
        "csrf": csrf, "operation": "branch", "confirm": "true",
    }, follow_redirects=False).status_code == 303
    assert reader.get(path).status_code == 404
    assert client.get("/system/logs").status_code == 200
    with psycopg.connect(database[0]) as db:
        assert not db.execute("select 1 from admin_core.role_menus where menu_id=%s", (menu_id,)).fetchone()
        assert db.execute("select 1 from admin_core.audit_logs where target='user_roles:remove'").fetchone()
        assert db.execute("select 1 from admin_core.audit_logs where action='role_copy'").fetchone()
        db.execute("delete from admin_core.roles where code=%s", (copy_code,))
        db.execute("delete from admin_core.menus where path='/pages/trang-moi-khong-mac-dinh'")
        db.execute("delete from admin_core.users where id=%s", (user_id,))
    reader.close()


def test_maxtool_accepts_published_releases_with_manual_tags():
    release = {"tag_name": "Foxit_PDF_Editor_Pro_2024.1.0.23997", "draft": False, "prerelease": False}
    assert published(release)
    assert not published({**release, "draft": True})
    assert not published({**release, "prerelease": True})


def test_maxtool_tag_preserves_name_and_normalizes_spaces():
    assert tag_from_title("LTE 4G WIFI DONGLE") == "LTE_4G_WIFI_DONGLE"
    assert tag_from_title("Bộ công cụ 1.2") == "Bộ_công_cụ_1.2"
    assert tag_from_title("Tool / bản..mới.lock") == "Tool_bản.mới_lock"
    with pytest.raises(ValueError):
        tag_from_title("!!!")


def test_maxtool_upload_is_admin_only(client, database, monkeypatch):
    assert client.get("/maxtool", follow_redirects=False).status_code == 303
    assert client.get("/maxtool/1/download/2", follow_redirects=False).status_code == 303
    assert sign_in(client).status_code == 303
    tool = {"id": 42, "name": "Tool mẫu", "description": "Mô tả",
            "assets": [{"id": 2, "download_name": "sample.zip", "label": ""}]}
    monkeypatch.setattr("app.presentation.controllers.list_tools", lambda token, page: ([tool], False))
    catalog = client.get("/maxtool").text
    assert "Đăng tool" in catalog
    assert '<th scope="col">Tool</th><th scope="col">Mô tả</th><th scope="col">Quản lý</th>' in catalog
    assert 'class="btn-primary" href="/maxtool/42/download/2"' in catalog
    assert 'href="/maxtool/42/edit"' in catalog
    received = []

    def publish(token, title, description, file):
        received.append((title, file.file.read()))

    monkeypatch.setattr("app.presentation.controllers.publish_tool", publish)
    fields = {"csrf": client.cookies["csrf"], "title": "Tool mẫu"}
    response = client.post("/maxtool/upload", data=fields, files={"file": ("sample.zip", b"test")},
                           follow_redirects=False)
    assert response.headers["location"] == "/maxtool?added=1"
    assert received == [("Tool mẫu", b"test")]
    with psycopg.connect(database[0]) as db:
        db.execute("delete from admin_core.user_roles")
        db.execute("insert into admin_core.user_roles select id,'legacy_maxtool' from admin_core.users where username='admin'")
    reader_catalog = client.get("/maxtool").text
    assert "Đăng tool" not in reader_catalog
    assert 'href="/maxtool/42/edit"' not in reader_catalog
    assert 'class="btn-primary" href="/maxtool/42/download/2"' in reader_catalog
    assert client.post("/maxtool/upload", data=fields, files={"file": ("sample.zip", b"test")}).status_code == 403
    assert len(received) == 1


def test_maxtool_admin_can_update_and_delete(client, database, monkeypatch):
    assert sign_in(client).status_code == 303
    tool = {"id": 42, "name": "Tool mẫu", "description": "Mô tả", "version": "1.0", "assets": []}
    monkeypatch.setattr("app.presentation.controllers.get_tool", lambda token, release_id: tool)
    changes, deleted = [], []

    def update(token, release_id, title, description, version, file):
        changes.append((release_id, title, version, file.file.read() if file else None))

    monkeypatch.setattr("app.presentation.controllers.update_tool", update)
    monkeypatch.setattr("app.presentation.controllers.delete_tool", lambda token, release_id: deleted.append(release_id))
    assert "Lưu cập nhật" in client.get("/maxtool/42/edit").text
    csrf = client.cookies["csrf"]
    fields = {"csrf": csrf, "release_id": "42", "title": "Đã sửa", "version": "2.0"}
    response = client.post("/maxtool/update", files={key: (None, val) for key, val in fields.items()},
                           follow_redirects=False)
    assert response.headers["location"] == "/maxtool?status=updated"
    response = client.post("/maxtool/update", data=fields, files={"file": ("new.zip", b"new")},
                           follow_redirects=False)
    assert response.headers["location"] == "/maxtool?status=updated"
    assert changes == [(42, "Đã sửa", "2.0", None), (42, "Đã sửa", "2.0", b"new")]
    assert client.post("/maxtool/42/delete", data={"csrf": csrf, "confirm": "no"}).status_code == 400
    assert client.post("/maxtool/42/delete", data={"csrf": "bad", "confirm": "yes"}).status_code == 403
    assert not deleted
    response = client.post("/maxtool/42/delete", data={"csrf": csrf, "confirm": "yes"}, follow_redirects=False)
    assert response.headers["location"] == "/maxtool?status=deleted"
    assert deleted == [42]
    with psycopg.connect(database[0]) as db:
        db.execute("delete from admin_core.user_roles")
    assert client.get("/maxtool/42/edit").status_code == 403
    assert client.post("/maxtool/42/delete", data={"csrf": csrf, "confirm": "yes"}).status_code == 403
    assert client.post("/maxtool/update", data=fields, files={"file": ("new.zip", b"new")}).status_code == 403


def test_eoffice_browser_is_permission_gated_and_embeds_viewer(client, database, monkeypatch):
    path = "/browser/eoffice"
    assert client.get(path, follow_redirects=False).status_code == 303
    assert sign_in(client).status_code == 303
    assert "Trình duyệt từ xa chưa được cấu hình." in client.get(path).text

    monkeypatch.setattr(client.app.state, "settings", replace(
        client.app.state.settings, browserless_token="test-token",
    ))
    assert 'id="eoffice-autostart"' in client.get(path).text
    assert "/static/eoffice.js" in client.get(path).text
    viewer = "https://production-sfo.browserless.io/example/live/index.html"
    monkeypatch.setattr("app.presentation.controllers.open_eoffice", lambda token: viewer)
    assert client.post(path, data={"csrf": "invalid"}).status_code == 403
    response = client.post(path, data={"csrf": client.cookies["csrf"]})
    assert response.status_code == 200
    assert viewer in response.text
    assert "test-token" not in response.text
    assert "frame-src https://production-sfo.browserless.io" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"

    def unavailable(token):
        raise RemoteBrowserUnavailable("connect")

    monkeypatch.setattr("app.presentation.controllers.open_eoffice", unavailable)
    failure = client.post(path, data={"csrf": client.cookies["csrf"]})
    assert failure.status_code == 503
    assert "Thử lại" in failure.text
    assert 'id="eoffice-autostart"' not in failure.text

    with psycopg.connect(database[0]) as db:
        db.execute("delete from admin_core.user_roles")
    assert client.get(path).status_code == 403


def test_session_login_errors_logout_and_audit(client, database):
    assert client.get("/account", follow_redirects=False).headers["location"] == "/login?notice=expired"
    assert sign_in(client, "wrong-password").status_code == 401
    response = sign_in(client)
    assert response.status_code == 303
    assert "HttpOnly" in response.headers["set-cookie"]
    assert client.get("/").status_code == 200
    assert client.get("/health").json() == {"status": "ok"}
    assert client.post("/logout", data={"csrf": "bad"}).status_code == 403
    assert client.post("/logout", data={"csrf": client.cookies["csrf"]}, follow_redirects=False).status_code == 303
    assert client.get("/audit", follow_redirects=False).status_code == 303
    assert ("login", "failure") in events(database)
    assert ("login", "success") in events(database)
    assert ("logout", "success") in events(database)


def test_profile_password_and_expiry(client, database):
    assert sign_in(client).status_code == 303
    token = client.cookies["session"]
    csrf = client.cookies["csrf"]
    assert client.post("/account/profile", data={"csrf": csrf, "full_name": "<script>alert(1)</script>"}).status_code == 200
    assert "&lt;script&gt;" in client.get("/account").text
    fields = {"csrf": csrf, "current": "bad", "new": "valid-phrase-824!", "confirmation": "valid-phrase-824!"}
    assert client.post("/account/password", data=fields).status_code == 400
    fields["current"] = "admin"
    response = client.post("/account/password", data=fields, follow_redirects=False)
    assert response.headers["location"] == "/login?notice=changed"
    client.cookies.set("session", token, domain="testserver.local", path="/")
    assert client.get("/account", follow_redirects=False).status_code == 303
    assert sign_in(client, fields["new"]).status_code == 303
    with psycopg.connect(database[0]) as db:
        db.execute("update admin_core.sessions set expires_at = now() - interval '1 second'")
    assert client.get("/account", follow_redirects=False).status_code == 303
    assert ("profile_update", "success") in events(database)
    assert ("password_change", "success") in events(database)


def test_permissions_rls_and_atomic_profile(client, database):
    assert sign_in(client).status_code == 303
    with psycopg.connect(database[0], autocommit=True) as db:
        db.execute("set role foundation_test_guest")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute("select * from admin_core.audit_logs")
        db.execute("reset role")
        db.execute("grant usage on schema admin_core to foundation_test_guest")
        db.execute("grant select on admin_core.audit_logs to foundation_test_guest")
        db.execute("set role foundation_test_guest")
        assert db.execute("select count(*) from admin_core.audit_logs").fetchone()[0] == 0
        db.execute("reset role")
        db.execute("set role foundation_test_web")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute("delete from admin_core.audit_logs")
        db.execute("reset role")
        db.execute("delete from admin_core.user_roles")
    assert client.get("/audit/export").status_code == 403
    assert client.get("/account").status_code == 403
    with psycopg.connect(database[0]) as db:
        db.execute("insert into admin_core.user_roles select id, 'super_admin' from admin_core.users")
        db.execute("revoke insert on admin_core.audit_logs from admin_app")
    response = client.post("/account/profile", data={"csrf": client.cookies["csrf"], "full_name": "rollback"})
    assert response.status_code == 503
    with psycopg.connect(database[0]) as db:
        assert db.execute("select full_name from admin_core.users").fetchone()[0] != "rollback"


def test_audit_filter_pagination_export_and_login_limit(client, database):
    assert sign_in(client).status_code == 303
    with psycopg.connect(database[0]) as db:
        db.execute("""
            insert into admin_core.audit_logs (username, module, action, description, result, severity, request_id)
            select 'admin', 'account', 'profile_update', 'fixture-note-' || n, 'success', 'info', gen_random_uuid()
            from generate_series(1, 28) n
        """)
    query = "username=admin&action=profile_update&module=account&result=success&severity=info&q=fixture-note"
    response = client.get(f"/audit?{query}")
    assert response.text.count("data-audit-detail") == 25
    assert "Trang tiếp" in response.text
    assert client.get(f"/audit?page=2&{query}").text.count("data-audit-detail") == 3
    assert client.get(f"/audit/export?{query}").text.count("fixture-note-") == 28
    assert client.get("/audit?start=invalid").status_code == 400
    for _ in range(7):
        assert sign_in(client, "bad").status_code == 401
    assert sign_in(client, "bad").status_code == 429


def test_time_and_csv_sanitization():
    filters = audit_filters({"start": "2026-12-01", "end": "2026-12-01"})
    assert filters["start"].astimezone(UTC).isoformat() == "2026-11-30T17:00:00+00:00"
    assert filters["end"].astimezone(UTC).isoformat() == "2026-12-01T17:00:00+00:00"
    assert safe_cell("  =1+1").startswith("'")
    assert safe_cell("\nTEXT").startswith("'")


def test_production_credentials_and_secure_cookie(clean_database):
    admin_dsn, runtime = clean_database
    settings = Settings(runtime, "https://testserver", "production")
    with TestClient(create_app(settings), base_url=settings.base_url) as browser:
        browser.get("/login")
        password = "valid-phrase-824!"
        fields = {"username": "admin", "password": "admin", "csrf": browser.cookies["__Host-csrf"]}
        assert browser.post("/login", data=fields).status_code == 401
        with psycopg.connect(admin_dsn) as db:
            db.execute("update admin_core.users set password_hash = %s", (hasher.hash(password),))
        fields["password"] = password
        response = browser.post("/login", data=fields, follow_redirects=False)
        assert response.status_code == 303
        session = response.headers.get_list("set-cookie")[0]
        assert session.startswith("__Host-session=")
        assert "Secure" in session and "HttpOnly" in session and "SameSite=strict" in session
        assert response.headers["Strict-Transport-Security"] == "max-age=31536000"


def test_development_start_seeds_once(clean_database, monkeypatch):
    admin_dsn, runtime = clean_database
    settings = Settings(runtime, "http://testserver", "development")
    with psycopg.connect(admin_dsn) as db:
        db.execute("delete from admin_core.users where username = 'admin'")
    with TestClient(create_app(settings)) as browser:
        assert sign_in(browser).status_code == 303
    changed_hash = hasher.hash("valid-phrase-824!")
    with psycopg.connect(admin_dsn) as db:
        original_id = db.execute("""
            update admin_core.users set password_hash = %s where username = 'admin'
            returning id
        """, (changed_hash,)).fetchone()[0]
    monkeypatch.delenv("MIGRATION_DATABASE_URL")
    with TestClient(create_app(settings)) as browser:
        assert sign_in(browser, "valid-phrase-824!").status_code == 303
    with psycopg.connect(admin_dsn) as db:
        assert db.execute("select id from admin_core.users where username = 'admin'").fetchall() == [(original_id,)]
