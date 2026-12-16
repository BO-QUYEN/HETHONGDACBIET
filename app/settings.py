import os
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

from dotenv import load_dotenv

load_dotenv()


def verify_full(dsn):
    return parse_qs(urlsplit(dsn).query, keep_blank_values=True).get("sslmode") == ["verify-full"]


@dataclass(frozen=True)
class Settings:
    database_url: str
    base_url: str
    environment: str
    browserless_token: str = field(default="", repr=False)
    maxtool_token: str = field(default="", repr=False)

    @classmethod
    def from_env(cls):
        environment = os.getenv("APP_ENV", "production")
        base_url = os.getenv("BASE_URL", "").rstrip("/")
        database_url = os.getenv("DATABASE_URL", "")
        url = urlsplit(base_url)
        if environment not in {"development", "production", "test"}:
            raise RuntimeError("APP_ENV không hợp lệ")
        if not database_url or not url.hostname or url.path or url.query or url.fragment or url.username:
            raise RuntimeError("Cần cấu hình DATABASE_URL và BASE_URL")
        db = urlsplit(database_url)
        if db.scheme not in {"postgresql", "postgres"}:
            raise RuntimeError("DATABASE_URL phải sử dụng PostgreSQL")
        if environment == "production" and (url.scheme != "https" or not verify_full(database_url)):
            raise RuntimeError("Production yêu cầu HTTPS và sslmode=verify-full")
        if url.scheme not in {"https", "http"}:
            raise RuntimeError("BASE_URL phải sử dụng HTTP hoặc HTTPS")
        return cls(database_url, base_url, environment, os.getenv("BROWSERLESS_TOKEN", "").strip(),
                   os.getenv("MAXTOOL_GITHUB_TOKEN", "").strip())

    @property
    def secure(self):
        return self.base_url.startswith("https://")

    def cookie(self, name):
        return f"__Host-{name}" if self.secure else name
