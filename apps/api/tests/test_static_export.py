import io
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

from cloudpilot.static_export import stage


def test_export_only_static_content(tmp_path: Path) -> None:
    sha = "a" * 40
    output = tmp_path / "site"
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.comment = sha.encode()
        z.writestr("repo/index.html", "site")
        z.writestr("repo/.env", "ignored")
        z.writestr("repo/img/icon.png", "image")
        z.writestr("repo/Dockerfile", "untrusted")
    with patch("cloudpilot.static_export.requests.get") as get:
        result = get.return_value.__enter__.return_value
        result.status_code = 200
        result.iter_content.return_value = [data.getvalue()]
        with pytest.raises(ValueError, match="mismatch"):
            stage("sample/site", "b" * 40, output)
        stage("sample/site", sha, output)
        assert (output / "public/index.html").read_text() == "site"
        assert not (output / "public/.env").exists()
        assert not (output / "public/Dockerfile").exists()
        assert "COPY img/" in (output / "Dockerfile").read_text()
        assert len((output / "checksums.txt").read_text().splitlines()) == 2
        with pytest.raises(ValueError):
            stage("sample/site", sha, output)
