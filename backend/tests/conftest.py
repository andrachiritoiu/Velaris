"""Pytest configuration for the backend test suite.

The application package is rooted at ``backend/app``, so ``backend`` must
be on ``sys.path`` for tests to import ``app.security.pqc`` when pytest is
invoked from the repository root.
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
