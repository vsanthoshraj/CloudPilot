from typing import Any
from uuid import uuid4

import pytest
from pydantic import SecretStr

from cloudpilot.config import Settings
from cloudpilot.k8s_runtime import (
    K8sRuntimeError,
    delete_pod,
    delete_project_pods,
    deploy_pod,
    pod_name,
)


def _k8s_settings(*, enabled: bool = True) -> Settings:
    return Settings(
        postgres_password=SecretStr("test-password"),
        k8s_api_url="https://k8s.example.internal" if enabled else "",
        k8s_token=SecretStr("k8s-sa-token" if enabled else ""),
        k8s_namespace="cloudpilot-apps",
    )


def test_pod_name_is_dns_safe() -> None:
    dep_id = uuid4()
    name = pod_name("My_App.Example", dep_id)
    assert name.startswith("cp-my-app-example-")
    assert name.endswith(dep_id.hex[:8])
    assert len(name) <= 63


def test_deploy_and_delete_pod(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(K8sRuntimeError):
        deploy_pod(_k8s_settings(enabled=False), name="cp-app-1", image_uri="ecr/app:1")

    seen: dict[str, Any] = {}

    class _Created:
        status_code = 201

        def json(self) -> dict[str, Any]:
            return {"metadata": {"name": "cp-app-1"}}

    def fake_post(url: str, **kwargs: Any) -> _Created:
        seen["post_url"] = url
        seen["manifest"] = kwargs["json"]
        seen["headers"] = kwargs["headers"]
        return _Created()

    monkeypatch.setattr("cloudpilot.k8s_runtime.requests.post", fake_post)
    res = deploy_pod(
        _k8s_settings(),
        name="cp-app-1",
        image_uri="123456789012.dkr.ecr.ap-south-1.amazonaws.com/apps:abc",
        labels={"cloudpilot.io/project-id": "p1"},
    )
    assert res["metadata"]["name"] == "cp-app-1"
    assert seen["post_url"] == "https://k8s.example.internal/api/v1/namespaces/cloudpilot-apps/pods"
    assert seen["manifest"]["spec"]["securityContext"]["runAsNonRoot"] is True
    assert seen["manifest"]["spec"]["containers"][0]["securityContext"]["readOnlyRootFilesystem"]

    class _Deleted:
        status_code = 200

    monkeypatch.setattr(
        "cloudpilot.k8s_runtime.requests.delete",
        lambda url, **_kw: seen.update(del_url=url) or _Deleted(),
    )
    assert delete_pod(_k8s_settings(), name="cp-app-1") is True
    assert seen["del_url"] == (
        "https://k8s.example.internal/api/v1/namespaces/cloudpilot-apps/pods/cp-app-1"
    )

    proj_id = uuid4()
    assert delete_project_pods(_k8s_settings(), project_id=proj_id) is True
    assert seen["del_url"] == "https://k8s.example.internal/api/v1/namespaces/cloudpilot-apps/pods"
