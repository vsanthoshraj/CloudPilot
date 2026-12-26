from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from cloudpilot import development as dev

SHA = "a" * 40
REPO = "sample/site"


def pull() -> dict[str, object]:
    return {
        "state": "open",
        "draft": False,
        "number": 7,
        "head": {"ref": "develop", "sha": SHA, "repo": {"full_name": REPO}},
        "base": {"ref": "main", "repo": {"full_name": REPO}},
    }


def test_pull_must_match_tested_repository_and_branch() -> None:
    assert dev.verify_pull(pull(), REPO, SHA) == 7
    for changed in [
        {"draft": True},
        {"state": "closed"},
        {"number": -1},
        {"base": {"ref": "dev"}},
        {"head": {"ref": "develop", "sha": SHA, "repo": {"full_name": "fork/site"}}},
    ]:
        with pytest.raises(HTTPException):
            dev.verify_pull({**pull(), **changed}, REPO, SHA)
    with pytest.raises(HTTPException):
        dev.verify_pull(pull(), REPO, "b" * 40)


def test_review_and_admin_merge() -> None:
    actor, service, request, config = [MagicMock() for _ in range(4)]
    project = MagicMock(id=uuid4(), archived_at=None, config={"github_repository_full_name": REPO})
    dep = MagicMock(id=uuid4(), branch="develop", commit_sha=SHA)
    org = uuid4()
    cache = request.app.state.redis
    values = {"source:" + dep.id.hex: REPO.encode()}
    cache.get.side_effect = values.get
    service.db.get.return_value.role = "developer"

    def run(action: dev.Action) -> dict[str, str]:
        service.db.scalar.side_effect = [project, dep]
        return dev.development(org, project.id, action, request, actor, service, config)

    with (
        patch.object(dev, "_get_token", return_value="fixture"),
        patch.object(dev, "_gh_get_json") as get,
        patch.object(dev, "write") as write,
    ):
        merge = dev.Action(action="merge", deployment_id=dep.id)
        review = dev.Action(action="review", deployment_id=dep.id)
        with pytest.raises(HTTPException) as denied:
            run(merge)
        assert denied.value.status_code == 403
        get.return_value = {"ref": "refs/heads/develop", "object": {"type": "commit", "sha": SHA}}
        cache.exists.return_value = False
        with pytest.raises(HTTPException):
            run(review)
        write.assert_not_called()
        cache.exists.return_value = True
        ref = get.return_value
        get.side_effect = [ref, []]
        write.return_value = pull()
        assert run(review)["pull"].endswith("/pull/7")
        write.assert_called_once()
        service.db.get.return_value.role = "owner"
        get.side_effect = [ref]
        with pytest.raises(HTTPException):
            run(merge)
        values["review:" + dep.id.hex] = b"7"
        get.side_effect = [
            {"ref": "refs/heads/develop", "object": {"type": "commit", "sha": "b" * 40}}
        ]
        with pytest.raises(HTTPException):
            run(merge)
        write.assert_called_once()
        approved = {
            "user": {"id": 2},
            "state": "APPROVED",
            "commit_id": SHA,
            "author_association": "COLLABORATOR",
        }
        checked = {
            "head_sha": SHA,
            "head_branch": "develop",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
        }
        current = {**pull(), "user": {"id": 1}}
        for reviews, check in [
            ([], checked),
            ([{**approved, "user": {"id": 1}}], checked),
            ([approved, {**approved, "state": "DISMISSED"}], checked),
            ([{**approved, "commit_id": "b" * 40}], checked),
            ([approved], {}),
            ([approved], {**checked, "status": "queued"}),
            ([approved], {**checked, "head_sha": "b" * 40}),
            ([approved], {**checked, "conclusion": "failure"}),
        ]:
            get.side_effect = [ref, current, reviews, {"workflow_runs": [check]}]
            with pytest.raises(HTTPException):
                run(merge)
            write.assert_called_once()
        get.side_effect = [ref, current, [approved], {"workflow_runs": [checked]}]
        write.return_value = {"merged": True}
        assert "Merged" in run(merge)["message"]
        write.assert_called_with("fixture", "/repos/sample/site/pulls/7/merge", {"sha": SHA}, "PUT")


def test_create_only_when_missing_and_requested() -> None:
    actor, service, request, config = [MagicMock() for _ in range(4)]
    project = MagicMock(
        id=uuid4(), archived_at=None, config={"github_repository_full_name": REPO}, slug="site"
    )
    service.db.get.return_value.role = "developer"
    service.db.scalar.return_value = project
    org = uuid4()
    with (
        patch.object(dev, "_get_token", return_value="fixture"),
        patch.object(dev, "head", side_effect=[HTTPException(404), HTTPException(404), SHA, SHA]),
        patch.object(dev, "write") as write,
        patch.object(dev, "publish") as publish,
    ):
        assert dev.development(
            org, project.id, dev.Action(action="preview"), request, actor, service, config
        ) == {"missing": "develop"}
        write.assert_not_called()
        dev.development(
            org, project.id, dev.Action(action="create"), request, actor, service, config
        )
        write.assert_called_once_with(
            "fixture", "/repos/sample/site/git/refs", {"ref": "refs/heads/develop", "sha": SHA}
        )
        assert publish.call_args.args[2].source.sha == SHA
