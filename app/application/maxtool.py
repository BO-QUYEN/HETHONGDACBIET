import re
from contextlib import contextmanager
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

REPO = "https://api.github.com/repos/BO-QUYEN/MAXTOOL"
UPLOAD = "https://uploads.github.com/repos/BO-QUYEN/MAXTOOL/releases"
ASSET_HOSTS = {"release-assets.githubusercontent.com", "objects.githubusercontent.com",
               "github-releases.githubusercontent.com"}
GITHUB_ASSET_LIMIT = 2 * 1024 ** 3
UPLOAD_PATH = "/maxtool/upload"
TAG_PREFIX = "maxtool-"


class MaxToolUnavailable(Exception):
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
    return release["tag_name"].startswith(TAG_PREFIX) and not release["draft"] and not release["prerelease"]


def list_tools(token, page):
    with repository(token) as client:
        response = client.get(f"{REPO}/releases", params={"per_page": 24, "page": page})
        response.raise_for_status()
        releases = response.json()
        return [release for release in releases if published(release) and release["assets"]], "next" in response.links


def publish_tool(token, title, description, file):
    filename = re.sub(r"[^a-zA-Z0-9._-]+", "-", file.filename or "").strip(".-")[:120]
    if not filename or not file.size:
        raise ValueError("Chọn một tệp có nội dung.")
    if file.size >= GITHUB_ASSET_LIMIT:
        raise ValueError("GitHub Releases yêu cầu mỗi tệp nhỏ hơn 2 GiB.")
    with repository(token) as client:
        created = client.post(f"{REPO}/releases", json={
            "tag_name": f"{TAG_PREFIX}{uuid4().hex}", "name": title, "body": description,
            "draft": True, "make_latest": "false",
        })
        created.raise_for_status()
        release_id = int(created.json()["id"])
        try:
            response = client.post(f"{UPLOAD}/{release_id}/assets", params={"name": filename},
                                   headers={"Content-Type": "application/octet-stream",
                                            "Content-Length": str(file.size)},
                                   content=iter(lambda: file.file.read(1024 * 1024), b""))
            response.raise_for_status()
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
    return asset["name"], result
