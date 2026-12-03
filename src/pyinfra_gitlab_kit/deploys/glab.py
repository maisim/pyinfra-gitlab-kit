from __future__ import annotations

from pyinfra import host
from pyinfra.api import deploy

from ..operations.glab import glab_cli


@deploy(
    "Deploy glab",
    data_defaults={
        "glab_version": "latest",
        "glab_dest": "/usr/local/bin/glab",
    },
)
def install_glab(
    version: str | None = None,
    dest: str | None = None,
    present: bool = True,
):
    """
    Install (or remove) the GitLab CLI, ``glab``.

    A data-driven entry point over the ``glab_cli`` operation: called with no arguments, the
    version and the destination come from host data, so an inventory can pin
    ``glab_version``/``glab_dest`` per host or per group and call this deploy bare.

    + version: version to install (default: host data ``glab_version``, ``"latest"`` when unset,
      which resolves the newest stable release at deploy time)
    + dest: destination path for the binary (default: host data ``glab_dest``,
      ``"/usr/local/bin/glab"`` when unset)
    + present: when ``False``, removes the binary and the telemetry snippet

    An install writes ``dest`` and ``/etc/profile.d/glab-no-telemetry.sh``, so pass
    ``_sudo=True`` at the call site when the connecting user is not root.
    """
    glab_cli(
        version=version or host.data.glab_version,
        dest=dest or host.data.glab_dest,
        present=present,
    )
