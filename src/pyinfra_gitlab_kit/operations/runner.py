from __future__ import annotations

from pyinfra import host
from pyinfra.api import HiddenValue, OperationError, StringCommand, operation
from pyinfra.operations import apt, files, systemd

from ..facts.runner import GitlabRunnerConcurrency, GitlabRunnerRegistrations, OsReleaseCodename


def hide(value: str | HiddenValue) -> HiddenValue:
    """
    Wrap a value so pyinfra masks it wherever the command is shown.

    A value that is already wrapped comes back as it is: wrapping twice would mask the mask, and the
    command would run with the literal string ``*MASKED*`` in place of the token.
    """
    return value if isinstance(value, HiddenValue) else HiddenValue(value)


def unmask(value: str | HiddenValue) -> str:
    """
    Return the real value of an argument the caller may have wrapped in
    :class:`HiddenValue`.

    pyinfra prints an operation's arguments, so a runner token passed as a plain string
    ends up in the terminal and in whatever collects that output. Callers wrap it; this is
    where it comes back out — and the same value stays wrapped inside the command, where
    pyinfra unmasks it at execution.
    """
    return value.unmask() if isinstance(value, HiddenValue) else value


@operation()
def package(version: str = "17.9.0", present: bool = True):
    """
    Ensure the ``gitlab-runner`` APT package matches the desired state.

    + version: pinned version to install (e.g. ``"17.9.0"``)
    + present: when ``False``, removes the package and the APT repository

    Both ``gitlab-runner`` and ``gitlab-runner-helper-images`` are managed
    together to avoid unmet-dependencies errors introduced in v17.7.1.
    Uses the OS codename from ``OsReleaseCodename`` so it works on any
    Debian/Ubuntu release.
    """
    if not present:
        yield from apt.packages._inner(
            packages=["gitlab-runner", "gitlab-runner-helper-images"],
            present=False,
        )
        yield from apt.repo._inner(
            src="deb https://packages.gitlab.com/runner/gitlab-runner/debian/ bookworm main",
            present=False,
            filename="runner_gitlab-runner",
        )
        return

    codename = host.get_fact(OsReleaseCodename)

    yield from apt.packages._inner(
        packages=["curl", "ca-certificates", "gnupg"],
        update=True,
    )

    yield from apt.key._inner(
        src="https://packages.gitlab.com/runner/gitlab-runner/gpgkey",
    )

    yield from apt.repo._inner(
        src=f"deb https://packages.gitlab.com/runner/gitlab-runner/debian/ {codename} main",
        filename="runner_gitlab-runner",
    )

    yield from apt.packages._inner(
        packages=[
            f"gitlab-runner={version}-1",
            f"gitlab-runner-helper-images={version}-1",
        ],
        update=True,
    )


@operation()
def registration(
    url: str,
    token: str | HiddenValue,
    description: str,
    executor: str = "shell",
    tags: str = "",
    run_untagged: bool = True,
    docker_image: str = "alpine:latest",
    present: bool = True,
):
    """
    Ensure a runner is registered with the GitLab instance (idempotent).

    + url: GitLab instance URL (e.g. ``"https://gitlab.com"``)
    + token: runner authentication token (``glrt-…`` format)
    + description: display name shown in GitLab UI — also used for idempotency check
    + executor: ``"shell"`` or ``"docker"`` (default: ``"shell"``)
    + tags: comma-separated tag list — ignored for ``glrt-`` tokens (configured server-side)
    + run_untagged: ignored for ``glrt-`` tokens (configured server-side)
    + docker_image: default image when executor is ``"docker"`` (default: ``"alpine:latest"``)
    + present: when ``False``, unregisters the runner

    Re-running the deploy is safe: registration is skipped when a runner with the
    same ``description`` already appears in ``/etc/gitlab-runner/config.toml``.

    Note: ``glrt-`` tokens (new runner creation workflow, GitLab ≥ 16.0) do not accept
    ``--tag-list``, ``--run-untagged`` and similar flags — those are configured in the
    GitLab UI when creating the runner.
    """
    if not url:
        raise OperationError("url is required")
    if not token:
        raise OperationError("token is required")
    if not description:
        raise OperationError("description is required")

    registered = host.get_fact(GitlabRunnerRegistrations)

    if not present:
        if description in registered:
            yield f"gitlab-runner unregister --name '{description}'"
        else:
            host.noop(f"GitLab Runner '{description}' not registered")
        return

    if description in registered:
        host.noop(f"GitLab Runner '{description}' already registered")
        return

    new_workflow = unmask(token).startswith("glrt-")

    # The token stays wrapped: pyinfra masks it wherever the command is shown, and puts the real
    # value back when it runs it.
    parts: list[str | StringCommand] = [
        "gitlab-runner register --non-interactive",
        f"--url '{url}'",
        StringCommand("--token '", hide(token), "'", _separator=""),
        f"--description '{description}'",
        f"--executor '{executor}'",
    ]

    # Legacy registration tokens support per-runner tag/untagged config.
    # New glrt- tokens: these are set in the GitLab UI at runner creation time.
    if not new_workflow:
        if tags:
            parts.append(f"--tag-list '{tags}'")
        if run_untagged:
            parts.append("--run-untagged")

    if executor == "docker":
        parts.append(f"--docker-image '{docker_image}'")

    yield StringCommand(*parts)


