# Which search setting finds the right clause (01 January 2027)

Ten questions in `data/eval/retrieval_questions.jsonl`, over 30 synthetic lease clauses. Filter by building: on.

| Way of searching | Right clause first | In top 3 |
|---|---|---|
| keyword | 1 of 10 | 2 of 10 |
| vector | 7 of 10 | 10 of 10 |
| hybrid | 3 of 10 | 6 of 10 |
| hybrid+semantic | 9 of 10 | 10 of 10 |
