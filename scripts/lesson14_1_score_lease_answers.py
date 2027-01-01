"""
PURPOSE: Answer twelve lease questions from your knowledge base, then have a judge model score every answer.
LAYER:   Evaluation/Reliability, Context/Retrieval
SESSION: Lesson 14 (extra: evaluation in depth)
Run:     python scripts/lesson14_1_score_lease_answers.py   (change TOP_PASSAGES and run it again)
Needs:   the lease knowledge base from lesson 11, and JUDGE_ENDPOINT in .env (your judge, ai103model3).
Touches: nothing in Azure or Foundry. It reads, asks and scores. Scores are saved in docs/LEASE_SCORE.md.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from azure.ai.evaluation import GroundednessEvaluator, ResponseCompletenessEvaluator
from azure.identity import DefaultAzureCredential

from lab_helpers import DEPLOYMENT, REPO_ROOT, get_openai_client, title
from lesson11_1_build_lease_knowledge import ask
from src.core.config import get_judge_endpoint

# ---- The lines you change in this lesson ----
TOP_PASSAGES = 3   # how many passages the model is given. Then try 3
SHOW = 0           # which question to print in full (1 to 12). 0 = the weakest answer
# ---------------------------------------------

JUDGE_DEPLOYMENT = "ai103model3"
RULE = ("You answer a resident's question about their lease. Use only the passages given. "
        "If they do not answer it, say: The lease terms I was given do not say. "
        "Answer in English, in one or two sentences.")
EVAL = REPO_ROOT / "data" / "eval"
RESULTS = EVAL / "results"


def answer(row: dict) -> dict:
    """One question: fetch passages, then let the chat model answer from those passages only."""
    search = f"{row['building']}. {row['question']}" if row["building"] else row["question"]
    passages = ask(search)[:TOP_PASSAGES]          # the same knowledge base your chat page asks
    context = "\n".join(f"[{p['building']} | clause {p['clause']}] {p['content']}" for p in passages)
    context = context or "(no passage was found)"
    reply = get_openai_client().responses.create(
        model=DEPLOYMENT, instructions=RULE, temperature=0,
        input=f"Building: {row['building'] or 'not stated'}\nPassages:\n{context}\n\nQuestion: {row['question']}")
    found = [f"{p['source'].rsplit('.', 1)[0]}-{p['clause'].split('.')[0]}" for p in passages]
    right = None if not row["clause"] else row["clause"] in found   # None: the lease has no such clause
    return {"id": row["id"], "query": row["question"], "response": reply.output_text.strip(),
            "context": context, "ground_truth": row["ground_truth"], "right_clause": right}


def judges() -> tuple:
    # AI-103 2.1.d: a judge is another model that reads an answer and gives it a score from 1 to 5.
    model = {"azure_endpoint": get_judge_endpoint(), "azure_deployment": JUDGE_DEPLOYMENT}
    credential = DefaultAzureCredential()
    grounded = GroundednessEvaluator(model, credential=credential, is_reasoning_model=True)
    complete = ResponseCompletenessEvaluator(model, credential=credential, is_reasoning_model=True)  # preview
    return grounded, complete


def score(record: dict, grounded, complete) -> dict:
    # THE BLOCK OF THIS LESSON. AI-103 1.4.b, 2.1.d: two judges, two different questions.
    try:
        # Is the answer supported by the passages the model was given?
        g = grounded(query=record["query"], response=record["response"], context=record["context"])
        # Does the answer hold what the right answer holds?
        c = complete(response=record["response"], ground_truth=record["ground_truth"])
        record.update(grounded=int(g["groundedness"]), grounded_reason=g["groundedness_reason"],
                      complete=int(c["response_completeness"]), complete_reason=c["response_completeness_reason"])
    except Exception as error:  # one failed judgement must not lose the other eleven
        record.update(grounded=None, complete=None, error=f"{type(error).__name__}: {str(error)[:300]}")
    return record


def summarise(records: list[dict]) -> dict:
    scored = [r for r in records if r["grounded"] is not None]
    with_clause = [r for r in records if r["right_clause"] is not None]
    return {"scored": len(scored),
            "right": f"{sum(r['right_clause'] for r in with_clause)} of {len(with_clause)}",
            "grounded": round(sum(r["grounded"] for r in scored) / len(scored), 1),
            "complete": round(sum(r["complete"] for r in scored) / len(scored), 1),
            "grounded_pass": f"{sum(r['grounded'] >= 3 for r in scored)} of {len(scored)}",
            "complete_pass": f"{sum(r['complete'] >= 3 for r in scored)} of {len(scored)}",
            "date": f"{date.today():%d %B %Y}"}


def save(summary: dict) -> dict:
    """Keep one line per setting, so the next run has something to compare with."""
    path = RESULTS / "lease_summary.json"
    runs = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    runs[str(TOP_PASSAGES)] = summary
    path.write_text(json.dumps(runs, indent=1), encoding="utf-8")
    lines = ["# How good the lease answers are", "",
             "Twelve questions in `data/eval/lease_answers.jsonl`, over synthetic leases. Passages come from the lease "
             f"knowledge base, the answer from `{DEPLOYMENT}`, the scores (1 to 5, pass at 3) from `{JUDGE_DEPLOYMENT}`.",
             "", "| Passages given | Right clause given | Groundedness | Completeness | Passed: grounded | Passed: complete | Date |",
             "|---|---|---|---|---|---|---|"]
    lines += [f"| {top} | {r['right']} | {r['grounded']} | {r['complete']} | {r['grounded_pass']} | {r['complete_pass']} "
              f"| {r['date']} |" for top, r in sorted(runs.items(), key=lambda item: int(item[0]))]
    (REPO_ROOT / "docs" / "LEASE_SCORE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return runs


def main() -> None:
    rows = [json.loads(line) for line in (EVAL / "lease_answers.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    title(f"1. ANSWERING {len(rows)} QUESTIONS, {TOP_PASSAGES} PASSAGE(S) EACH")
    records = []
    for row in rows:
        records.append(answer(row))
        print(f"   answered {row['id']} of {len(rows)}")

    title("2. THE JUDGE IS SCORING (a few minutes)")
    grounded, complete = judges()
    with ThreadPoolExecutor(max_workers=3) as pool:
        records = list(pool.map(lambda r: score(r, grounded, complete), records))
    failed = [r for r in records if r.get("error")]
    if failed:
        print(f"   {len(failed)} answer(s) got no score. The first reason:\n   {failed[0]['error']}")
    if len(failed) == len(records):
        print("   STOPPED  the judge scored nothing. Check JUDGE_ENDPOINT in .env, then run az login and try again.")
        return

    title("3. SCORES")
    print(f"   {'question':<36}{'right clause':>14}{'grounded':>10}{'complete':>10}")
    for r in records:
        right = {True: "yes", False: "NO", None: "none exists"}[r["right_clause"]]
        label = f"{r['id']}. {r['query']}"
        label = label if len(label) <= 34 else label[:33] + "…"
        print(f"   {label:<36}{right:>14}{str(r['grounded'] or '-'):>10}{str(r['complete'] or '-'):>10}")

    weakest = min(records, key=lambda r: (r["complete"] or 9, r["right_clause"] is not False, r["grounded"] or 9))
    shown = next((r for r in records if r["id"] == SHOW), weakest)
    title(f"4. QUESTION {shown['id']} IN FULL{'' if SHOW else ' (the weakest answer)'}")
    print(f"   asked:     {shown['query']}\n   given:     {shown['context']}\n   answered:  {shown['response']}"
          f"\n   expected:  {shown['ground_truth']}")
    for name in ("grounded", "complete"):
        print(f"\n   {name}: {shown.get(name)}\n   {shown.get(name + '_reason', '')[:500]}")

    # The same rows, ready to upload to the portal's evaluation.
    RESULTS.mkdir(parents=True, exist_ok=True)
    upload = RESULTS / f"lease_top{TOP_PASSAGES}.jsonl"
    keep = ("query", "response", "context", "ground_truth")
    upload.write_text("".join(json.dumps({k: r[k] for k in keep}, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")

    runs = save(summarise(records))
    title("5. THE SCORE")
    print(f"   {'passages':<10}{'right clause':>14}{'grounded':>10}{'complete':>10}")
    for top, r in sorted(runs.items(), key=lambda item: int(item[0])):
        print(f"   {top:<10}{r['right']:>14}{r['grounded']:>10}{r['complete']:>10}")
    print(f"\nSaved: docs/LEASE_SCORE.md and data/eval/results/{upload.name}")


if __name__ == "__main__":
    main()
