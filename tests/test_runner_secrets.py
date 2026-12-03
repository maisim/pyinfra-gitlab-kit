"""
The runner token, and where it may appear.

pyinfra prints the command an operation yields — in the "Detected changes" table, and
again when a command fails. A registration token passed as a plain string is a credential
for a machine that can run jobs, so it travels wrapped in ``HiddenValue``: masked wherever
the command is shown, and put back by pyinfra when the command is run.
"""

from __future__ import annotations

from unittest.mock import patch

from pyinfra.api import HiddenValue

from pyinfra_gitlab_kit.operations.runner import registration

TOKEN = "glrt-abcdefghijklmnop"


def _register(token):
    with patch("pyinfra_gitlab_kit.operations.runner.host") as mock_host:
        mock_host.get_fact.return_value = {}
        return list(
            registration._inner(
                url="https://gitlab.example.com",
                token=token,
                description="a-runner",
            )
        )


def test_the_token_is_masked_where_the_command_is_shown() -> None:
    command = _register(HiddenValue(TOKEN))[0]

    assert TOKEN not in repr(command)
    assert TOKEN not in str(command)
    assert "*MASKED*" in repr(command)


def test_the_token_still_reaches_the_command_that_runs() -> None:
    """
    Masked for display, real for execution: without this the runner would register with
    the literal string ``*MASKED*``.
    """
    command = _register(HiddenValue(TOKEN))[0]

    assert TOKEN in command.get_raw_value()


def test_a_plain_token_still_works() -> None:
    """
    A caller with nothing to hide should not have to wrap anything.
    """
    command = _register(TOKEN)[0]

    assert TOKEN in command.get_raw_value()
