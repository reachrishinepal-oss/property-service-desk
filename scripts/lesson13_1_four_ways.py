"""
PURPOSE: Ask the same ten lease questions four ways and count how often each way finds the right clause.
LAYER:   Context/Retrieval, Evaluation
SESSION: Lesson 13 (extra: RAG in depth)
Run:     python scripts/lesson13_1_four_ways.py   (again after a change; nothing is duplicated)
Needs:   SEARCH_ENDPOINT in .env, your two roles from lesson 11, and the embed-small deployment.
Touches: its own index, contoso-leases-lab. Your knowledge base and contoso-leases are left alone.
"""
import json
import os
import sys
import time
from datetime import date

import requests
from azure.identity import DefaultAzureCredential

from lab_helpers import REPO_ROOT, direct_openai_client, title
from lesson11_1_build_lease_knowledge import read_clauses

# ---- The lines you change in this lesson ----
FILTER_BY_BUILDING = True   # True: search only inside the resident's own building
SHOW = 1                     # which question to print the passages for (1 to 10)
# ---------------------------------------------

SEARCH = os.getenv("SEARCH_ENDPOINT", "").strip().rstrip("/")
EMBEDDING_DEPLOYMENT = os.getenv("EMBEDDING_DEPLOYMENT", "embed-small")
API = "2026-10-01"
INDEX = "contoso-leases-lab"
MODES = ["keyword", "vector", "hybrid", "hybrid+semantic"]
credential = DefaultAzureCredential()


def call(method: str, path: str, body: dict | None = None, allow_missing: bool = False):
    """One request to your search service, signed in as you. No keys."""
    token = credential.get_token("https://search.azure.com/.default").token
    answer = requests.request(method, f"{SEARCH}/{path}?api-version={API}", json=body, timeout=60,
                              headers={"Authorization": f"Bearer {token}", "Prefer": "return=representation"})
    if allow_missing and answer.status_code == 404:
        return None
    if not answer.ok:
        print(f"\n   STOPPED  {answer.status_code} on {method} {path}\n   {answer.text[:400]}")
        sys.exit(1)
    return answer.json() if answer.content else {}


def embed(texts: list[str]) -> list[list[float]]:
    # AI-103 2.1.b: one list of numbers per text. Questions and passages must use the same embedding model.
    result = direct_openai_client().embeddings.create(model=EMBEDDING_DEPLOYMENT, input=texts)
    return [item.embedding for item in result.data]


def build_index(index: str, documents: list[dict]) -> None:
    """Start clean, so pieces from an earlier run cannot stay behind."""
    vectors = embed([f"{d['building']}. {d['clause']}. {d['content']}" for d in documents])
    call("DELETE", f"indexes('{index}')", allow_missing=True)
    words = {"type": "Edm.String", "searchable": True, "retrievable": True}
    # AI-103 5.1.b: a vector field holds the numbers. The profile says how to find the nearest ones.
    call("PUT", f"indexes('{index}')", {
        "name": index,
        "fields": [{"name": "id", "type": "Edm.String", "key": True},
                   {"name": "building", **words, "filterable": True}, {"name": "clause", **words},
                   {"name": "content", **words},
                   {"name": "vector", "type": "Collection(Edm.Single)", "searchable": True,
                    "dimensions": len(vectors[0]), "vectorSearchProfile": "lab-profile"}],
        "vectorSearch": {"algorithms": [{"name": "lab-hnsw", "kind": "hnsw"}],
                         "profiles": [{"name": "lab-profile", "algorithm": "lab-hnsw"}]},
        "semantic": {"configurations": [{"name": "lab-meaning", "prioritizedFields": {
            "titleField": {"fieldName": "clause"}, "prioritizedContentFields": [{"fieldName": "content"}],
            "prioritizedKeywordsFields": [{"fieldName": "building"}]}}]}})
    upload = [{"@search.action": "upload", "id": d["id"], "building": d["building"], "clause": d["clause"],
               "content": d["content"], "vector": v} for d, v in zip(documents, vectors)]
    call("POST", f"indexes('{index}')/docs/search.index", {"value": upload})
    for _ in range(30):  # a new document takes a moment to become searchable
        found = call("POST", f"indexes('{index}')/docs/search.post.search", {"search": "*", "count": True, "top": 0})
        if found.get("@odata.count") == len(documents):
            return
        time.sleep(1)
    print("   WARNING: the index is still filling. Run the script again in a minute.")


