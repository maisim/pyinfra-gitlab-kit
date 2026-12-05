# Changelog

## 0.1.2

- CI/CD variable values are sent in the request body (JSON via stdin) instead of `-f key=value`
  arguments. The age private key, and any other variable value, no longer appears in the `glab`
  process arguments, the process list, or an error message that echoes the command.
- The runner authentication token is written with `sops set --value-stdin`, so it no longer
  appears in the `sops` arguments. The runner-token helpers now require `sops` 3.11 or newer.

## 0.1.1

First public release.

- GitLab Runner operations: `package`, `registration`, `service`, `concurrency`, and the
  `gitlab_runner` composite.
- GitLab API operations: `gitlab_project`, `gitlab_project_variable`, `gitlab_group_variable`,
  `gitlab_protected_branch`, `gitlab_protected_tag`, `gitlab_deploy_token`, `runner_token`.
- `glab_cli` operation and `install_glab` deploy.
- Facts: `GlabVersion`, `SopsSecret`, `GitlabRunnerRegistrations`, `GitlabRunnerConcurrency`,
  `OsReleaseCodename`.
- Deploy: `docker_kernel_tuning`.
