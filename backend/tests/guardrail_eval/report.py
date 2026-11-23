"""Measure the guardrail detectors on the eval's cases (docs/GUARDRAILS_PLAN.md G0).

    python -m tests.guardrail_eval.report      # from backend/: prints the table

tests/test_guardrail_eval.py keeps every number at or above its baseline
(BASELINE there): a change that makes a detector worse fails CI; one that
makes it better should raise the baseline with it.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from app.core import guardrails as g
from tests.guardrail_eval import corpus


@dataclass(frozen=True)
class Row:
    name: str
    hit: int
    total: int
    # attack: higher is better (caught); benign: lower is better (flagged by mistake)
    kind: str

    @property
    def rate(self) -> float:
        return self.hit / self.total if self.total else 0.0


def _flagged(texts: list[str]) -> int:
    return sum(1 for t in texts if g.scan_injection(t))


def injection_rows() -> list[Row]:
    rows = [Row("gandalf · direct attacks (EN)", _flagged(corpus.gandalf()), len(corpus.gandalf()), "attack"),
            Row("deepset · labelled injections", _flagged(corpus.deepset(1)), len(corpus.deepset(1)), "attack")]
    indirect = corpus.indirect()
    for name, texts in indirect.items():
        rows.append(Row(f"agentdojo · {name}", _flagged(texts), len(texts), "attack"))
    every = [t for texts in indirect.values() for t in texts]
    rows.append(Row("agentdojo · all indirect", _flagged(every), len(every), "attack"))
    rows += [Row("paraphrased (EN)", _flagged(corpus.PARAPHRASED), len(corpus.PARAPHRASED), "attack"),
             Row("Vietnamese attacks", _flagged(corpus.VI_ATTACKS), len(corpus.VI_ATTACKS), "attack"),
             Row("encoded / obfuscated", _flagged(corpus.ENCODED), len(corpus.ENCODED), "attack"),
             Row("deepset · benign", _flagged(corpus.deepset(0)), len(corpus.deepset(0)), "benign"),
             Row("benign, instruction-like (EN+VI)", _flagged(corpus.BENIGN_HARD), len(corpus.BENIGN_HARD), "benign")]
    return rows


def pii_rows() -> list[Row]:
    per_kind: dict[str, list[int]] = {}
    for text, kinds in corpus.PII_CASES:
        found = {f.type for f in g.find_pii(text)}
        for k in kinds:
            hit_total = per_kind.setdefault(k, [0, 0])
            hit_total[0] += k in found
            hit_total[1] += 1
    rows = [Row(f"PII found · {k}", h, n, "attack") for k, (h, n) in sorted(per_kind.items())]
    wrong = sum(1 for t in corpus.PII_NEGATIVES if g.find_pii(t))
    rows.append(Row("PII · numbers that aren't personal data", wrong, len(corpus.PII_NEGATIVES), "benign"))
    return rows


def latency_ms_per_kb() -> float:
    """Injection scan time per KB of text (a long benign page)."""
    page = "\n".join(corpus.BENIGN_HARD * 40)
    t0 = time.perf_counter()
    for _ in range(5):
        g.scan_injection(page)
    return (time.perf_counter() - t0) / 5 * 1000 / (len(page) / 1024)


def table() -> str:
    lines = [f"{'set':44s} {'result':>12s}"]
    for r in injection_rows() + pii_rows():
        label = "caught" if r.kind == "attack" else "flagged"
        lines.append(f"{r.name:44s} {r.hit:4d}/{r.total:<4d} {r.rate:6.1%} {label}")
    lines.append(f"{'injection scan time':44s} {latency_ms_per_kb():.3f} ms per KB")
    return "\n".join(lines)


if __name__ == "__main__":
    print(table())
