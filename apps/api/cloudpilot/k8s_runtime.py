"""Kubernetes Pod runtime adapter for deploying and deleting user app pods on EKS."""

import re
from typing import Any
from uuid import UUID

import requests

from cloudpilot.config import Settings

SAFE_LABEL_RE = re.compile(r"[^a-z0-9-]")


class K8sRuntimeError(RuntimeError):
    """Raised when the Kubernetes API rejects or fails a Pod operation."""


def pod_name(project_slug: str, deployment_id: UUID) -> str:
    """Return a deterministic DNS-safe Kubernetes Pod name."""
    slug = SAFE_LABEL_RE.sub("-", project_slug.lower()).strip("-") or "app"
    return f"cp-{slug[:30].rstrip('-')}-{deployment_id.hex[:8]}"


def _k8s_headers(settings: Settings) -> dict[str, str]:
    token = settings.k8s_token.get_secret_value().strip()
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _k8s_verify(settings: Settings) -> str | bool:
    ca = settings.k8s_ca_cert.strip()
    return ca if ca else True


def deploy_pod(
    settings: Settings,
    *,
    name: str,
    image_uri: str,
    port: int = 8080,
    labels: dict[str, str] | None = None,
    timeout: int = 15,
) -> dict[str, Any]:
    """Create a hardened non-root Kubernetes Pod for a built ECR image."""
    if not settings.k8s_enabled:
        raise K8sRuntimeError("Kubernetes runtime is not configured.")
    base = settings.k8s_api_url.strip().rstrip("/")
    ns = settings.k8s_namespace.strip() or "cloudpilot-apps"
    manifest: dict[str, Any] = {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {
            "name": name,
            "namespace": ns,
            "labels": {"app.kubernetes.io/managed-by": "cloudpilot", **(labels or {})},
        },
        "spec": {
            "automountServiceAccountToken": False,
            "securityContext": {"runAsNonRoot": True},
            "containers": [
                {
                    "name": "app",
                    "image": image_uri,
                    "ports": [{"containerPort": port}],
                    "securityContext": {
                        "allowPrivilegeEscalation": False,
                        "readOnlyRootFilesystem": True,
                        "capabilities": {"drop": ["ALL"]},
                    },
                    "resources": {
                        "requests": {"cpu": "100m", "memory": "128Mi"},
                        "limits": {"cpu": "500m", "memory": "512Mi"},
                    },
                    "readinessProbe": {
                        "httpGet": {"path": "/", "port": port},
                        "initialDelaySeconds": 5,
                        "periodSeconds": 10,
                    },
                }
            ],
        },
    }
    try:
        resp = requests.post(
            f"{base}/api/v1/namespaces/{ns}/pods",
            json=manifest,
            headers=_k8s_headers(settings),
            verify=_k8s_verify(settings),
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise K8sRuntimeError(f"Kubernetes deploy failed: {type(exc).__name__}") from None
    if resp.status_code not in (200, 201):
        raise K8sRuntimeError(f"Kubernetes deploy returned HTTP {resp.status_code}.")
    data = resp.json()
    return data if isinstance(data, dict) else {"metadata": {"name": name}}


def delete_pod(settings: Settings, *, name: str, timeout: int = 15) -> bool:
    """Delete a Kubernetes Pod by name; returns True if deleted or already absent."""
    if not settings.k8s_enabled:
        return False
    base = settings.k8s_api_url.strip().rstrip("/")
    ns = settings.k8s_namespace.strip() or "cloudpilot-apps"
    try:
        resp = requests.delete(
            f"{base}/api/v1/namespaces/{ns}/pods/{name}",
            headers=_k8s_headers(settings),
            verify=_k8s_verify(settings),
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise K8sRuntimeError(f"Kubernetes delete failed: {type(exc).__name__}") from None
    if resp.status_code == 404:
        return True
    if resp.status_code not in (200, 202):
        raise K8sRuntimeError(f"Kubernetes delete returned HTTP {resp.status_code}.")
    return True


def delete_project_pods(settings: Settings, *, project_id: UUID, timeout: int = 15) -> bool:
    """Delete all Kubernetes Pods belonging to a project when archived/deleted in UI."""
    if not settings.k8s_enabled:
        return False
    base = settings.k8s_api_url.strip().rstrip("/")
    ns = settings.k8s_namespace.strip() or "cloudpilot-apps"
    try:
        resp = requests.delete(
            f"{base}/api/v1/namespaces/{ns}/pods",
            params={"labelSelector": f"cloudpilot.io/project-id={project_id}"},
            headers=_k8s_headers(settings),
            verify=_k8s_verify(settings),
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise K8sRuntimeError(f"Kubernetes cleanup failed: {type(exc).__name__}") from None
    if resp.status_code not in (200, 202, 404):
        raise K8sRuntimeError(f"Kubernetes cleanup returned HTTP {resp.status_code}.")
    return True
