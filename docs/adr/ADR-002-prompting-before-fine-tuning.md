# ADR-002: Improve triage with a better prompt, not fine-tuning or retrieval

- **Status:** accepted. Proposed by the course tutor on 24 Nov 2026; agreed by the product owner (Rishi) on 8 Dec 2026, who replied "agree" and gave no further reason
- **Date:** 2026-11-24
- **Session:** S04

## Context

Triage (category and urgency) is right on 15 of 20 rows with the S01 prompt. The wrong rows include two emergencies labelled urgent. There are three ways to improve it: a better prompt, giving the model documents to look up (retrieval), or fine-tuning the model on labelled examples. The cheapest should be tried first.

## Facts, assumptions, design choice

| Type | Statement | Evidence |
|---|---|---|
| Fact | Prompt v2 (shared triage policy, four worked examples, delimiters, a Check line, a reminder at the end) got 16 of 20 on the S01 answer key (v1: 15) and 17 of 20 on a fresh held-out set T21 to T40 (v1: 15). One row is 5 points. | `docs/EVAL_COMPARISON.md`, runs of 24 Nov 2026 |
| Fact | Prompt v2 uses about 730 input tokens per call against about 150 for v1, about 4.7 times as many (14,675 against 3,095 over 20 calls). Mean time per call stayed 1.5 to 1.8 s. | Same file |
| Fact | v2 broke two rows that v1 had right (T16, T33): it chose emergency where the key says urgent. Still wrong under both prompts: T12, T14, T18, T21, T37. | Same file |
| Fact | Fine-tuning needs a training file of labelled examples in one consistent format, in the hundreds, and the test set must never be part of it. A tuned model is hosted and billed by the hour while deployed. | Microsoft fine-tuning pages, taught in the S04 study guide |
| Fact | Fine-tuning changes how the model behaves (format, tone, a labelling habit). It does not teach it facts. | Same guide |
| Fact | The triage policy is short enough to sit inside the prompt, so retrieval is not needed to find it. | `src/intelligence/triage_policy.md` |
| Assumption | The 20-row labels are judgement calls, and v2 was written after seeing the S01 failures, so the S01 gain is partly tuning to that set. The held-out set is the fairer number, and it is still only 20 rows. | Check with a larger set before any client commitment |
| Assumption | Fine-tuning availability and price for gpt-4.1-mini in our region (East US 2) were not checked; the guide names other regions for training. | Read the current Microsoft pages before proposing it to a client |
| Design choice | Use prompt v2 on `ai103model1`. Do not fine-tune and do not add retrieval for triage. | Tutor decision, 24 Nov 2026 |

## Options considered

| Option | For | Against | Measured result |
|---|---|---|---|
| A. Better prompt (chosen) | Free to change, instant to test, no new service | More input tokens on every call; rules and examples can pull a row the wrong way | 17 of 20 held-out, 16 of 20 on the S01 key |
| B. Retrieval over the policy | Right when the policy is long or changes often | The policy is short; adds an index, ranking and cost for no gain | Not tested |
| C. Fine-tune gpt-4.1-mini | Shorter prompts and a steadier labelling habit once there is real data | About 20 labelled rows is far too few; hourly hosting; the test set cannot be used for training; the model retires 2027-04-14 so the tuning would be redone | Not tested |
| D. Distil gpt-5 into gpt-4.1-mini | Could give gpt-5 style labels at gpt-4.1-mini cost | Needs hundreds of examples first; same retirement problem | Not tested |

## Decision

Use prompt v2 for triage. Revisit fine-tuning only when there are hundreds of reviewed, labelled real tickets and a held-out set that is not touched, and when the prompt cost or the labelling habit is the problem. The over-escalation seen in T16 and T33 is a prompt wording problem ("choose the higher when unsure"), so fix it in the prompt first.

## Consequences

Triage costs about 4.7 times the input tokens of v1 per call. That is acceptable at this volume and should be re-checked with the pricing page before a client quote. The prompt is now a file that needs the same care as code: change it, rerun both sets, record the table. If the model changes before 2027-04-14, rerun both sets on the new model.
