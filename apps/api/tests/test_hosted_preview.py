import base64
import time
from unittest.mock import MagicMock, patch
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from pydantic import SecretStr

from cloudpilot.config import PreviewHost, Settings
from cloudpilot.development import Action, development
from cloudpilot.hosted_preview import hosted_grant


def test_hosted_grant_scope_and_ttl() -> None:
    pid = uuid4()
    binding = PreviewHost(hostname="dev-test.pages.dev", repository="org/site")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    config = Settings(
        postgres_password=SecretStr("fixture"),
        preview_hosts={str(pid): binding},
        preview_signing_key=SecretStr(base64.b64encode(pem).decode()),
    )
    result = hosted_grant(config, pid, binding.repository, "b" * 40)
    claims = jwt.decode(
        result["grant"],
        key.public_key(),
        algorithms=["RS256"],
        audience=binding.hostname,
        issuer="cloudpilot-preview",
    )
    assert claims["exp"] - claims["iat"] == 600 and claims["exp"] <= time.time() + 600
    assert claims["sha"] == "b" * 40 and claims["branch"] == "develop" and claims["sub"] == str(pid)
    with pytest.raises(HTTPException):
        hosted_grant(config, pid, "other/site", "b" * 40)
    with pytest.raises(HTTPException):
        hosted_grant(config, uuid4(), binding.repository, "b" * 40)
    config.preview_signing_key = SecretStr("broken")
    with pytest.raises(HTTPException):
        hosted_grant(config, pid, binding.repository, "b" * 40)


def test_hosted_action_requires_current_access() -> None:
    service, actor, config, request = [MagicMock() for _ in range(4)]
    pid = uuid4()
    project = MagicMock(
        id=pid, archived_at=None, config={"github_repository_full_name": "org/site"}
    )
    service.db.scalar.return_value = project

    def run() -> dict[str, str]:
        return development(uuid4(), pid, Action(action="hosted"), request, actor, service, config)

    with (
        patch("cloudpilot.development._get_token", return_value="fixture"),
        patch("cloudpilot.development.head", return_value="a" * 40) as head,
        patch(
            "cloudpilot.development.hosted_grant", return_value={"host": "dev.pages.dev"}
        ) as grant,
    ):
        service.db.get.return_value.role = "viewer"
        with pytest.raises(HTTPException) as denied:
            run()
        assert denied.value.status_code == 403
        service.db.get.return_value.role = "developer"
        project.archived_at = 1
        with pytest.raises(HTTPException):
            run()
        grant.assert_not_called()
        project.archived_at = None
        assert run()["host"] == "dev.pages.dev"
        head.assert_called_once_with("fixture", "org/site", "develop")
        grant.assert_called_once_with(config, pid, "org/site", "a" * 40)
