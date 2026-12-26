"""Stage an asset-free Pages Worker for one operator-approved public repository."""

import argparse
import base64
import json
import re
from pathlib import Path
from uuid import UUID

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from cloudpilot.config import PreviewHost


def stage_worker(project: UUID, repository: str, hostname: str, origin: str, dest: Path) -> None:
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_-][A-Za-z0-9_.-]*", repository):
        raise ValueError("Use owner/repository")
    if not re.fullmatch(r"(https://[a-zA-Z0-9.-]+|http://127\.0\.0\.1)(:[0-9]+)?", origin):
        raise ValueError("Expected an HTTPS or loopback origin")
    binding = PreviewHost(repository=repository, hostname=hostname)
    if dest.exists():
        raise ValueError("Choose a new private staging directory outside source control")
    template = Path(__file__).resolve().parents[3] / "infrastructure/preview/worker.mjs"
    source = template.read_text(encoding="utf8")
    if source.count("/*PUBLIC_BINDING*/ null") != 1:
        raise ValueError("Invalid preview Worker template")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    public = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    config = {
        **binding.model_dump(),
        "publicKey": base64.b64encode(public).decode(),
        "project": str(project),
        "origin": origin,
    }
    dest.mkdir(mode=0o700)
    worker = dest / "worker"
    worker.mkdir()
    (worker / "_worker.js").write_text(
        source.replace("/*PUBLIC_BINDING*/ null", json.dumps(config)), encoding="utf8"
    )
    with (dest / ".env.preview").open("x", encoding="ascii") as f:
        f.write("PREVIEW_HOSTS='" + json.dumps({str(project): binding.model_dump()}) + "'\n")
        f.write("PREVIEW_SIGNING_KEY=" + base64.b64encode(private).decode() + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=UUID)
    parser.add_argument("repository")
    parser.add_argument("hostname")
    parser.add_argument("origin")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    stage_worker(args.project, args.repository, args.hostname, args.origin, args.destination)
