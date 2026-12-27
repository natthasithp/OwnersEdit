"""All texts, names and addresses here are made up."""
import random
import unicodedata
from datetime import date, datetime, timezone

import pytest

from ownersedit import examples, mask_numbers, one_recipients, own, recipient_key

ANN, BO = "ann@kite.test", "bo@choir.test"
LONG = "The blue kite is ready for the garden"


# ---- who is one recipient ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("same", ["ann@kite.test", "ANN@Kite.test", "Ann Lee <ann@kite.test>", '"Lee, Ann" <Ann@kite.test>',
                                  "<ann@kite.test>", "mailto:ann@kite.test?subject=hi", "'ann@kite.test'",
                                  "'ann@kite.test' <ann@kite.test>", "ann@kite.test.", "ann\u200b@kite.test"])
def test_one_mailbox_has_one_key_however_it_is_written(same):
    """Two spellings would count as two people, and a habit with one person would pass as a rule for everybody."""
    assert recipient_key(same) == ANN
    assert own([(same, "a", "b", 1)], [ANN]) == own([(ANN, "a", "b", 1)], [same]) == [1]
    assert one_recipients("Be brief", [], [ANN, same])


@pytest.mark.parametrize("nobody", [
    None, "", "  ", "unknown", "N/A", "None", "ไม่ระบุ", "ลูกค้า", "--", "N.A.", "<unknown>",
    "ann@kite.test, bo@drum.test", "ann@kite.test;bo@drum.test", '"ann@kite.test" <bo@drum.test>', "ann@kite.test\nbcc: bo@drum.test",
    "noreply@kite.test", "No-Reply@kite.test", "do_not_reply@kite.test", "shop+bounces@kite.test", "mailer-daemon@kite.test",
    "notifications@kite.test", "unknown@unknown", "none@none.test", "@kite.test", "ann@", "ann@@kite.test", "a b@kite.test",
    ["ann@kite.test"], {"email": None}, ("ann", "bo"), b"ann", True, 1.5, float("nan"), object(), 0, -1, "0", "-1", "000",
    "Ann <>", "U1, U2", "U1;U2", "not available", "Unknown customer", "undisclosed-recipients:;", "false"])
def test_nobody_never_gets_or_gives_a_text(nobody):
    assert recipient_key(nobody) is None
    assert own([(nobody, "a", "b", 1), (ANN, "a", "b", 2)], [nobody]) == []
    assert own([(nobody, "a", "b", 1)], [ANN]) == []
    assert examples([(nobody, LONG, None)], [nobody], 3) == [] == examples([(nobody, LONG, None)], [ANN], 3)
    assert one_recipients("Be brief", [], [ANN, nobody])


def test_real_recipients_keep_their_own_key():
    for a, b in [("o'brien@kite.test", "brien@kite.test"), ("ann+a@kite.test", "ann+b@kite.test"), ("U-aB", "U-Ab"),
                 ("12", "120"), ("reply.ann@kite.test", "ann@kite.test"), ("na@kite.test", "guest@kite.test"),
                 ("ann@faß.test", "ann@fass.test")]:
        assert None not in (recipient_key(a), recipient_key(b)) and recipient_key(a) != recipient_key(b)
    assert recipient_key(12) == "12" and recipient_key("สมใจ") == "สมใจ" and recipient_key("<C001>") == "C001"
    assert recipient_key("\udc80a") is None is recipient_key("\udc80@kite.test")


def test_a_key_is_its_own_key():
    """Keys are stored by callers and made again: a changed key would lose or mix rows."""
    def plain(c):                                               # one that no step ever changes; most of Unicode
        return unicodedata.category(c) in ("Cn", "Co", "Lo") and unicodedata.normalize("NFKC", c) == c == c.casefold()
    for c in (c for c in map(chr, range(0x110000)) if not plain(c)):
        for raw in (f"a{c}b", f"{c}b@kite.test", f"b@kite{c}"):
            key = recipient_key(raw)
            assert key is None or recipient_key(key) == key, hex(ord(c))
    rng = random.Random(9)
    for _ in range(20000):
        key = recipient_key("".join(rng.choice("ab@.'\" <>:;-ßİ\u200b") for _ in range(rng.randint(1, 9))))
        assert key is None or recipient_key(key) == key


# ---- own edits ---------------------------------------------------------------------------------------------------
def test_own_keeps_the_order_and_joins_all_keys_of_one_customer():
    rows = [(ANN, "a", "b", 1), (BO, "a", "b", 2), ("C7", "a", "b", 3), (ANN, "", "b", 4), (ANN, "a", " \n", 5), (ANN, None, "b", 6), ("Ann <ann@kite.test>", "a", "b", 7)]
    assert own(rows, [ANN, "C7"]) == [1, 3, 7]
    assert own(rows, ["c7"]) == [] == own(rows, [])


