from __future__ import annotations

import io

from pyinfra import host
from pyinfra.api import OperationError, operation
from pyinfra.facts.server import Arch
from pyinfra.operations import apt, files

from ..facts.glab import GlabVersion

# Architecture mapping: uname -m → glab release asset name
_GLAB_ARCH = {
    "x86_64": "amd64",
    "aarch64": "arm64",
    "armv7l": "armv6",
    "i686": "386",
}

# Path to the telemetry suppression snippet installed alongside glab.
_GLAB_NO_TELEMETRY_PATH = "/etc/profile.d/glab-no-telemetry.sh"


def _resolve_latest_glab_version() -> str:
    """
    Return the latest stable ``glab`` version tag (e.g. ``"1.91.0"``).

    Calls the GitLab releases API ``permalink/latest`` for ``gitlab-org/cli``.
    """
    import json as _json
    import urllib.parse as _urllib_parse
    import urllib.request as _urllib_request

    project = _urllib_parse.quote("gitlab-org/cli", safe="")
    url = f"https://gitlab.com/api/v4/projects/{project}/releases/permalink/latest"
    try:
        with _urllib_request.urlopen(url, timeout=15) as resp:
            release = _json.load(resp)
    except Exception as exc:
        raise OperationError(f"Failed to fetch latest glab version from GitLab API: {exc}") from exc

    tag = release.get("tag_name", "")
    if not tag:
        raise OperationError("GitLab API response missing tag_name for latest glab release")
    return tag.lstrip("v")


@operation()
def glab_cli(version: str = "latest", dest: str = "/usr/local/bin/glab", present: bool = True):
    """
    Install or remove the ``glab`` GitLab CLI.

    + version: version to install, or ``"latest"`` to resolve the latest
      stable release tag at deploy time (default: ``"latest"``).
    + dest: destination path for the binary (default: ``"/usr/local/bin/glab"``).
    + present: when ``False``, removes the binary and the telemetry snippet
      if they exist.

    Downloads the pre-built tarball from the GitLab releases page.
    Idempotent: skips download when the requested version is already installed.
    """
    if not present:
        current = host.get_fact(GlabVersion)
        if current:
            yield from files.file._inner(path=dest, present=False)
            yield from files.file._inner(path=_GLAB_NO_TELEMETRY_PATH, present=False)
        else:
            host.noop("glab is not installed")
        return

    if version == "latest":
        version = _resolve_latest_glab_version()

    current = host.get_fact(GlabVersion)
    if current == version:
        host.noop(f"glab {version} already installed")
    else:
        arch_raw = host.get_fact(Arch)
        arch = _GLAB_ARCH.get(arch_raw)
        if not arch:
            raise OperationError(f"Unsupported architecture for glab: {arch_raw}")

        tarball = f"glab_{version}_linux_{arch}.tar.gz"
        url = f"https://gitlab.com/gitlab-org/cli/-/releases/v{version}/downloads/{tarball}"
        tmp = f"/tmp/{tarball}"

        # Prerequisites: curl + tar
        yield from apt.packages._inner(packages=["curl", "tar"])

        yield from files.download._inner(
            src=url,
            dest=tmp,
        )
        dest_dir = dest.rsplit("/", 1)[0]
        yield f'rm -f "{dest}"'
        yield f'tar -xzf "{tmp}" -C "{dest_dir}" --strip-components=1 bin/glab'
        yield from files.file._inner(path=dest, mode="755")
        yield f'rm -f "{tmp}"'

    # Always ensure telemetry is disabled (glab sends usage data to gitlab.com).
    yield from files.put._inner(
        src=io.StringIO("export GLAB_SEND_TELEMETRY=false\n"),
        dest=_GLAB_NO_TELEMETRY_PATH,
        mode="644",
    )
