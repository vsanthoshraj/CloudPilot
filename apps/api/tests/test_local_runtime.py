import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from cloudpilot.auth.routes import SESSION
from cloudpilot.auth.service import csrf_token
from cloudpilot.auth.store import LIFETIME, digest
from cloudpilot.local_runtime import Command, Pulse
from cloudpilot.main import app
from cloudpilot.models import AuthSession, Identity, Membership, Organization, Project, User

SHA = "a" * 40
SLOT = {"state": "empty", "head": SHA}


def test_limits() -> None:
    for change in [{"action": "promote"}, {"branch": "other"}, {"sha": "latest"}, {"path": "/tmp"}]:
        with pytest.raises(ValidationError):
            Command.model_validate({"action": "build", "branch": "develop", "sha": SHA, **change})
    for url in [
        "https://example.com",
        "http://127.0.0.1:8100",
        "http://cp-pair-1111111111111111-develop-1111111111.localhost:1234",
    ]:
        with pytest.raises(ValidationError):
            Pulse.model_validate(
                {"main": {**SLOT, "state": "running", "url": url}, "develop": SLOT}
            )


@pytest.mark.integration
@pytest.mark.skipif(os.getenv("RUN_INTEGRATION") != "1", reason="disposable stack")
def test_agent_connection_and_revocation() -> None:
    now = datetime.now(UTC)
    handle = uuid4().hex
    with TestClient(app, base_url="https://testserver") as client, Session(app.state.engine) as db:
        org = Organization(name="Local", slug=uuid4().hex)
        user = User(email=handle + "@example.invalid", display_name="Runtime")
        db.add_all([org, user])
        db.flush()
        identity = Identity(
            user_id=user.id,
            issuer="https://accounts.example.test",
            subject=handle,
            email=user.email,
        )
        project = Project(organization_id=org.id, slug="local", config={})
        member = Membership(organization_id=org.id, user_id=user.id, role="owner")
        db.add_all([identity, project, member])
        db.flush()
        db.add(
            AuthSession(
                identity_id=identity.id,
                handle_digest=digest(handle),
                last_seen=now,
                expires_at=now + LIFETIME,
            )
        )
        db.commit()
        route = f"/api/v1/organizations/{org.id}/projects/{project.id}/runtime"
        headers = {"origin": app.state.settings.web_origin, "X-CSRF-Token": csrf_token(handle)}
        assert client.get(route).status_code == 401
        client.cookies.set(SESSION, handle)
        assert client.post(route + "/pair").status_code == 403
        assert (
            client.post(
                route.replace(str(project.id), str(uuid4())) + "/pair", headers=headers
            ).status_code
            == 404
        )
        code = client.post(route + "/pair", headers=headers).json()["code"]
        proof = {"Authorization": "Bearer " + code}
        connect = "/api/local-agent/connect"
        key = "pair:code:" + digest(code)
        assert 0 < app.state.redis.ttl(key) <= 180
        app.state.redis.expire(key, 0)
        assert client.post(connect, headers=proof).status_code == 401
        code = client.post(route + "/pair", headers=headers).json()["code"]
        proof = {"Authorization": "Bearer " + code}
        token = client.post(connect, headers=proof).json()["token"]
        assert client.post(connect, headers=proof).status_code == 401
        auth = {"Authorization": "Bearer " + token}
        pulse = {"main": SLOT, "develop": SLOT}
        poll = "/api/local-agent/poll"
        assert client.post(poll, json=pulse).status_code == 401
        assert client.post(poll, headers=auth, json=pulse).json()["job"] is None
        job = {"action": "build", "branch": "develop", "sha": SHA}
        stack = {**SLOT, "services": {"db": False, "web": False, "api": False}}
        pulse = {"main": stack, "develop": stack}
        assert client.post(poll, headers=auth, json=pulse).status_code == 200
        for change in [{"branch": "main"}, {"action": "restart"}]:
            assert client.post(route, headers=headers, json={**job, **change}).status_code == 409
        assert client.post(route, headers=headers, json={**job, "sha": "b" * 40}).status_code == 409
        assert client.post(route, headers=headers, json=job).status_code == 200
        assert client.post(route, headers=headers, json=job).status_code == 409
        claimed = client.post(poll, headers=auth, json=pulse).json()["job"]
        assert claimed["sha"] == SHA
        assert client.post(poll, headers=auth, json=pulse).json()["job"] is None
        client.post(
            poll, headers=auth, json={**pulse, "completed": claimed["id"], "result": "failed"}
        )
        status = client.get(route).json()
        assert status["job"] is None and status["events"][0]["state"] == "failed"
        member.role = "viewer"
        db.commit()
        assert client.post(poll, headers=auth, json=pulse).status_code == 403
        assert client.post(route, headers=headers, json=job).status_code == 403
        member.role = "owner"
        db.commit()
        assert client.post(route + "/disconnect", headers=headers).status_code == 200
        assert client.post(poll, headers=auth, json=pulse).status_code == 401


def test_campus_health_contract() -> None:
    healthy = {"web": True, "api": True, "db": True}
    row = {
        **SLOT,
        "state": "running",
        "commit": SHA,
        "services": healthy,
        "url": "http://cp-pair-1111111111111111-main-1111111111.localhost:1234",
    }
    dev = {**SLOT, "state": "unhealthy", "services": {**healthy, "db": False}}
    Pulse.model_validate({"main": row, "develop": dev})
    for change in [{"services": dev["services"]}, {"services": None}, {"commit": None}]:
        with pytest.raises(ValidationError):
            Pulse.model_validate({"main": {**row, **change}, "develop": dev})
