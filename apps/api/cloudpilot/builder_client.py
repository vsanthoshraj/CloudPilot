"""HTTP microservice client for the isolated apps/builder service."""

from typing import Any

import requests

from cloudpilot.config import Settings


class BuilderConfigError(RuntimeError):
    """Raised when BUILDER_URL or BUILDER_TOKEN is not configured."""


class BuilderDispatchError(RuntimeError):
    """Raised when the isolated builder service rejects or fails a request."""


def dispatch_build_and_push(
    settings: Settings,
    payload: dict[str, Any],
    *,
    timeout: int = 180,
) -> dict[str, Any]:
    """Send a build-and-push job to the isolated builder microservice."""
    if not settings.builder_enabled:
        raise BuilderConfigError("Builder service is not configured.")
    base = settings.builder_url.strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise BuilderConfigError("Invalid BUILDER_URL scheme.")
    token = settings.builder_token.get_secret_value().strip()
    try:
        resp = requests.post(
            f"{base}/build-and-push",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise BuilderDispatchError(f"Builder request failed: {type(exc).__name__}") from None

    if resp.status_code >= 400:
        raise BuilderDispatchError(f"Builder returned HTTP {resp.status_code}.")
    try:
        data = resp.json()
    except ValueError:
        raise BuilderDispatchError("Builder returned invalid JSON.") from None
    if not isinstance(data, dict):
        raise BuilderDispatchError("Builder returned unexpected payload.")
    return data
