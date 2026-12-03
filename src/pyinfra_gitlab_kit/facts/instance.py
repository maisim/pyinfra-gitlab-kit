from __future__ import annotations

from pyinfra.api import FactBase
from typing_extensions import override


class SopsSecret(FactBase[str | None]):
    """
    Returns the decrypted value of a key from a SOPS-encrypted YAML file, or ``None`` if
    the key does not exist or the file is not accessible.

    Requires ``sops`` to be installed and a valid age key available
    (either ``~/.config/sops/age/keys.txt`` or the ``SOPS_AGE_KEY`` env var).

    Designed for use on ``@local`` only — the ``sops`` binary and age key are
    not expected to be present on remote hosts.

    .. code:: python

        "a value from the SOPS file"
    """

    default: str | None = None  # type: ignore[assignment]

    @override
    def command(self, secrets_file: str, key: str) -> str:
        return f'sops --decrypt --extract \'["{key}"]\' "{secrets_file}" 2>/dev/null || true'

    @override
    def process(self, output: list[str]) -> str | None:
        value = "".join(output).strip()
        return value if value else None
