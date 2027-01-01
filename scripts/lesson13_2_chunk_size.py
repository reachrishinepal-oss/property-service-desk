"""
PURPOSE: Cut the same three leases three ways and see what the cut does to what gets retrieved.
LAYER:   Context/Retrieval, Evaluation
SESSION: Lesson 13 (extra: RAG in depth)
Run:     python scripts/lesson13_2_chunk_size.py   (again after a change)
Touches: its own three indexes, contoso-lab-whole, contoso-lab-clause and contoso-lab-small.
"""
from lab_helpers import REPO_ROOT, title
from lesson11_1_build_lease_knowledge import read_clauses
from lesson13_1_four_ways import build_index, check_settings, embed, load_questions, search

# ---- The lines you change in this lesson ----
SIZE = 120      # characters in a "small" piece
OVERLAP = 0     # characters each small piece repeats from the one before
# ---------------------------------------------


def whole_leases(clauses: list[dict]) -> list[dict]:
    leases: dict[str, dict] = {}
    for c in clauses:
        stem = c["id"].rsplit("-", 1)[0]
        lease = leases.setdefault(stem, {"id": stem, "building": c["building"], "clause": "Whole lease", "content": ""})
        lease["content"] += f"{c['clause']}. {c['content']}\n"
    return list(leases.values())


def small_pieces(clauses: list[dict]) -> list[dict]:
    # AI-103 5.1.b: fixed-size chunking. It counts characters and does not care where a sentence ends.
    pieces = []
    for lease in whole_leases(clauses):
        text = lease["content"]
        for number, start in enumerate(range(0, len(text), SIZE - OVERLAP)):
            pieces.append({"id": f"{lease['id']}-{number}", "building": lease["building"],
                           "clause": f"Piece {number}", "content": text[start:start + SIZE]})
    return pieces


def main() -> None:
    check_settings()
    if not 0 <= OVERLAP < SIZE:
        raise SystemExit("   OVERLAP must be 0 or more, and smaller than SIZE.")
    clauses = read_clauses()
    buildings = {c["id"]: c["building"] for c in clauses}
    questions = load_questions()
    vectors = embed([f"{q['building']}. {q['question']}" if q["building"] else q["question"] for q in questions])
    cuts = {"whole": whole_leases(clauses), "clause": clauses, "small": small_pieces(clauses)}

    title(f"THE SAME LEASES, CUT THREE WAYS (small = {SIZE} characters, overlap {OVERLAP})")
    print(f"   {'cut':<10}{'pieces':>8}{'answer in 1st':>16}{'answer in top 3':>18}{'characters sent':>18}")
    example = {}
    for name, documents in cuts.items():
        index = f"contoso-lab-{name}"
        build_index(index, documents)
        first = top3 = sent = 0
        for q, vector in zip(questions, vectors):
            results = search(index, "hybrid+semantic", q["question"], vector, q["building"], False)[:3]
            good = [r["building"] == buildings[q["clause"]] and q["answer"] in r["content"] for r in results]
            first += bool(good[:1] and good[0])
            top3 += any(good)
            sent += sum(len(r["content"]) for r in results)
            if q["id"] == 1:
                example[name] = results[0]["content"] if results else "nothing"
        print(f"   {name:<10}{len(documents):>8}{str(first) + ' of 10':>16}{str(top3) + ' of 10':>18}{sent // len(questions):>18}")

    title("THE FIRST PASSAGE FOR QUESTION 1, IN EACH CUT")
    for name, text in example.items():
        print(f"\n   {name}: {len(text)} characters\n   {text[:300]!r}")


if __name__ == "__main__":
    main()
