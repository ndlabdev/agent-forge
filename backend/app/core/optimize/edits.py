"""Apply an optimizer's edit list to a system prompt, with the guards that
keep a candidate honest: edits must anchor on text that really is in the
prompt, may not copy case content into it, and may not bloat it."""

from __future__ import annotations

import re
from typing import Any

LEAK_WORDS = 8          # this many consecutive words shared with a case = copied
_MAX_EDITS = 12
_WORD = re.compile(r"\w+", re.U)


def max_prompt_chars(base: str) -> int:
    """A candidate may grow the prompt by 60% or 2,000 characters, whichever
    is more (a longer prompt costs on every run), within the agent limit."""
    return min(50_000, max(int(len(base) * 1.6), len(base) + 2_000))


def shingles(text: str, n: int = LEAK_WORDS) -> set[tuple[str, ...]]:
    words = _WORD.findall((text or "").lower())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def _copied(new: str, case_shingles: set, base_shingles: set) -> bool:
    # Wording already in the prompt (e.g. a rule quoted back) isn't a copy.
    return bool((shingles(new) - base_shingles) & case_shingles)


def apply_edits(
    base: str, edits: list[Any], case_shingles: set,
) -> tuple[str, list[dict], list[dict]]:
    """→ (prompt, applied edits, dropped edits with the reason)."""
    prompt = base
    base_shingles = shingles(base)
    applied: list[dict] = []
    dropped: list[dict] = []
    for raw in (edits or [])[:_MAX_EDITS]:
        if not isinstance(raw, dict):
            continue
        op = str(raw.get("op") or "").strip().lower()
        old = str(raw.get("old") or "")
        after = str(raw.get("after") or "")
        new = str(raw.get("new") or "")
        edit = {"op": op, "old": old or None, "after": after or None, "new": new or None,
                "why": str(raw.get("why") or "")[:300],
                "causes": [c for c in raw.get("causes") or [] if isinstance(c, int)][:4]}

        def drop(reason: str) -> None:
            dropped.append({**edit, "reason": reason})

        if op not in ("replace", "remove", "add"):
            drop("unknown operation")
            continue
        if op in ("replace", "add") and not new.strip():
            drop("no new text")
            continue
        if new and _copied(new, case_shingles, base_shingles):
            drop("copies text from a test case")
            continue
        if op in ("replace", "remove"):
            if not old.strip() or prompt.count(old) != 1:
                drop("text to change not found in the prompt")
                continue
            prompt = prompt.replace(old, new if op == "replace" else "", 1)
        else:  # add
            if after.strip():
                if prompt.count(after) != 1:
                    drop("anchor text not found in the prompt")
                    continue
                at = prompt.index(after) + len(after)
                prompt = f"{prompt[:at]}\n{new.strip()}{prompt[at:]}"
            else:
                prompt = f"{prompt.rstrip()}\n\n{new.strip()}"
        applied.append(edit)
    prompt = re.sub(r"\n{3,}", "\n\n", prompt).strip()
    return prompt, applied, dropped


def case_corpus(texts: list[str]) -> set:
    """Shingles of everything a candidate must not copy: tasks, earlier and
    replayed answers, expected values. Not rubrics or user comments — those
    state requirements, which a prompt may legitimately spell out."""
    out: set = set()
    for t in texts:
        out |= shingles(t)
    return out
