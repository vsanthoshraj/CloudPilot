import os
from datetime import UTC, datetime
from functools import cache
from typing import Any
from uuid import UUID

from celery import Celery
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from cloudpilot.builder_client import (
    BuilderConfigError,
    BuilderDispatchError,
    dispatch_build_and_push,
)
from cloudpilot.config import Settings
from cloudpilot.database import make_engine
from cloudpilot.k8s_runtime import K8sRuntimeError, deploy_pod, pod_name
from cloudpilot.models import Deployment, ReleaseEvent
from cloudpilot.rehearsal import advance_rehearsals

app = Celery("cloudpilot", broker=os.environ["REDIS_URL"])
app.conf.update(
    beat_schedule={
        "local-rehearsals": {
            "task": "cloudpilot.advance_rehearsals",
            "schedule": 3.0,
            "options": {"expires": 3},
        }
    },
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    task_time_limit=60,
    task_soft_time_limit=50,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)


@cache
def worker_engine() -> Engine:
    return make_engine(Settings())


def advance_batch() -> int:
    with Session(worker_engine()) as db, db.begin():
        return advance_rehearsals(db)


def rehearse_deployment(
    deployment_id: str, environment_id: str, request_key: str
) -> dict[str, str]:
    """Validate and trace a local rehearsal job without executing repository code."""
    dep = str(UUID(deployment_id))
    env = str(UUID(environment_id))
    req = str(UUID(request_key))
    return {
        "deployment_id": dep,
        "environment_id": env,
        "request_key": req,
        "status": "rehearsed",
    }


def execute_remote_build(
    deployment_id: str,
    project_slug: str,
    archive_b64: str,
    dockerfile: str | None = None,
    ecr: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Dispatch a build-and-push job to the isolated builder microservice and record results."""
    dep_uuid = UUID(deployment_id)
    settings = Settings()
    payload: dict[str, Any] = {
        "deployment_id": str(dep_uuid),
        "project_slug": project_slug,
        "archive_b64": archive_b64,
    }
    if dockerfile is not None:
        payload["dockerfile"] = dockerfile
    if ecr is not None:
        payload["ecr"] = ecr

    now = datetime.now(UTC)
    with Session(worker_engine()) as db, db.begin():
        job = db.get(Deployment, dep_uuid)
        if job is None:
            return {"deployment_id": str(dep_uuid), "status": "missing"}
        job.status = "building"
        db.add(ReleaseEvent(deployment_id=job.id, message="Dispatched to builder microservice."))

    try:
        result = dispatch_build_and_push(settings, payload)
    except (BuilderConfigError, BuilderDispatchError) as exc:
        with Session(worker_engine()) as db, db.begin():
            job = db.get(Deployment, dep_uuid)
            if job is not None:
                job.status = "failed"
                job.finished_at = datetime.now(UTC)
                db.add(ReleaseEvent(deployment_id=job.id, message=str(exc)[:255]))
        return {"deployment_id": str(dep_uuid), "status": "failed", "error": str(exc)}

    status = "successful" if result.get("status") == "successful" else "failed"
    digest = result.get("image_digest")
    ecr_uri = result.get("ecr_image_uri")
    logs = str(result.get("logs") or status)[:200]
    pod_msg = ""
    if status == "successful" and settings.k8s_enabled and isinstance(ecr_uri, str) and ecr_uri:
        target_pod = pod_name(project_slug, dep_uuid)
        try:
            deploy_pod(
                settings,
                name=target_pod,
                image_uri=ecr_uri,
                labels={
                    "cloudpilot.io/deployment-id": str(dep_uuid),
                    "cloudpilot.io/project-slug": project_slug,
                },
            )
            pod_msg = f" | Pod {target_pod} started"
        except K8sRuntimeError as exc:
            status = "failed"
            pod_msg = f" | {exc}"

    with Session(worker_engine()) as db, db.begin():
        job = db.get(Deployment, dep_uuid)
        if job is not None:
            job.status = status
            job.finished_at = now
            if isinstance(digest, str) and digest:
                job.image_digest = digest
            msg = f"Builder {status}: {logs}" + (f" ({ecr_uri})" if ecr_uri else "") + pod_msg
            db.add(ReleaseEvent(deployment_id=job.id, message=msg[:255]))
    return {"deployment_id": str(dep_uuid), "status": status, "image_digest": digest}


app.task(name="cloudpilot.advance_rehearsals")(advance_batch)
app.task(name="cloudpilot.rehearse_deployment", ignore_result=True)(rehearse_deployment)
app.task(name="cloudpilot.execute_remote_build", ignore_result=True)(execute_remote_build)
