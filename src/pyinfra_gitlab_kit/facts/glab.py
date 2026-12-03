from __future__ import annotations

import re

from pyinfra.api import FactBase
from typing_extensions import override


class GlabVersion(FactBase[str | None]):
    """
    Returns the installed ``glab`` version string (e.g. ``"1.50.0"``), or ``None`` if
    ``glab`` is not installed.

    .. code:: python

        "1.50.0"
    """

    command: str = "glab version 2>/dev/null | head -1 || true"  # type: ignore[assignment]
    default = lambda self: None  # type: ignore[assignment,misc] # noqa: E731

    @override
    def process(self, output: list[str]) -> str | None:
        if not output or not output[0].strip():
            return None
        # "glab version 1.50.0 (2024-01-01)"
        match = re.search(r"(\d+\.\d+\.\d+)", output[0])
        return match.group(1) if match else None
