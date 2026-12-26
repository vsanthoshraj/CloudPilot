from pathlib import Path
from unittest.mock import patch

import pytest
from campus_profile import EDITABLE, FIXED, TEMPLATE, campus, validate
from pair import recipe


def sample() -> dict[str, bytes]:
    return {name: (TEMPLATE / name).read_bytes() for name in FIXED | EDITABLE}


@pytest.mark.parametrize("name", ["compose.yaml", "docker-compose.yml", "compose.override.yaml"])
def test_manifest_precedes_static(name: str) -> None:
    with pytest.raises(ValueError, match="Multi-service"):
        recipe({name: b"services: {}", "index.html": b"home"})


@pytest.mark.parametrize(
    "name",
    [
        "compose.yaml",
        "compose.override.yml",
        "web/Dockerfile",
        "api/main.py",
        "api/extra.py",
        "web/default.conf",
    ],
)
def test_refuse_both_before_launch(tmp_path: Path, name: str) -> None:
    files = sample()
    with patch("campus_profile.run_branch") as launch, pytest.raises(ValueError):
        campus(
            tmp_path,
            "fixture",
            ("main", "develop"),
            {},
            {"main": files, "develop": {**files, name: b"privileged: true"}},
            "campus-init",
        )
    launch.assert_not_called()


def test_frontend_edits_allowed() -> None:
    validate({**sample(), "web/app.js": b"console.log(1)"})
