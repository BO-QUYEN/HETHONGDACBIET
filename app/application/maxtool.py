import re
from contextlib import contextmanager
from urllib.parse import quote, urlsplit
from uuid import uuid4

import httpx

REPO = "https://api.github.com/repos/BO-QUYEN/MAXTOOL"
UPLOAD = "https://uploads.github.com/repos/BO-QUYEN/MAXTOOL/releases"
ASSET_HOSTS = {"release-assets.githubusercontent.com", "objects.githubusercontent.com",
               "github-releases.githubusercontent.com"}
WEB_UPLOAD_LIMIT_MB = 99
WEB_UPLOAD_LIMIT = WEB_UPLOAD_LIMIT_MB * 1_000_000
UPLOAD_PATH = "/maxtool/upload"
UPDATE_PATH = "/maxtool/update"
MULTIPART_PATHS = {UPLOAD_PATH, UPDATE_PATH}
VERSION_PREFIX = "Phiên bản: "


class MaxToolUnavailable(Exception):
    pass


class MaxToolNotFound(Exception):
    pass


@contextmanager
def repository(token):
    if not token:
        raise MaxToolUnavailable("Kho Max tool chưa được cấu hình.")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    try:
        with httpx.Client(headers=headers, timeout=30) as client:
            info = client.get(REPO)
            info.raise_for_status()
            if info.json().get("private") is not True:
                raise MaxToolUnavailable("Kho MAXTOOL phải ở chế độ Private.")
            yield client
    except (httpx.HTTPError, ValueError):
        raise MaxToolUnavailable("Không thể kết nối kho Max tool.") from None


def published(release):
    return not release["draft"] and not release["prerelease"]


def tool_details(release):
    body = release["body"] or ""
    first, separator, rest = body.partition("\n\n")
    version = first.removeprefix(VERSION_PREFIX) if separator and first.startswith(VERSION_PREFIX) else ""
    assets = [{**asset, "download_name": download_name(asset)} for asset in release["assets"]]
    return {**release, "version": version, "description": rest if version else body, "assets": assets}


def download_name(asset):
    name = asset["name"]
    if (asset.get("label") or "").startswith(VERSION_PREFIX):
        return re.sub(r"^[a-f0-9]{10}-", "", name)
    return name


def release_body(description, version):
    return f"{VERSION_PREFIX}{version}\n\n{description}" if version else description


def fetch_tool(client, release_id):
    response = client.get(f"{REPO}/releases/{release_id}")
    if response.status_code == 404:
        raise MaxToolNotFound
    response.raise_for_status()
    release = response.json()
    if not published(release):
        raise MaxToolNotFound
    return tool_details(release)


def get_tool(token, release_id):
    with repository(token) as client:
        return fetch_tool(client, release_id)


def list_tools(token, page):
    with repository(token) as client:
        response = client.get(f"{REPO}/releases", params={"per_page": 24, "page": page})
        response.raise_for_status()
        releases = response.json()
        return [tool_details(release) for release in releases if published(release) and release["assets"]], "next" in response.links


def asset_filename(file):
    filename = re.sub(r"[^a-zA-Z0-9._-]+", "-", file.filename or "").strip(".-")[:120]
    if not filename or not file.size:
        raise ValueError("Chọn một tệp có nội dung.")
    if file.size > WEB_UPLOAD_LIMIT:
        raise ValueError(f"Tệp vượt {WEB_UPLOAD_LIMIT_MB} MB. Hãy đăng tệp qua GitHub Releases.")
    return filename


def upload_asset(client, release_id, file, filename, label=None):
    params = {"name": filename}
    if label:
        params["label"] = label
    response = client.post(f"{UPLOAD}/{release_id}/assets", params=params,
                           headers={"Content-Type": "application/octet-stream",
                                    "Content-Length": str(file.size)},
                           content=iter(lambda: file.file.read(1024 * 1024), b""))
    response.raise_for_status()
    return response.json()