# ---- examples ----------------------------------------------------------------------------------------------------
def test_examples_newest_first_masked_and_only_their_own():
    rows = [(ANN, f"{LONG}, 500 today.\n\n See you", "2026-01-01"), (BO, "Choir secret words for Bo alone", "2026-01-09"),
            (ANN, "Lanterns arrive by boat at 10:30", datetime(2026, 1, 3, tzinfo=timezone.utc)), (ANN, "Short", "2026-01-05"),
            (ANN, "Lanterns arrive by boat at 11:45", "2026-01-02")]
    assert examples(rows, [ANN], 5) == ["Lanterns arrive by boat at #", f"{LONG}, # today. / See you"]
    assert examples(rows, [ANN], 1) == ["Lanterns arrive by boat at #"] and examples(rows, [ANN], 0) == []
    assert examples(rows, [ANN], 5, usable=lambda sent: "boat" not in sent) == [f"{LONG}, # today. / See you"]


def test_a_long_example_is_cut():
    (shown,) = examples([(ANN, "kite " * 200, date(2026, 1, 1))], [ANN], 1)
    assert len(shown) == 300 and shown.endswith("…")


@pytest.mark.parametrize("newer", ["2026-07-10 10:59:43.86+00", "2026-07-10T10:59:43.860000Z", "2026-07-10 17:59:43.86+07",
                                   "2026-07-10T17:59:43.86+0700", "2026-07-10 10:59", None])
def test_times_as_databases_write_them(newer):
    rows = [(ANN, "The newer text about the lanterns", newer), (ANN, "The older text about the lanterns", "2026-07-10T10:58:00+00:00")]
    assert examples(rows, [ANN], 1) == ["The newer text about the lanterns"]


def test_a_wrong_time_raises():
    with pytest.raises(TypeError):
        examples([(ANN, LONG, 5)], [ANN], 1)
    with pytest.raises(ValueError):
        examples([(ANN, LONG, "yesterday")], [ANN], 1)


def test_mask_numbers():
    assert mask_numbers("5,400.50 on 7/12/2026, ๕๐๐ and v2") == "# on #, # and v#"


# ---- a rule for everybody ----------------------------------------------------------------------------------------
def private(rule, rows, **kw):
    return one_recipients(rule, rows, [ANN, BO], **kw)


def test_two_known_recipients_must_have_taught_it():
    assert not one_recipients("Be brief", [], [ANN, BO])
    assert one_recipients("Be brief", [], [ANN]) and one_recipients("Be brief", [], [])


def test_copied_text_of_one_recipient():
    rows = [(ANN, "x", "Deliver to the silver river depot please"), (ANN, "keep the answer short and clear", "x"), (BO, "x", "keep the answer short and clear"),
            (ANN, "The golden harbour offer stands", "")]             # thrown away: only the draft is there
    assert private("Always name the silver river depot", rows) and private("Mention the golden harbour offer", rows)
    assert not private("Keep the answer short and clear", rows)
    assert private("si\u200blver ri\u200bver de\u200bpot", rows)      # signs nobody can see hide nothing
    assert private("Always name the silver river depot", [(None, "x", "Deliver to the silver river depot please")])


@pytest.mark.parametrize("rule", ["Marisol gets the first greeting", 'Open with "Marisol" as greeting', "Offer help to (Marisol) first",
                                  "Always greet marisol first"])
def test_a_name_known_by_its_capital(rule):
    rows = [(ANN, "Marisol waits.", "Marisol waits for you."), (BO, "Kites", "Kites fly")]
    assert private(rule, rows) and not private("Offer help first", rows)


@pytest.mark.parametrize("rule", ["Greet marisol first", "Greet Marisol first", "Name quillfeather in the subject"])
def test_an_address_in_the_text_does_not_hide_a_name(rule):
    who = "marisol@quillfeather.test"
    rows = [(who, "Dear Marisol, write to marisol@quillfeather.test. Contact us.", "Marisol, marisol@quillfeather.test. Contact us."),
            ("contact@drum.test", "Contact us at noon", "Contact us"), ("bo_k7@drum.test", "Hi there", "Hi")]
    assert private(rule, rows) and private("Greet bo_k7 first", rows) and not private("Leave out contact us", rows)


def test_your_own_finder_of_names():
    def split(text):
        return text.replace("เกาะว่าว", " เกาะว่าว ").split()
    rows = [("ann@kite.example", "ส่งของวันนี้", "ส่งของวันนี้ที่เกาะว่าว"), ("ann@kite.example", "send it today", "send it to sandytown today"),
            ("bo@choir.example", "ส่งของวันนี้", "ส่งของวันนี้ที่ท่าเรือ"), ("bo@choir.example", "send it today", "send it now")]
    for name in ("ไปเกาะว่าว", "Go to Sandytown"):
        assert private(name, rows, names=split) and not private(name, rows)
    for fine in ("ส่งของวันนี้", "send it", "unheard of"):
        assert not private(fine, rows, names=split)
    assert not private("Go to Sandytown", [*rows, ("cy@drum.example", "x", "sandytown")], names=split)      # two recipients: no longer one's own

    def broken(_text):
        raise RuntimeError
    with pytest.raises(RuntimeError):                                 # never a quiet "it may go to everybody"
        private("ส่งของวันนี้", rows, names=broken)


def test_half_characters_of_broken_mail_do_not_stop_it():
    assert not private("Be brief", [(ANN, "a \udc80 b", "a c!")])
    assert examples([(ANN, LONG + " \udc80", None)], [ANN], 1) == [LONG + " ?"]
