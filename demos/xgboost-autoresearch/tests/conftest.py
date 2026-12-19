"""Use the installed runtime and the compiler on PATH for integration tests."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

DEMO_ROOT = Path(__file__).resolve().parents[1]
HARNESS_DIR = DEMO_ROOT / "harness"
if str(HARNESS_DIR) not in sys.path:
    sys.path.insert(0, str(HARNESS_DIR))

_binary = shutil.which("nemo")
NEMO_PATH = Path(_binary).resolve() if _binary else None


# ---- Pytest hooks -----------------------------------------------------------


def pytest_configure(config: pytest.Config) -> None:  # type: ignore[reportUnknownParameterType]
    config.addinivalue_line(  # type: ignore[reportUnknownMemberType]
        "markers",
        "needs_nemo: test requires the compiled nemo binary",
    )
    config.addinivalue_line(  # type: ignore[reportUnknownMemberType]
        "markers",
        "needs_numpy: test requires numpy",
    )
    config.addinivalue_line(  # type: ignore[reportUnknownMemberType]
        "markers",
        "needs_sklearn: test requires scikit-learn",
    )
