"""
PURPOSE: A workflow that stops for a manager and carries on later: the cost rule, a saved pause, then resume.
LAYER:   Orchestration/Action, Memory/State
SESSION: Lesson 16 (workflows, human in the loop)
Run:     python scripts/lesson16_2_pause_and_resume.py              (start a work order)
         python scripts/lesson16_2_pause_and_resume.py approve 1    (or: reject 1)
         python scripts/lesson16_2_pause_and_resume.py list
Touches: one local file, mock_systems/approvals.json. No model is called.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so the script finds src/

from src.governance.approval import decide, load, needs_approval, park  # noqa: E402

# ---- The lines you change in this lesson ----
ESTIMATE_AED = 1450      # then try 450
PAYER = "landlord"       # or "resident"
# ---------------------------------------------


def next_step(request: dict) -> str:
    if request["status"] == "rejected":
        return "Tell the resident the work is not going ahead, and why. No contractor is called."
    return "Send the work order to the contractor."


def start() -> None:
    job = "Replace the AC compressor, Contoso Gardens"
    print(f"Work order: {job}, estimate AED {ESTIMATE_AED}, paid by the {PAYER}.")
    if not needs_approval(ESTIMATE_AED, PAYER):
        print("Rule: no approval needed.")
        print("Next: Send the work order to the contractor.")
        return
    request = park(job, ESTIMATE_AED, PAYER)
    print(f"Rule: a manager must approve. PAUSED as request {request['id']}.")
    print("The program now ends. Nothing is waiting in memory; the request is saved in mock_systems/approvals.json.")
    print(f"To carry on: python scripts/lesson16_2_pause_and_resume.py approve {request['id']}")


def main(args: list[str]) -> None:
    if not args:
        start()
    elif args == ["list"]:
        for request in load() or [{"id": "-", "job": "nothing saved yet", "status": ""}]:
            print(request["id"], request["status"], request["job"])
    elif len(args) == 2 and args[0] in ("approve", "reject") and args[1].isdigit():
        request = decide(int(args[1]), args[0] == "approve")
        if request is None:
            print("Nothing to do: no waiting request with that number. An answer counts only once.")
        else:
            print(f"Request {request['id']} was read back from the file and is now {request['status']}.")
            print("Next:", next_step(request))
    else:
        print("Use:  (nothing)  |  list  |  approve NUMBER  |  reject NUMBER")


if __name__ == "__main__":
    main(sys.argv[1:])
