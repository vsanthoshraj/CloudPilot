"""Operator-only Docker Desktop adapter. Never serve this module over HTTP."""

import argparse
import hashlib
import http.client
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import time
from contextlib import suppress
from pathlib import Path
from typing import Any
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
from campus_profile import campus, manifests
from fastapi import HTTPException

from cloudpilot.analyzer import Inspection, analyze
from cloudpilot.builds import validate_dockerfile_policy

BRANCHES = ("main", "develop")
LIMIT = 32 * 1024 * 1024


def run(*cmd: str, data: bytes | None = None, timeout: int = 45) -> str:
    res = subprocess.run(cmd, input=data, capture_output=True, timeout=timeout, check=False)
    if res.returncode:
        # Never echo untrusted build output or credentials into the control plane.
        raise ValueError(f"{cmd[0]} {cmd[1]} failed (exit {res.returncode}). Check Docker and Git.")
    return res.stdout.decode("utf8").strip()


def recipe(files: dict[str, bytes]) -> tuple[str, int, str]:
    if manifests(files):
        raise ValueError(
            "Multi-service source requires an approved profile. Use campus-init for Campus Seats."
        )
    for name in ("Dockerfile", "requirements.txt", "package.json"):
        if name in files:
            body = files[name].decode("utf8")
            plan = analyze(Inspection.model_validate({"filename": name, "content": body}))
            dockerfile = body if name == "Dockerfile" else plan.dockerfile
            if not dockerfile or not validate_dockerfile_policy(dockerfile).passed:
                raise ValueError("Missing or rejected Dockerfile.")
            if re.search(r"(?im)^\s*(?:#\s*syntax\s*=|ADD\s|VOLUME\s)", dockerfile):
                raise ValueError("External build frontends, ADD and volumes are disabled.")
            if name == "package.json" and "package-lock.json" not in files:
                raise ValueError("Commit package-lock.json before building.")
            return dockerfile, plan.port, plan.framework
    if "index.html" not in files:
        raise ValueError("Expected index.html, requirements.txt, package.json or Dockerfile.")
    return (
        """FROM nginxinc/nginx-unprivileged:stable-alpine
COPY . /usr/share/nginx/html/
USER 101
EXPOSE 8080
""",
        8080,
        "Static HTML",
    )


def source(repo: Path, sha: str) -> tuple[dict[str, bytes], set[str]]:
    raw = subprocess.check_output(["git", "-C", str(repo), "ls-tree", "-rlz", sha], timeout=15)
    files: dict[str, bytes] = {}
    total = 0
    entries: list[tuple[str, bytes, int, bytes]] = []
    for row in raw.rstrip(b"\0").split(b"\0"):
        meta, path = row.split(b"\t", 1)
        mode, kind, oid, size = meta.split()
        name = path.decode("utf8")
        if mode not in {b"100644", b"100755"} or kind != b"blob":
            raise ValueError("Symlinks and submodules are unsupported.")
        parts = name.lower().split("/")
        if any(p.startswith(".") or p in {"node_modules", "__pycache__", "venv"} for p in parts):
            continue
        if any(
            p in {"id_rsa", "id_ed25519", "credentials", "secrets.json", "dockerfile.dockerignore"}
            or p.endswith((".key", ".pem", ".p12", ".pfx", ".env", ".sqlite", ".db"))
            for p in parts
        ):
            raise ValueError("Remove private material from the source.")
        if "\\" in name or ":" in name or not name.isprintable():
            raise ValueError("Unsafe filename.")
        total += int(size)
        if total > LIMIT or len(entries) >= 3000:
            raise ValueError("Limit is 32 MiB and 3000 files.")
        entries.append((name, oid, int(size), mode))
    batch = subprocess.check_output(
        ["git", "-C", str(repo), "cat-file", "--batch"],
        input=b"".join(e[1] + b"\n" for e in entries),
        timeout=30,
    )
    stream = io.BytesIO(batch)
    for name, oid, length, _ in entries:
        if stream.readline() != oid + b" blob " + str(length).encode() + b"\n":
            raise ValueError("Source changed.")
        files[name] = stream.read(length)
        if stream.read(1) != b"\n":
            raise ValueError("Truncated source.")
    return files, {e[0] for e in entries if e[3] == b"100755"}


