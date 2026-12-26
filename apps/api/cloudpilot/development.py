"""Project-scoped developer previews and explicit GitHub pull request actions."""

import re
from typing import Literal
from uuid import UUID

import requests
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from redis import Redis
from sqlalchemy import select

from cloudpilot.auth.access import require_permission
from cloudpilot.auth.routes import Actor, Config, Service
from cloudpilot.github_oauth import GITHUB_API, _get_token, _gh_get_json, _gh_headers
from cloudpilot.hosted_preview import hosted_grant
from cloudpilot.models import Deployment, Environment, ReleaseEvent
from cloudpilot.projects import _get_owned_project
from cloudpilot.sites import Site, Source, issue_grant, publish

router = APIRouter(prefix="/api/v1/organizations/{organization_id}/projects")


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["hosted", "preview", "create", "review", "merge", "open", "status"]
    deployment_id: UUID | None = None


def head(token: str, repo: str, branch: str) -> str:
    result = _gh_get_json(token, f"/repos/{repo}/git/ref/heads/{branch}")
    if isinstance(result, dict) and result.get("ref") == "refs/heads/" + branch:
        obj = result.get("object")
        if isinstance(obj, dict) and obj.get("type") == "commit":
            sha = obj.get("sha")
            if isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha):
                return sha
    raise HTTPException(502, "Unable to verify branch.")


def write(token: str, path: str, body: dict[str, str], method: str = "POST") -> dict[str, object]:
    try:
        res = requests.request(
            method,
            GITHUB_API + path,
            headers=_gh_headers(token),
            json=body,
            timeout=15,
            allow_redirects=False,
        )
        if res.status_code not in {200, 201}:
            raise HTTPException(
                409, "GitHub declined this action. Check permissions, changes and branch rules."
            )
        data = res.json()
        if isinstance(data, dict):
            return data
    except (requests.RequestException, ValueError):
        pass
    raise HTTPException(502, "Check GitHub before retrying. The result could not be verified.")


def verify_pull(data: object, repo: str, sha: str) -> int:
    if isinstance(data, dict) and data.get("state") == "open" and not data.get("draft"):
        for side, ref in [("head", "develop"), ("base", "main")]:
            info = data.get(side)
            if (
                not isinstance(info, dict)
                or info.get("ref") != ref
                or (side == "head" and info.get("sha") != sha)
            ):
                break
            source = info.get("repo")
            if not isinstance(source, dict) or source.get("full_name") != repo:
                break
        else:
            number = data.get("number")
            if type(number) is int and number > 0:
                return number
    raise HTTPException(409, "Pull request changed. Test the latest develop commit again.")


def require_review(token: str, repo: str, path: str, sha: str, author: object) -> None:
    reviews = _gh_get_json(token, path + "/reviews", {"per_page": 100})
    if not isinstance(author, int) or not isinstance(reviews, list) or len(reviews) >= 100:
        raise HTTPException(409, "Cannot verify all reviews. Review on GitHub.")
    decisions: dict[int, bool] = {}
    for review_item in reviews:
        if not isinstance(review_item, dict):
            raise HTTPException(409, "Invalid review data.")
        user = review_item.get("user")
        reviewer = user.get("id") if isinstance(user, dict) else None
        if not isinstance(reviewer, int):
            raise HTTPException(409, "Cannot identify reviewer.")
        state = review_item.get("state")
        if reviewer == author or state in ("COMMENTED", "PENDING"):
            continue
        if state == "DISMISSED":
            decisions.pop(reviewer, None)
        elif state == "CHANGES_REQUESTED":
            decisions[reviewer] = False
        elif state == "APPROVED":
            decisions[reviewer] = review_item.get("commit_id") == sha and review_item.get(
                "author_association"
            ) in ("OWNER", "MEMBER", "COLLABORATOR")
        else:
            raise HTTPException(409, "Unknown review state.")
    if not decisions or not all(decisions.values()):
        raise HTTPException(409, "Get an independent approval for this develop commit.")
    evidence = _gh_get_json(
        token,
        f"/repos/{repo}/actions/workflows/cloudpilot-check.yml/runs",
        {"branch": "develop", "head_sha": sha, "event": "push", "per_page": 1},
    )
    runs = evidence.get("workflow_runs") if isinstance(evidence, dict) else None
    run = runs[0] if isinstance(runs, list) and runs else None
    if not (
        isinstance(run, dict)
        and run.get("head_sha") == sha
        and run.get("head_branch") == "develop"
        and run.get("event") == "push"
        and run.get("status") == "completed"
        and run.get("conclusion") == "success"
    ):
        raise HTTPException(409, "Wait for a successful CloudPilot branch check on this commit.")


