"""Which past edits may the next draft see? Three questions, answered from the rows you hand in. Nothing is stored.

  own()               the edits made for this same recipient, and nobody else's
  examples()          the newest texts sent to this one recipient, numbers masked
  one_recipients()    does a rule for everybody repeat something only one recipient's texts hold?

In doubt the answer is the careful one: no row, no example, "yes, it belongs to one recipient"."""
from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Callable, Iterable
from datetime import date, datetime, timezone
from typing import Any

Recipient = str | int | uuid.UUID | None

# Values that systems write when they do not know the recipient. Treating one as a real recipient would pool
# the text of everybody unknown. Compared without spaces and signs: "N/A", "<none>" and "no name" are all here.
_NO_RECIPIENT = frozenset([
    "na", "nan", "nat", "nil", "none", "null", "unknown", "undefined", "unspecified", "missing", "notset", "notfound",
    "notavailable", "notapplicable", "notspecified", "notprovided", "noname", "norecipient", "noemail", "noaddress",
    "anonymous", "nobody", "tbd", "empty", "blank", "default", "false", "true", "guest", "someone", "everyone",
    "everybody", "all", "customer", "client", "recipient", "unknowncustomer", "unknownclient", "unknownrecipient",
    "unknownsender", "undisclosedrecipients", "ไม่ทราบ", "ไม่ทราบชื่อ", "ไม่ระบุ", "ไม่ระบุชื่อ", "ไม่มี", "ไม่มีชื่อ",
    "ไม่มีข้อมูล", "ไม่มีอีเมล", "ลูกค้า", "ทุกคน"])
# The same in front of the @, where fewer words are safe to refuse: "na@" or "guest@" can be a real mailbox.
_NO_MAILBOX = frozenset(["none", "null", "nil", "unknown", "undefined", "missing", "noname", "noemail",
                         "anonymous", "nobody"])
# Senders that write for everybody: their mails belong to many different people.
_ROBOT = re.compile(r"(?:.*[._+-])?(?:no[-_.]?reply|do[-_.]?not[-_.]?reply|mailer-daemon|postmaster|bounces?|notifications?)"
                    r"(?:[._+-].*)?", re.IGNORECASE)
_ADDRESS = re.compile(r"[^\s<>,;:\"()\[\]\\@]+@[^\s<>,;:\"()\[\]\\@]+")
_LINK = re.compile(r"\S+@\S+|https?://\S+|www\.\S+", re.IGNORECASE)
_WORD = re.compile(r"[^\W\d_]+")
_NUMBER = re.compile(r"\d+(?:[.,:/\-]\d+)*")
COPY_CHARS = 14             # a shared rule may not repeat this many characters found with one recipient only
MIN_EXAMPLE, MAX_EXAMPLE = 20, 300      # characters: a shorter text shows nothing about how the person writes


def own(rows: Iterable[tuple[Recipient, str, str, Any]], recipients: Iterable[Recipient]) -> list:
    """rows = (recipient, draft, text that was sent, anything) → the `anything` of the rows that belong to one of
    `recipients` (all the keys one person or company is stored under), in the order given."""
    mine = {recipient_key(r) for r in recipients} - {None}
    return [x for who, draft, sent, x in rows if str(draft or "").strip() and str(sent or "").strip() and recipient_key(who) in mine]


def examples(rows: Iterable[tuple[Recipient, str, str | date | None]], recipients: Iterable[Recipient], limit: int,
             usable: Callable[[str], bool] = lambda sent: True) -> list[str]:
    """rows = (recipient, a text the person sent unchanged, when) → the newest different texts sent to `recipients`,
    each on one line. usable(text) = your own last word on a text."""
    mine, texts = {recipient_key(r) for r in recipients} - {None}, []
    for who, sent, at in rows:
        line = " / ".join(ln.strip() for ln in str(sent or "").splitlines() if ln.strip())
        if line and recipient_key(who) in mine:
            texts.append((_utc(at) if at else _now(), line.encode("utf-8", "replace").decode(), sent))
    seen: set[str] = set()
    out: list[str] = []
    for _at, line, sent in reversed(sorted(texts, key=lambda t: t[0])):
        shown = mask_numbers(line)
        if len(seen) >= limit:
            break
        if len(shown) >= MIN_EXAMPLE and shown not in seen and usable(sent):
            seen.add(shown)
            short = mask_numbers(_norm(line))
            short = short if len(short) <= MAX_EXAMPLE else short[:MAX_EXAMPLE - 1] + "…"
            if short not in out:
                out.append(short)
    return out


def one_recipients(rule: str, rows: Iterable[tuple[Recipient, str, str]], learned_from: Iterable[Recipient],
                   names: Callable[[str], Iterable[str]] | None = None) -> bool:
    """May this rule NOT go to everybody? rows = (recipient, draft, text sent), a thrown-away draft too: it names its
    recipient as well. Yes when fewer than two known recipients taught it, or when it holds copied text, an address or
    a possible name found with one recipient only. names(text) = the words of a text that may be a name, for Thai (no
    capitals to know a name by) and names in small letters. Leave everyday words out."""
    if len({recipient_key(r) for r in learned_from} - {None}) < 2:
        return True
    texts = [(recipient_key(who), [t.encode("utf-8", "replace").decode() for t in (str(draft or ""), str(sent or "")) if t.strip()])
             for who, draft, sent in rows]
    seen = _Seen((who, "%s\n%s" % (ts[0], ts[-1])) for who, ts in texts if ts)
    return seen.private(rule) or (names is not None and seen.lone(names(rule)))


def mask_numbers(text: str) -> str:
    return _NUMBER.sub("#", text)