def context(repo: Path, sha: str) -> tuple[bytes, int, str]:
    files, executable = source(repo, sha)
    dockerfile, port, framework = recipe(files)
    files["Dockerfile"] = dockerfile.encode()
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as archive:
        for name, content in files.items():
            item = tarfile.TarInfo(name)
            item.mode = 0o755 if name in executable else 0o644
            item.size = len(content)
            archive.addfile(item, io.BytesIO(content))
    return out.getvalue(), port, framework


def healthy(port: int, path: str, name: str, attempts: int = 1) -> bool:
    for _ in range(attempts):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            conn.request("GET", path, headers={"Host": name + ".localhost"})
            if 200 <= conn.getresponse().status < 300:
                return True
        except (OSError, http.client.HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(0.35)
    return False


class Pair:
    def __init__(self, repo: Path):
        self.repo = repo.resolve(strict=True)
        if self.git("rev-parse", "--show-prefix"):
            raise ValueError("Use the repository root.")
        self.key = "cp-pair-" + hashlib.sha256(str(self.repo).encode()).hexdigest()[:16]
        self.home = Path.home() / ".cloudpilot" / "pairs" / self.key
        self.home.mkdir(parents=True, exist_ok=True)
        self.state = self.home / "state.json"
        self.slots: dict[str, dict[str, Any]] = (
            json.loads(self.state.read_text()) if self.state.exists() else {}
        )

    def git(self, *args: str) -> str:
        return run("git", "-C", str(self.repo), *args)

    def head(self, branch: str) -> str:
        return self.git("rev-parse", "--verify", f"refs/heads/{branch}^{{commit}}")

    def require_clean_develop(self, tested: str) -> None:
        folder = self.git("for-each-ref", "--format=%(worktreepath)", "refs/heads/develop")
        if not folder or not Path(folder).is_dir():
            raise ValueError("Prepare the develop checkout before promotion.")
        if (
            run("git", "-C", folder, "branch", "--show-current") != "develop"
            or run("git", "-C", folder, "rev-parse", "HEAD") != tested
            or run("git", "-C", folder, "status", "--porcelain", "--untracked-files=normal")
        ):
            raise ValueError("Commit development edits, rebuild and test the new revision.")

    def save(self) -> None:
        temp = self.state.with_suffix(".tmp")
        temp.write_text(json.dumps(self.slots, indent=2))
        temp.replace(self.state)

    def build(self, branch: str, downloads: bool, path: str, expected: str | None = None) -> None:
        sha = self.head(branch)
        if expected and sha != expected:
            raise ValueError("Branch changed.")
        data, port, framework = context(self.repo, sha)
        print("Building", branch, sha, framework, flush=True)
        tag = self.key + ":" + uuid4().hex
        run(
            "docker",
            "build",
            "--network",
            "default" if downloads else "none",
            "--label",
            "cloudpilot.pair=" + self.key,
            "-t",
            tag,
            "-",
            data=data,
            timeout=300,
        )
        digest = run("docker", "image", "inspect", tag, "--format", "{{.Id}}")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError("Missing image ID.")
        if run("docker", "image", "inspect", tag, "--format", "{{json .Config.Volumes}}") not in (
            "null",
            "{}",
        ):
            raise ValueError("Image declares persistent volumes.")
        self.launch(
            branch, dict(sha=sha, image=digest, port=port, framework=framework, path=path), sha
        )

    def launch(
        self,
        branch: str,
        release: dict[str, Any],
        expected: str | None = None,
        *,
        promote: bool = False,
    ) -> None:
        name = self.key + "-" + branch + "-" + uuid4().hex[:10]
        net = name + "-net"
        old = self.slots.get(branch)
        run(
            "docker",
            "network",
            "create",
            "--internal",
            "--label",
            "cloudpilot.pair=" + self.key,
            net,
        )
        try:
            run(
                "docker",
                "run",
                "-d",
                "--name",
                name,
                "--label",
                "cloudpilot.pair=" + self.key,
                "--network",
                net,
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--read-only",
                "--tmpfs",
                "/tmp:rw,noexec,nosuid,size=64m,mode=1777",
                "--cpus",
                "0.5",
                "--memory",
                "384m",
                "--pids-limit",
                "96",
                "--log-opt",
                "max-size=2m",
                "--log-opt",
                "max-file=2",
                "--user",
                "10001:10001",
                "--no-healthcheck",
                release["image"],
            )
            # Docker Desktop disables published ports on internal-only networks.
            # Only a stock gateway joins the loopback-facing network.
            gateway = name + "-gateway"
            config = (
                "worker_processes 1; pid /tmp/nginx.pid; error_log stderr; events {} http { "
                "client_body_temp_path /tmp/client; proxy_temp_path /tmp/proxy; "
                "fastcgi_temp_path /tmp/fastcgi; uwsgi_temp_path /tmp/uwsgi; "
                "scgi_temp_path /tmp/scgi; access_log off; server { listen 8080; "
                f"if ($host != {name}.localhost) {{ return 403; }} "
                "location / { proxy_set_header Host $http_host; "
                f"proxy_pass http://{name}:{int(release['port'])}; "
                "} } }"
            )
            run("docker", "network", "create", "--label", "cloudpilot.pair=" + self.key, gateway)
            run(
                "docker",
                "create",
                "--name",
                gateway,
                "--network",
                gateway,
                "--label",
                "cloudpilot.pair=" + self.key,
                "--read-only",
                "--tmpfs",
                "/tmp:size=16m",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--user",
                "101:101",
                "--memory",
                "64m",
                "--pids-limit",
                "16",
                "-p",
                "127.0.0.1::8080",
                "--entrypoint",
                "sh",
                "nginxinc/nginx-unprivileged:stable-alpine",
                "-c",
                'printf "%s" "$1" >/tmp/site.conf && exec nginx -c /tmp/site.conf -g "daemon off;"',
                "gateway",
                config,
                timeout=120,
            )
            run("docker", "network", "connect", net, gateway)
            run("docker", "start", gateway)
            mapping = run("docker", "port", gateway, "8080/tcp")
            match = re.fullmatch(r"127\.0\.0\.1:(\d+)", mapping)
            if not match or not healthy(int(match[1]), release["path"], name, 28):
                raise ValueError("HTTP probe failed. Previous release retained.")
            if promote:
                if (
                    branch != "main"
                    or not old
                    or not expected
                    or self.head("develop") != expected
                    or self.head("main") != old["release"]["sha"]
                    or self.git("branch", "--show-current") != "main"
                    or self.git("status", "--porcelain")
                ):
                    raise ValueError("Checkout changed. Review and test again.")
                self.require_clean_develop(expected)
                self.git("merge", "--ff-only", expected)
            if expected and self.head(branch) != expected:
                raise ValueError("Branch changed during build.")
            self.slots[branch] = {
                "name": name,
                "local": int(match[1]),
                "release": release,
                "previous": (
                    old.get("previous")
                    if old and old["release"] == release
                    else old["release"]
                    if old
                    else None
                ),
            }
            self.save()
        except BaseException:
            self.remove(name)
            raise
        if old:
            self.remove(old["name"])

    def remove(self, name: str) -> None:
        if not re.fullmatch(self.key + r"-(main|develop)-[a-f0-9]{10}", name):
            raise ValueError("Unrecognized pair.")
        with suppress(ValueError):
            run("docker", "rm", "-f", name + "-gateway", name)
        with suppress(ValueError):
            run("docker", "network", "rm", name + "-gateway")
        with suppress(ValueError):
            run("docker", "network", "rm", name + "-net")

    def report(self) -> None:
        rows = []
        for branch, slot in self.slots.items():
            rel = slot["release"]
            name = slot["name"]
            running = run("docker", "inspect", "--format", "{{.State.Running}}", name) == "true"
            ok = running and healthy(slot["local"], rel["path"], name)
            url = f"http://{name}.localhost:{slot['local']}"
            print(branch, rel["sha"], url, "healthy" if ok else "unavailable")
            rows.append(
                dict(
                    branch=branch,
                    sha=rel["sha"],
                    framework=rel["framework"],
                    url=url,
                    healthy=ok,
                    image=rel["image"],
                )
            )
        output = self.home / "preview.json"
        output.write_text(
            json.dumps(dict(version=1, checked=int(time.time()), slots=rows), indent=2)
        )
        print("Local dashboard snapshot:", output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument(
        "action",
        choices=[
            "init",
            "campus-init",
            "campus-develop",
            "campus-down",
            "prepare",
            "build",
            "status",
            "stop",
            "start",
            "restart",
            "rollback",
            "logs",
            "stats",
            "clean",
            "promote",
        ],
    )
    parser.add_argument("branch", choices=BRANCHES, nargs="?", default="develop")
    parser.add_argument("--allow-downloads", action="store_true")
    parser.add_argument("--health", default="/")
    parser.add_argument("--tested")
    parser.add_argument("--expected")
    args = parser.parse_args()
    if not re.fullmatch(r"/[A-Za-z0-9_./-]*", args.health):
        parser.error("Provide an HTTP path.")
    pair = Pair(args.repo)
    if os.getenv("DOCKER_HOST") or os.getenv("BUILDX_BUILDER"):
        parser.error("Use a local Docker context without host or builder overrides.")
    branch = args.branch
    action = args.action
    if not run("docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}").startswith(
        ("npipe://", "unix://")
    ):
        raise ValueError("Select a local Docker context.")
    lock = pair.home / "busy"
    lock.mkdir()
    try:
        if args.expected and pair.head(branch) != args.expected:
            raise ValueError("Branch changed.")
        if action.startswith("campus-") and action != "campus-down" and not args.allow_downloads:
            raise ValueError("Campus Seats needs --allow-downloads for reviewed dependencies.")
        if action in {"init", "prepare", "campus-init"}:
            pair.head("main")
            if not pair.git("branch", "--list", "develop"):
                if pair.git("branch", "-r", "--list", "origin/develop"):
                    pair.git("branch", "develop", "origin/develop")
                else:
                    pair.git("branch", "develop", "main")
            if (
                "branch refs/heads/develop"
                not in pair.git("worktree", "list", "--porcelain").splitlines()
            ):
                pair.git("worktree", "add", str(pair.home / "develop"), "develop")
            print(pair.git("worktree", "list"))
            if action == "prepare":
                return
        if action.startswith("campus-"):
            refs = ("develop",) if action == "campus-develop" else BRANCHES
            revisions = {} if action == "campus-down" else {ref: pair.head(ref) for ref in refs}
            if (
                args.expected
                and action == "campus-develop"
                and revisions["develop"] != args.expected
            ):
                raise ValueError("Development branch changed.")
            snapshots = {ref: source(pair.repo, sha)[0] for ref, sha in revisions.items()}
            campus(pair.home, pair.key, refs, revisions, snapshots, action)
            return
        if action == "init":
            for ref in BRANCHES:
                if ref not in pair.slots:
                    pair.build(ref, args.allow_downloads, args.health)
        elif action == "build":
            pair.build(branch, args.allow_downloads, args.health, args.expected)
        elif action == "clean":
            for slot in pair.slots.values():
                pair.remove(slot["name"])
            pair.slots.clear()
            pair.save()
            tags = run(
                "docker",
                "image",
                "ls",
                "--filter",
                "label=cloudpilot.pair=" + pair.key,
                "--format",
                "{{.Repository}}:{{.Tag}}",
            )
            for tag in tags.splitlines():
                if re.fullmatch(pair.key + ":[a-f0-9]{32}", tag):
                    run("docker", "image", "rm", tag)
        elif action == "promote":
            dev = pair.slots["develop"]
            sha = pair.head("develop")
            if (
                args.tested != sha
                or dev["release"]["sha"] != sha
                or not healthy(dev["local"], dev["release"]["path"], dev["name"])
                or pair.git("branch", "--show-current") != "main"
                or pair.git("status", "--porcelain")
                or pair.head("main") != pair.slots["main"]["release"]["sha"]
            ):
                raise ValueError("Need a healthy tested SHA and a clean current main checkout.")
            pair.require_clean_develop(sha)
            pair.launch("main", dev["release"], sha, promote=True)
        elif action != "status":
            slot = pair.slots[branch]
            name = slot["name"]
            if action == "rollback":
                if not slot["previous"]:
                    raise ValueError("No previous image.")
                pair.launch(branch, slot["previous"])
            elif action == "logs":
                result = subprocess.run(
                    ["docker", "logs", "--tail", "50", name],
                    capture_output=True,
                    timeout=10,
                    check=True,
                )
                for line in (result.stdout + result.stderr).decode(errors="replace").splitlines():
                    print("".join(c for c in line if c.isprintable()))
            elif action == "stats":
                print(run("docker", "stats", "--no-stream", name))
            elif action == "stop":
                run("docker", "stop", "-t", "3", name)
                run("docker", "stop", "-t", "3", name + "-gateway")
            else:
                pair.launch(branch, slot["release"])
        pair.report()
    finally:
        lock.rmdir()


if __name__ == "__main__":
    try:
        main()
    except HTTPException as exc:
        sys.exit(f"Source analysis failed: {exc.detail}")
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"Pair operation failed: {exc}")
