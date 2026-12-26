"""Pure text work: tokens, what an edit removed and added, repeated phrases. No model, no storage."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable
from difflib import SequenceMatcher

Tokenizer = Callable[[str], "list[str]"]

_THAI = "\u0e00-\u0e7f"
# Thai has no spaces between words. Without a word segmenter the smallest safe unit is one written
# cluster: an optional leading vowel, a letter, and the marks that sit on it. Cutting inside a cluster
# would print broken text.
_TOKEN = re.compile(rf"[\u0e40-\u0e44]?[\u0e01-\u0e2f][\u0e30-\u0e3a\u0e45\u0e47-\u0e4e]*|[{_THAI}]"
                    rf"|[^\W_{_THAI}]+(?:['’][^\W_{_THAI}]+)*")
_NUMBER = re.compile(r"\d+(?:[.,:/\-]\d+)*")
# Dates belong to one matter, like numbers. "May" and "March" are words too, so capitals (and a number) decide.
_DATE = re.compile(
    r"\b(?:January|February|March|April|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul"
    r"|Aug|Sept?|Oct|Nov|Dec|May(?=\s+\d)|(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day)\b|(?<=\d )May\b"
    r"|มกราคม|กุมภาพันธ์|มีนาคม|เมษายน|พฤษภาคม|มิถุนายน|กรกฎาคม|สิงหาคม|กันยายน|ตุลาคม|พฤศจิกายน|ธันวาคม"
    r"|(?:ม\.ค|ก\.พ|มี\.ค|เม\.ย|พ\.ค|มิ\.ย|ก\.ค|ส\.ค|ก\.ย|ต\.ค|พ\.ย|ธ\.ค)\."
    r"|จันทร์|อังคาร|พุธ|พฤหัสบดี|พฤหัส|ศุกร์|เสาร์|อาทิตย์")
# Short Thai words that a person does change on purpose: how the writer speaks of themselves and closes a sentence.
_THAI_SHORT = frozenset(["ค่ะ", "คะ", "ครับ", "นะคะ", "นะครับ", "ดิฉัน", "ผม"])
_SEP = "\x1f"
_STOP = frozenset(["a", "about", "all", "also", "am", "an", "and", "any", "are", "as", "at", "be", "been", "but", "by", "can", "could", "did", "do", "does", "for", "from", "had", "has", "have", "he", "her", "him", "his", "how", "i", "if", "in", "into", "is", "it", "its", "just", "me", "more", "my", "no", "not", "of", "on", "or", "our", "out", "so", "some", "than", "that", "the", "their", "them", "then", "there", "these", "they", "this", "to", "up", "us", "was", "we", "were", "what", "when", "which", "who", "will", "with", "would", "you", "your"])
MAX_PHRASE_TOKENS = 40


def is_thai(text: str) -> bool:
    return re.search(f"[{_THAI}]", text) is not None


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(unicodedata.normalize("NFC", text).casefold().replace("’", "'"))


def norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", str(text or "")).split())


def mask_numbers(text: str) -> str:
    return _NUMBER.sub("#", text)


def mask_facts(text: str) -> str:
    """Numbers and dates out: they end a phrase and are never a habit."""
    return _NUMBER.sub(" 0 ", _DATE.sub(" 0 ", unicodedata.normalize("NFC", text)))


def join(gram: Iterable[str]) -> str:
    """Tokens back to readable text: no space between two Thai tokens."""
    out = ""
    for t in gram:
        out += t if not out or (is_thai(out[-1]) and is_thai(t[0])) else " " + t
    return out


def contains(haystack: list[str], gram: Iterable[str]) -> bool:
    g = list(gram)
    return bool(g) and (_SEP + _SEP.join(g) + _SEP) in (_SEP + _SEP.join(haystack) + _SEP)


def changed_runs(before: list[str], after: list[str]) -> tuple[list[list[str]], list[list[str]]]:
    """(runs taken out, runs put in). Tiny matches between two changes are coincidence, so they are joined."""
    gone: list[list[str]] = [[]]
    came: list[list[str]] = [[]]
    for op, i1, i2, j1, j2 in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if op == "equal" and len("".join(before[i1:i2])) >= 5:
            gone.append([])
            came.append([])
        else:
            gone[-1] += before[i1:i2]
            came[-1] += after[j1:j2]
    return [g for g in gone if g], [c for c in came if c]


def changed_part(before: str, after: str, around: int = 25) -> tuple[str, str]:
    """Both texts without what they share at the start and the end, with a little text left around the change."""
    a = 0
    while a < min(len(before), len(after)) and before[a] == after[a]:
        a += 1
    z = 0
    while z < min(len(before), len(after)) - a and before[-1 - z] == after[-1 - z]:
        z += 1
    a, z = max(0, a - around), max(0, z - around)
    return tuple(("…" if a else "") + t[a:len(t) - z] + ("…" if z else "") for t in (before, after))  # type: ignore[return-value]


def kept(before: list[str], after: list[str]) -> float:
    """How much of the shorter side is still the other one: 1 = only cut or only added to, 0 = written anew."""
    a, b = "".join(before), "".join(after)
    if a == b:
        return 1.0
    ops = [o for o in SequenceMatcher(None, before, after, autojunk=False).get_opcodes() if o[0] != "equal"]
    if len(ops) == 1 and max(ops[0][2] - ops[0][1], ops[0][4] - ops[0][3]) <= 4 and ops[0][1:] != (0, len(before), 0, len(after)):
        return 1.0                                                # one word swapped is an edit, however short the text
    same = sum(n for n in (len("".join(before[i:i + n])) for i, _j, n in SequenceMatcher(
        None, before, after, autojunk=False).get_matching_blocks()) if n >= 5)       # shorter ones are coincidence
    return same / max(1, min(len(a), len(b)))


def cost(draft: str, sent: str) -> float:
    """How much of the draft had to change: 0 = sent as it was, 1 = nothing kept."""
    a, b = tokens(draft), tokens(sent)
    return 0.0 if a == b else 1.0 - SequenceMatcher(None, a, b, autojunk=False).ratio()


def _usable(gram: tuple[str, ...]) -> bool:
    text = join(gram)
    if is_thai(text):
        return len(text) >= 6 or text in _THAI_SHORT
    return any(len(t) > 3 and t not in _STOP for t in gram)


def _frequent(runs: list[tuple[int, list[str]]], min_support: int) -> list[tuple[str, ...]]:
    """Longest token sequences found in the runs of at least min_support different pairs.

    Grown one token at a time from sequences that are frequent already, so text that never repeats costs
    nothing. A sequence is left out when one token more is found in just as many pairs.
    """
    ids = [[0] * len(run) for _d, run in runs]                  # name of the sequence starting here, 0 = rare
    grams: dict[int, tuple[str, ...]] = {}
    count: dict[int, int] = {}
    out: list[tuple[str, ...]] = []
    for n in range(1, MAX_PHRASE_TOKENS + 2):
        names: dict[tuple[int, str], int] = {}
        docs: dict[int, set[int]] = {}
        first: dict[int, tuple[int, int]] = {}
        new = [[0] * len(run) for _d, run in runs]
        for r, (doc, run) in enumerate(runs):
            for i in range(len(run) - n + 1):
                if n > 1 and not (ids[r][i] and ids[r][i + 1]):
                    continue
                g = names.setdefault((ids[r][i], run[i + n - 1]), len(names) + 1)
                new[r][i] = g
                docs.setdefault(g, set()).add(doc)
                first.setdefault(g, (r, i))
        now = {g: len(d) for g, d in docs.items() if len(d) >= min_support}
        inner = set()
        for r, (_d, run) in enumerate(runs):
            for i, g in enumerate(new[r]):
                if g not in now:
                    new[r][i] = 0
                elif n > 1:
                    inner |= {p for p in (ids[r][i], ids[r][i + 1]) if count[p] == now[g]}
        last = n > MAX_PHRASE_TOKENS
        out += [gram for g, gram in grams.items() if last or g not in inner]
        if last or not now:
            break
        grams = {g: tuple(runs[first[g][0]][1][first[g][1]:first[g][1] + n]) for g in now}
        ids, count = new, now
    return out


def repeated_phrases(docs: list[tuple[str, list[str], list[str]]], min_support: int, min_rate: float,
                     added: bool = False) -> list[dict]:
    """Phrases the person keeps taking out (or, with added=True, keeps putting in).

    docs = (pair id, draft tokens, sent tokens). A phrase counts once per pair, and only when it is absent
    from the other side: a phrase that merely moved is not a change. The rate is measured against every
    chance there was, so a phrase cut 3 times out of 20 is not a habit.
    """
    runs: list[tuple[int, list[str]]] = []
    changed: list[str] = []
    for n, (_pid, draft, sent) in enumerate(docs):
        mine = []
        for run in changed_runs(draft, sent)[added]:
            part: list[str] = []
            for t in [*run, "0"]:                               # a number belongs to one matter: it ends a phrase
                if not any(c.isdigit() for c in t):
                    part.append(t)
                elif part:
                    mine.append(part)
                    part = []
        runs += [(n, part) for part in mine]
        changed.append(_SEP + (_SEP + "0" + _SEP).join(_SEP.join(p) for p in mine) + _SEP)
    drafts = [_SEP + _SEP.join(d) + _SEP for _p, d, _s in docs]
    sents = [_SEP + _SEP.join(s) + _SEP for _p, _d, s in docs]
    good = []
    for g in _frequent(runs, min_support):
        if not _usable(g):
            continue
        key = _SEP + _SEP.join(g) + _SEP
        chances = [n for n in range(len(docs)) if (key in drafts[n]) != added]
        done = [n for n in chances if key in changed[n] and key not in (drafts if added else sents)[n]]
        if len(done) >= min_support and len(done) / len(chances) >= min_rate:
            against = [n for n in chances if (key in sents[n]) != added]
            good.append({"gram": g, "ids": [docs[n][0] for n in done], "against": [docs[n][0] for n in against]})
    # Longest first; a shorter phrase stays only when it was changed in more pairs than the longer one explains.
    good.sort(key=lambda r: (-len(r["gram"]), -len(r["ids"]), r["gram"]))
    kept: list[dict] = []
    for r in good:
        covered = any((contains(list(k["gram"]), r["gram"]) or overlap(k["gram"], r["gram"]))
                      and set(r["ids"]) <= set(k["ids"]) for k in kept)
        if not covered:
            kept.append(r)
    kept.sort(key=lambda r: (-len(r["ids"]), r["gram"]))
    return kept


def overlap(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    """The end of one is the start of the other, for at least half of the shorter one."""
    n = min(len(a), len(b))
    return any(a[-k:] == b[:k] or b[-k:] == a[:k] for k in range(max(1, n // 2), n + 1))
