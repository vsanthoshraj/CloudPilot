"""Short-lived, private static releases. Customer files are data only."""

import base64
import hashlib
import io
import re
import secrets
import zipfile
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from redis import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from cloudpilot.auth.access import require_permission
from cloudpilot.auth.routes import Actor, Config, Service
from cloudpilot.github_oauth import _download_zip, _get_token, _resolve_commit
from cloudpilot.models import Deployment, Environment, Project, ReleaseEvent
from cloudpilot.projects import SLUG_PATTERN

router = APIRouter(prefix="/api/v1/organizations/{organization_id}/projects")
MAX = 2 * 1024 * 1024
ARCHIVE_MAX = 12 * 1024 * 1024
TYPES = {
    "html": "text/html",
    "css": "text/css",
    "js": "text/javascript",
    "mjs": "text/javascript",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "svg": "image/svg+xml",
    "gif": "image/gif",
    "ico": "image/x-icon",
    "woff": "font/woff",
    "woff2": "font/woff2",
    "avif": "image/avif",
}
HOST = re.compile(r"([a-f0-9]{32})\.localhost")
BOOT = """<script>
const token=location.hash.slice(1);
history.replaceState(null,"","/");
fetch("/_access",{method:"POST",body:token}).then(r=>{
location.replace("/")})
</script><body></body>"""


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repository: str = Field(pattern=r"^[\w-]+/[\w.-]+$", max_length=200)
    branch: str = Field(min_length=1, max_length=255, pattern=r"^[^\s\x00-\x1f]+$")
    sha: str = Field(pattern=r"^[a-f0-9]{40}$")


class Site(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slug: str = Field(pattern=SLUG_PATTERN.pattern)
    files: dict[str, str] = Field(default_factory=dict, max_length=200)
    source: Source | None = None


def allowed(path: str) -> bool:
    return (
        len(path) <= 240
        and all(
            re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.() -]*", p)
            and p.lower() not in {"node_modules", "_worker.js", "_routes.json"}
            for p in path.split("/")
        )
        and path.rsplit(".", 1)[-1].lower() in TYPES
    )


def unpack(body: Site, archive: bytes | None) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    try:
        if archive is None:
            for path, data in body.files.items():
                if not allowed(path):
                    raise HTTPException(422, "Unsupported file or path.")
                files[path] = base64.b64decode(data, validate=True)
                if sum(map(len, files.values())) > MAX:
                    raise HTTPException(413, "Choose a site under 2 MiB.")
        else:
            with zipfile.ZipFile(io.BytesIO(archive)) as z:
                for f in z.infolist():
                    path = f.filename.partition("/")[2]
                    if not allowed(path):
                        continue
                    if path in files or (f.external_attr >> 28) == 10 or f.flag_bits & 1:
                        raise HTTPException(422, "Unsupported archive entry.")
                    if (
                        len(files) >= 200
                        or f.file_size + sum(map(len, files.values())) > ARCHIVE_MAX
                    ):
                        raise HTTPException(413, "Choose up to 200 static files under 12 MiB.")
                    files[path] = z.read(f)
    except (ValueError, zipfile.BadZipFile, NotImplementedError):
        raise HTTPException(422, "Invalid site data.") from None
    if not files.get("index.html", b"").strip():
        raise HTTPException(422, "Choose a published folder with index.html at the top level.")
    return files


