"""
Unit tests for the glab CLI operations.
"""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from pyinfra.operations import apt as apt_ops
from pyinfra.operations import files as files_ops

from pyinfra_gitlab_kit.facts.glab import GlabVersion
from pyinfra_gitlab_kit.operations import glab as glab_ops

# ─── _resolve_latest_glab_version ───────────────────────────────────────────

_FAKE_RELEASE_RESPONSE = json.dumps({"tag_name": "v1.91.0", "name": "v1.91.0", "released_at": "2025-01-15"}).encode()


def test_resolve_latest_glab_version_returns_version():
    """
    Returns the latest version tag without the leading 'v'.
    """
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_urlopen.return_value.__enter__.return_value.read.return_value = _FAKE_RELEASE_RESPONSE
        assert glab_ops._resolve_latest_glab_version() == "1.91.0"


def test_resolve_latest_glab_version_strips_v_prefix():
    """
    Strips the 'v' prefix from the tag name.
    """
    resp = json.dumps({"tag_name": "v2025.03.0-rc1"}).encode()
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_urlopen.return_value.__enter__.return_value.read.return_value = resp
        assert glab_ops._resolve_latest_glab_version() == "2025.03.0-rc1"


def test_resolve_latest_glab_version_raises_on_http_error():
    """
    Raises OperationError when the HTTP request fails.
    """
    with patch("urllib.request.urlopen", side_effect=OSError("network unreachable")):
        with pytest.raises(glab_ops.OperationError, match="Failed to fetch latest glab version"):
            glab_ops._resolve_latest_glab_version()


def test_resolve_latest_glab_version_raises_on_missing_tag():
    """
    Raises OperationError when the response is missing tag_name.
    """
    resp = json.dumps({"name": "no-tag-here"}).encode()
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_urlopen.return_value.__enter__.return_value.read.return_value = resp
        with pytest.raises(glab_ops.OperationError, match="missing tag_name"):
            glab_ops._resolve_latest_glab_version()


# ─── glab_cli generator ─────────────────────────────────────────────────────


class _FakeHost:
    """
    Minimal host for testing ``@operation`` generators.
    """

    print_prefix = ""

    def __init__(self, glab_version: str | None = None, arch: str = "x86_64"):
        self._glab_version = glab_version
        self._arch = arch
        self.noop_description: str | None = None

    def noop(self, description: str) -> None:
        self.noop_description = description

    def get_fact(self, fact_cls, *args, **kwargs):
        if fact_cls is GlabVersion:
            return self._glab_version
        if fact_cls.__name__ == "Arch":
            return self._arch
        return None


# ── Helpers to mock pyinfra _inner generators ──────────────────────────────


def _fake_file_inner(path, present=True, mode=None, **__):
    if present is False:
        yield f"rm -f {path}"
    elif mode is not None:
        yield f"chmod {mode} {path}"


def _fake_put_inner(src, dest, mode=None, **__):
    yield f"put {dest}"


def _fake_download_inner(src, dest, **__):
    yield f"download {src} -> {dest}"


def _fake_apt_packages_inner(packages, **__):
    yield f"apt install {' '.join(packages)}"


def test_glab_cli_uninstall_when_installed():
    """
    Present=False removes the binary and telemetry file when glab is installed.
    """
    fake_host = _FakeHost(glab_version="1.50.0")

    with patch.object(glab_ops, "host", fake_host):
        with patch.object(files_ops.file, "_inner", side_effect=_fake_file_inner):
            commands = list(glab_ops.glab_cli._inner(present=False))

    assert commands == [
        "rm -f /usr/local/bin/glab",
        "rm -f /etc/profile.d/glab-no-telemetry.sh",
    ]


def test_glab_cli_uninstall_noop_when_absent():
    """
    Present=False is a noop when glab is not installed.
    """
    fake_host = _FakeHost(glab_version=None)

    with patch.object(glab_ops, "host", fake_host):
        with patch.object(files_ops.file, "_inner", side_effect=_fake_file_inner):
            commands = list(glab_ops.glab_cli._inner(present=False))

    assert commands == []
    assert fake_host.noop_description is not None
    assert "not installed" in fake_host.noop_description


def test_glab_cli_noop_when_version_matches():
    """
    Noop when the installed version matches the requested version.
    """
    fake_host = _FakeHost(glab_version="1.50.0")

    with patch.object(glab_ops, "host", fake_host):
        with patch.object(files_ops.put, "_inner", side_effect=_fake_put_inner):
            commands = list(glab_ops.glab_cli._inner(version="1.50.0"))

    assert commands == ["put /etc/profile.d/glab-no-telemetry.sh"]
    assert fake_host.noop_description is not None
    assert "1.50.0 already installed" in fake_host.noop_description


def test_glab_cli_resolves_latest():
    """
    Version='latest' resolves the version via _resolve_latest_glab_version.
    """
    fake_host = _FakeHost(glab_version=None)

    with patch.object(glab_ops, "_resolve_latest_glab_version", return_value="1.91.0"):
        with patch.object(glab_ops, "host", fake_host):
            with patch.object(apt_ops.packages, "_inner", side_effect=_fake_apt_packages_inner):
                with patch.object(files_ops.download, "_inner", side_effect=_fake_download_inner):
                    with patch.object(files_ops.file, "_inner", side_effect=_fake_file_inner):
                        with patch.object(files_ops.put, "_inner", side_effect=_fake_put_inner):
                            commands = list(glab_ops.glab_cli._inner(version="latest"))

    cmd_strs = [c for c in commands if isinstance(c, str)]
    assert any("glab_1.91.0_linux" in c for c in cmd_strs)
    assert any("tar -xzf" in c for c in cmd_strs)
    assert any("/etc/profile.d/glab-no-telemetry.sh" in c for c in cmd_strs)