def search(index: str, mode: str, question: str, vector: list[float], building: str, filtered: bool) -> list[dict]:
    text = f"{building}. {question}" if building else question
    body = {"top": 5, "select": "id,building,clause,content"}
    # THE BLOCK OF THIS LESSON. AI-103 5.1.b: the four ways differ only in these lines.
    if mode in ("keyword", "hybrid", "hybrid+semantic"):
        body["search"] = text                                   # match the words
    if mode in ("vector", "hybrid", "hybrid+semantic"):
        body["vectorQueries"] = [{"kind": "vector", "vector": vector, "fields": "vector", "k": 50}]  # match the meaning
    if mode == "hybrid+semantic":
        body["queryType"] = "semantic"                          # read the results again and reorder them
        body["semanticConfiguration"] = "lab-meaning"
    if filtered and building:
        body["filter"] = f"building eq '{building}'"            # a rule: other buildings are not allowed in
    return call("POST", f"indexes('{index}')/docs/search.post.search", body)["value"]


def load_questions() -> list[dict]:
    path = REPO_ROOT / "data" / "eval" / "retrieval_questions.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def check_settings() -> None:
    if not SEARCH.startswith("https://") or "<" in SEARCH:
        print("   STOPPED  add SEARCH_ENDPOINT=https://<your-search-service>.search.windows.net to capstone/.env")
        sys.exit(1)


def main() -> None:
    check_settings()
    questions = load_questions()
    title("BUILDING THE LAB INDEX")
    clauses = read_clauses()
    build_index(INDEX, clauses)
    print(f"   {INDEX}: {len(clauses)} clauses, each with words and a vector")
    vectors = embed([f"{q['building']}. {q['question']}" if q["building"] else q["question"] for q in questions])

    title(f"WHERE THE RIGHT CLAUSE CAME (filter by building: {'on' if FILTER_BY_BUILDING else 'off'})")
    header = f"   {'question':<28}" + "".join(f"{m:>17}" for m in MODES)
    print(header)
    places = {mode: [] for mode in MODES}
    shown = {}
    for q, vector in zip(questions, vectors):
        for mode in MODES:
            results = search(INDEX, mode, q["question"], vector, q["building"], FILTER_BY_BUILDING)
            ids = [r["id"] for r in results]
            places[mode].append(ids.index(q["clause"]) + 1 if q["clause"] in ids else 0)
            if q["id"] == SHOW:
                shown[mode] = results[:3]
        label = f"{q['id']}. {q['label']}"
        print(f"   {label:<28}" + "".join(f"{places[m][-1] or 'missed':>17}" for m in MODES))
    first = {m: sum(1 for p in places[m] if p == 1) for m in MODES}
    top3 = {m: sum(1 for p in places[m] if 1 <= p <= 3) for m in MODES}
    print(f"\n   {'right clause first':<28}" + "".join(f"{str(first[m]) + ' of 10':>17}" for m in MODES))
    print(f"   {'right clause in top 3':<28}" + "".join(f"{str(top3[m]) + ' of 10':>17}" for m in MODES))

    title(f"WHAT WAS RETRIEVED FOR QUESTION {SHOW}")
    for mode, results in shown.items():
        print(f"\n   {mode}")
        for r in results:
            print(f"      {r['building']} | clause {r['clause']}")
        if not results:
            print("      nothing")

    record = [f"# Which search setting finds the right clause ({date.today():%d %B %Y})", "",
              f"Ten questions in `data/eval/retrieval_questions.jsonl`, over {len(clauses)} synthetic lease clauses. "
              f"Filter by building: {'on' if FILTER_BY_BUILDING else 'off'}.", "",
              "| Way of searching | Right clause first | In top 3 |", "|---|---|---|"]
    record += [f"| {m} | {first[m]} of 10 | {top3[m]} of 10 |" for m in MODES]
    (REPO_ROOT / "docs" / "SEARCH_SETTING.md").write_text("\n".join(record) + "\n", encoding="utf-8")
    print("\nSaved this table to docs/SEARCH_SETTING.md")


if __name__ == "__main__":
    main()
