"""Session-bound local deployments. Only the explicitly paired host touches Docker."""

import json
import secrets
from datetime import UTC, datetime
from time import time
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from redis import Redis

from cloudpilot.auth.access import require_permission
from cloudpilot.auth.routes import SESSION, Actor, Service
from cloudpilot.auth.service import Principal
from cloudpilot.auth.store import IDLE, digest
from cloudpilot.models import AuthSession, User
from cloudpilot.projects import _get_owned_project

router = APIRouter()
PATH = "/api/v1/organizations/{organization_id}/projects/{project_id}/runtime"
Branch = Literal["main", "develop"]
Action = Literal["build", "start", "stop", "restart", "rollback"]
SHA = r"^[a-f0-9]{40}$"
TTL = 4 * 3600


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Command(Contract):
    action: Action
    branch: Branch
    sha: str = Field(pattern=SHA)


class Services(Contract):
    web: bool
    api: bool
    db: bool


class Slot(Contract):
    services: Services | None = None
    head: str = Field(pattern=SHA)
    commit: str | None = Field(default=None, pattern=SHA)
    state: Literal["empty", "running", "unhealthy", "stopped"]
    url: str | None = Field(
        default=None,
        pattern=r"^http://cp-pair-[a-f0-9]{16}-(main|develop)-[a-f0-9]{10}\.localhost:[1-9][0-9]{3,4}$",
    )
    rollback: bool = False


class Pulse(Contract):
    main: Slot
    develop: Slot
    completed: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    result: Literal["success", "failed", "changed", "unhealthy"] | None = None

    @model_validator(mode="after")
    def validate_pair(self) -> "Pulse":
        if bool(self.completed) != bool(self.result):
            raise ValueError("Missing job outcome")
        if bool(self.main.services) != bool(self.develop.services):
            raise ValueError("Inconsistent branch profiles")
        for branch in ("main", "develop"):
            slot = getattr(self, branch)
            if (
                slot.services
                and slot.state == "running"
                and (not slot.commit or not all(slot.services.model_dump().values()))
            ):
                raise ValueError("Incomplete stack")
            if (slot.state == "running") != bool(slot.url):
                raise ValueError("Only provide healthy URLs")
            if slot.url and (
                f"-{branch}-" not in slot.url or int(slot.url.rsplit(":", 1)[1]) > 65535
            ):
                raise ValueError("Wrong branch URL")
        return self


class Binding(Contract):
    org: str
    project: str
    session: str
    user: str
    repository: str

    def key(self) -> str:
        return f"pair:{self.org}:{self.project}:{self.session}:{digest(self.repository)}"


def binding(service: Service, actor: Principal, org: UUID, project_id: UUID) -> Binding:
    require_permission(service.db, actor, org, "project.manage")
    project = _get_owned_project(service, org, project_id)
    if project.archived_at:
        raise HTTPException(409, "Archived project.")
    return Binding(
        org=str(org),
        project=str(project_id),
        session=str(actor.session.id),
        user=str(actor.user.id),
        repository=project.config.get("github_repository_full_name") or "",
    )


def bearer(request: Request) -> str:
    value = request.headers.get("authorization", "")
    if not value.startswith("Bearer ") or len(value) > 100 or len(value) < 35:
        raise HTTPException(401, "Invalid agent authorization.")
    return digest(value[7:])


def resolve_agent(service: Service, raw: bytes | str | None) -> Binding:
    if not raw:
        raise HTTPException(401, "Reconnect the local agent.")
    bound = Binding.model_validate_json(raw)
    session = service.db.get(AuthSession, UUID(bound.session))
    user = service.db.get(User, UUID(bound.user))
    now = datetime.now(UTC)
    if (
        not session
        or not user
        or session.revoked_at
        or session.expires_at <= now
        or session.last_seen <= now - IDLE
    ):
        raise HTTPException(401, "Session expired.")
    if binding(service, Principal(session, user), UUID(bound.org), UUID(bound.project)) != bound:
        raise HTTPException(403, "Project changed.")
    return bound


def record(cache: Redis, key: str, job: dict[str, Any], state: str) -> None:
    entry = dict(
        action=job["action"], branch=job["branch"], sha=job["sha"], state=state, at=int(time())
    )
    with cache.pipeline() as pipe:
        pipe.lpush(key + ":events", json.dumps(entry))
        pipe.ltrim(key + ":events", 0, 9)
        pipe.expire(key + ":events", TTL)
        pipe.execute()


