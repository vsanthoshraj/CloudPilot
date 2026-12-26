import io
import zipfile

import pytest
from fastapi import HTTPException

from cloudpilot.sites import ARCHIVE_MAX, MAX, Site, allowed, unpack


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        "_worker.js",
        "_WORKER.JS/index.js",
        "../index.html",
        "dir/../../a.js",
        "/root.js",
        "dir/.git/a.js",
        "x.py",
        "node_modules/a.js",
        "a\\b.html",
    ],
)
def test_unsafe_paths(path: str) -> None:
    assert not allowed(path)


def test_site_files() -> None:
    assert unpack(Site(slug="demo", files={"index.html": "aGk="}), None) == {"index.html": b"hi"}
    for files in [{}, {"index.html": "!"}, {"index.html": "aGk=", ".env": "aGk="}]:
        with pytest.raises(HTTPException):
            unpack(Site(slug="demo", files=files), None)


def test_github_zip() -> None:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("repo-sha/index.html", "site")
        z.writestr("repo-sha/assets/main.js", "run")
        z.writestr("repo-sha/../escape.html", "ignored")
        z.writestr("repo-sha/.env", "ignored")
    assert unpack(Site(slug="demo"), data.getvalue()) == {
        "index.html": b"site",
        "assets/main.js": b"run",
    }
    with zipfile.ZipFile(data, "a", zipfile.ZIP_DEFLATED) as z:
        z.writestr("repo-sha/img/Gallery Image (1).png", b"x" * MAX)
    files = unpack(Site(slug="demo"), data.getvalue())
    assert len(files["img/Gallery Image (1).png"]) == MAX
    with zipfile.ZipFile(data, "a", zipfile.ZIP_DEFLATED) as z:
        z.writestr("repo-sha/large.js", b"x" * (ARCHIVE_MAX - MAX))
    with pytest.raises(HTTPException) as error:
        unpack(Site(slug="demo"), data.getvalue())
    assert error.value.status_code == 413


def test_pinned_github_release_and_grant() -> None:
    from unittest.mock import MagicMock, patch
    from uuid import uuid4

    from cloudpilot.sites import Source, publish, serve

    actor, service, request, config = [MagicMock() for _ in range(4)]
    actor.user.id = uuid4()
    org = uuid4()
    config.web_origin = "http://127.0.0.1:3100"
    config.preview_port = 8100
    project = MagicMock(
        id=uuid4(), archived_at=None, config={"github_repository_full_name": "sample/site"}
    )
    env = MagicMock(id=uuid4(), kind="preview", expires_at=None)
    service.db.get.return_value.role = "viewer"
    site = Site(
        slug="sample", source=Source(repository="sample/site", branch="develop", sha="a" * 40)
    )
    with pytest.raises(HTTPException) as denied:
        publish(request, org, site, actor, service, config)
    assert denied.value.status_code == 403
    service.db.get.return_value.role = "developer"
    service.db.scalar.side_effect = [project, project, env]
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("repo-sha/index.html", "running")

    def assign() -> None:
        service.db.add.call_args.args[0].id = uuid4()

    service.db.flush.side_effect = assign
    with (
        patch("cloudpilot.sites._get_token", return_value="fixture"),
        patch("cloudpilot.sites._resolve_commit", side_effect=["b" * 40, "a" * 40]),
        patch("cloudpilot.sites._download_zip", return_value=data.getvalue()) as download,
    ):
        with pytest.raises(HTTPException) as stale:
            publish(request, org, site, actor, service, config)
        assert stale.value.status_code == 409
        download.assert_not_called()
        url = publish(request, org, site, actor, service, config)["preview_url"]
        download.assert_called_once_with("fixture", "sample", "site", "a" * 40)
        assert url.startswith("http://") and ".localhost:8100/_open#" in url
    cache = request.app.state.redis
    request.cookies = {}
    request.url.path = "/"
    assert serve(request, "example", "").status_code == 403
    request.url.path = "/_access"
    cache.getdel.side_effect = [str(actor.user.id).encode(), None]
    grant = url.split("#")[1]
    response = serve(request, "example", grant)
    assert response.status_code == 204 and "HttpOnly" in response.headers["set-cookie"]
    assert serve(request, "example", grant).status_code == 403
    request.cookies = {"__Host-visit": "a" * 43}
    request.url.path = "/"
    cache.get.return_value = str(actor.user.id).encode()
    cache.hget.return_value = b"running"
    assert serve(request, "example", "").body == b"running"
    request.url.path = "/../secret"
    assert serve(request, "example", "").status_code == 404
