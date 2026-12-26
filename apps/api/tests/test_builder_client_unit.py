import os
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
import requests
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from cloudpilot.builder_client import (
    BuilderConfigError,
    BuilderDispatchError,
    dispatch_build_and_push,
)
from cloudpilot.config import Settings
from cloudpilot.models import Deployment, Environment, Organization, Project, ReleaseEvent


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(_type: object, _compiler: object, **_kw: object) -> str:
    return "JSON"


def _settings(*, url: str = "", token: str = "") -> Settings:
    return Settings(
        postgres_password=SecretStr("test-password"),
        builder_url=url,
        builder_token=SecretStr(token),
    )


def test_dispatch_requires_configured_builder() -> None:
    with pytest.raises(BuilderConfigError):
        dispatch_build_and_push(_settings(), {"deployment_id": str(uuid4())})
    with pytest.raises(BuilderConfigError):
        dispatch_build_and_push(
            _settings(url="ftp://builder:8090", token="secret"),
            {"deployment_id": str(uuid4())},
        )


def test_dispatch_success_and_error_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    class _OkResp:
        status_code = 200

        def json(self) -> dict[str, Any]:
            return {"status": "successful", "image_digest": f"sha256:{'a' * 64}"}

    seen: dict[str, Any] = {}

    def fake_post(url: str, **kwargs: Any) -> _OkResp:
        seen["url"] = url
        seen["headers"] = kwargs["headers"]
        return _OkResp()

    monkeypatch.setattr("cloudpilot.builder_client.requests.post", fake_post)
    out = dispatch_build_and_push(
        _settings(url="http://builder:8090/", token="tok-123"),
        {"deployment_id": str(uuid4())},
    )
    assert seen["url"] == "http://builder:8090/build-and-push"
    assert seen["headers"] == {"Authorization": "Bearer tok-123"}
    assert out["status"] == "successful"

    class _ErrResp:
        status_code = 502

        def json(self) -> dict[str, Any]:
            return {}

    monkeypatch.setattr("cloudpilot.builder_client.requests.post", lambda *_a, **_kw: _ErrResp())
    with pytest.raises(BuilderDispatchError, match="HTTP 502"):
        dispatch_build_and_push(_settings(url="http://builder:8090", token="tok-123"), {})

    def boom(*_a: Any, **_kw: Any) -> None:
        raise requests.Timeout("timed out")

    monkeypatch.setattr("cloudpilot.builder_client.requests.post", boom)
    with pytest.raises(BuilderDispatchError, match="Timeout"):
        dispatch_build_and_push(_settings(url="http://builder:8090", token="tok-123"), {})


def test_worker_execute_remote_build(monkeypatch: pytest.MonkeyPatch) -> None:
    os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/0")
    worker_dir = str(Path(__file__).resolve().parents[2] / "worker")
    if worker_dir not in sys.path:
        sys.path.insert(0, worker_dir)
    import worker

    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    for table in (
        Organization.__table__,
        Project.__table__,
        Environment.__table__,
        Deployment.__table__,
        ReleaseEvent.__table__,
    ):
        table.create(engine)

    dep_id = uuid4()
    with Session(engine) as db, db.begin():
        org = Organization(slug="org-1", name="Org 1")
        db.add(org)
        db.flush()
        proj = Project(organization_id=org.id, slug="app-1")
        db.add(proj)
        db.flush()
        env = Environment(project_id=proj.id, name="production", kind="production")
        db.add(env)
        db.flush()
        db.add(
            Deployment(
                id=dep_id,
                environment_id=env.id,
                request_key=uuid4(),
                commit_sha="abc1234",
                branch="main",
                rehearsal=False,
                status="queued",
            )
        )

    monkeypatch.setattr(worker, "worker_engine", lambda: engine)
    monkeypatch.setattr(worker, "Settings", lambda: _settings(url="http://builder:8090", token="t"))
    monkeypatch.setattr(
        worker,
        "dispatch_build_and_push",
        lambda *_a, **_kw: {
            "status": "successful",
            "image_digest": f"sha256:{'b' * 64}",
            "ecr_image_uri": "123456789012.dkr.ecr.ap-south-1.amazonaws.com/app:abc1234",
            "logs": "Image built.",
        },
    )

    res = worker.execute_remote_build(str(dep_id), "app-1", "AAAA")
    assert res["status"] == "successful"
    assert res["image_digest"] == f"sha256:{'b' * 64}"

    with Session(engine) as db:
        dep = db.get_one(Deployment, dep_id)
        assert dep.status == "successful"
        assert dep.image_digest == f"sha256:{'b' * 64}"
        events = list(db.scalars(select(ReleaseEvent.message)).all())
        assert len(events) == 2
        assert "Dispatched to builder microservice" in events[0]
        assert "123456789012.dkr.ecr.ap-south-1.amazonaws.com/app:abc1234" in events[1]
    engine.dispose()
