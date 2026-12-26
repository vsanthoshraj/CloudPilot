"""Short-lived, commit-bound grants for a dedicated static preview host."""

import base64
import time
from uuid import UUID, uuid4

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi import HTTPException

from cloudpilot.config import Settings


def preview_host(config: Settings, project_id: UUID, repository: str) -> str | None:
    bindings = getattr(config, "preview_hosts", None) or {}
    binding = bindings.get(str(project_id))
    if (
        not binding
        or binding.repository != repository
        or not config.preview_signing_key.get_secret_value()
    ):
        return None
    return str(binding.hostname)


def hosted_grant(config: Settings, project_id: UUID, repository: str, sha: str) -> dict[str, str]:
    hostname = preview_host(config, project_id, repository)
    if not hostname:
        raise HTTPException(409, "Private hosting is not configured for this repository.")
    try:
        key = serialization.load_pem_private_key(
            base64.b64decode(config.preview_signing_key.get_secret_value(), validate=True),
            password=None,
        )
        if not isinstance(key, RSAPrivateKey) or key.key_size < 2048:
            raise ValueError
    except (TypeError, ValueError):
        raise HTTPException(503, "Preview signing is unavailable.") from None
    now = int(time.time())
    grant = jwt.encode(
        {
            "iss": "cloudpilot-preview",
            "aud": hostname,
            "sub": str(project_id),
            "repo": repository,
            "branch": "develop",
            "sha": sha,
            "iat": now,
            "exp": now + 600,
            "jti": uuid4().hex,
        },
        key,
        algorithm="RS256",
    )
    return {"host": hostname, "grant": grant}
