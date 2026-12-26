"""Operator-only, allowlisted Campus Seats Compose profile."""

import os
import re
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

TEMPLATE = Path(__file__).resolve().parents[2] / "demos" / "campus-seats"
EDITABLE = {"web/index.html", "web/app.js", "web/style.css"}
FIXED = {
    "compose.yaml",
    "web/Dockerfile",
    "web/default.conf",
    "api/Dockerfile",
    "api/requirements.txt",
    "api/main.py",
    "api/db.py",
    "api/alembic.ini",
    "api/migrations/env.py",
    "api/migrations/versions/001_events.py",
}


def manifests(files: dict[str, bytes]) -> set[str]:
    return {
        name
        for name in files
        if re.fullmatch(r"(?:docker-)?compose(?:[.-][^/]*)?\.ya?ml", name, re.I)
    }


def validate(files: dict[str, bytes]) -> None:
    if manifests(files) != {"compose.yaml"} or not EDITABLE.issubset(files):
        raise ValueError("Expected the reviewed Campus Seats layout.")
    for name in FIXED:
        reference = (TEMPLATE / name).read_bytes().replace(b"\r\n", b"\n")
        if files.get(name, b"").replace(b"\r\n", b"\n") != reference:
            raise ValueError(f"Unreviewed Campus Seats file: {name}")
    for name in files.keys() - FIXED - EDITABLE:
        if name.startswith(("api/", "web/")) and name not in {"api/uv.lock", "api/pyproject.toml"}:
            raise ValueError("Unexpected service files. Review the profile first.")


def campus(
    home: Path,
    key: str,
    refs: tuple[str, ...],
    revisions: dict[str, str],
    snapshots: dict[str, dict[str, bytes]],
    action: str,
) -> None:
    for files in snapshots.values():
        validate(files)
    for ref in refs:
        run_branch(home, key, ref, revisions, snapshots, action)


def run_branch(
    home: Path,
    key: str,
    ref: str,
    revisions: dict[str, str],
    snapshots: dict[str, dict[str, bytes]],
    action: str,
) -> None:
    project = f"{key}-campus-{ref}"
    secret = home / f"campus-{ref}.env"
    if not secret.exists() and action != "campus-down":
        with secret.open("x", encoding="ascii") as handle:
            handle.write("CAMPUS_DB_PASSWORD=" + secrets.token_hex(32) + "\n")
        secret.chmod(0o600)
    if not secret.exists():
        return
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CAMPUS_", "COMPOSE_"))}
    env["CAMPUS_PORT"] = "0"
    with TemporaryDirectory(prefix="cp-campus-") as directory:
        root = Path(directory)
        for name in FIXED:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((TEMPLATE / name).read_bytes())

        def compose(*args: str) -> str:
            result = subprocess.run(
                [
                    "docker",
                    "compose",
                    "-p",
                    project,
                    "--env-file",
                    str(secret),
                    "-f",
                    "compose.yaml",
                    *args,
                ],
                cwd=root,
                env=env,
                capture_output=True,
                timeout=300,
                check=False,
            )
            if result.returncode:
                raise ValueError(f"{project} failed during {args[0]}. Check Docker Desktop.")
            return result.stdout.decode().strip()

        if action == "campus-down":
            compose("down")
            return
        for name in EDITABLE:
            (root / name).write_bytes(snapshots[ref][name])
        template = root / "compose.yaml"
        template.write_text(
            template.read_text().replace(
                "  web:\n", f'  web:\n    labels:\n      cloudpilot.commit: "{revisions[ref]}"\n'
            )
        )
        if action == "campus-init" and compose("ps", "-aq"):
            print(project, "already exists, preserved")
            return
        compose("up", "-d", "--build", "--wait", "--wait-timeout", "120")
        address = compose("port", "web", "8080")
        if not re.fullmatch(r"127\.0\.0\.1:\d+", address):
            raise ValueError("Unexpected Campus Seats binding.")
        print(ref, revisions[ref], "http://" + address, "healthy")
