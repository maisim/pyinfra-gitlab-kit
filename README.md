# pyinfra-gitlab-kit

> **⚠️ ALPHA RELEASE**: This project is currently in the **Alpha** stage. The API, operation arguments, and features are subject to change at any time without backward compatibility. Do not use in production environments.

> **Packaging status**: this repository is the source of truth and is public. Install the latest
> release from PyPI; while the project is alpha, pin the version you use.

GitLab automation operations, facts, and deploys for [pyinfra](https://pyinfra.com/): install and
register GitLab Runner, manage project and group resources through the GitLab API, and install the
`glab` CLI.

[![CI](https://github.com/maisim/pyinfra-gitlab-kit/actions/workflows/python-publish.yml/badge.svg)](https://github.com/maisim/pyinfra-gitlab-kit/actions/workflows/python-publish.yml)
[![PyPI](https://img.shields.io/pypi/v/pyinfra-gitlab-kit)](https://pypi.org/project/pyinfra-gitlab-kit/)
[![Python versions](https://img.shields.io/pypi/pyversions/pyinfra-gitlab-kit)](https://pypi.org/project/pyinfra-gitlab-kit/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

## Install

```bash
pip install pyinfra-gitlab-kit
uv add pyinfra-gitlab-kit
```

Requires pyinfra 3.11+ (`pyinfra>=3.11,<4`).

## Package structure

```
pyinfra_gitlab_kit/
  operations/
    glab.py        — glab CLI install / uninstall
    instance.py    — GitLab API resources (projects, variables, protected refs, deploy tokens)
    runner.py      — GitLab Runner package, registration, service, concurrency
  facts/
    glab.py        — GlabVersion
    instance.py    — SopsSecret (SOPS-decrypted values)
    runner.py      — GitlabRunnerRegistrations, GitlabRunnerConcurrency, OsReleaseCodename
  deploys/
    glab.py        — install_glab (data-driven glab install)
    runner.py      — docker_kernel_tuning (sysctl for Docker executor)
```

## Operations

### GitLab API (`operations.instance`)

All API operations target `GITLAB_HOST` and authenticate with `GITLAB_TOKEN`
(environment variables, or pyinfra `config.ENV`). They are intended for `@local`.

| Operation                 | Description                                                                   |
| ------------------------- | ----------------------------------------------------------------------------- |
| `gitlab_project`          | Ensure a project under a group, with the requested visibility.                |
| `gitlab_project_variable` | Ensure a project-level CI variable (masked, protected, raw, file-type).       |
| `gitlab_group_variable`   | Ensure a group-level CI variable.                                             |
| `gitlab_protected_branch` | Ensure a branch protection rule.                                              |
| `gitlab_protected_tag`    | Ensure a protected-tag rule (for immutable, content-addressed tags).          |
| `gitlab_deploy_token`     | Ensure a project deploy token with the given scopes.                          |
| `runner_token`            | Manage a GitLab runner authentication token stored in SOPS.                   |

These wrap internal `_fn_ensure_*` helpers callable outside pyinfra's operation system (for example
from other Python code). Refer to the docstrings for full signatures.

`runner_token` requires `sops` 3.11 or newer: the token is written with `sops set --value-stdin`
so it never appears in the process arguments.

### GitLab Runner (`operations.runner`)

| Operation       | Description                                              |
| --------------- | -------------------------------------------------------- |
| `package`       | APT install of GitLab Runner (Debian / Ubuntu).          |
| `registration`  | Register a runner via `gitlab-runner register`.          |
| `service`       | Enable / start the systemd service.                      |
| `concurrency`   | Set the global `concurrent` job limit in `config.toml`.  |
| `gitlab_runner` | Composite: `package` → `registration` → `service`.       |

### glab CLI (`operations.glab`)

| Operation  | Description                                               |
| ---------- | --------------------------------------------------------- |
| `glab_cli` | Install or remove the `glab` binary from GitHub releases. |

## Facts

| Fact                        | Returns       | Description                                                |
| --------------------------- | ------------- | ---------------------------------------------------------- |
| `GlabVersion`               | `str \| None` | Installed `glab` version.                                  |
| `SopsSecret`                | `str \| None` | Decrypted value of a SOPS-encrypted file.                  |
| `GitlabRunnerRegistrations` | `list[str]`   | Runner names from `/etc/gitlab-runner/config.toml`.        |
| `GitlabRunnerConcurrency`   | `int`         | Global `concurrent` limit (defaults to `1` when absent).   |
| `OsReleaseCodename`         | `str`         | Debian / Ubuntu codename from `/etc/os-release`.           |

## Deploys

| Deploy                 | Description                                                        |
| ---------------------- | ------------------------------------------------------------------ |
| `docker_kernel_tuning` | Sysctl `kernel.keys.maxkeys=2000` for the Docker executor.         |
| `install_glab`         | Install the `glab` CLI, versioned from host data (`glab_version`). |

## Usage

### Via the pyinfra CLI

```python
# runner_deploy.py
from pyinfra import host
from pyinfra_gitlab_kit import gitlab_runner

gitlab_runner(
    url=host.data.get("gitlab_url"),
    token=host.data.get("gitlab_runner_token"),
    description=host.data.get("gitlab_runner_description"),
)
```

```bash
pyinfra -y @docker/ubuntu deploy.py
```

### As a Python API

```python
from pyinfra_gitlab_kit.operations.instance import (
    _fn_ensure_project_variable,
    _fn_ensure_protected_branch,
    _fn_ensure_deploy_token,
)

# Set GITLAB_HOST and GITLAB_TOKEN before calling.
_fn_ensure_project_variable(
    project="acme/odoo",
    key="SOPS_AGE_KEY",
    value="<value from your secret store>",
    masked=False,
    protected=True,
    variable_type="file",
    raw=True,
    environment_scope="*",
    present=True,
)
```

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup,
tests, and commit conventions.

## License

MIT — see [LICENSE](LICENSE).
