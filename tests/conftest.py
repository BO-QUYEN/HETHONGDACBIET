import os
import socket
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
import uvicorn
from fastapi.testclient import TestClient

from app.bootstrap import initialize
from app.core.security import hasher
from app.main import create_app
from app.settings import Settings


@pytest.fixture(scope="session")
def database(monkeypatch_session):
    dsn = os.environ["TEST_DATABASE_URL"]
    parsed = urlsplit(dsn)
    assert parsed.hostname in {"localhost", "127.0.0.1"}
    assert parsed.path == "/admin_foundation_test"
    with psycopg.connect(dsn, autocommit=True) as db:
        for migration in sorted(Path("supabase/migrations").glob("*.sql")):
            db.execute(migration.read_text(encoding="utf-8"))
        db.execute("create role foundation_test_web login password 'runtime-test-only' in role admin_app")
        db.execute("create role foundation_test_guest")
    netloc = f"foundation_test_web:runtime-test-only@{parsed.hostname}:{parsed.port or 5432}"
    runtime = urlunsplit(parsed._replace(netloc=netloc))
    monkeypatch_session.setenv("MIGRATION_DATABASE_URL", dsn)
    settings = Settings(runtime, "http://testserver", "development")
    initialize(settings)
    initialize(settings)
    try:
        yield dsn, runtime
    finally:
        with psycopg.connect(dsn, autocommit=True) as db:
            db.execute("drop schema admin_core cascade")
            db.execute("drop role foundation_test_web, foundation_test_guest, admin_app")


@pytest.fixture(scope="session")
def monkeypatch_session():
    with pytest.MonkeyPatch.context() as patch:
        yield patch


@pytest.fixture
def clean_database(database):
    dsn, _ = database
    with psycopg.connect(dsn) as db:
        db.execute("truncate admin_core.sessions, admin_core.login_limits, admin_core.audit_logs")
    yield database
    with psycopg.connect(dsn) as db:
        db.execute("grant insert on admin_core.audit_logs to admin_app")
        db.execute("insert into admin_core.user_roles select id, 'super_admin' from admin_core.users on conflict do nothing")
        db.execute("update admin_core.users set full_name = 'Quản trị viên', password_hash = %s",
                   (hasher.hash("admin"),))


@pytest.fixture
def client(clean_database):
    _, runtime = clean_database
    with TestClient(create_app(Settings(runtime, "http://testserver", "test"))) as browser:
        yield browser


@pytest.fixture
def server(database):
    dsn, runtime = database
    with psycopg.connect(dsn) as db:
        db.execute("truncate admin_core.sessions, admin_core.login_limits, admin_core.audit_logs")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        base_url = f"http://127.0.0.1:{port}"
        app = create_app(Settings(runtime, base_url, "development"))
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.03)
            assert server.started
            yield base_url
        finally:
            server.should_exit = True
            thread.join(timeout=10)