@router.post(PATH + "/pair")
def issue(
    organization_id: UUID, project_id: UUID, request: Request, actor: Actor, service: Service
) -> dict[str, str]:
    cache: Redis = request.app.state.redis
    bound = binding(service, actor, organization_id, project_id)
    code = secrets.token_urlsafe(24)
    cache.set("pair:code:" + digest(code), bound.model_dump_json(), ex=180)
    cache.set(bound.key() + ":pending", digest(code), ex=180)
    return {"code": code}


@router.post("/api/local-agent/connect")
def connect(request: Request, service: Service) -> dict[str, str]:
    cache: Redis = request.app.state.redis
    code = bearer(request)
    bound = resolve_agent(service, cache.getdel("pair:code:" + code))
    key = bound.key()
    if cache.get(key + ":pending") != code.encode() or cache.exists(key + ":job"):
        raise HTTPException(409, "Request a new pairing code when idle.")
    token = secrets.token_urlsafe(32)
    with cache.pipeline() as pipe:
        pipe.delete(key + ":pending", key + ":pulse", key + ":events")
        pipe.set("agent:" + digest(token), bound.model_dump_json(), ex=TTL)
        pipe.set(key, digest(token), ex=TTL)
        pipe.execute()
    service.audit("local.connected", UUID(bound.user), UUID(bound.project))
    service.db.commit()
    return {"token": token, "repository": bound.repository, "project": bound.project}


@router.post("/api/local-agent/poll")
def poll(body: Pulse, request: Request, service: Service) -> dict[str, Any]:
    cache: Redis = request.app.state.redis
    token = bearer(request)
    bound = resolve_agent(service, cache.get("agent:" + token))
    key = bound.key()
    if cache.get(key) != token.encode():
        raise HTTPException(401, "Agent disconnected.")
    cache.set(key + ":pulse", body.model_dump_json(exclude={"completed", "result"}), ex=25)
    raw = cache.get(key + ":job")
    if raw:
        job = json.loads(raw)
        if body.completed == job["id"] and body.result:
            record(cache, key, job, body.result)
            cache.delete(key + ":job")
        elif not job["claimed"]:
            job["claimed"] = True
            cache.set(key + ":job", json.dumps(job), ex=600)
            return {"job": job}
    return {"job": None}


@router.get(PATH)
def status(
    organization_id: UUID, project_id: UUID, request: Request, service: Service
) -> dict[str, Any]:
    actor = service.resolve(request.cookies.get(SESSION, ""))
    if not actor:
        raise HTTPException(401, "Sign in to continue.")
    key = binding(service, actor, organization_id, project_id).key()
    cache: Redis = request.app.state.redis
    pulse, job = cache.mget(key + ":pulse", key + ":job")
    return {
        "branches": json.loads(pulse) if pulse else None,
        "job": json.loads(job) if job else None,
        "events": [json.loads(row) for row in cache.lrange(key + ":events", 0, 9)],
    }


@router.post(PATH)
def submit(
    organization_id: UUID,
    project_id: UUID,
    body: Command,
    request: Request,
    actor: Actor,
    service: Service,
) -> dict[str, bool]:
    cache: Redis = request.app.state.redis
    key = binding(service, actor, organization_id, project_id).key()
    if body.branch == "main":
        require_permission(service.db, actor, organization_id, "production.promote")
    pulse = cache.get(key + ":pulse")
    if not pulse or not cache.exists(key):
        raise HTTPException(409, "Connect the local agent first.")
    slot = Slot.model_validate(json.loads(pulse)[body.branch])
    if slot.services and (body.action != "build" or body.branch != "develop"):
        raise HTTPException(409, "Only development builds are available for Campus Seats.")
    if body.sha != slot.head:
        raise HTTPException(409, "Branch changed. Refresh and try again.")
    if body.action != "build" and (
        not slot.commit or (body.action == "rollback" and not slot.rollback)
    ):
        raise HTTPException(409, "No matching deployment.")
    job = dict(**body.model_dump(), id=uuid4().hex, claimed=False)
    if not cache.set(key + ":job", json.dumps(job), ex=25, nx=True):
        raise HTTPException(409, "Another operation is in progress.")
    record(cache, key, job, "requested")
    service.audit("local." + body.action, actor.user.id, project_id)
    service.db.commit()
    return {"accepted": True}


@router.post(PATH + "/disconnect")
def disconnect(
    organization_id: UUID, project_id: UUID, request: Request, actor: Actor, service: Service
) -> dict[str, bool]:
    key = binding(service, actor, organization_id, project_id).key()
    cache: Redis = request.app.state.redis
    cache.delete(key, key + ":pending", key + ":job", key + ":pulse", key + ":events")
    return {"disconnected": True}
