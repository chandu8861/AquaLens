import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import models  # noqa: F401  (registers tables)
from app.db.database import Base, get_db
from app.db.seed import seed_if_empty
from app.main import app


@pytest.fixture(scope="session")
def client(tmp_path_factory):
    """Isolated SQLite DB via dependency_overrides — tests never touch the live DB."""
    tmp_dir = tmp_path_factory.mktemp("aqualens-test")
    engine = create_engine(
        f"sqlite:///{tmp_dir.as_posix()}/test_aqualens.db",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    db = TestingSession()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.pop(get_db, None)
    engine.dispose()


def login(client, email, password):
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]


@pytest.fixture(scope="session")
def citizen_headers(client):
    headers, _ = login(client, "citizen@aqualens.local", "Citizen@123")
    return headers


@pytest.fixture(scope="session")
def admin_headers(client):
    headers, _ = login(client, "admin@aqualens.local", "Admin@123")
    return headers


@pytest.fixture(scope="session")
def researcher_headers(client):
    headers, _ = login(client, "researcher@aqualens.local", "Research@123")
    return headers