def tag_from_title(title):
    tag = re.sub(r"[^\w.-]+", "_", title)
    tag = re.sub(r"\.{2,}", ".", tag)
    tag = tag.encode("utf-8")[:200].decode("utf-8", errors="ignore").strip("._-")
    if tag.endswith(".lock"):
        tag = f"{tag[:-5]}_lock"
    if not tag:
        raise ValueError("Tên tool phải có chữ hoặc số để tạo tag.")
    return tag


def publish_tool(token, title, description, file):
    filename = asset_filename(file)
    tag = tag_from_title(title)
    with repository(token) as client:
        existing = client.get(f"{REPO}/git/ref/tags/{quote(tag, safe='')}")
        if existing.is_success:
            raise MaxToolUnavailable("Tag đã tồn tại. Hãy cập nhật tool hiện có hoặc chọn tên khác.")
        if existing.status_code != 404:
            existing.raise_for_status()
        created = client.post(f"{REPO}/releases", json={
            "tag_name": tag, "name": title, "body": description,
            "draft": True, "make_latest": "false",
        })
        created.raise_for_status()
        release_id = int(created.json()["id"])
        try:
            upload_asset(client, release_id, file, filename)
            client.patch(f"{REPO}/releases/{release_id}", json={"draft": False}).raise_for_status()
        except httpx.HTTPError:
            try:
                # A timed-out publish can already have succeeded. Only clean up drafts.
                state = client.get(f"{REPO}/releases/{release_id}")
                if state.is_success and state.json()["draft"]:
                    client.delete(f"{REPO}/releases/{release_id}")
            except (httpx.HTTPError, ValueError):
                pass
            raise


def update_tool(token, release_id, title, description, version, file=None):
    if version and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{0,39}", version):
        raise ValueError("Phiên bản chỉ dùng chữ, số và các dấu . _ + -.")
    if file and not version:
        raise ValueError("Nhập số phiên bản cho tệp mới.")
    filename = asset_filename(file) if file else None
    with repository(token) as client:
        tool = fetch_tool(client, release_id)
        if file and (version == tool["version"] or any(
            asset.get("label") == f"{VERSION_PREFIX}{version}" for asset in tool["assets"]
        )):
            raise MaxToolUnavailable("Phiên bản này đã có tệp. Chọn số phiên bản mới.")
        uploaded = None
        if file:
            uploaded = upload_asset(client, release_id, file, f"{uuid4().hex[:10]}-{filename}",
                                    f"{VERSION_PREFIX}{version}")
        try:
            client.patch(f"{REPO}/releases/{release_id}", json={
                "name": title, "body": release_body(description, version),
            }).raise_for_status()
        except httpx.HTTPStatusError:
            if uploaded:
                try:
                    client.delete(f"{REPO}/releases/assets/{int(uploaded['id'])}")
                except httpx.HTTPError:
                    pass
            raise


def delete_tool(token, release_id):
    with repository(token) as client:
        fetch_tool(client, release_id)
        client.delete(f"{REPO}/releases/{release_id}").raise_for_status()


def open_download(token, release_id, asset_id, resources):
    client = resources.enter_context(repository(token))
    release = client.get(f"{REPO}/releases/{release_id}")
    if release.status_code == 404:
        return None
    release.raise_for_status()
    data = release.json()
    asset = next((item for item in data["assets"] if item["id"] == asset_id), None)
    if not published(data) or not asset:
        return None
    result = resources.enter_context(client.stream(
        "GET", f"{REPO}/releases/assets/{asset_id}", headers={"Accept": "application/octet-stream"},
    ))
    if result.status_code == 302:
        location = result.headers.get("location", "")
        target = urlsplit(location)
        if target.scheme != "https" or target.netloc not in ASSET_HOSTS:
            raise MaxToolUnavailable("GitHub trả về địa chỉ tải không hợp lệ.")
        delivery = resources.enter_context(httpx.Client(timeout=30))
        result = resources.enter_context(delivery.stream("GET", location))
    result.raise_for_status()
    return download_name(asset), result
