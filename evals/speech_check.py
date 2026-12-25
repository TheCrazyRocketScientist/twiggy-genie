"""How well does the Prism faithfulness check catch wrong spoken text? (voice.speech_script)

Positives: real Genie replies from the database, spoken via the deterministic for_speech rewrite (which keeps
every name and number). Negatives: the same spoken text with one planted error: a changed price, ETA or
restaurant number, or a dropped sentence that has a price in it. Reports catch rate per error type and the false
rejection rate at the threshold the app uses, then runs the real model rewrite on each reply to show how often
it is accepted. Spends Sarvam credits (Prism: ~Rs 4 per 1M input tokens).

    uv run python -m evals.speech_check [--n 25]
"""

import argparse
import asyncio
import random
import re
import statistics
import time

import httpx
from sqlmodel import Session, select

from app import voice
from app.db import engine
from app.models import Message
from evals.run_eval import wilson


def mutations(spoken: str) -> dict[str, str]:
    out = {}
    m = re.search(r"\b(\d+) rupees", spoken)
    if m:
        out["price"] = spoken[:m.start(1)] + str(int(m.group(1)) + 20) + spoken[m.end(1):]
    m = re.search(r"\b(\d+) minutes", spoken)
    if m:
        out["eta"] = spoken[:m.start(1)] + str(int(m.group(1)) + 10) + spoken[m.end(1):]
    m = re.search(r"\b[A-Z][a-z]+(?: [A-Z][a-z]+)* (\d{1,3})\b(?! (?:rupees|minutes))", spoken)
    if m:
        out["restaurant_no"] = spoken[:m.start(1)] + str(int(m.group(1)) + 7) + spoken[m.end(1):]
    sentences = re.split(r"(?<=[.!?])\s+", spoken)
    priced = [i for i, s in enumerate(sentences) if "rupees" in s]
    if len(sentences) > 2 and len(priced) > 1:
        out["dropped_item"] = " ".join(s for i, s in enumerate(sentences) if i != priced[0])
    return out


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=25)
    n = ap.parse_args().n
    with Session(engine) as s:
        rows = s.exec(select(Message.content).where(Message.role == "assistant")).all()
    texts = (r.get("content") for r in rows)  # content is the stored OpenAI-format message
    replies = sorted({t for t in texts if isinstance(t, str) and "₹" in t and 80 < len(t) < 900})
    random.Random(7).shuffle(replies)
    replies = replies[:n]

    cases = []  # (kind, screen, spoken)
    for r in replies:
        screen = re.sub(r"[*_#`>|]|\[[A-Z]\d+\]", "", r).strip()
        spoken = voice.for_speech(r)
        cases.append(("faithful", screen, spoken))
        cases += [(k, screen, v) for k, v in mutations(spoken).items()]

    sem, results = asyncio.Semaphore(2), []
    async with httpx.AsyncClient(timeout=30) as http:
        async def judge(kind, screen, spoken):
            async with sem:
                for attempt in range(6):
                    try:
                        t = time.time()
                        p = await voice._faithful_p(http, screen, spoken)
                        break
                    except httpx.HTTPStatusError as e:
                        if e.response.status_code != 429 or attempt == 5:
                            raise
                        await asyncio.sleep(2 ** attempt)  # Sarvam rate limit
                results.append((kind, p, time.time() - t, voice.numbers_kept(voice.for_speech(screen), spoken)))
        await asyncio.gather(*(judge(*c) for c in cases))

        print(f"{len(replies)} real replies, {len(cases)} cases; threshold {voice.FAITHFUL_MIN}\n")
        print("| Case | n | Prism alone: judged faithful | + number check: accepted |\n|---|---|---|---|")
        for kind in ["faithful", "price", "eta", "restaurant_no", "dropped_item"]:
            ps = [p for k, p, _, _ in results if k == kind]
            both = sum(p >= voice.FAITHFUL_MIN and kept for k, p, _, kept in results if k == kind)
            if not ps:
                continue
            ok = sum(p >= voice.FAITHFUL_MIN for p in ps)
            lo, hi = wilson(ok, len(ps))
            label = "correct (should pass)" if kind == "faithful" else f"wrong {kind} (should fail)"
            print(f"| {label} | {len(ps)} | {ok} = {ok/len(ps):.0%} ({max(lo, 0):.0%}–{hi:.0%}) | {both} |")
        lat = sorted(d for _, _, d, _ in results)
        print(f"\nPrism latency: p50 {statistics.median(lat):.2f}s, p95 {lat[int(0.95 * (len(lat) - 1))]:.2f}s")

        used, lat = [], []
        for r in replies:
            t = time.time()
            _, how = await voice.speech_script(r)
            used.append(how); lat.append(time.time() - t)
        model = sum(h["source"] == "model" for h in used)
        numbers = sum(h.get("reason") == "numbers changed" for h in used)
        failed = sum(h["p"] is None for h in used) - numbers
        low = len(used) - model - numbers - failed
        print(f"Model rewrite accepted for {model}/{len(used)} replies; rejected: {numbers} numbers changed, "
              f"{low} low Prism score, {failed} call failures (rate limit/timeout); "
              f"rewrite + check p50 {statistics.median(lat):.2f}s, max {max(lat):.2f}s")


if __name__ == "__main__":
    asyncio.run(main())
