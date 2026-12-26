from pathlib import Path

import pytest
from agent import command


def test_agent_only_accepts_fixed_operations_on_operator_repository(tmp_path: Path) -> None:
    options = ["--health", "/ready"]
    job = {"action": "build", "branch": "develop", "sha": "a" * 40, "id": "b" * 32}
    args = command(tmp_path, {**job, "repo": "outside", "options": ["--allow-downloads"]}, options)
    assert args[2:] == [str(tmp_path), "build", "develop", "--expected", "a" * 40, *options]
    for change in [
        {"branch": "--help"},
        {"sha": "main"},
        {"action": "promote"},
        {"action": "clean"},
        {"action": "logs"},
        {"id": "abc"},
    ]:
        with pytest.raises(ValueError):
            command(tmp_path, {**job, **change}, options)


@pytest.mark.parametrize("enabled, action", [(False, "prepare"), (True, "init")])
def test_pair_start_is_operator_controlled(tmp_path: Path, enabled: bool, action: str) -> None:
    import sys
    from unittest.mock import patch

    from agent import CLI, serve

    options = ["--health", "/ready"]
    with (
        patch("agent.send", return_value={"repository": None, "start_pair": not enabled}),
        patch("agent.subprocess.run", side_effect=KeyboardInterrupt) as launch,
        pytest.raises(KeyboardInterrupt),
    ):
        serve(tmp_path, "fixture", options, start_pair=enabled)
    launch.assert_called_once_with(
        [sys.executable, CLI, str(tmp_path), action, *options], check=True
    )


def test_campus_agent_only_builds_develop(tmp_path: Path) -> None:
    job = {"action": "build", "branch": "develop", "sha": "a" * 40, "id": "b" * 32}
    assert command(tmp_path, job, [], campus=True)[3:7] == [
        "campus-develop",
        "develop",
        "--expected",
        job["sha"],
    ]
    for change in [{"branch": "main"}, {"action": "stop"}, {"action": "rollback"}]:
        with pytest.raises(ValueError):
            command(tmp_path, {**job, **change}, [], campus=True)
