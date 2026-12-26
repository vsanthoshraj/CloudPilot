import io
import tarfile
from pathlib import Path
from unittest.mock import patch

import pytest
from pair import Pair, context, recipe, run


def test_sources_and_limits() -> None:
    assert recipe({"index.html": b"Hello"})[1:] == (8080, "Static HTML")
    assert recipe({"requirements.txt": b"fastapi\nuvicorn"})[1:] == (8000, "FastAPI")
    assert recipe({"Dockerfile": b"FROM scratch\nEXPOSE 9090"})[1] == 9090
    with pytest.raises(ValueError):
        recipe({"Dockerfile": b"FROM scratch\nVOLUME /data"})
    with pytest.raises(ValueError):
        recipe({"package.json": b'{"scripts":{"start":"node app.js"}}'})
    with pytest.raises(ValueError):
        recipe({})


def test_git_context_ignores_working_copy(tmp_path: Path) -> None:
    run("git", "init", "-b", "main", str(tmp_path))
    (tmp_path / "index.html").write_text("committed")
    (tmp_path / ".env").write_text("fixture")
    run("git", "-C", str(tmp_path), "add", "-f", "index.html", ".env")
    run(
        "git",
        "-C",
        str(tmp_path),
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-m",
        "fixture",
    )
    sha = run("git", "-C", str(tmp_path), "rev-parse", "HEAD")
    (tmp_path / "index.html").write_text("changed")
    data, _, _ = context(tmp_path, sha)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        assert set(archive.getnames()) == {"Dockerfile", "index.html"}
        f = archive.extractfile("index.html")
        assert f and f.read() == b"committed"


def test_failed_candidate_does_not_merge_or_replace() -> None:
    pair = object.__new__(Pair)
    pair.key = "cp-pair-" + "1" * 16
    old = {"name": "original", "release": {"sha": "a" * 40}}
    pair.slots = {"main": old}
    with (
        patch("pair.run", return_value="127.0.0.1:43000"),
        patch("pair.healthy", return_value=False),
        patch.object(Pair, "git") as git,
        patch.object(Pair, "remove") as remove,
        pytest.raises(ValueError, match="probe"),
    ):
        pair.launch(
            "main", {"port": 8000, "image": "candidate", "path": "/"}, "b" * 40, promote=True
        )
    git.assert_not_called()
    assert pair.slots["main"] == old
    assert remove.call_args.args[0] != "original"


def test_promotion_requires_clean_tested_worktree(tmp_path: Path) -> None:
    root = tmp_path / "main"
    dev = tmp_path / "developer edits"
    run("git", "init", "-b", "main", str(root))
    run(
        "git",
        "-C",
        str(root),
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "--allow-empty",
        "-m",
        "fixture",
    )
    with patch.object(Path, "home", return_value=tmp_path):
        pair = Pair(root)
    sha = pair.head("main")
    pair.git("worktree", "add", "-b", "develop", str(dev))
    pair.require_clean_develop(sha)
    with pytest.raises(ValueError):
        pair.require_clean_develop("a" * 40)
    (dev / "new.txt").write_text("draft")
    with pytest.raises(ValueError):
        pair.require_clean_develop(sha)
    run("git", "-C", str(dev), "add", "new.txt")
    with pytest.raises(ValueError):
        pair.require_clean_develop(sha)
