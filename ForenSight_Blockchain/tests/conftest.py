import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.config.settings import settings
from app.database.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"
    ev_dir = tmp_path / "evidence"
    key_dir = tmp_path / "keys"
    ev_dir.mkdir(parents=True, exist_ok=True)
    key_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setattr(settings, "EVIDENCE_STORAGE_DIR", ev_dir)
    monkeypatch.setattr(settings, "SIGNING_PRIVATE_KEY_PATH", key_dir / "signing.pem")
    monkeypatch.setattr(settings, "SIGNING_PUBLIC_KEY_PATH", key_dir / "signing.pub")
    monkeypatch.setattr(settings, "ANCHORING_ENABLED", False)
    # The fixture creates its own temporary test database below.
    monkeypatch.setattr("app.main.init_db", lambda: None)

    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c, ev_dir
    app.dependency_overrides.clear()
