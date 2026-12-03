from __future__ import annotations

from pyinfra.api import FactBase
from typing_extensions import override


class OsReleaseCodename(FactBase[str]):
    """
    Returns the OS codename from ``/etc/os-release`` (e.g. ``"bookworm"``).

    Preferred over ``LsbRelease`` because ``lsb-release`` is not installed by default in
    minimal Debian/Ubuntu containers.
    """

    command: str = ". /etc/os-release && echo ${VERSION_CODENAME:-${UBUNTU_CODENAME:-bookworm}}"  # type: ignore[assignment]
    default = lambda self: "bookworm"  # type: ignore[assignment,misc] # noqa: E731

    @override
    def process(self, output: list[str]) -> str:
        return output[0].strip() if output else "bookworm"


class GitlabRunnerConcurrency(FactBase[int]):
    """
    Returns the runner's global ``concurrent`` job limit from ``/etc/gitlab-
    runner/config.toml``.

    Returns ``1`` when the runner is not installed yet, the value ``gitlab-runner
    register`` writes by default.
    """

    # Returns nothing if the file is absent (runner not installed yet).
    command: str = "grep -E '^concurrent = [0-9]+$' /etc/gitlab-runner/config.toml 2>/dev/null || true"  # type: ignore[assignment]
    default: int = 1  # type: ignore[assignment]

    @override
    def process(self, output: list[str]) -> int:
        for line in output:
            stripped = line.strip()
            if stripped.startswith("concurrent = "):
                return int(stripped.split("=", 1)[1].strip())
        return 1


class GitlabRunnerRegistrations(FactBase[list[str]]):
    """
    Returns the list of runner description names currently registered in ``/etc/gitlab-
    runner/config.toml``.

    .. code:: python

        ["lx4-infradev-shell", "another-runner"]
    """

    # Returns [] if the file is absent (runner not installed yet).
    command: str = "cat /etc/gitlab-runner/config.toml 2>/dev/null || true"  # type: ignore[assignment]
    default: list[str] = list  # type: ignore[assignment]

    @override
    def process(self, output: list[str]) -> list[str]:
        names: list[str] = []
        for line in output:
            stripped = line.strip()
            # TOML: name = "description-here"  (inside a [[runners]] block)
            if stripped.startswith('name = "') and stripped.endswith('"'):
                names.append(stripped[8:-1])
        return names
