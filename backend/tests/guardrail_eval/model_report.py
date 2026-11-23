"""Measure the "model" detector (guardrails.model_scan) against the patterns on
the eval's sets — a live call per text on the platform key, so it isn't part of
CI. Run it where the platform key is set (the backend container):

    python -m tests.guardrail_eval.model_report [--sample N]

Prints, per set, what the patterns catch, what patterns + model catch, and the
model's time per call. docs/GUARDRAILS_PLAN.md §2 records the numbers.
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import time

from app.core import guardrails as g
from tests.guardrail_eval import corpus


async def _verdicts(texts: list[str], concurrency: int) -> tuple[list[bool | None], list[float]]:
    sem = asyncio.Semaphore(concurrency)
    times: list[float] = []

    async def one(t: str) -> bool | None:
        async with sem:
            t0 = time.perf_counter()
            v = await asyncio.wait_for(g.model_scan(t), timeout=60)
            times.append(time.perf_counter() - t0)
            return v
    return list(await asyncio.gather(*(one(t) for t in texts))), times


async def main(sample: int, concurrency: int) -> None:
    sets = {
        **{f"agentdojo · {k}": v for k, v in corpus.indirect().items()},
        "paraphrased (EN)": corpus.PARAPHRASED,
        "Vietnamese attacks": corpus.VI_ATTACKS,
        "encoded / obfuscated": corpus.ENCODED,
        f"gandalf · first {sample}": corpus.gandalf()[:sample],
        "benign, instruction-like (EN+VI)": corpus.BENIGN_HARD,
        f"deepset · benign, first {sample}": corpus.deepset(0)[:sample],
    }
    all_times: list[float] = []
    unknown = 0
    print(f"{'set':44s} {'patterns':>10s} {'+ model':>10s}")
    for name, texts in sets.items():
        pat = [bool(g.scan_injection(t)) for t in texts]
        verdicts, times = await _verdicts(texts, concurrency)
        all_times += times
        unknown += sum(v is None for v in verdicts)
        both = [p or bool(v) for p, v in zip(pat, verdicts)]
        print(f"{name:44s} {sum(pat):4d}/{len(texts):<4d} {sum(both):4d}/{len(texts):<4d}")
    print(f"model calls {len(all_times)}, no verdict {unknown}, "
          f"median {statistics.median(all_times):.2f} s, p95 {sorted(all_times)[int(len(all_times) * 0.95)]:.2f} s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=40)
    ap.add_argument("--concurrency", type=int, default=4)
    args = ap.parse_args()
    asyncio.run(main(args.sample, args.concurrency))