@operation()
def concurrency(value: int = 1):
    """
    Ensure the runner's global concurrent job limit.

    + param value: number of jobs the runner executes at once (minimum 1)

    Writes ``concurrent`` in ``/etc/gitlab-runner/config.toml`` and restarts the
    service only when the value changes. The registered config always carries the
    line, so the edit is a substitution rather than an append.
    """
    if value < 1:
        raise OperationError("concurrency must be at least 1")

    if host.get_fact(GitlabRunnerConcurrency) == value:
        host.noop(f"gitlab-runner already runs {value} jobs concurrently")
        return

    yield from files.line._inner(
        path="/etc/gitlab-runner/config.toml",
        line=r"^concurrent = [0-9]+$",
        replace=f"concurrent = {value}",
    )
    yield from systemd.service._inner(service="gitlab-runner", restarted=True)


@operation()
def service(running: bool = True, enabled: bool = True):
    """
    Manage the gitlab-runner systemd service.

    + running: whether the service should be running (default: ``True``)
    + enabled: whether the service should start on boot (default: ``True``)
    """
    yield from systemd.service._inner(
        service="gitlab-runner",
        running=running,
        enabled=enabled,
        daemon_reload=True,
    )


@operation()
def gitlab_runner(
    url: str,
    token: str | HiddenValue,
    description: str,
    executor: str = "shell",
    tags: str = "",
    run_untagged: bool = True,
    docker_image: str = "alpine:latest",
    version: str = "17.9.0",
    present: bool = True,
):
    """
    Ensure a complete GitLab Runner matches the desired state.

    Composes :func:`package`, :func:`registration`, and :func:`service` via their
    ``_inner`` functions to provide a single-entry-point operation for provisioning
    a GitLab Runner host.

    + url: GitLab instance URL (e.g. ``"https://gitlab.com"``)
    + token: runner authentication token (``glrt-…`` format)
    + description: display name shown in GitLab UI — also used for idempotency
    + executor: ``"shell"`` or ``"docker"`` (default: ``"shell"``)
    + tags: comma-separated tag list
    + run_untagged: whether to run untagged jobs (default: ``True``)
    + docker_image: default image when executor is ``"docker"`` (default: ``"alpine:latest"``)
    + version: pinned gitlab-runner package version (default: ``"17.9.0"``)
    + present: when ``False``, unregisters, stops, and uninstalls the runner

    The individual sub-operations remain usable on their own for partial
    management (e.g. only update the package without touching registration).
    """
    if not present:
        yield from registration._inner(
            url=url,
            token=token,
            description=description,
            present=False,
        )
        yield from service._inner(running=False, enabled=False)
        yield from package._inner(version=version, present=False)
        return

    yield from package._inner(version=version)
    yield from registration._inner(
        url=url,
        token=token,
        description=description,
        executor=executor,
        tags=tags,
        run_untagged=run_untagged,
        docker_image=docker_image,
    )
    yield from service._inner(running=True, enabled=True)
