"""Stage a pinned public GitHub archive as static data, without running repository code."""

import argparse
import hashlib
import io
import re
import zipfile
from pathlib import Path

import requests

from cloudpilot.github_oauth import TreeEntry, static_dockerfile
from cloudpilot.sites import Site, unpack


def stage(repository: str, sha: str, dest: Path) -> None:
    if not re.fullmatch(
        r"[A-Za-z0-9-]+/[A-Za-z0-9_-][A-Za-z0-9_.-]*", repository
    ) or not re.fullmatch("[a-f0-9]{40}", sha):
        raise ValueError("Expected owner/repository and a full lowercase commit SHA")
    if dest.exists():
        raise ValueError("Use a new output directory")
    raw = bytearray()
    with requests.get(
        f"https://codeload.github.com/{repository}/zip/{sha}",
        stream=True,
        timeout=30,
        allow_redirects=False,
    ) as response:
        if response.status_code != 200:
            raise ValueError("Cannot download this public commit")
        for chunk in response.iter_content(65536):
            raw.extend(chunk)
            if len(raw) > 25 * 1024 * 1024:
                raise ValueError("Archive exceeds 25 MiB")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if archive.comment != sha.encode():
            raise ValueError("GitHub archive commit mismatch")
    files = unpack(Site(slug="export"), bytes(raw))
    public = dest / "public"
    public.mkdir(parents=True)
    for name, data in files.items():
        target = public / name
        if target.resolve().is_relative_to(public.resolve()) and not any(
            part.endswith((" ", "."))
            or part.split(".")[0].upper()
            in {
                "CON",
                "PRN",
                "AUX",
                "NUL",
                *(f"COM{i}" for i in range(10)),
                *(f"LPT{i}" for i in range(10)),
            }
            for part in target.relative_to(public).parts
        ):
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("xb") as out:
                out.write(data)
        else:
            raise ValueError("Unsupported output path")
    entries = [
        TreeEntry(name=item.name, path=item.name, type="dir" if item.is_dir() else "file")
        for item in public.iterdir()
    ]
    (dest / "Dockerfile").write_text(static_dockerfile(entries), encoding="utf-8", newline="\n")
    (dest / "checksums.txt").write_text(
        "".join(f"{hashlib.sha256(files[key]).hexdigest()}  {key}\n" for key in sorted(files)),
        encoding="utf-8",
    )
    print(f"Prepared {len(files)} files at {sha}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository")
    parser.add_argument("sha")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    stage(args.repository, args.sha, args.destination)
