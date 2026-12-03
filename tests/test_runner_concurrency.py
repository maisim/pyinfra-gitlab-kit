"""
The runner's concurrent-job limit is a config line, not a register flag.

``gitlab-runner register`` writes ``concurrent = 1``; the operation substitutes that
line and restarts the service, but only when the value actually changes.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from pyinfra.api import OperationError

from pyinfra_gitlab_kit.facts.runner import GitlabRunnerConcurrency
from pyinfra_gitlab_kit.operations import runner as runner_ops
from pyinfra_gitlab_kit.operations.runner import concurrency


def test_the_fact_reads_the_limit() -> None:
    assert GitlabRunnerConcurrency().process(["concurrent = 3"]) == 3
    assert GitlabRunnerConcurrency().process([]) == 1


def test_the_limit_is_written_and_the_service_restarted() -> None:
    with (
        patch("pyinfra_gitlab_kit.operations.runner.host") as mock_host,
        patch.object(runner_ops.files.line, "_inner", return_value=iter(())) as line_op,
        patch.object(runner_ops.systemd.service, "_inner", return_value=iter(())) as service_op,
    ):
        mock_host.get_fact.return_value = 1
        list(concurrency._inner(value=3))

    line_op.assert_called_once()
    assert line_op.call_args.kwargs["path"] == "/etc/gitlab-runner/config.toml"
    assert line_op.call_args.kwargs["replace"] == "concurrent = 3"
    service_op.assert_called_once()
    assert service_op.call_args.kwargs["restarted"] is True


def test_an_unchanged_limit_is_a_noop() -> None:
    with patch("pyinfra_gitlab_kit.operations.runner.host") as mock_host:
        mock_host.get_fact.return_value = 3
        commands = list(concurrency._inner(value=3))

    assert commands == []
    mock_host.noop.assert_called_once()


def test_zero_is_rejected() -> None:
    with pytest.raises(OperationError):
        list(concurrency._inner(value=0))
