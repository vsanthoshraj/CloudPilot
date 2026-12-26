"""Middleware build helpers: stack detection, hardened Dockerfile generation, and ECR push."""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

ECR_REGISTRY_PATTERN = re.compile(r"^[0-9]{12}\.dkr\.ecr\.[a-z]{2}-[a-z]+-[0-9]+\.amazonaws\.com$")
ECR_REPO_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,127}$")
ECR_TAG_PATTERN = re.compile(r"^[a-zA-Z0-9._-]{1,128}$")
AWS_REGION_PATTERN = re.compile(r"^[a-z]{2}-[a-z]+-[0-9]+$")
FORBIDDEN_DOCKERFILE_PATTERN = re.compile(
    r"(?i)(docker\.sock|--privileged|\b(curl|wget)\b[^\n|]*\|\s*(sh|bash|ash)\b|"
    r"^\s*ADD\s+https?://|AWS_SECRET_ACCESS_KEY|POSTGRES_PASSWORD|VARIABLE_KEY)",
    re.MULTILINE,
)


@dataclass(frozen=True)
class EcrPushResult:
    image_uri: str
    pushed: bool
    dry_run: bool
    message: str


def validate_dockerfile_safety(dockerfile: str) -> list[str]:
    """Return policy errors if a Dockerfile contains unsafe instructions."""
    issues: list[str] = []
    if not re.search(r"(?im)^\s*FROM\s+\S+", dockerfile):
        issues.append("Dockerfile must include a FROM instruction.")
    if FORBIDDEN_DOCKERFILE_PATTERN.search(dockerfile):
        issues.append("Dockerfile contains forbidden privileged, remote-pipe, or secret patterns.")
    return issues


def detect_and_generate_dockerfile(src_root: Path) -> tuple[str, str]:
    """Return (dockerfile_contents, source_kind) for a repository directory."""
    existing = src_root / "Dockerfile"
    if existing.is_symlink():
        raise ValueError("Dockerfile symlink is not allowed.")
    if existing.is_file():
        return existing.read_text(encoding="utf-8"), "repository"

    if (src_root / "package.json").is_file():
        return (
            "FROM node:22-alpine\n"
            "WORKDIR /app\n"
            "COPY package*.json ./\n"
            "RUN npm ci --omit=dev\n"
            "COPY . .\n"
            "USER node\n"
            "EXPOSE 3000\n"
            'CMD ["npm", "start"]\n'
        ), "generated:node"

    if (src_root / "requirements.txt").is_file() or (src_root / "pyproject.toml").is_file():
        install_cmd = (
            "RUN pip install --no-cache-dir -r requirements.txt\n"
            if (src_root / "requirements.txt").is_file()
            else "RUN pip install --no-cache-dir .\n"
        )
        return (
            "FROM python:3.12-slim\n"
            "WORKDIR /app\n"
            "RUN useradd --uid 10001 --create-home appuser\n"
            "COPY . .\n"
            f"{install_cmd}"
            "USER 10001\n"
            "EXPOSE 8000\n"
            'CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]\n'
        ), "generated:python"

    if (src_root / "index.html").is_file():
        return (
            "FROM nginxinc/nginx-unprivileged:stable-alpine\n"
            "COPY . /usr/share/nginx/html/\n"
            "USER 101\n"
            "EXPOSE 8080\n"
        ), "generated:static"

    raise ValueError(
        "No Dockerfile found and unsupported stack "
        "(expected package.json, requirements.txt, pyproject.toml, or index.html)."
    )


def push_to_ecr(
    image_tag: str,
    registry: str,
    repository: str,
    tag: str,
    region: str,
    *,
    dry_run: bool = False,
) -> EcrPushResult:
    """Tag and push a built local image to Amazon ECR using AWS CLI + Docker."""
    if not ECR_REGISTRY_PATTERN.fullmatch(registry):
        raise ValueError("Invalid ECR registry format.")
    if not ECR_REPO_PATTERN.fullmatch(repository) or ".." in repository:
        raise ValueError("Invalid ECR repository name.")
    if not ECR_TAG_PATTERN.fullmatch(tag):
        raise ValueError("Invalid ECR image tag.")
    if not AWS_REGION_PATTERN.fullmatch(region):
        raise ValueError("Invalid AWS region.")

    image_uri = f"{registry}/{repository}:{tag}"
    if dry_run:
        return EcrPushResult(
            image_uri=image_uri,
            pushed=False,
            dry_run=True,
            message="Dry-run validated ECR target without pushing.",
        )

    pw_proc = subprocess.run(
        ["aws", "ecr", "get-login-password", "--region", region],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if pw_proc.returncode != 0 or not pw_proc.stdout.strip():
        raise RuntimeError("Failed to retrieve ECR login password.")

    login_proc = subprocess.run(
        ["docker", "login", "--username", "AWS", "--password-stdin", registry],
        input=pw_proc.stdout,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if login_proc.returncode != 0:
        raise RuntimeError("Docker login to ECR failed.")

    tag_proc = subprocess.run(
        ["docker", "tag", image_tag, image_uri],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if tag_proc.returncode != 0:
        raise RuntimeError("Failed to tag image for ECR.")

    push_proc = subprocess.run(
        ["docker", "push", image_uri],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if push_proc.returncode != 0:
        raise RuntimeError("Failed to push image to ECR.")

    return EcrPushResult(
        image_uri=image_uri,
        pushed=True,
        dry_run=False,
        message="Image pushed to Amazon ECR.",
    )
