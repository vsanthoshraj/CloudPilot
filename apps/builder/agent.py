"""Outbound-only operator agent. The browser cannot choose paths, recipes or commands."""

import argparse
import getpass
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import requests
from pair import BRANCHES, Pair, healthy, run

BASE = "http://127.0.0.1:8100/api/local-agent/"
CLI = str(Path(__file__).with_name("pair.py"))


def campus_snapshot(pair: Pair) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    for branch in BRANCHES:
        prefix = f"{pair.key}-campus-{branch}"
        services = {"web": False, "api": False, "db": False}
        row: dict[str, Any] = {
            "head": pair.head(branch),
            "state": "unhealthy",
            "services": services,
        }
        rows[branch] = row
        for service in services:
            name = f"{prefix}-{service}-1"
            try:
                status = run(
                    "docker",
                    "inspect",
                    "--format",
                    "{{.State.Running}} {{.State.Health.Status}} "
                    '{{index .Config.Labels "cloudpilot.commit"}}',
                    name,
                ).split()
                services[service] = status[:2] == ["true", "healthy"]
                if (
                    service == "web"
                    and len(status) == 3
                    and re.fullmatch("[a-f0-9]{40}", status[2])
                ):
                    row["commit"] = status[2]
            except ValueError:
                continue
        if not all(services.values()) or "commit" not in row:
            continue
        try:
            address = run("docker", "port", prefix + "-web-1", "8080/tcp")
        except ValueError:
            continue
        match = re.fullmatch(r"127\.0\.0\.1:([1-9][0-9]{3,4})", address)
        host = f"{pair.key}-{branch}-{row['commit'][:10]}"
        if (
            match
            and healthy(int(match[1]), "/api/health", host)
            and healthy(int(match[1]), "/", host)
        ):
            row.update(state="running", url=f"http://{host}.localhost:{match[1]}")
    return rows


def snapshot(pair: Pair) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    for branch in BRANCHES:
        row: dict[str, Any] = {"head": pair.head(branch), "state": "empty"}
        rows[branch] = row
        slot = pair.slots.get(branch)
        if not slot:
            continue
        name = slot["name"]
        if not re.fullmatch(pair.key + "-" + branch + "-[0-9a-f]{10}", name):
            raise ValueError("Unexpected local state.")
        release = slot["release"]
        row.update(commit=release["sha"], rollback=bool(slot.get("previous")), state="stopped")
        try:
            running = run("docker", "inspect", "--format", "{{.State.Running}}", name) == "true"
        except ValueError:
            continue
        if running:
            row["state"] = "unhealthy"
            if healthy(slot["local"], release["path"], name):
                row.update(state="running", url=f"http://{name}.localhost:{slot['local']}")
    return rows


def command(
    repo: Path, job: dict[str, Any], options: list[str], *, campus: bool = False
) -> list[str]:
    action, branch = job["action"], job["branch"]
    if (
        action not in {"build", "start", "stop", "restart", "rollback"}
        or branch not in BRANCHES
        or not re.fullmatch("[0-9a-f]{40}", job["sha"])
        or not re.fullmatch("[0-9a-f]{32}", job["id"])
    ):
        raise ValueError("Unsupported agent request.")
    if campus:
        if branch != "develop" or action != "build":
            raise ValueError("Only development builds are available for Campus Seats.")
        action = "campus-develop"
    return [sys.executable, CLI, str(repo), action, branch, "--expected", job["sha"], *options]


def send(session: requests.Session, path: str, token: str, body: dict[str, Any]) -> dict[str, Any]:
    response = session.post(
        BASE + path,
        headers={"Authorization": "Bearer " + token},
        json=body,
        timeout=8,
        allow_redirects=False,
    )
    if response.status_code != 200:
        raise ValueError(
            f"Agent request rejected ({response.status_code}). Reconnect from Projects."
        )
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("Invalid agent response.")
    return data


def serve(
    repo: Path, code: str, options: list[str], *, start_pair: bool = False, campus: bool = False
) -> None:
    session = requests.Session()
    session.trust_env = False
    bound = send(session, "connect", code, {})
    repository = bound["repository"]
    if repository:
        origin = Pair(repo).git("remote", "get-url", "origin").removesuffix(".git").lower()
        if origin not in {
            "https://github.com/" + repository.lower(),
            "git@github.com:" + repository.lower(),
        }:
            raise ValueError("The origin does not match the project's GitHub repository.")
    action = "campus-init" if campus else "init" if start_pair else "prepare"
    subprocess.run([sys.executable, CLI, str(repo), action, *options], check=True)
    print("Connected for up to four hours. Keep this window open. Ctrl+C disconnects.")
    process: subprocess.Popen[bytes] | None = None
    current: dict[str, Any] = {}
    failures = 0
    while True:
        rows = (campus_snapshot if campus else snapshot)(Pair(repo))
        if process and process.poll() is not None:
            result = "success" if process.returncode == 0 else "failed"
            if rows[current["branch"]]["head"] != current["sha"]:
                result = "changed"
            elif (
                result == "success"
                and current["action"] != "stop"
                and rows[current["branch"]]["state"] != "running"
            ):
                result = "unhealthy"
            rows.update(completed=current["id"], result=result)
        try:
            reply = send(session, "poll", bound["token"], rows)
        except requests.RequestException:
            failures += 1
            if failures >= 3:
                raise
            time.sleep(3)
            continue
        failures = 0
        if "completed" in rows:
            process = None
        if reply.get("job") and process is None:
            current = reply["job"]
            process = subprocess.Popen(command(repo, current, options, campus=campus))
        time.sleep(4)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--allow-downloads", action="store_true")
    parser.add_argument(
        "--start-pair", action="store_true", help="Build missing main and develop slots on connect."
    )
    parser.add_argument(
        "--campus", action="store_true", help="Start the reviewed Campus Seats stacks."
    )
    parser.add_argument("--health", default="/")
    args = parser.parse_args()
    if args.campus and (not args.allow_downloads or args.start_pair or args.health != "/"):
        parser.error("Use --campus with --allow-downloads and no single-app options.")
    repo = args.repo.resolve(strict=True)
    options = ["--health", args.health]
    if args.allow_downloads:
        options.append("--allow-downloads")
    print("Allow this CloudPilot session to run trusted commits in", repo)
    code = getpass.getpass("Paste the code from your own project (hidden): ").strip()
    if not re.fullmatch("[a-zA-Z0-9_-]{32}", code):
        parser.error("Invalid connection code.")
    serve(repo, code, options, start_pair=args.start_pair, campus=args.campus)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Agent stopped.")
    except (ValueError, OSError, subprocess.SubprocessError, requests.RequestException) as exc:
        sys.exit(str(exc))