@router.post("/sites", status_code=201)
def publish(
    request: Request,
    organization_id: UUID,
    body: Site,
    actor: Actor,
    service: Service,
    config: Config,
) -> dict[str, str]:
    require_permission(service.db, actor, organization_id, "preview.deploy")
    if not config.web_origin.startswith("http://127.0.0.1:"):
        raise HTTPException(409, "Local previews require the 127.0.0.1 workspace.")
    src = body.source
    project = service.db.scalar(
        select(Project).where(Project.organization_id == organization_id, Project.slug == body.slug)
    )
    if project is None:
        require_permission(service.db, actor, organization_id, "project.manage")
        project = Project(
            organization_id=organization_id,
            slug=body.slug,
            config={
                "github_repository_full_name": src.repository,
                "github_default_branch": src.branch,
            }
            if src
            else {"source": "folder"},
        )
        service.db.add(project)
        try:
            service.db.flush()
        except IntegrityError:
            raise HTTPException(409, "Project name already in use.") from None
    elif project.archived_at or (
        project.config.get("github_repository_full_name") != src.repository
        if src
        else project.config.get("source") != "folder"
    ):
        raise HTTPException(409, "Choose a different project name.")
    archive = None
    if src:
        owner, repo = src.repository.split("/")
        if repo in {".", ".."} or body.files:
            raise HTTPException(422, "Invalid repository source.")
        token = _get_token(service, config, organization_id, actor.user.id)
        if _resolve_commit(token, owner, repo, src.branch) != src.sha:
            raise HTTPException(409, "Branch changed. Review it again.")
        archive = _download_zip(token, owner, repo, src.sha)
    files = unpack(body, archive)
    env = service.db.scalar(
        select(Environment).where(
            Environment.project_id == project.id, Environment.name == "development"
        )
    )
    if not env:
        env = Environment(project_id=project.id, name="development", kind="preview")
        service.db.add(env)
        service.db.flush()
    if env.kind != "preview" or env.expires_at:
        raise HTTPException(409, "Development environment unavailable.")
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(path.encode() + b"\0" + hashlib.sha256(files[path]).digest())
    dep = Deployment(
        environment_id=env.id,
        request_key=uuid4(),
        branch=src.branch if src else "folder",
        commit_sha=src.sha if src else digest.hexdigest(),
        rehearsal=False,
        status="successful",
        finished_at=datetime.now(UTC),
    )
    service.db.add(dep)
    service.db.flush()
    service.db.add(
        ReleaseEvent(
            deployment_id=dep.id,
            message=f"Private local site prepared from {len(files)} files. Expires in 15 minutes.",
        )
    )
    service.audit("site.preview", actor.user.id, dep.id)
    cache: Redis = request.app.state.redis
    site = dep.id.hex
    with cache.pipeline() as pipe:
        pipe.hset("site:" + site, mapping={k: v for k, v in files.items()})
        pipe.expire("site:" + site, 900)
        if src:
            pipe.set("source:" + site, src.repository, ex=900)
        pipe.execute()
    service.db.commit()
    return {"project_id": str(project.id), **issue_grant(cache, site, config, actor.user.id)}


def issue_grant(cache: Redis, site: str, config: Config, user: UUID) -> dict[str, str]:
    if not cache.exists("site:" + site):
        raise HTTPException(410, "Preview expired. Deploy again.")
    grant = secrets.token_urlsafe(32)
    cache.set("grant:" + site + ":" + grant, str(user), ex=900)
    return {
        "preview_url": f"http://{site}.localhost:{config.preview_port}/_open#{grant}",
    }


def serve(request: Request, site: str, grant: str) -> Response:
    cache: Redis = request.app.state.redis
    path = request.url.path[1:]
    if path == "_open":
        return Response(BOOT, media_type="text/html", headers={"Referrer-Policy": "no-referrer"})
    if (
        path == "_access"
        and re.fullmatch(r"[\w-]{43}", grant)
        and isinstance((user := cache.getdel("grant:" + site + ":" + grant)), bytes)
    ):
        key = secrets.token_urlsafe(32)
        cache.set("visit:" + site + ":" + key, user, ex=900)
        response = Response(status_code=204)
        response.set_cookie(
            "__Host-visit", key, max_age=900, secure=True, httponly=True, samesite="strict"
        )
        return response
    cookie = request.cookies.get("__Host-visit", "")
    if not re.fullmatch(r"[\w-]{43}", cookie) or not isinstance(
        (visitor := cache.get("visit:" + site + ":" + cookie)), bytes
    ):
        return Response("Private preview. Open it from CloudPilot.", 403)
    if not path or path.endswith("/"):
        path += "index.html"
    data = cache.hget("site:" + site, path) if allowed(path) else None
    if not isinstance(data, bytes):
        return Response("File missing or preview expired.", 404)
    if path == "index.html":
        cache.set(f"opened:{site}:{visitor.decode()}", "1", ex=900)
    return Response(
        data,
        media_type=TYPES[path.rsplit(".", 1)[-1].lower()],
        headers={
            "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; worker-src 'none'; "
            "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        },
    )
