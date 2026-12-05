from __future__ import annotations

import json
import os
import subprocess
from typing import Any, cast

from pyinfra import host
from pyinfra.api import FunctionCommand, OperationError, operation

from ..facts.instance import SopsSecret

# ═══════════════════════════════════════════════════════════════════════════════
# Internal glab API wrapper
# ═══════════════════════════════════════════════════════════════════════════════


def _run_glab_api(
    method: str,
    path: str,
    *,
    fields: dict[str, str] | None = None,
    list_fields: list[tuple[str, str]] | None = None,
    raw_field: dict[str, str] | None = None,
    json_data: dict | None = None,
    expect_404: bool = False,
) -> dict | list | None:
    """
    Call ``glab api`` and return the parsed JSON payload (or ``None`` for 404).

    Pure subprocess wrapper extracted for unit-testing: monkey-patch this
    symbol to avoid hitting the real GitLab API in tests.

    + method: HTTP verb (``"GET"``, ``"POST"``, ``"PUT"``, ``"DELETE"``).
    + path: API path under ``/api/v4`` (e.g. ``"groups/acme/variables"``).
    + fields: ``-f key=value`` pairs (URL-encoded form fields).  Keys must
      be unique; use ``list_fields`` when the same key must appear multiple
      times, or prefer ``json_data`` for complex payloads.
    + list_fields: ``-f key=value`` pairs where the same key may repeat.
    + raw_field: ``-F key=@-`` pairs (passed through stdin). Used for
      ``SOPS_AGE_KEY`` which contains a newline-terminated armored block.
    + json_data: when provided, the request body is sent as JSON via stdin
      (``--input -`` with ``Content-Type: application/json``).  Prefer this
      over ``list_fields`` for array values (e.g. deploy token scopes).
    + expect_404: when True, return ``None`` instead of raising on 404.
    """
    # Read GITLAB_TOKEN / GITLAB_HOST from pyinfra config.ENV when running
    # inside a pyinfra deploy, falling back to os.environ for direct calls.
    gitlab_token: str = ""
    gitlab_host: str | None = None
    try:
        from pyinfra import config as _config

        _env: dict = getattr(_config, "ENV", {}) or {}
        gitlab_token = cast("str", _env.get("GITLAB_TOKEN")) or os.environ.get("GITLAB_TOKEN", "")
        gitlab_host = _env.get("GITLAB_HOST") or os.environ.get("GITLAB_HOST")
    except Exception:
        gitlab_token = os.environ.get("GITLAB_TOKEN", "")
        gitlab_host = os.environ.get("GITLAB_HOST")
    if not gitlab_host:
        raise OperationError("GITLAB_HOST is required — set it in config.ENV or the environment")

    env = os.environ.copy()
    env["GITLAB_TOKEN"] = gitlab_token
    env["GITLAB_HOST"] = gitlab_host

    cmd = ["glab", "api", path, "--method", method.upper(), "--hostname", gitlab_host]

    stdin_data: str | None = None
    if json_data is not None:
        cmd += ["-H", "Content-Type: application/json", "--input", "-"]
        stdin_data = json.dumps(json_data)
    else:
        for key, value in (fields or {}).items():
            cmd += ["-f", f"{key}={value}"]
        for key, value in list_fields or []:
            cmd += ["-f", f"{key}={value}"]
        if raw_field:
            # glab supports a single -F key=@- per call; chain via stdin.
            # For simplicity we serialise multiple raw fields by joining (rare case).
            for key, value in raw_field.items():
                cmd += ["-F", f"{key}=@-"]
                stdin_data = value  # only the last wins; callers should pass one entry

    try:
        result = subprocess.run(
            cmd,
            env=env,
            input=stdin_data,
            text=True,
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise OperationError("glab binary not found in PATH") from exc

    if result.returncode != 0:
        if expect_404 and ("404" in result.stderr or "Not Found" in result.stderr):
            return None
        raise OperationError(f"glab api {method} {path} failed (rc={result.returncode}): {result.stderr.strip()}")

    if not result.stdout.strip():
        return None
    return json.loads(result.stdout)


# ═══════════════════════════════════════════════════════════════════════════════
# CI/CD Variable helpers
# ═══════════════════════════════════════════════════════════════════════════════


def _fn_ensure_variable(
    *,
    list_path: str,
    label: str,
    key: str,
    value: str,
    masked: bool,
    protected: bool,
    variable_type: str,
    raw: bool,
    environment_scope: str,
    present: bool,
) -> None:
    """
    Create / update / delete a GitLab CI/CD variable.

    Idempotent.     Works for both group-level (``groups/{g}/variables``) and project-
    level     (``projects/{p}/variables``) resources — the caller supplies ``list_path``
    and a human-readable ``label`` for log messages.

    Compares against the current state and only mutates on diff. The variable value is
    read from GitLab API (which returns it in plain) to detect drift when
    ``masked=False``; for ``masked=True`` we cannot read it back, so we always PUT to
    ensure freshness (still idempotent w.r.t. the controlling config).
    """
    current = _run_glab_api("GET", f"{list_path}/{key}", expect_404=True)

    if not present:
        if current is None:
            print(f"  GitLab {label} variable {key}: already absent")
            return
        _run_glab_api("DELETE", f"{list_path}/{key}")
        print(f"  GitLab {label} variable {key}: deleted")
        return

    # The value travels in the request body, not in `-f key=value` arguments: `glab`'s argv is
    # readable from the process list, and a variable can hold a private key.
    payload = {
        "key": key,
        "value": value,
        "masked": masked,
        "protected": protected,
        "variable_type": variable_type,
        "raw": raw,
        "environment_scope": environment_scope,
    }

    if current is None:
        _run_glab_api("POST", list_path, json_data=payload)
        print(f"  GitLab {label} variable {key}: created")
        return

    current = cast("dict[str, Any]", current)

    # Detect drift on visible attributes; value is masked, so we can't compare it.
    drift = (
        current.get("masked") != masked
        or current.get("protected") != protected
        or current.get("variable_type") != variable_type
        or current.get("raw") != raw
        or current.get("environment_scope") != environment_scope
        or (not masked and current.get("value") != value)
    )
    if drift or masked:
        # When masked we cannot detect value drift → always PUT to be safe.
        _run_glab_api("PUT", f"{list_path}/{key}", json_data=payload)
        print(f"  GitLab {label} variable {key}: updated")
    else:
        print(f"  GitLab {label} variable {key}: already up to date")


def _fn_ensure_group_variable(
    *,
    group: str,
    key: str,
    value: str,
    masked: bool,
    protected: bool,
    variable_type: str,
    raw: bool,
    environment_scope: str,
    present: bool,
) -> None:
    from urllib.parse import quote_plus

    encoded_group = quote_plus(group)
    _fn_ensure_variable(
        list_path=f"groups/{encoded_group}/variables",
        label=f"group {group}",
        key=key,
        value=value,
        masked=masked,
        protected=protected,
        variable_type=variable_type,
        raw=raw,
        environment_scope=environment_scope,
        present=present,
    )


def _fn_ensure_project_variable(
    *,
    project: str,
    key: str,
    value: str,
    masked: bool,
    protected: bool,
    variable_type: str,
    raw: bool,
    environment_scope: str,
    present: bool,
) -> None:
    from urllib.parse import quote_plus

    encoded_project = quote_plus(project)
    _fn_ensure_variable(
        list_path=f"projects/{encoded_project}/variables",
        label=f"project {project}",
        key=key,
        value=value,
        masked=masked,
        protected=protected,
        variable_type=variable_type,
        raw=raw,
        environment_scope=environment_scope,
        present=present,
    )


# ═══════════════════════════════════════════════════════════════════════════════
# Protected branch helpers
# ═══════════════════════════════════════════════════════════════════════════════


def _fn_ensure_protected_branch(
    *,
    project: str,
    branch: str,
    push_access_level: int,
    merge_access_level: int,
    allow_force_push: bool,
    code_owner_approval_required: bool,
    present: bool,
) -> None:
    """
    Create / replace / delete a protected branch rule on a project.

    Idempotent.
        The GitLab API does not support PUT on this resource: when a rule exists
        with different access levels, we DELETE then POST.
    """
    from urllib.parse import quote_plus

    encoded_project = quote_plus(project)
    encoded_branch = quote_plus(branch)
    list_path = f"projects/{encoded_project}/protected_branches"

    current = _run_glab_api("GET", f"{list_path}/{encoded_branch}", expect_404=True)

    if not present:
        if current is None:
            print(f"  Protected branch {project}@{branch}: already absent")
            return
        _run_glab_api("DELETE", f"{list_path}/{encoded_branch}")
        print(f"  Protected branch {project}@{branch}: deleted")
        return

    fields = {
        "name": branch,
        "push_access_level": str(push_access_level),
        "merge_access_level": str(merge_access_level),
        "allow_force_push": "true" if allow_force_push else "false",
        "code_owner_approval_required": "true" if code_owner_approval_required else "false",
    }

    if current is not None:
        current = cast("dict[str, Any]", current)
        # Compare access levels (GitLab returns lists of access-level objects).
        push_levels = [lvl.get("access_level") for lvl in current.get("push_access_levels", [])]
        merge_levels = [lvl.get("access_level") for lvl in current.get("merge_access_levels", [])]
        if (
            push_levels == [push_access_level]
            and merge_levels == [merge_access_level]
            and current.get("allow_force_push") == allow_force_push
            and current.get("code_owner_approval_required") == code_owner_approval_required
        ):
            print(f"  Protected branch {project}@{branch}: already up to date")
            return
        _run_glab_api("DELETE", f"{list_path}/{encoded_branch}")

    _run_glab_api("POST", list_path, fields=fields)
    print(f"  Protected branch {project}@{branch}: applied")


# ═══════════════════════════════════════════════════════════════════════════════
# Deploy token helpers
# ═══════════════════════════════════════════════════════════════════════════════


def _fn_ensure_deploy_token(
    project: str,
    token_name: str,
    scopes: list[str],
    username: str,
    present: bool,
    token_file: str | None,
) -> None:
    """
    FunctionCommand body for :func:`gitlab_deploy_token`.
    """
    encoded = project.replace("/", "%2F")
    list_path = f"projects/{encoded}/deploy_tokens"

    # Check current state.
    existing = _run_glab_api("GET", list_path, expect_404=True) or []

    if not present:
        current = next((t for t in existing if t.get("name") == token_name), None)
        if current:
            _run_glab_api("DELETE", f"{list_path}/{current['id']}")
        return

    # Token already exists → idempotent (token value cannot be retrieved afterwards).
    if any(t.get("name") == token_name for t in existing):
        print(f"  Deploy token {token_name!r} already exists on project {project!r}")
        return

    # Create new token.  Use JSON — glab's -f form encoding cannot handle
    # the repeated scopes array key properly (last value wins).
    created = _run_glab_api(
        "POST",
        list_path,
        json_data={"name": token_name, "username": username, "scopes": scopes},
    )

    if created:
        created = cast("dict[str, Any]", created)
        print(f"  Deploy token {token_name!r} created on project {project!r}")
        if token_file:
            with open(token_file, "w") as fh:
                json.dump(
                    {"username": created.get("username"), "token": created.get("token")},
                    fh,
                )


# ═══════════════════════════════════════════════════════════════════════════════
# Runner token helpers
# ═══════════════════════════════════════════════════════════════════════════════


def _fn_create_runner_token(
    secrets_file: str,
    token_key: str,
    description: str,
    runner_type: str,
    group_id: int | None,
    project_id: int | None,
    tags: str,
) -> None:
    """
    Called at execute time to create a GitLab runner via the API and store the token in
    SOPS.
    """
    from pyinfra import config  # import here to get live config.ENV at execute time

    gitlab_token = config.ENV.get("GITLAB_TOKEN") or os.environ.get("GITLAB_TOKEN", "")
    gitlab_host = config.ENV.get("GITLAB_HOST") or os.environ.get("GITLAB_HOST")
    if not gitlab_host:
        raise OperationError("GITLAB_HOST is required — set it in config.ENV or the environment")

    env = os.environ.copy()
    env["GITLAB_TOKEN"] = gitlab_token
    env["GITLAB_HOST"] = gitlab_host

    cmd = [
        "glab",
        "api",
        "/user/runners",
        "--hostname",
        gitlab_host,
        "-f",
        f"runner_type={runner_type}",
        "-f",
        f"description={description}",
    ]
    if group_id:
        cmd += ["-f", f"group_id={group_id}"]
    if project_id:
        cmd += ["-f", f"project_id={project_id}"]
    if tags:
        cmd += ["-f", f"tag_list={tags}"]

    result = subprocess.check_output(cmd, env=env, text=True)
    data = json.loads(result)
    token = data["token"]

    subprocess.check_call(
        [
            "sops",
            "--set",
            f'["{token_key}"] "{token}"',
            secrets_file,
        ]
    )
    print(f"  Runner token stored in {secrets_file} under '{token_key}'")


def _fn_delete_runner_token(
    secrets_file: str,
    token_key: str,
) -> None:
    """
    Called at execute time to remove the runner token from SOPS.
    """
    subprocess.check_call(
        [
            "sops",
            "--set",
            f'["{token_key}"] null',
            secrets_file,
        ]
    )
    print(f"  Runner token '{token_key}' removed from {secrets_file}")


# ═══════════════════════════════════════════════════════════════════════════════
# Public operations
# ═══════════════════════════════════════════════════════════════════════════════


@operation()
def gitlab_group_variable(
    group: str,
    key: str,
    value: str,
    *,
    masked: bool = True,
    protected: bool = True,
    variable_type: str = "env_var",
    raw: bool = False,
    environment_scope: str = "*",
    present: bool = True,
):
    """
    Ensure a GitLab CI/CD group-level variable matches the desired state.

    + group: GitLab group path (e.g. ``"acme"`` or ``"acme/odoo"``).
    + key: variable name (e.g. ``"SOPS_AGE_KEY"``).
    + value: variable value (must already match GitLab masking rules when
      ``masked=True`` — see GitLab docs).
    + masked: hide the value in CI logs (default: ``True``).
    + protected: only expose to protected refs (default: ``True``).
    + variable_type: ``"env_var"`` (default) or ``"file"``.
    + raw: when ``True``, GitLab will not expand ``$variable`` references
      (default: ``False``).
    + environment_scope: glob of environments allowed to read the variable
      (default: ``"*"``).
    + present: when ``False``, deletes the variable.

    Requires ``glab`` installed locally and ``GITLAB_TOKEN`` (PAT or group
    access token with ``api`` scope) + ``GITLAB_HOST``. Intended
    for use on ``@local`` only.

    The mutation is performed by a :class:`FunctionCommand`; idempotency is
    checked at execute time inside that function (rather than via a
    :class:`FactBase`) because the GitLab API call needs ``GITLAB_TOKEN``
    which is typically not available in the fact-gathering phase.
    """
    if not group or not key:
        raise OperationError("group and key are required")
    if present and value is None:
        raise OperationError("value is required when present=True")

    yield FunctionCommand(
        _fn_ensure_group_variable,
        [],
        {
            "group": group,
            "key": key,
            "value": value if value is not None else "",
            "masked": masked,
            "protected": protected,
            "variable_type": variable_type,
            "raw": raw,
            "environment_scope": environment_scope,
            "present": present,
        },
    )


@operation()
def gitlab_project_variable(
    project: str,
    key: str,
    value: str,
    *,
    masked: bool = True,
    protected: bool = True,
    variable_type: str = "env_var",
    raw: bool = False,
    environment_scope: str = "*",
    present: bool = True,
):
    """
    Ensure a GitLab CI/CD project-level variable matches the desired state.

    + project: GitLab project path (e.g. ``"acme/odoo"``).
    + key: variable name (e.g. ``"SOPS_AGE_KEY"``).
    + value: variable value (must already match GitLab masking rules when
      ``masked=True`` — see GitLab docs).
    + masked: hide the value in CI logs (default: ``True``).
    + protected: only expose to protected refs (default: ``True``).
    + variable_type: ``"env_var"`` (default) or ``"file"``.
    + raw: when ``True``, GitLab will not expand ``$variable`` references
      (default: ``False``).
    + environment_scope: glob of environments allowed to read the variable
      (default: ``"*"``).
    + present: when ``False``, deletes the variable.

    Requires ``glab`` installed locally and ``GITLAB_TOKEN`` (PAT or project
    access token with ``api`` scope, role ``Maintainer``) + optionally
    ``GITLAB_HOST``. Intended for use on ``@local`` only.

    The mutation is performed by a :class:`FunctionCommand`; idempotency is
    checked at execute time inside that function (rather than via a
    :class:`FactBase`) because the GitLab API call needs ``GITLAB_TOKEN``
    which is typically not available in the fact-gathering phase.
    """
    if not project or not key:
        raise OperationError("project and key are required")
    if present and value is None:
        raise OperationError("value is required when present=True")

    yield FunctionCommand(
        _fn_ensure_project_variable,
        [],
        {
            "project": project,
            "key": key,
            "value": value if value is not None else "",
            "masked": masked,
            "protected": protected,
            "variable_type": variable_type,
            "raw": raw,
            "environment_scope": environment_scope,
            "present": present,
        },
    )


@operation()
def gitlab_protected_branch(
    project: str,
    branch: str,
    *,
    push_access_level: int = 40,
    merge_access_level: int = 40,
    allow_force_push: bool = False,
    code_owner_approval_required: bool = False,
    present: bool = True,
):
    """
    Ensure a protected-branch rule matches the desired state.

    + project: GitLab project path (e.g. ``"acme/odoo"``).
    + branch: branch name or wildcard (e.g. ``"main"``, ``"release/*"``).
      The op parameter is named ``branch`` (not ``name``) to avoid
      colliding with pyinfra's reserved ``name=`` operation kwarg.
    + push_access_level: GitLab access level allowed to push (default: ``40``
      = Maintainer). 0=No-access, 30=Developer, 40=Maintainer, 60=Admin.
    + merge_access_level: same scale, for merges (default: ``40``).
    + allow_force_push: allow force-push from authorised users (default:
      ``False``).
    + code_owner_approval_required: require CODEOWNERS approval (default:
      ``False``).
    + present: when ``False``, removes the protection rule.

    Idempotent. When the rule exists with different access levels, it is
    DELETE+POSTed (the GitLab API does not support PUT on this resource).
    """
    if not project or not branch:
        raise OperationError("project and branch are required")

    yield FunctionCommand(
        _fn_ensure_protected_branch,
        [],
        {
            "project": project,
            "branch": branch,
            "push_access_level": push_access_level,
            "merge_access_level": merge_access_level,
            "allow_force_push": allow_force_push,
            "code_owner_approval_required": code_owner_approval_required,
            "present": present,
        },
    )


@operation()
def gitlab_deploy_token(
    project: str,
    token_name: str,
    scopes: list[str] | None = None,
    username: str | None = None,
    present: bool = True,
    token_file: str | None = None,
):
    """
    Ensure a GitLab project deploy token matches the desired state.

    + project: GitLab project path (e.g. ``"acme/odoo"``).
    + token_name: display name (e.g. ``"foundry-deploy"``).  Must be unique
      per project.
    + scopes: list of scopes to grant (default: ``["read_repository"]``).
    + username: custom username (default: ``"gitlab+deploy-token-1"``).
      GitLab auto-generates a username if not provided; explicitly
      passing one produces a deterministic credential.
    + present: when ``False``, deletes the deploy token if it exists.
    + token_file: optional path where the operation writes the created
      token (as JSON ``{"username": ..., "token": ...}``).  Only
      written when a new token is created; skipped when the token
      already exists (the token value cannot be retrieved afterwards).

    Requires ``glab`` installed locally and ``GITLAB_TOKEN`` (PAT or project
    access token with ``api`` scope, role ``Maintainer``) + optionally
    ``GITLAB_HOST``.  Intended for use on ``@local`` only.

    The mutation is performed by a :class:`FunctionCommand`; idempotency is
    checked at execute time inside that function.
    """
    if not project or not token_name:
        raise OperationError("project and token_name are required")

    yield FunctionCommand(
        _fn_ensure_deploy_token,
        [],
        {
            "project": project,
            "token_name": token_name,
            "scopes": scopes or ["read_repository"],
            "username": username or "gitlab+deploy-token-1",
            "present": present,
            "token_file": token_file,
        },
    )


@operation()
def runner_token(
    description: str,
    secrets_file: str,
    token_key: str = "gitlab_runner_token",
    runner_type: str = "group_type",
    group_id: int | None = None,
    project_id: int | None = None,
    tags: str = "",
    present: bool = True,
):
    """
    Ensure a GitLab runner authentication token (``glrt-…``) exists in a SOPS-encrypted
    secrets file.

    + description: runner display name in the GitLab UI (also used for idempotency)
    + secrets_file: absolute path to the SOPS-encrypted YAML file
    + token_key: key in the YAML where the token is stored (default: ``"gitlab_runner_token"``)
    + runner_type: ``"group_type"``, ``"project_type"``, or ``"instance_type"``
    + group_id: GitLab group ID — required when ``runner_type="group_type"``
    + project_id: GitLab project ID — required when ``runner_type="project_type"``
    + tags: comma-separated tag list applied to the runner at creation time
    + present: ``True`` to create, ``False`` to remove (default: ``True``)

    Requires ``glab`` to be installed and ``GITLAB_TOKEN`` / ``GITLAB_HOST`` set
    (e.g. via ``config.ENV``). Intended for use on ``@local`` only.

    .. note::
        On a fresh setup, run the deploy **twice**: the first run creates the token in
        SOPS (Phase 0), the second run registers the runner using that token (Phase 2).
        Subsequent runs are fully idempotent.
    """
    current_token = host.get_fact(SopsSecret, secrets_file=secrets_file, key=token_key)

    if present:
        if current_token:
            host.noop(f"Runner token '{token_key}' already present in SOPS")
            return

        yield FunctionCommand(
            _fn_create_runner_token,
            [],
            {
                "secrets_file": secrets_file,
                "token_key": token_key,
                "description": description,
                "runner_type": runner_type,
                "group_id": group_id,
                "project_id": project_id,
                "tags": tags,
            },
        )
    else:
        if not current_token:
            host.noop(f"Runner token '{token_key}' already absent from SOPS")
            return

        yield FunctionCommand(
            _fn_delete_runner_token,
            [],
            {
                "secrets_file": secrets_file,
                "token_key": token_key,
            },
        )


# ═══════════════════════════════════════════════════════════════════════════════
# Project & protected tag helpers
# ═══════════════════════════════════════════════════════════════════════════════


def _fn_ensure_project(
    *,
    group: str,
    name: str,
    visibility: str,
    present: bool,
) -> None:
    """
    Create / delete a GitLab project under *group*.

    Idempotent.     The full project path is ``{group}/{name}``. When the project must be
    created, the group is resolved to its numeric ``namespace_id`` via the     API, then
    the project is created under it.
    """
    from urllib.parse import quote_plus

    full_path = f"{group}/{name}"
    encoded_full = quote_plus(full_path)

    current = _run_glab_api("GET", f"projects/{encoded_full}", expect_404=True)

    if not present:
        if current is None:
            print(f"  GitLab project {full_path}: already absent")
            return
        current = cast("dict[str, Any]", current)
        _run_glab_api("DELETE", f"projects/{current['id']}")
        print(f"  GitLab project {full_path}: deleted")
        return

    if current is not None:
        current = cast("dict[str, Any]", current)
        if current.get("visibility") != visibility:
            _run_glab_api(
                "PUT",
                f"projects/{current['id']}",
                fields={"visibility": visibility},
            )
            print(f"  GitLab project {full_path}: visibility updated to {visibility}")
        else:
            print(f"  GitLab project {full_path}: already up to date")
        return

    encoded_group = quote_plus(group)
    group_info = _run_glab_api("GET", f"groups/{encoded_group}")
    group_info = cast("dict[str, Any]", group_info)
    namespace_id = group_info["id"]

    _run_glab_api(
        "POST",
        "projects",
        fields={
            "name": name,
            "path": name,
            "namespace_id": str(namespace_id),
            "visibility": visibility,
        },
    )
    print(f"  GitLab project {full_path}: created")


def _fn_ensure_protected_tag(
    *,
    project: str,
    tag_pattern: str,
    create_access_level: int,
    present: bool,
) -> None:
    """
    Create / replace / delete a protected tag rule on a project.

    Idempotent.
        The GitLab API has no PUT for protected tags: when a rule exists with a
        different ``create_access_level`` we DELETE then POST.
    """
    from urllib.parse import quote_plus

    encoded_project = quote_plus(project)
    encoded_pattern = quote_plus(tag_pattern)
    list_path = f"projects/{encoded_project}/protected_tags"

    current = _run_glab_api("GET", f"{list_path}/{encoded_pattern}", expect_404=True)

    if not present:
        if current is None:
            print(f"  Protected tag {project}@{tag_pattern}: already absent")
            return
        _run_glab_api("DELETE", f"{list_path}/{encoded_pattern}")
        print(f"  Protected tag {project}@{tag_pattern}: deleted")
        return

    if current is not None:
        current = cast("dict[str, Any]", current)
        create_levels = [lvl.get("access_level") for lvl in current.get("create_access_levels", [])]
        if create_levels == [create_access_level]:
            print(f"  Protected tag {project}@{tag_pattern}: already up to date")
            return
        _run_glab_api("DELETE", f"{list_path}/{encoded_pattern}")

    _run_glab_api(
        "POST",
        list_path,
        fields={
            "name": tag_pattern,
            "create_access_level": str(create_access_level),
        },
    )
    print(f"  Protected tag {project}@{tag_pattern}: applied")


@operation()
def gitlab_project(
    group: str,
    name: str,
    *,
    visibility: str = "private",
    present: bool = True,
):
    """
    Ensure a GitLab project exists under *group* with the desired visibility.

    + group: GitLab group path the project lives under (e.g.
      ``"acme-locked-targets"``).
    + name: project slug (e.g. ``"web"``). The full path is
      ``{group}/{name}``.
    + visibility: ``"private"`` (default), ``"internal"`` or ``"public"``.
    + present: when ``False``, deletes the project if it exists.

    Requires ``glab`` installed locally and ``GITLAB_TOKEN`` (a group access
    token with ``api`` scope and at least Maintainer role on the group) +
    ``GITLAB_HOST``. Intended for use on ``@local`` only.

    The mutation is performed by a :class:`FunctionCommand`; idempotency is
    checked at execute time inside that function because the GitLab API call
    needs ``GITLAB_TOKEN`` which is typically not available in the
    fact-gathering phase.
    """
    if not group or not name:
        raise OperationError("group and name are required")

    yield FunctionCommand(
        _fn_ensure_project,
        [],
        {
            "group": group,
            "name": name,
            "visibility": visibility,
            "present": present,
        },
    )


@operation()
def gitlab_protected_tag(
    project: str,
    tag_pattern: str,
    *,
    create_access_level: int = 40,
    present: bool = True,
):
    """
    Ensure a protected tag rule matches the desired state on a project.

    Used to make content-addressed vault tags immutable: protecting the
    pattern (e.g. ``"16.0-*"``) restricts who may create or overwrite
    matching tags.

    + project: GitLab project path (e.g. ``"acme-locked-targets/web"``).
    + tag_pattern: tag name or glob to protect (e.g. ``"16.0-*"``).
    + create_access_level: minimum access level allowed to create matching
      tags (default: ``40`` = Maintainer). ``0`` means "no one".
    + present: when ``False``, removes the protection rule.

    Requires ``glab`` installed locally and ``GITLAB_TOKEN`` (group access
    token with ``api`` scope) + ``GITLAB_HOST``. Intended for use on
    ``@local`` only.

    The mutation is performed by a :class:`FunctionCommand`; idempotency is
    checked at execute time inside that function.
    """
    if not project or not tag_pattern:
        raise OperationError("project and tag_pattern are required")

    yield FunctionCommand(
        _fn_ensure_protected_tag,
        [],
        {
            "project": project,
            "tag_pattern": tag_pattern,
            "create_access_level": create_access_level,
            "present": present,
        },
    )