def review(token: str, repo: str, sha: str) -> int:
    path = f"/repos/{repo}/pulls"
    pulls = _gh_get_json(
        token, path, {"head": repo.split("/")[0] + ":develop", "base": "main", "state": "open"}
    )
    if not isinstance(pulls, list):
        raise HTTPException(502, "Unable to check pull requests.")
    pull = (
        pulls[0]
        if pulls
        else write(
            token,
            path,
            {
                "title": "Review develop for main",
                "head": "develop",
                "base": "main",
                "body": f"Developer reports testing the static preview of {sha}.",
            },
        )
    )
    return verify_pull(pull, repo, sha)


@router.post("/{project_id}/development")
def development(
    organization_id: UUID,
    project_id: UUID,
    body: Action,
    request: Request,
    actor: Actor,
    service: Service,
    config: Config,
) -> dict[str, str]:
    require_permission(service.db, actor, organization_id, "preview.deploy")
    if body.action == "merge":
        require_permission(service.db, actor, organization_id, "production.promote")
    project = _get_owned_project(service, organization_id, project_id)
    if project.archived_at:
        raise HTTPException(409, "Project archived.")
    repo = project.config.get("github_repository_full_name", "")
    cache: Redis = request.app.state.redis
    dep = None
    if body.action in {"open", "review", "merge", "status"}:
        dep = service.db.scalar(
            select(Deployment)
            .join(Environment)
            .where(
                Deployment.id == body.deployment_id,
                Environment.project_id == project.id,
                Environment.kind == "preview",
                Environment.name == "development",
                Deployment.rehearsal.is_(False),
                Deployment.status == "successful",
            )
        )
        if not dep:
            raise HTTPException(404, "Preview not found.")
        site = dep.id.hex
        if body.action == "open":
            return issue_grant(cache, site, config, actor.user.id)
        if body.action == "status":
            if not cache.exists("site:" + site):
                return {"state": "expired"}
            cached_pr = cache.get("review:" + site)
            if (
                isinstance(cached_pr, bytes)
                and cached_pr.isdigit()
                and cache.get("source:" + site) == repo.encode()
            ):
                return {
                    "state": "review",
                    "pull": f"https://github.com/{repo}/pull/{int(cached_pr)}",
                }
            return {
                "state": "opened" if cache.exists(f"opened:{site}:{actor.user.id}") else "ready"
            }
        if dep.branch != "develop" or cache.get("source:" + site) != repo.encode():
            raise HTTPException(409, "Preview expired or source changed. Deploy develop again.")
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo) or repo.split("/")[1] in {
        ".",
        "..",
    }:
        raise HTTPException(409, "Connect a GitHub repository.")
    token = _get_token(service, config, organization_id, actor.user.id)
    try:
        sha = head(token, repo, "develop")
    except HTTPException as exc:
        if exc.status_code != 404 or dep or body.action == "hosted":
            raise
        if body.action != "create":
            return {"missing": "develop"}
        base = head(token, repo, "main")
        write(token, f"/repos/{repo}/git/refs", {"ref": "refs/heads/develop", "sha": base})
        sha = head(token, repo, "develop")
        if sha != base:
            raise HTTPException(409, "Branch changed. Retry the preview.") from None
    if body.action == "hosted":
        result_grant = hosted_grant(config, project.id, repo, sha)
        service.audit("development.hosted_access", actor.user.id, project.id)
        service.db.commit()
        return result_grant
    if dep is None:
        return publish(
            request,
            organization_id,
            Site(slug=project.slug, source=Source(repository=repo, branch="develop", sha=sha)),
            actor,
            service,
            config,
        )
    if dep.commit_sha != sha:
        raise HTTPException(409, "Develop changed. Test a new preview.")
    key = "review:" + dep.id.hex
    if body.action == "review":
        if not cache.exists(f"opened:{dep.id.hex}:{actor.user.id}"):
            raise HTTPException(409, "Open and test this preview before submitting.")
        number = review(token, repo, sha)
        cache.set(key, str(number), ex=900)
        message = f"Developer reported tests passed for {sha}. Review PR #{number}."
    else:
        stored = cache.get(key)
        if not isinstance(stored, bytes) or not stored.isdigit():
            raise HTTPException(409, "Request a review after testing first.")
        number = int(stored)
        path = f"/repos/{repo}/pulls/{number}"
        current = _gh_get_json(token, path)
        if not isinstance(current, dict) or verify_pull(current, repo, sha) != number:
            raise HTTPException(409, "Wrong pull request.")
        author = current.get("user")
        require_review(
            token, repo, path, sha, author.get("id") if isinstance(author, dict) else None
        )
        result = write(token, path + "/merge", {"sha": sha}, "PUT")
        if result.get("merged") is not True:
            raise HTTPException(409, "GitHub did not merge the pull request.")
        cache.delete(key)
        message = f"Merged PR #{number} into main."
    service.db.add(ReleaseEvent(deployment_id=dep.id, message=message))
    service.audit("development." + body.action, actor.user.id, dep.id)
    service.db.commit()
    return {"message": message, "pull": f"https://github.com/{repo}/pull/{number}"}
