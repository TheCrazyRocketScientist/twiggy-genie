# Spoken-reply faithfulness check (Sarvam Prism + number check)

`uv run python -m evals.speech_check --n 40`, run 2026-12-25. Correct spoken text comes from `voice.for_speech` on
real Genie replies; each error is planted into it (see the module docstring). "Judged faithful" means Prism
yes-probability >= 0.9; "accepted" also requires every number on screen to appear in the spoken text
(`voice.numbers_kept`). Both are what `voice.speech_script` requires before speaking a model rewrite.

40 real replies, 181 cases; threshold 0.9

| Case | n | Prism alone: judged faithful | + number check: accepted |
|---|---|---|---|
| correct (should pass) | 40 | 39 = 98% (87%–100%) | 39 |
| wrong price (should fail) | 40 | 0 = 0% (0%–9%) | 0 |
| wrong eta (should fail) | 39 | 0 = 0% (0%–9%) | 0 |
| wrong restaurant_no (should fail) | 35 | 0 = 0% (0%–10%) | 0 |
| wrong dropped_item (should fail) | 27 | 3 = 11% (4%–28%) | 0 |

Prism latency: p50 0.08s, p95 0.11s
Model rewrite accepted for 37/40 replies; rejected: 2 numbers changed, 1 low Prism score, 0 call failures (rate limit/timeout); rewrite + check p50 0.44s, max 0.61s

Findings while building this:
- Prism alone let 3 of 27 dropped-dish errors through (2 were order previews; scores 0.90-0.94). The number check
  rejects all of them in code, so a probability is never the only thing between the user and a wrong preview.
- An earlier run missed a changed budget ("fits under ₹350" -> 370); the number check now covers that too.
- Prism's rejections of *correct* text exposed bugs in `for_speech` itself ("228, rupees", "36, 48 minutes",
  bullets joined by commas), now fixed and unit-tested.
- Neither check judges delivery: the model once wrote "exclamation mark" and read "111" as "one one one".
  The prompt now forbids both; that part is prompt-only.
- Small sample: the confidence intervals are wide.