def recipient_key(recipient: Recipient) -> str | None:
    """One spelling per recipient. None = unknown. Use a stable id (an address, an account number), not a name.

    In doubt the answer is None: that costs some learning, a wrong key shows one person's text to another.
    """
    if isinstance(recipient, bool) or not isinstance(recipient, (str, int, uuid.UUID)):
        return None                                               # a list, a dict, NaN, bytes: not one recipient
    key = _plain(str(recipient))
    if "@" in key:
        return None if any(unicodedata.category(c) == "Cs" for c in key) else _mailbox(key)
    if key.endswith("<>") or any(unicodedata.category(c) == "Cs" for c in key):
        return None
    key = key.strip("<> ")
    bare = "".join(c for c in key.casefold() if unicodedata.category(c)[0] in "LMN")
    if not bare or bare in _NO_RECIPIENT or re.fullmatch(r"-\d+|0+", key) or re.search(r"[,;<>]", key):
        return None
    return key                                                    # ids can differ by capitals alone


def _mailbox(key: str) -> str | None:
    """'Ann <ann@x>', 'mailto:ann@x' and 'ANN@x' are all ann@x. Several addresses or a robot = nobody."""
    name, addr = "", key
    if key.endswith(">") and "<" in key:
        name, addr = key[:-1].rsplit("<", 1)
    if addr[:7].casefold() == "mailto:":
        addr = addr[7:].partition("?")[0]
    addr, name = (_plain(t.lower()).strip(" '\"").rstrip(" '\".") for t in (addr, name))      # casefold() makes ß and ss one
    local = addr.partition("@")[0]
    if not _ADDRESS.fullmatch(addr) or ("@" in name and name != addr) or _ROBOT.fullmatch(local) \
            or "".join(c for c in local if c.isalnum()) in _NO_MAILBOX:
        return None
    return addr


def _plain(text: str) -> str:
    """One way to write the same characters; signs that nobody can see go out."""
    text = unicodedata.normalize("NFKC", text)
    return " ".join(unicodedata.normalize("NFKC", "".join(c for c in text if unicodedata.category(c) != "Cf")).split())


class _Seen:
    """Which recipient's texts hold what. """

    def __init__(self, rows: Iterable[tuple[str | None, str]]) -> None:
        parts: dict[str | None, list[str]] = {}
        for rec, text in rows:
            parts.setdefault(rec, []).append(_norm(_visible(text)))
        where = {rec: "\n".join(ts) for rec, ts in parts.items()}
        self.recipients = [rec.casefold() for rec in where if rec and len(rec) >= 3]
        boxes = [rec.partition("@")[0] for rec in where if rec and "@" in rec]
        self.boxes = [b for b in boxes if len(b) >= 4 and not b.isalpha()]        # "ann.lee"; plain words: see private()
        self.texts = {rec: t.casefold() for rec, t in where.items()}
        self.forms: dict[str, dict[str | None, set[str]]] = {}                    # word -> recipient -> ways it is written
        for rec, t in where.items():
            for v in set(_WORD.findall(_LINK.sub(" ", t))):
                self.forms.setdefault(v.casefold(), {}).setdefault(rec, set()).add(v)
        self.inside: dict[str, set[str | None]] = {}                              # word of an address -> recipients
        for rec in where:
            for w in _WORD.findall(rec) if rec and "@" in rec else []:
                if len(w) >= 4:
                    self.inside.setdefault(w, set()).add(rec)

    def lone(self, words: Iterable[str]) -> bool:
        """Is one of these words found with one recipient only?"""
        for w in {_visible(w).strip().casefold() for w in words}:
            found = {rec for rec, t in self.texts.items() if w and w in t}
            if found and len(found - {None}) < 2:
                return True
        return False

    def private(self, words: str) -> bool:
        low = _visible(words).casefold()
        if any(rec in low for rec in self.recipients) or any(b in low for b in self.boxes):
            return True

        def one(found: set[str | None]) -> bool:
            return bool(found) and len(found - {None}) < 2
        for i in range(len(low) - COPY_CHARS + 1):
            found: set[str | None] = set()
            for rec, t in self.texts.items():
                if low[i:i + COPY_CHARS] in t:
                    found.add(rec)
                    if len(found - {None}) > 1:
                        break
            if one(found):
                return True
        # a word that the texts only ever write with a capital is most likely a name, and so is a word of the address
        for w in {w.casefold() for w in _WORD.findall(words)}:
            forms = self.forms.get(w, {})
            owners = self.inside.get(w, set())
            if owners and one(owners | set(forms)):
                return True
            if one(set(forms)) and all(v[0].isupper() for vs in forms.values() for v in vs):
                return True
        return False


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def _visible(text: str) -> str:
    """Without the signs that nobody can see: they could hide a copied sentence from a check."""
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def _utc(at: str | date) -> str:
    """One form for every time. Python 3.10 reads fewer forms than databases write, such as "10:59:43.86+00"."""
    if not isinstance(at, (str, date)):
        raise TypeError("at is a text such as 2026-07-10T10:59, a date or a datetime")
    if not isinstance(at, datetime):
        at = str(at)
        m = re.fullmatch(r"(\d{4}-\d\d-\d\d[T ]\d\d:\d\d)(:\d\d)?(?:[.,](\d+))?\s*(?:([+-]\d\d)(?::?(\d\d))?|[Zz])?",
                         at.strip())
        if m:
            zone = f"{m[4]}:{m[5] or '00'}" if m[4] else "+00:00"
            at = f"{m[1]}{m[2] or ':00'}.{(m[3] or '0')[:6]:0<6}{zone}"
        at = datetime.fromisoformat(at)
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat(
        timespec="microseconds")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")
