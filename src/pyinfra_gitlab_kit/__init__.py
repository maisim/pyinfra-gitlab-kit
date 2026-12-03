"""
Public API for the ``pyinfra_gitlab_kit`` package.
"""

from __future__ import annotations

from . import deploys, facts, operations
from .deploys.glab import install_glab
from .deploys.runner import docker_kernel_tuning
from .facts.glab import GlabVersion
from .facts.instance import SopsSecret
from .facts.runner import GitlabRunnerConcurrency, GitlabRunnerRegistrations, OsReleaseCodename
from .operations.glab import glab_cli
from .operations.instance import (
    gitlab_deploy_token,
    gitlab_group_variable,
    gitlab_project,
    gitlab_project_variable,
    gitlab_protected_branch,
    gitlab_protected_tag,
    runner_token,
)
from .operations.runner import (
    concurrency,
    gitlab_runner,
    package,
    registration,
    service,
)

__all__ = [
    # facts
    "GitlabRunnerConcurrency",
    "GitlabRunnerRegistrations",
    "GlabVersion",
    "OsReleaseCodename",
    "SopsSecret",
    # operations — glab
    "glab_cli",
    # operations — instance (GitLab API)
    "gitlab_deploy_token",
    "gitlab_group_variable",
    "gitlab_project",
    "gitlab_project_variable",
    "gitlab_protected_branch",
    "gitlab_protected_tag",
    "runner_token",
    # operations — runner
    "concurrency",
    "gitlab_runner",
    "package",
    "registration",
    "service",
    # deploys
    "docker_kernel_tuning",
    "install_glab",
    # subpackages
    "deploys",
    "facts",
    "operations",
]
