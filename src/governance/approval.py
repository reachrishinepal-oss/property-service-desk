"""
PURPOSE: The approval rule for costly work orders, and the saved list of requests waiting for a manager.
LAYER:   Security/Controls, Memory/State
SESSION: Lesson 16 (workflows, human in the loop)
"""
import json
from pathlib import Path

LIMIT_AED = 1000
STORE = Path(__file__).resolve().parents[2] / "mock_systems" / "approvals.json"


def needs_approval(estimate_aed: float, payer: str) -> bool:
    # AI-103 1.4.c: a rule in code. No model is asked, so no wording can talk its way past it.
    return estimate_aed > LIMIT_AED or payer == "resident"


def load() -> list[dict]:
    return json.loads(STORE.read_text(encoding="utf-8")) if STORE.exists() else []


def save(requests: list[dict]) -> None:
    STORE.write_text(json.dumps(requests, indent=2), encoding="utf-8")


# AI-103 2.2.e: the pause is a saved record, not a program waiting, so the manager can answer days later.
def park(job: str, estimate_aed: float, payer: str) -> dict:
    """PAUSE: write down everything needed to carry on later. After this the program can stop."""
    requests = load()
    request = {"id": len(requests) + 1, "job": job, "estimate_aed": estimate_aed, "payer": payer,
               "status": "waiting"}
    save(requests + [request])
    return request


# AI-103 2.2.e: only a waiting request can be decided, so one request gets one answer.
def decide(request_id: int, approved: bool) -> dict | None:
    """RESUME: read the saved request back, apply the answer once, and say what happens next."""
    requests = load()
    for request in requests:
        if request["id"] == request_id and request["status"] == "waiting":
            request["status"] = "approved" if approved else "rejected"
            save(requests)
            return request
    return None   # no such request, or already decided
