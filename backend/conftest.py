from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.engines import route_optimization
from app.models.route_cache import RouteCache


@pytest.fixture(autouse=True)
def isolated_route_cache(monkeypatch):
    """Keep route-cache tests independent while using real SQLite persistence."""
    database_path = Path(__file__).parent / f".route-cache-test-{uuid4().hex}.sqlite3"
    cache_engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={"check_same_thread": False},
    )
    RouteCache.metadata.create_all(cache_engine)
    monkeypatch.setattr(
        route_optimization,
        "SessionLocal",
        sessionmaker(bind=cache_engine, expire_on_commit=False),
    )
    yield database_path
    cache_engine.dispose()
    database_path.unlink(missing_ok=True)
