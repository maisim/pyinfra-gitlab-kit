"""
Unit tests for GitLab instance API operations (variables, branches, deploy tokens).
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from pyinfra_gitlab_kit.operations import instance as ops


@pytest.fixture
def fake_api(monkeypatch):
    calls: list[dict[str, Any]] = []
    responses: list[Any] = []

    def fake(method, path, *, fields=None, list_fields=None, json_data=None, expect_404=False):
        calls.append(
            {
                "method": method,
                "path": path,
                "fields": fields or {},
                "list_fields": list_fields or [],
                "json_data": json_data,
                "expect_404": expect_404,
            }
        )
        if not responses:
            return None
        return responses.pop(0)

    monkeypatch.setattr(ops, "_run_glab_api", fake)
    return calls, responses


# ─── gitlab_group_variable ──────────────────────────────────────────────────


def test_group_variable_creates_when_absent(fake_api):
    calls, responses = fake_api
    responses.append(None)  # GET → 404

    ops._fn_ensure_group_variable(
        group="acme",
        key="SOPS_AGE_KEY",
        value="AGE-SECRET-KEY-XXX",
        masked=True,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "POST"]
    assert calls[0]["path"] == "groups/acme/variables/SOPS_AGE_KEY"
    assert calls[1]["path"] == "groups/acme/variables"
    assert calls[1]["json_data"]["key"] == "SOPS_AGE_KEY"
    assert calls[1]["json_data"]["value"] == "AGE-SECRET-KEY-XXX"
    assert calls[1]["json_data"]["masked"] is True


def test_group_variable_url_encodes_nested_group(fake_api):
    calls, responses = fake_api
    responses.append(None)

    ops._fn_ensure_group_variable(
        group="acme/odoo",
        key="K",
        value="v",
        masked=False,
        protected=False,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=True,
    )

    assert calls[0]["path"] == "groups/acme%2Fodoo/variables/K"


def test_group_variable_noop_when_unmasked_value_matches(fake_api):
    calls, responses = fake_api
    responses.append(
        {
            "value": "v",
            "masked": False,
            "protected": True,
            "variable_type": "env_var",
            "raw": False,
            "environment_scope": "*",
        }
    )

    ops._fn_ensure_group_variable(
        group="acme",
        key="K",
        value="v",
        masked=False,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET"]


def test_group_variable_updates_when_masked_existing(fake_api):
    """
    When ``masked=True`` we cannot read the value back, so we always PUT.
    """
    calls, responses = fake_api
    responses.append(
        {
            "masked": True,
            "protected": True,
            "variable_type": "env_var",
            "raw": False,
            "environment_scope": "*",
        }
    )

    ops._fn_ensure_group_variable(
        group="acme",
        key="K",
        value="v",
        masked=True,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "PUT"]


def test_group_variable_updates_on_drift(fake_api):
    calls, responses = fake_api
    responses.append(
        {
            "value": "v",
            "masked": False,
            "protected": False,  # drift
            "variable_type": "env_var",
            "raw": False,
            "environment_scope": "*",
        }
    )

    ops._fn_ensure_group_variable(
        group="acme",
        key="K",
        value="v",
        masked=False,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "PUT"]


def test_group_variable_deletes_when_present_false(fake_api):
    calls, responses = fake_api
    responses.append({"value": "v", "masked": True, "protected": True})

    ops._fn_ensure_group_variable(
        group="acme",
        key="K",
        value="",
        masked=True,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=False,
    )

    assert [c["method"] for c in calls] == ["GET", "DELETE"]


def test_group_variable_noop_delete_when_absent(fake_api):
    calls, responses = fake_api
    responses.append(None)

    ops._fn_ensure_group_variable(
        group="acme",
        key="K",
        value="",
        masked=True,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=False,
    )

    assert [c["method"] for c in calls] == ["GET"]


# ─── gitlab_project_variable ─────────────────────────────────────────────────


def test_project_variable_creates_when_absent(fake_api):
    calls, responses = fake_api
    responses.append(None)  # GET → 404

    ops._fn_ensure_project_variable(
        project="acme/odoo",
        key="SOPS_AGE_KEY",
        value="AGE-SECRET-KEY-XXX",
        masked=True,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "POST"]
    assert calls[0]["path"] == "projects/acme%2Fodoo/variables/SOPS_AGE_KEY"
    assert calls[1]["path"] == "projects/acme%2Fodoo/variables"
    assert calls[1]["json_data"]["key"] == "SOPS_AGE_KEY"
    assert calls[1]["json_data"]["value"] == "AGE-SECRET-KEY-XXX"
    assert calls[1]["json_data"]["masked"] is True


def test_project_variable_url_encodes_nested_path(fake_api):
    calls, responses = fake_api
    responses.append(None)

    ops._fn_ensure_project_variable(
        project="acme/odoo-platform",
        key="K",
        value="v",
        masked=False,
        protected=False,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=True,
    )

    assert calls[0]["path"] == "projects/acme%2Fodoo-platform/variables/K"


def test_project_variable_noop_when_unmasked_value_matches(fake_api):
    calls, responses = fake_api
    responses.append(
        {
            "value": "v",
            "masked": False,
            "protected": True,
            "variable_type": "env_var",
            "raw": False,
            "environment_scope": "*",
        }
    )

    ops._fn_ensure_project_variable(
        project="acme/odoo",
        key="K",
        value="v",
        masked=False,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET"]


def test_project_variable_updates_when_masked_existing(fake_api):
    """
    When ``masked=True`` we cannot read the value back, so we always PUT.
    """
    calls, responses = fake_api
    responses.append(
        {
            "masked": True,
            "protected": True,
            "variable_type": "env_var",
            "raw": False,
            "environment_scope": "*",
        }
    )

    ops._fn_ensure_project_variable(
        project="acme/odoo",
        key="K",
        value="v",
        masked=True,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "PUT"]


def test_project_variable_updates_on_drift(fake_api):
    calls, responses = fake_api
    responses.append(
        {
            "value": "v",
            "masked": False,
            "protected": False,  # drift
            "variable_type": "env_var",
            "raw": False,
            "environment_scope": "*",
        }
    )

    ops._fn_ensure_project_variable(
        project="acme/odoo",
        key="K",
        value="v",
        masked=False,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "PUT"]


def test_project_variable_deletes_when_present_false(fake_api):
    calls, responses = fake_api
    responses.append({"value": "v", "masked": True, "protected": True})

    ops._fn_ensure_project_variable(
        project="acme/odoo",
        key="K",
        value="",
        masked=True,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=False,
    )

    assert [c["method"] for c in calls] == ["GET", "DELETE"]


def test_project_variable_noop_delete_when_absent(fake_api):
    calls, responses = fake_api
    responses.append(None)

    ops._fn_ensure_project_variable(
        project="acme/odoo",
        key="K",
        value="",
        masked=True,
        protected=True,
        variable_type="env_var",
        raw=False,
        environment_scope="*",
        present=False,
    )

    assert [c["method"] for c in calls] == ["GET"]


# ─── gitlab_protected_branch ────────────────────────────────────────────────


def test_protected_branch_creates_when_absent(fake_api):
    calls, responses = fake_api
    responses.append(None)

    ops._fn_ensure_protected_branch(
        project="acme/odoo",
        branch="main",
        push_access_level=40,
        merge_access_level=40,
        allow_force_push=False,
        code_owner_approval_required=False,
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "POST"]
    assert calls[0]["path"] == "projects/acme%2Fodoo/protected_branches/main"
    assert calls[1]["path"] == "projects/acme%2Fodoo/protected_branches"
    assert calls[1]["fields"]["name"] == "main"
    assert calls[1]["fields"]["push_access_level"] == "40"


def test_protected_branch_noop_when_matches(fake_api):
    calls, responses = fake_api
    responses.append(
        {
            "name": "main",
            "push_access_levels": [{"access_level": 40}],
            "merge_access_levels": [{"access_level": 40}],
            "allow_force_push": False,
            "code_owner_approval_required": False,
        }
    )

    ops._fn_ensure_protected_branch(
        project="acme/odoo",
        branch="main",
        push_access_level=40,
        merge_access_level=40,
        allow_force_push=False,
        code_owner_approval_required=False,
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET"]


def test_protected_branch_replaces_on_drift(fake_api):
    calls, responses = fake_api
    responses.append(
        {
            "name": "main",
            "push_access_levels": [{"access_level": 30}],  # drift: was Developer
            "merge_access_levels": [{"access_level": 40}],
            "allow_force_push": False,
            "code_owner_approval_required": False,
        }
    )

    ops._fn_ensure_protected_branch(
        project="acme/odoo",
        branch="main",
        push_access_level=40,
        merge_access_level=40,
        allow_force_push=False,
        code_owner_approval_required=False,
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "DELETE", "POST"]


def test_protected_branch_deletes_when_present_false(fake_api):
    calls, responses = fake_api
    responses.append({"name": "main", "push_access_levels": [], "merge_access_levels": []})

    ops._fn_ensure_protected_branch(
        project="acme/odoo",
        branch="main",
        push_access_level=40,
        merge_access_level=40,
        allow_force_push=False,
        code_owner_approval_required=False,
        present=False,
    )

    assert [c["method"] for c in calls] == ["GET", "DELETE"]


def test_protected_branch_noop_delete_when_absent(fake_api):
    calls, responses = fake_api
    responses.append(None)

    ops._fn_ensure_protected_branch(
        project="acme/odoo",
        branch="main",
        push_access_level=40,
        merge_access_level=40,
        allow_force_push=False,
        code_owner_approval_required=False,
        present=False,
    )

    assert [c["method"] for c in calls] == ["GET"]


# ─── gitlab_deploy_token ────────────────────────────────────────────────────


def test_deploy_token_creates_when_absent(fake_api):
    """
    Creates a new deploy token when none exists with that name.
    """
    calls, responses = fake_api
    responses.append([])  # GET → empty list
    responses.append(
        {"id": 42, "name": "foundry-deploy", "username": "gitlab+deploy-token-1", "token": "glpat-xxx"}
    )  # POST → created

    ops._fn_ensure_deploy_token(
        project="acme/odoo",
        token_name="foundry-deploy",
        scopes=["read_repository", "read_registry"],
        username="gitlab+deploy-token-1",
        present=True,
        token_file=None,
    )

    assert [c["method"] for c in calls] == ["GET", "POST"]
    assert calls[0]["path"] == "projects/acme%2Fodoo/deploy_tokens"
    assert calls[0]["expect_404"] is True
    assert calls[1]["path"] == "projects/acme%2Fodoo/deploy_tokens"
    assert calls[1]["json_data"] == {
        "name": "foundry-deploy",
        "username": "gitlab+deploy-token-1",
        "scopes": ["read_repository", "read_registry"],
    }


def test_deploy_token_noop_when_exists(fake_api, capsys):
    """
    No-op when a deploy token with the same name already exists.
    """
    calls, responses = fake_api
    responses.append([{"id": 42, "name": "foundry-deploy", "username": "gitlab+deploy-token-1"}])

    ops._fn_ensure_deploy_token(
        project="acme/odoo",
        token_name="foundry-deploy",
        scopes=["read_repository"],
        username="gitlab+deploy-token-1",
        present=True,
        token_file=None,
    )

    # Only GET — no POST and no DELETE.
    assert [c["method"] for c in calls] == ["GET"]
    assert "already exists" in capsys.readouterr().out


def test_deploy_token_deletes_when_present_false(fake_api):
    """
    Deletes the deploy token when present=False and it exists.
    """
    calls, responses = fake_api
    responses.append([{"id": 42, "name": "foundry-deploy", "username": "gitlab+deploy-token-1"}])

    ops._fn_ensure_deploy_token(
        project="acme/odoo",
        token_name="foundry-deploy",
        scopes=["read_repository"],
        username="gitlab+deploy-token-1",
        present=False,
        token_file=None,
    )

    assert [c["method"] for c in calls] == ["GET", "DELETE"]
    assert calls[1]["path"] == "projects/acme%2Fodoo/deploy_tokens/42"


def test_deploy_token_noop_delete_when_absent(fake_api):
    """
    No-op delete when the token doesn't exist.
    """
    calls, responses = fake_api
    responses.append([])  # GET → empty list

    ops._fn_ensure_deploy_token(
        project="acme/odoo",
        token_name="foundry-deploy",
        scopes=["read_repository"],
        username="gitlab+deploy-token-1",
        present=False,
        token_file=None,
    )

    assert [c["method"] for c in calls] == ["GET"]


def test_deploy_token_writes_token_file(fake_api, tmp_path):
    """
    Writes the token to disk when token_file is provided and a new token is created.
    """
    calls, responses = fake_api
    responses.append([])  # GET → empty list
    responses.append(
        {"id": 42, "name": "foundry-deploy", "username": "gitlab+deploy-token-1", "token": "glpat-secret"}
    )  # POST

    token_file = tmp_path / "deploy_token.json"

    ops._fn_ensure_deploy_token(
        project="acme/odoo",
        token_name="foundry-deploy",
        scopes=["read_repository"],
        username="gitlab+deploy-token-1",
        present=True,
        token_file=str(token_file),
    )

    assert token_file.exists()
    data = json.loads(token_file.read_text())
    assert data == {"username": "gitlab+deploy-token-1", "token": "glpat-secret"}


def test_deploy_token_handles_404_project(fake_api):
    """
    When the project doesn't exist, the GET 404 is treated as empty (no crash).
    """
    calls, responses = fake_api
    responses.append(None)  # GET → 404 → None (expect_404=True)
    # Since existing is None, `or []` makes it [], so no match → POST
    responses.append({"id": 1, "name": "foundry-deploy", "username": "gitlab+deploy-token-1", "token": "glpat-xxx"})

    ops._fn_ensure_deploy_token(
        project="nonexistent/project",
        token_name="foundry-deploy",
        scopes=["read_repository"],
        username="gitlab+deploy-token-1",
        present=True,
        token_file=None,
    )

    assert [c["method"] for c in calls] == ["GET", "POST"]
    assert calls[0]["expect_404"] is True


# ─── gitlab_project ──────────────────────────────────────────────────────────


def test_project_creates_under_group_when_absent(fake_api):
    calls, responses = fake_api
    responses.append(None)  # GET project → 404
    responses.append({"id": 42})  # GET group → namespace id
    responses.append({"id": 100})  # POST project

    ops._fn_ensure_project(
        group="acme-locked-targets",
        name="web",
        visibility="private",
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "GET", "POST"]
    assert calls[0]["path"] == "projects/acme-locked-targets%2Fweb"
    assert calls[1]["path"] == "groups/acme-locked-targets"
    assert calls[2]["path"] == "projects"
    assert calls[2]["fields"]["name"] == "web"
    assert calls[2]["fields"]["path"] == "web"
    assert calls[2]["fields"]["namespace_id"] == "42"
    assert calls[2]["fields"]["visibility"] == "private"


def test_project_noop_when_present_and_matching(fake_api):
    calls, responses = fake_api
    responses.append({"id": 100, "visibility": "private"})

    ops._fn_ensure_project(
        group="acme-locked-targets",
        name="web",
        visibility="private",
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET"]


def test_project_updates_visibility_on_drift(fake_api):
    calls, responses = fake_api
    responses.append({"id": 100, "visibility": "public"})  # drift

    ops._fn_ensure_project(
        group="acme-locked-targets",
        name="web",
        visibility="private",
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "PUT"]
    assert calls[1]["path"] == "projects/100"
    assert calls[1]["fields"]["visibility"] == "private"


def test_project_deletes_when_present_false(fake_api):
    calls, responses = fake_api
    responses.append({"id": 100, "visibility": "private"})

    ops._fn_ensure_project(
        group="acme-locked-targets",
        name="web",
        visibility="private",
        present=False,
    )

    assert [c["method"] for c in calls] == ["GET", "DELETE"]
    assert calls[1]["path"] == "projects/100"


def test_project_noop_delete_when_absent(fake_api):
    calls, responses = fake_api
    responses.append(None)

    ops._fn_ensure_project(
        group="acme-locked-targets",
        name="web",
        visibility="private",
        present=False,
    )

    assert [c["method"] for c in calls] == ["GET"]


# ─── gitlab_protected_tag ────────────────────────────────────────────────────


def test_protected_tag_creates_when_absent(fake_api):
    calls, responses = fake_api
    responses.append(None)  # GET → 404

    ops._fn_ensure_protected_tag(
        project="acme-locked-targets/web",
        tag_pattern="16.0-*",
        create_access_level=40,
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "POST"]
    assert calls[0]["path"] == "projects/acme-locked-targets%2Fweb/protected_tags/16.0-%2A"
    assert calls[1]["path"] == "projects/acme-locked-targets%2Fweb/protected_tags"
    assert calls[1]["fields"]["name"] == "16.0-*"
    assert calls[1]["fields"]["create_access_level"] == "40"


def test_protected_tag_noop_when_matching(fake_api):
    calls, responses = fake_api
    responses.append({"name": "16.0-*", "create_access_levels": [{"access_level": 40}]})

    ops._fn_ensure_protected_tag(
        project="acme-locked-targets/web",
        tag_pattern="16.0-*",
        create_access_level=40,
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET"]


def test_protected_tag_replaces_on_drift(fake_api):
    calls, responses = fake_api
    responses.append({"name": "16.0-*", "create_access_levels": [{"access_level": 30}]})

    ops._fn_ensure_protected_tag(
        project="acme-locked-targets/web",
        tag_pattern="16.0-*",
        create_access_level=40,
        present=True,
    )

    assert [c["method"] for c in calls] == ["GET", "DELETE", "POST"]


def test_protected_tag_deletes_when_present_false(fake_api):
    calls, responses = fake_api
    responses.append({"name": "16.0-*", "create_access_levels": [{"access_level": 40}]})

    ops._fn_ensure_protected_tag(
        project="acme-locked-targets/web",
        tag_pattern="16.0-*",
        create_access_level=40,
        present=False,
    )

    assert [c["method"] for c in calls] == ["GET", "DELETE"]


def test_protected_tag_noop_delete_when_absent(fake_api):
    calls, responses = fake_api
    responses.append(None)

    ops._fn_ensure_protected_tag(
        project="acme-locked-targets/web",
        tag_pattern="16.0-*",
        create_access_level=40,
        present=False,
    )

    assert [c["method"] for c in calls] == ["GET"]


# ─── argv / stdin boundary ──────────────────────────────────────────────────


class _FakeCompleted:
    def __init__(self, returncode: int, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@pytest.mark.parametrize(
    ("ensure", "scope_kwarg"),
    [
        (ops._fn_ensure_project_variable, "project"),
        (ops._fn_ensure_group_variable, "group"),
    ],
)
def test_variable_values_never_reach_the_command_line(monkeypatch, ensure, scope_kwarg):
    """
    The age key and any other variable value travel on stdin, never in glab's argv.
    """
    calls: list[dict] = []

    def fake_run(cmd, *, input=None, **kwargs):
        calls.append({"cmd": cmd, "input": input})
        if cmd[cmd.index("--method") + 1] == "GET":
            return _FakeCompleted(1, stderr="404 Not Found")
        return _FakeCompleted(0, stdout="{}")

    monkeypatch.setattr(ops.subprocess, "run", fake_run)
    monkeypatch.setenv("GITLAB_TOKEN", "glpat-test")
    monkeypatch.setenv("GITLAB_HOST", "gitlab.example.com")

    value = "AGE-SECRET-KEY-1-THIS-IS-THE-PRIVATE-KEY"
    ensure(
        **{scope_kwarg: "acme/odoo"},
        key="SOPS_AGE_KEY_FILE",
        value=value,
        masked=False,
        protected=True,
        variable_type="file",
        raw=True,
        environment_scope="*",
        present=True,
    )

    assert len(calls) == 2, "expected a GET then a POST"
    for call in calls:
        assert all(value not in argument for argument in call["cmd"])
    assert calls[1]["input"] is not None
    body = json.loads(calls[1]["input"])
    assert body["value"] == value
    assert body["masked"] is False
    assert body["raw"] is True


def test_the_runner_token_never_reaches_the_command_line(monkeypatch):
    """
    Storing the runner token goes through sops stdin, not --set arguments.
    """
    monkeypatch.setattr(
        "pyinfra.config",
        SimpleNamespace(ENV={"GITLAB_TOKEN": "glpat-test", "GITLAB_HOST": "gitlab.example.com"}),
    )

    def fake_check_output(cmd, **kwargs):
        return json.dumps({"token": "runner-secret-token"})

    monkeypatch.setattr(ops.subprocess, "check_output", fake_check_output)

    sops_calls: list[dict] = []

    def fake_run(cmd, **kwargs):
        sops_calls.append({"cmd": cmd, "input": kwargs.get("input")})

    monkeypatch.setattr(ops.subprocess, "run", fake_run)

    ops._fn_create_runner_token(
        secrets_file="/tmp/secrets.yaml",
        token_key="gitlab_runner_token",
        description="runner",
        runner_type="project_type",
        group_id=None,
        project_id=1,
        tags="",
    )

    (sops,) = sops_calls
    assert "runner-secret-token" not in " ".join(sops["cmd"])
    assert sops["cmd"] == [
        "sops",
        "set",
        "--value-stdin",
        "/tmp/secrets.yaml",
        '["gitlab_runner_token"]',
    ]
    assert json.loads(sops["input"]) == "runner-secret-token"


def test_the_runner_token_deletion_uses_the_set_subcommand(monkeypatch):
    calls: list = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)

    monkeypatch.setattr(ops.subprocess, "run", fake_run)

    ops._fn_delete_runner_token(
        secrets_file="/tmp/secrets.yaml",
        token_key="gitlab_runner_token",
    )

    assert calls == [["sops", "set", "/tmp/secrets.yaml", '["gitlab_runner_token"]', "null"]]
