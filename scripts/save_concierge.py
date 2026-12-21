"""
PURPOSE: Save the Concierge agent to your Foundry project as a new version and print the version number for .env.
LAYER:   Orchestration/Action
SESSION: S05
Run:     python scripts/save_concierge.py   (again after the system message, triage policy, tools or VECTOR_STORE_ID change)
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.agents.concierge import save_concierge  # noqa: E402

if __name__ == "__main__":
    print(f"CONCIERGE_VERSION={save_concierge()}")
