from __future__ import annotations

from pyinfra.api import deploy
from pyinfra.operations import server


@deploy()
def docker_kernel_tuning(
    maxkeys: int = 50000,
    maxbytes: int = 2000000,
    persist_file: str = "/etc/sysctl.d/99-gitlab-runner.conf",
):
    """
    Raise per-user kernel keyring limits to prevent ``unable to join session
    keyring: disk quota exceeded`` errors when the Docker executor accumulates
    container/keyring entries.

    + maxkeys: ``kernel.keys.maxkeys`` value (default: ``50000``)
    + maxbytes: ``kernel.keys.maxbytes`` value (default: ``2000000``)
    + persist_file: sysctl drop-in to write (default:
      ``"/etc/sysctl.d/99-gitlab-runner.conf"``)

    Only relevant when the runner uses the Docker executor. The defaults match
    the values empirically required to keep a busy runner from exhausting the
    keyring quota.
    """
    server.sysctl(
        key="kernel.keys.maxkeys",
        value=maxkeys,
        persist=True,
        persist_file=persist_file,
    )
    server.sysctl(
        key="kernel.keys.maxbytes",
        value=maxbytes,
        persist=True,
        persist_file=persist_file,
    )
