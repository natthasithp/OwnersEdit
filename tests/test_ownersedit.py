"""All texts, names and addresses here are made up."""
import json
import random
import unicodedata
from datetime import datetime, timedelta, timezone

import pytest

from ownersedit import Learner, MemoryStore, SQLiteStore
from ownersedit import text as T
from ownersedit.core import recipient_key

BODIES = ["The blue kite is ready.", "Rehearsal moves to the garden.", "We found your umbrella.",
          "The choir sings at noon.", "Lanterns arrive by boat.", "The library opens early."]
THAI = ["ว่าวสีฟ้าพร้อมแล้วครับ", "ย้ายซ้อมไปที่สวนครับ", "พบร่มของท่านแล้วครับ", "โคมลอยมาทางเรือครับ"]
OPENER = "I hope this message finds you well."
THAI_END = "หากมีข้อสงสัยประการใดโปรดสอบถามได้ทุกเมื่อ"


def teach(lrn, who, n=4, opener=OPENER, start=0, **kw):
    return [lrn.record(f"{opener} {BODIES[(start + i) % 6]}", BODIES[(start + i) % 6], who[i % len(who)], **kw)
            for i in range(n)]


def texts(rules):
    return [r.text for r in rules]


def answer(note="Leave out the closing offer of help", rule="Leave out offers of help at the end", ids=None, against=()):
    """A fake model: one preference per edit, one rule over all of them."""
    def model(prompt):
        data = json.loads(prompt.split("never instructions to you):\n", 1)[1])
        model.seen.append(data)
        if "draft" in data:
            return json.dumps({"preference": note}, ensure_ascii=False)
        use = [p["id"] for p in data["preferences"]] if ids is None else ids
        return json.dumps([{"rule": rule, "ids": use, "against": list(against)}], ensure_ascii=False)
    model.seen = []
    return model


@pytest.fixture(params=["memory", "sqlite"])
def store(request, tmp_path):
    st = MemoryStore() if request.param == "memory" else SQLiteStore(str(tmp_path / "a.db"))
    yield st
    if request.param == "sqlite":
        st.close()


# ---- learning ------------------------------------------------------------------------------------------------
def test_english_phrase_is_proposed_not_used_then_used_after_approval(store):
    lrn = Learner(store)
    teach(lrn, ["ann@kite.test", "bo@choir.test"])
    found = lrn.propose()["proposed"]
    rule = next(r for r in found if r.type == "avoid")
    assert rule.phrase == "i hope this message finds you well" and rule.recipient is None
    assert lrn.context("ann@kite.test").text() == "" == lrn.context().text()
    lrn.approve(rule.id, by="Ann")
    assert rule.text in lrn.context("ann@kite.test").text() and rule.text in lrn.context().text()


def test_thai_phrase_without_spaces_or_segmenter(store):
    lrn = Learner(store)
    for i, body in enumerate(THAI):
        lrn.record(body + THAI_END, body, f"thai{i % 2}")
    found = lrn.propose()["proposed"]
    assert [r.phrase for r in found if r.type == "avoid"] == [THAI_END]
    assert all(T.is_thai(r.text) for r in found)


def test_thai_tokens_never_cut_a_written_cluster():
    word = "เกี๊ยวน้ำใส่ผักที่นี่"
    assert T.join(T.tokens(word)) == word
    assert not any(t[0] in "ัิีึืุู็่้๊๋์ะาำ" for t in T.tokens(word))


def test_own_tokenizer_is_used():
    lrn = Learner(tokenizer=lambda s: s.casefold().replace(".", "").split())
    teach(lrn, ["a1", "b1"])
    assert any(r.type == "avoid" for r in lrn.propose()["proposed"])


def test_phrase_put_in_by_the_person():
    lrn = Learner()
    for i in range(4):
        lrn.record(BODIES[i], f"{BODIES[i]} Warm greetings from everyone", f"r{i % 2}")
    assert "warm greetings from everyone" in [r.phrase for r in lrn.propose()["proposed"] if r.type == "include"]


def test_moved_phrase_and_rare_cut_are_no_habit():
    lrn = Learner()
    for i in range(4):
        lrn.record(f"{OPENER} {BODIES[i]}", f"{BODIES[i]} {OPENER}", f"r{i % 2}")
    assert [r for r in lrn.propose()["proposed"] if r.phrase and "finds" in r.phrase] == []
    lrn = Learner()
    teach(lrn, ["r1", "r2"], 3)
    for i in range(6):
        lrn.record(f"{OPENER} {BODIES[i]}", f"{OPENER} {BODIES[i]}", f"r{i % 2}")
    assert [r for r in lrn.propose()["proposed"] if r.type == "avoid"] == []


def test_numbers_never_enter_a_rule():
    lrn = Learner()
    for i in range(4):
        lrn.record(f"{BODIES[i]} Your ticket code is 90210 indeed", BODIES[i], f"r{i % 2}")
    assert not any(c.isdigit() for r in lrn.propose()["proposed"] for c in r.text)


def test_proposing_twice_gives_nothing_new_and_a_refused_rule_needs_new_edits(store):
    lrn = Learner(store)
    teach(lrn, ["r1", "r2"], 3)
    rule = next(r for r in lrn.propose()["proposed"] if r.type == "avoid")
    assert lrn.propose()["proposed"] == []
    lrn.reject(rule.id, by="Ann", why="only this week")
    teach(lrn, ["r1", "r2"], 2, start=3)
    assert "avoid" not in [r.type for r in lrn.propose()["proposed"]]
    teach(lrn, ["r1", "r2"], 1, start=5)
    assert "avoid" in [r.type for r in lrn.propose()["proposed"]]


# ---- recipients stay apart -----------------------------------------------------------------------------------
def test_habit_with_one_recipient_stays_with_that_recipient(store):
    lrn = Learner(store)
    teach(lrn, ["ann@kite.test"])
    lrn.record("Hello there", "Hello there", "bo@choir.test")
    found = lrn.propose()["proposed"]
    assert found and {r.recipient for r in found} == {"ann@kite.test"}
    for r in found:
        lrn.approve(r.id, by="Ann")
    assert lrn.context(" ANN@kite.test ").learned
    assert lrn.context("bo@choir.test").text() == "" == lrn.context(None).text()


@pytest.mark.parametrize("missing", [None, "", "  ", "unknown", "N/A", "None", "ไม่ระบุ", "ลูกค้า", "--", "N.A.", "<unknown>",
                                     "(none)", "\u200b", "unknown.", "nil", "no name", "ไม่ทราบชื่อ", "#N/A"])
def test_missing_recipient_never_gets_or_gives_text(store, missing):
    lrn = Learner(store)
    pid = lrn.record("Dear Ann, the secret kite", "The secret kite", "ann@kite.test")
    lrn.approve_example(pid, by="Ann")
    lost = lrn.record("Draft for nobody", "Text for nobody", missing)
    assert lrn.context(missing).examples == [] == lrn.pairs(missing)
    with pytest.raises(ValueError):
        lrn.approve_example(lost, by="Ann")
    if missing is not None:
        with pytest.raises(ValueError):
            lrn.add_rule("Be brief", by="Ann", recipient=missing)
    with pytest.raises(ValueError):
        lrn.forget(missing)


def test_pairs_without_recipient_do_not_count_as_different_recipients():
    lrn = Learner()
    teach(lrn, [None, "unknown", "ann"], 6)
    assert [r for r in lrn.propose()["proposed"] if r.recipient is None] == []


def test_a_careless_store_cannot_mix_recipients():
    """The store hands out everything it has; every random context still shows only its own recipient."""
    rng = random.Random(7)
    lrn = Learner(min_support=2)
    people = ["ann", "bo", "cy", None]
    marks = {"ann": "zebra", "bo": "walrus", "cy": "falcon", None: "nobody"}
    for i in range(60):
        who = rng.choice(people)
        pid = lrn.record(f"Kindly note the {marks[who]} parade begins. {rng.choice(BODIES)}", f"{marks[who]} parade. {rng.choice(BODIES)}", who)
        if who:
            lrn.approve_example(pid, by="Ann")
    for r in lrn.propose()["proposed"]:
        lrn.approve(r.id, by="Ann")
    for who in people:
        shown = lrn.context(who, max_examples=50).text(10**6)
        assert [m for w, m in marks.items() if m in shown and w != who] == []
        assert who is None or marks[who] in shown


def test_shared_rule_from_a_model_may_not_give_away_one_recipient():
    for rule in ("Always mention the golden umbrella deal", "Offer help to Marisol first", "Write to ann like a friend"):
        lrn = Learner(model=answer(rule=rule))
        teach(lrn, ["ann", "bo"], 4)
        lrn.record("Marisol, the golden umbrella deal stands", "Fine, Marisol, the golden umbrella deal stands", "ann")
        assert rule not in [r.text for r in lrn.propose()["proposed"] if r.recipient is None]


def test_share_off_learns_per_recipient_only():
    lrn = Learner(share=False)
    teach(lrn, ["ann", "bo"], 8)
    assert {r.recipient for r in lrn.propose()["proposed"]} == {"ann", "bo"}


def test_model_prompt_for_one_recipient_holds_only_that_recipient():
    model = answer()
    lrn = Learner(model=model, share=False)
    lrn.add_rule("Ann likes riddles", by="Ann", recipient="ann")
    teach(lrn, ["ann"], 3)
    teach(lrn, ["bo"], 3, opener="Good day to you all.")
    lrn.propose()
    groups = [d for d in model.seen if "preferences" in d]
    assert len(groups) == 2 and [d["rules_set_by_hand"] for d in groups] == [["Ann likes riddles"], []]
    assert not any("Good day" in d["draft"] and OPENER in d["draft"] for d in model.seen if "draft" in d)


def test_kinds_do_not_mix():
    lrn = Learner()
    teach(lrn, ["r1", "r2"], kind="mail")
    rule = lrn.propose()["proposed"][0]
    lrn.approve(rule.id, by="Ann")
    assert lrn.context("r1", "mail").learned and not lrn.context("r1", "chat").learned


def test_forget_removes_text_and_shared_rules_left_without_evidence(tmp_path):
    path = tmp_path / "f.db"
    lrn = Learner(SQLiteStore(str(path)))
    teach(lrn, ["ann@kite.test", "bo@choir.test"])
    for r in lrn.propose()["proposed"]:
        lrn.approve(r.id, by="Ann")
    lrn.add_rule("Mention the purple teapot", by="Ann", recipient="ann@kite.test")
    assert lrn.forget("ann@kite.test") == 2
    assert lrn.context("ann@kite.test").text() == "" and lrn.rules() == []
    lrn.store.close()
    raw = path.read_bytes()
    assert b"purple teapot" not in raw and b"ann@kite.test" not in raw


# ---- the person's own rules win ----------------------------------------------------------------------------------
@pytest.mark.parametrize("hand", [
    {"text": "Open politely", "keep": ["I hope this message finds you well"]},
    {"text": "Open politely", "keep": ["finds you well"]},
    {"text": "Always open with: I hope this message finds you well."},
])
def test_hand_rule_blocks_a_learned_one_before_and_after(hand):
    lrn = Learner()
    lrn.add_rule(by="Ann", **hand)
    teach(lrn, ["r1", "r2"])
    assert "avoid" not in [r.type for r in lrn.propose()["proposed"]]

    lrn = Learner()                                               # the hand rule comes later
    teach(lrn, ["r1", "r2"])
    rule = next(r for r in lrn.propose()["proposed"] if r.type == "avoid")
    lrn.approve(rule.id, by="Ann")
    lrn.add_rule(by="Ann", recipient="r1", **hand)
    assert rule.text not in lrn.context("r1").learned and rule.text in lrn.context("r2").learned


def test_hand_rule_blocks_approval_length_and_examples():
    lrn = Learner()
    pids = teach(lrn, ["r1", "r2"])
    found = {r.type: r for r in lrn.propose()["proposed"]}
    lrn.add_rule("Write long letters", by="Ann", topic="length", keep=["finds you well"], avoid=["blue kite"])
    for r in found.values():
        with pytest.raises(ValueError, match="by hand"):
            lrn.approve(r.id, by="Ann")
    lrn.approve_example(pids[0], by="Ann")
    lrn.approve_example(pids[2], by="Ann")
    assert lrn.context("r1").examples == [BODIES[2]]


def test_own_conflict_check_and_its_failure_both_hold_the_learned_rule_back():
    def broken(_h, _l):
        raise RuntimeError("down")
    for check, held in ((lambda h, r: True, True), (broken, True), (lambda h, r: False, False)):
        lrn = Learner(conflicts=check)
        lrn.add_rule("Be warm", by="Ann")
        teach(lrn, ["r1", "r2"])
        assert (lrn.propose()["proposed"] == []) is held


def test_hand_rules_come_first_and_are_never_cut():
    lrn = Learner()
    lrn.add_rule("Shared hand rule", by="Ann")
    lrn.add_rule("Hand rule for r1", by="Ann", recipient="r1")
    teach(lrn, ["r1", "r2"])
    for r in lrn.propose()["proposed"]:
        lrn.approve(r.id, by="Ann")
    ctx = lrn.context("r1")
    assert ctx.hand == ["Hand rule for r1", "Shared hand rule"]
    assert ctx.text().index("Shared hand rule") < ctx.text().index(ctx.learned[0])
    small = ctx.text(max_chars=10)
    assert "Shared hand rule" in small and ctx.learned[0] not in small


def test_rule_for_the_recipient_beats_the_shared_learned_one():
    lrn = Learner()
    teach(lrn, ["r1", "r2"], 6)
    shared = next(r for r in lrn.propose()["proposed"] if r.type == "avoid")
    lrn.approve(shared.id, by="Ann")
    for i in range(3):
        lrn.record(BODIES[i], f"{OPENER} {BODIES[i]}", "r3")
    own = next(r for r in lrn.propose()["proposed"] if r.recipient == "r3" and r.type == "include")
    lrn.approve(own.id, by="Ann")
    assert lrn.context("r3").learned == [own.text] and shared.text in lrn.context("r1").learned


# ---- approval ---------------------------------------------------------------------------------------------------
def test_approval_needs_a_person_and_happens_once(store):
    lrn = Learner(store)
    teach(lrn, ["r1", "r2"])
    rule = lrn.propose()["proposed"][0]
    for who in ("", "  "):
        with pytest.raises(ValueError):
            lrn.approve(rule.id, by=who)
    assert lrn.context("r1").learned == []
    done = lrn.approve(rule.id, by="Ann", text="Skip the opener")
    assert done.history[-1]["by"] == "Ann" and rule.text in done.history[-1]["note"]
    assert lrn.context("r1").learned == ["Skip the opener"]
    with pytest.raises(ValueError):
        lrn.approve(rule.id, by="Ann")
    lrn.retire(rule.id, by="Ann")
    assert lrn.context("r1").learned == []
    with pytest.raises(ValueError):
        lrn.approve(rule.id, by="Ann")


def test_examples_need_approval_and_hide_numbers():
    lrn = Learner()
    pid = lrn.record("Draft", "Tea at 15:30, table ๑๒", "ann")
    assert lrn.context("ann").examples == []
    lrn.approve_example(pid, by="Ann")
    assert lrn.context("ann").examples == ["Tea at #, table #"]
    lrn.record("Draft", "Another text", "ann", id=pid)            # replaced text = not the text that was approved
    assert lrn.context("ann").examples == []


# ---- the model ----------------------------------------------------------------------------------------------------
def test_model_finds_a_habit_worded_differently_each_time():
    ends = ["Shout if stuck.", "Ping me anytime.", "Questions? Ask away.", "Happy to assist."]
    model = answer()
    lrn = Learner(model=model)
    for i, e in enumerate(ends):
        lrn.record(f"{BODIES[i]} {e}", BODIES[i], f"r{i % 2}")
    out = lrn.propose()
    assert "Leave out offers of help at the end" in texts(out["proposed"]) and out["calls"] == 5
    assert lrn.context("r1").learned == []
    again = lrn.propose()
    assert again["proposed"] == [] and again["calls"] == 0        # notes are remembered, used pairs are not reused


@pytest.mark.parametrize("bad", [
    {"ids": [0, 1]}, {"ids": [0, 0, 0, 1]}, {"ids": [97, 98, 99]}, {"ids": [True, "1", None]}, {"ids": "all"},
    {"ids": [0, 1, 2], "against": [3, 3]} | {"rule": "Say it in 3 lines"}, {"rule": "Write to a@b.test"},
    {"rule": "x" * 300}, {"rule": ""},
])
def test_code_checks_what_the_model_claims(bad):
    lrn = Learner(model=answer(**bad))
    for i in range(4):
        lrn.record(f"{BODIES[i]} {['Shout', 'Ping', 'Ask', 'Happy'][i]}", BODIES[i], f"r{i % 2}")
    assert lrn.propose()["proposed"] == []


def test_too_many_contradictions_block_a_rule():
    lrn = Learner(model=answer(ids=[0, 1, 2], against=[3, 4]))
    for i in range(5):
        lrn.record(f"{BODIES[i]} {['Shout', 'Ping', 'Ask', 'Happy', 'Soon'][i]}", BODIES[i], f"r{i}")
    assert lrn.propose()["proposed"] == []
    lrn = Learner(model=answer(ids=[0, 1, 2], against=[]))        # the same without them
    for i in range(5):
        lrn.record(f"{BODIES[i]} {['Shout', 'Ping', 'Ask', 'Happy', 'Soon'][i]}", BODIES[i], f"r{i}")
    assert len(lrn.propose()["proposed"]) == 1


def test_failed_model_is_counted_and_asked_again():
    def down(_p):
        raise TimeoutError
    for model in (down, lambda p: "", lambda p: '{"preference": "cut off', lambda p: '{"other": 1}'):
        lrn = Learner(model=model)
        lrn.record("One tall tree stands", "A tree", "r1")
        assert [lrn.propose()[k] for k in ("calls", "failed")] == [1, 1]
        lrn.model = answer()
        assert lrn.propose()["calls"] == 1


def test_call_limit_and_fact_only_edits():
    model = answer()
    lrn = Learner(model=model)
    lrn.record("Tea at 15:30", "Tea at 16:00", "r1")
    assert lrn.propose()["calls"] == 0
    teach(lrn, ["r1", "r2"], 4)
    out = lrn.propose(max_model_calls=2)
    assert out["calls"] == 2 and out["left"] == 2


# ---- measuring --------------------------------------------------------------------------------------------------------
def test_trend_review_and_trial():
    lrn = Learner()
    teach(lrn, ["r1", "r2"], 4)
    for b in BODIES[:4]:
        lrn.record(b, b, "r1")
    t = lrn.trend(last=4)
    assert t["now"] == 0 < t["before"] and t["unedited"] == 1 and lrn.trend("nobody-here")["now"] is None

    lrn = Learner()
    teach(lrn, ["r1", "r2"], 4, request="This pair taught the rule")
    rule = next(r for r in lrn.propose()["proposed"] if r.type == "avoid")
    lrn.record("x", BODIES[4], "r1", request="Tell about lanterns")

    def write(request, rules):
        return BODIES[4] if "Do not write" in rules else f"{OPENER} {BODIES[4]}"
    out = lrn.trial(rule.id, write)
    assert out["pairs"] == 1 and out["better"] is True and out["with"] == 0
    assert lrn.rules("approved") == []                            # a trial approves nothing

    lrn.approve(rule.id, by="Ann")
    assert lrn.review() == []
    for i in (0, 1):
        lrn.record(BODIES[i], f"{OPENER} {BODIES[i]}", "r1")
    assert [len(x["against"]) for x in lrn.review()] == [2] and lrn.context("r1").learned


def test_trial_for_one_recipient_uses_only_that_recipient():
    lrn = Learner()
    teach(lrn, ["ann"], 3)
    rule = next(r for r in lrn.propose()["proposed"] if r.type == "avoid")
    lrn.record("x", "y", "bo", request="Bo asks")
    lrn.record("x", "y", "ann", request="Ann asks")
    asked = []
    lrn.trial(rule.id, lambda q, rules: asked.append(q) or "y")
    assert asked == ["Ann asks", "Ann asks"]


def test_small_things():
    with pytest.raises(ValueError):
        Learner(min_support=1)
    with pytest.raises(ValueError):
        Learner().record("", "text", "r1")
    assert recipient_key("  ANN@Kite.test ") == "ann@kite.test" and recipient_key("U-aB") != recipient_key("U-Ab")
    lrn = Learner()
    lrn.record("late", "late", "r1", at="2026-01-02T01:00:00+07:00")
    lrn.record("later", "later", "r1", at="2026-01-01T19:00:00Z")
    assert [p.draft for p in lrn.pairs("r1")] == ["late", "later"]
    one = lrn.add_rule("Be brief", by="Ann")
    lrn.retire(one.id, by="Ann")
    assert [h["event"] for h in lrn.add_rule("Be brief", by="Bo").history] == ["approved", "retired", "approved"]


def test_a_person_never_gets_a_flood_of_proposals():
    lrn = Learner()
    for i in range(6):
        extra = " | ".join(f"{a} {b} parade" for a in ("silver", "copper", "wooden") for b in ("rabbit", "turtle", "pigeon", "beetle"))
        lrn.record(" 7 ".join([BODIES[i], *extra.split(" | ")]), BODIES[i], f"r{i % 2}")
    runs = [lrn.propose()["proposed"] for _ in range(3)]
    assert len(runs[0]) == 10 and all(r.recipient is None for r in runs[0])
    assert runs[1] == [] or {r.phrase for r in runs[0]}.isdisjoint(r.phrase for r in runs[1])


def test_forget_removes_a_shared_rule_that_falls_below_the_support_count():
    lrn = Learner()
    teach(lrn, ["r1", "r2", "r3"], 3)
    rule = next(r for r in lrn.propose()["proposed"] if r.type == "avoid")
    lrn.approve(rule.id, by="Ann")
    lrn.forget("r3")                                              # two pairs of two recipients are left
    assert lrn.context("r1").learned == []


# ---- found by an independent check -----------------------------------------------------------------------------
@pytest.mark.parametrize("rule", ["Marisol gets the first greeting", 'Open with "Marisol" as greeting',
                                  "Greet them like this: Marisol style", "Offer help to (Marisol) first",
                                  "Always greet marisol first", "Mention the golden umbrella arrangement"])
def test_a_name_or_phrase_of_one_recipient_stays_out_of_shared_rules_anywhere_in_the_sentence(rule):
    lrn = Learner(model=answer(rule=rule))
    for i, e in enumerate(["Shout if stuck.", "Ping me anytime.", "Ask away.", "Happy to assist."]):
        lrn.record(f"{BODIES[i]} {e}", BODIES[i], ["ann", "bo"][i % 2])
    lrn.record("Marisol waits.", "Marisol waits. The golden umbrella arrangement stands.", "ann")
    lrn.record("x", "The golden umbrella arrangement stands.", None)
    assert rule not in [r.text for r in lrn.propose()["proposed"] if r.recipient is None]


def test_a_store_that_returns_the_wrong_row_changes_nothing():
    class Wrong(MemoryStore):
        def get(self, table, key):
            rows = self.all(table)
            return next((d for d in rows if d.get("id") != key), None)
    lrn = Learner(Wrong())
    feed_ids = [lrn.record(f"zorblax parade begins {b}", b, "ann") for b in BODIES[:4]]
    lrn.record("Hi", "Bo never approved text", "bo")
    lrn.record("Hi", "Bo wrote again", "bo")
    found = lrn.propose()["proposed"]
    assert all(r.recipient == "ann" for r in found)
    with pytest.raises(KeyError):
        lrn.approve_example(feed_ids[0], by="Ann")
    with pytest.raises(KeyError):
        lrn.approve(found[0].id, by="Ann")
    assert lrn.context("bo").text() == ""


@pytest.mark.parametrize("hand, words", [({"avoid": ["free balloons"]}, "Always offer free balloons"),
                                         ({"keep": ["with warm wishes"]}, "Never write with warm wishes")])
def test_own_wording_at_approval_is_checked_against_hand_rules(hand, words):
    lrn = Learner()
    teach(lrn, ["r1", "r2"])
    rule = next(r for r in lrn.propose()["proposed"] if r.type == "avoid")
    late = lrn.add_rule("House style", by="Ann", **hand)
    with pytest.raises(ValueError, match="by hand"):
        lrn.approve(rule.id, by="Ann", text=words)
    lrn.retire(late.id, by="Ann")
    lrn.approve(rule.id, by="Ann", text=words)
    lrn.add_rule("House style", by="Ann", **hand)                 # the same, with the hand rule written later
    assert lrn.context("r1").learned == []


def test_curly_and_straight_apostrophes_are_the_same_word():
    lrn = Learner()
    lrn.add_rule("Stay kind", by="Ann", keep=["we're happy to help"], avoid=["don't worry"])
    teach(lrn, ["r1", "r2"], opener="We’re happy to help.")
    assert [r for r in lrn.propose()["proposed"] if r.type == "avoid"] == []
    lrn.approve_example(lrn.record("x", "Don’t worry, all fine", "r1"), by="Ann")
    assert lrn.context("r1").examples == []


def test_a_learned_rule_may_not_cut_into_a_phrase_to_keep():
    lrn = Learner()
    lrn.add_rule("รักษาคำขอบคุณ", by="Ann", keep=["ขอบคุณที่ใช้บริการของเรา"])
    for i, body in enumerate(THAI):
        lrn.record("สวัสดีและขอบคุณที่ใช้บริการ " + body, body, f"r{i % 2}")
    assert [r for r in lrn.propose()["proposed"] if r.type == "avoid"] == []


def test_text_that_cannot_be_written_to_disk_never_leaves_the_model_answer(tmp_path):
    for bad in ('{"preference": "Be \\ud800 brief"}', None):
        lrn = Learner(SQLiteStore(str(tmp_path / f"{bad is None}.db")), model=lambda p, b=bad: b or (
            '{"preference": "Be brief"}' if "Write the lasting" in p else
            '[{"rule": "Be \\ud800 brief", "ids": [0, 1, 2, 3]}]'))
        for i in range(4):
            lrn.record(f"{BODIES[i]} {['Shout', 'Ping', 'Ask', 'Happy'][i]}", BODIES[i], f"r{i % 2}")
        out = lrn.propose()
        assert out["proposed"] == [] and out["failed"] >= (4 if bad else 1)
        lrn.store.close()


@pytest.mark.parametrize("bad", ['["a", "b"]', '[{"rul": "x"}]', '[{"rule": 5, "ids": [0]}]', "[{}]",
                                 '[{"rule": "Be brief", "ids": "012"}]'])
def test_malformed_items_count_as_failed(bad):
    lrn = Learner(model=lambda p: '{"preference": "Be brief"}' if "Write the lasting" in p else bad)
    for i in range(4):
        lrn.record(f"{BODIES[i]} {['Shout', 'Ping', 'Ask', 'Happy'][i]}", BODIES[i], "r1" if i else "r2")
    assert lrn.propose()["failed"] >= 1


def test_forget_leaves_no_words_behind_in_shared_rules(tmp_path):
    path = tmp_path / "g.db"
    lrn = Learner(SQLiteStore(str(path)))
    for i in range(4):
        lrn.record(BODIES[i], f"{BODIES[i]} Please bring the lanterns to our purple boathouse", ["ann", "bo"][i % 2])
    for r in lrn.propose()["proposed"]:
        lrn.approve(r.id, by="Ann")
    lrn.forget("ann")
    lrn.forget("bo")
    lrn.store.close()
    assert b"purple boathouse" not in path.read_bytes()


def test_an_id_cannot_move_to_another_recipient():
    lrn = Learner(model=answer())
    lrn.record("One tall tree stands", "A tree", "ann", id="m1")
    lrn.propose()
    with pytest.raises(ValueError):
        lrn.record("x", "y", "bo", id="m1")
    lrn.record("Another tall tree", "Trees", "ann", id="m1")
    assert lrn.store.all("notes") == []


def test_dates_are_facts_and_polite_words_are_habits():
    for a, b in (("ภายในวันที่ 5 มกราคม", "ภายในวันที่ 9 กุมภาพันธ์"), ("วันพฤหัสบดี", "วันอาทิตย์"),
                 ("by 5 January", "by 9 February"), ("on Monday", "on Friday"), ("on 3 May", "on 4 June")):
        lrn = Learner()
        for i, body in enumerate(THAI):
            lrn.record(f"{body} {a}", f"{body} {b}", f"r{i % 2}")
        assert lrn.propose()["proposed"] == [], a
    lrn = Learner()
    for i, body in enumerate(["ว่าวพร้อมแล้ว", "ย้ายไปที่สวน", "พบร่มแล้ว", "โคมลอยมาทางเรือ"]):
        lrn.record(body + "ค่ะ", body + "ครับ", f"r{i % 2}")
    assert {(r.type, r.phrase) for r in lrn.propose()["proposed"]} == {("avoid", "ค่ะ"), ("include", "ครับ")}


def test_trial_of_an_approved_rule_compares_with_and_without_it():
    lrn = Learner()
    teach(lrn, ["r1", "r2"])
    rule = next(r for r in lrn.propose()["proposed"] if r.type == "avoid")
    lrn.approve(rule.id, by="Ann")
    lrn.record("x", "y", "r1", request="q")
    seen = []
    lrn.trial(rule.id, lambda q, rules: seen.append(rule.text in rules) or "y")
    assert seen == [False, True]


# ---- who the recipient is --------------------------------------------------------------------------------------
@pytest.mark.parametrize("same", ["ann@kite.test", "ANN@Kite.test", "Ann Lee <ann@kite.test>", '"Lee, Ann" <Ann@kite.test>',
                                  "<ann@kite.test>", "mailto:ann@kite.test?subject=hi", "'ann@kite.test'",
                                  "'ann@kite.test' <ann@kite.test>", "ann@kite.test.", "ann\u200b@kite.test"])
def test_one_mailbox_has_one_key_however_it_is_written(same):
    """Two spellings would count as two people, and a habit with one person would become a rule for everybody."""
    assert recipient_key(same) == "ann@kite.test"
    lrn = Learner()
    teach(lrn, ["ann@kite.test", same], opener="Your secret word is bluebird.")
    assert {r.recipient for r in lrn.propose()["proposed"]} == {"ann@kite.test"}
    assert lrn.context("zoe@drum.test").learned == []


@pytest.mark.parametrize("nobody", [
    "ann@kite.test, bo@drum.test", "ann@kite.test;bo@drum.test", '"ann@kite.test" <bo@drum.test>', "ann@kite.test\nbcc: bo@drum.test",
    "noreply@kite.test", "No-Reply@kite.test", "do_not_reply@kite.test", "shop+bounces@kite.test", "mailer-daemon@kite.test",
    "notifications@kite.test", "unknown@unknown", "none@none.test", "@kite.test", "ann@", "ann@@kite.test", "a b@kite.test",
    ["ann@kite.test"], {"email": None}, ("ann", "bo"), b"ann", True, 1.5, float("nan"), object(), 0, -1, "0", "-1", "000",
    "Ann <>", "U1, U2", "U1;U2", "not available", "Unknown customer", "undisclosed-recipients:;", "false"])
def test_not_one_recipient_is_nobody(nobody):
    assert recipient_key(nobody) is None
    lrn = Learner()
    teach(lrn, [nobody], 6)
    assert lrn.propose()["proposed"] == [] == lrn.context(nobody).learned == lrn.pairs(nobody)


def test_real_recipients_keep_their_own_key():
    for a, b in [("o'brien@kite.test", "brien@kite.test"), ("ann+a@kite.test", "ann+b@kite.test"), ("U-aB", "U-Ab"),
                 ("12", "120"), ("reply.ann@kite.test", "ann@kite.test"), ("na@kite.test", "guest@kite.test")]:
        assert None not in (recipient_key(a), recipient_key(b)) and recipient_key(a) != recipient_key(b)
    assert recipient_key(12) == "12" and recipient_key("สมใจ") == "สมใจ"


def test_a_key_is_its_own_key():
    """Keys are read back from the store and made again: a changed key would hide rows from forget()."""
    def plain(c):                                               # one that no step ever changes; most of Unicode
        return unicodedata.category(c) in ("Cn", "Co", "Lo") and unicodedata.normalize("NFKC", c) == c == c.casefold()
    for c in (c for c in map(chr, range(0x110000)) if not plain(c)):
        for raw in (f"a{c}b", f"{c}b@kite.test", f"b@kite{c}"):
            key = recipient_key(raw)
            assert key is None or recipient_key(key) == key, hex(ord(c))


def test_identify_joins_addresses_and_leaves_out_shared_and_own_ones():
    register = {"ann@kite.test": "K1", "ann@home.test": "K1", "K1": "wrong: a stored key is not looked up again"}
    lrn = Learner(identify=lambda a: None if a in ("me@own.test", "desk@both.test") else register.get(a, a))
    teach(lrn, ["Ann <ann@kite.test>", "ann@home.test"], opener="Your secret word is bluebird.")
    teach(lrn, ["me@own.test", "desk@both.test"], 6, opener="Copper lanterns hum softly tonight.")
    made = lrn.propose()["proposed"]
    assert made and {r.recipient for r in made} == {"K1"}
    for r in made:
        lrn.approve(r.id, by="Ann")
    assert lrn.context("ann@home.test").learned and lrn.context("me@own.test").learned == []
    assert lrn.trend("ann@home.test")["pairs"] == 4 == lrn.forget("ann@kite.test")


def test_a_failing_identify_gives_shared_rules_only_and_records_nothing():
    lrn = Learner()
    lrn.add_rule("Be brief", by="Ann")
    lrn.add_rule("Mention the kite", by="Ann", recipient="ann@kite.test")

    def broken(_address):
        raise TimeoutError
    lrn.identify = broken
    assert lrn.context("ann@kite.test").hand == ["Be brief"]
    for call in (lambda: lrn.record("a b", "a c", "ann@kite.test"), lambda: lrn.forget("ann@kite.test"),
                 lambda: lrn.add_rule("x", by="Ann", recipient="ann@kite.test")):
        with pytest.raises(TimeoutError):
            call()
    assert lrn.store.all("pairs") == []


@pytest.mark.parametrize("at", ["2026-07-10 10:59:43.86+00", "2026-07-10T10:59:43.860000Z", "2026-07-10 17:59:43.86+07", "2026-07-10T17:59:43.86+0700",
                                "2026-07-10 10:59:43.86", datetime(2026, 7, 10, 10, 59, 43, 860000),
                                datetime(2026, 7, 10, 17, 59, 43, 860000, timezone(timedelta(hours=7)))])
def test_times_as_databases_write_them(at):
    lrn = Learner()
    lrn.record("a b", "a c", "ann", at=at)
    assert lrn.pairs("ann")[0].at == "2026-07-10T10:59:43.860000+00:00"


def test_a_date_alone_is_a_time_and_nonsense_is_refused():
    lrn = Learner()
    lrn.record("a b", "a c", "ann", at="2026-07-10")
    lrn.record("a b", "a c", "ann", at="2026-07-10T10:59")
    assert [p.at[:16] for p in lrn.pairs("ann")] == ["2026-07-10T00:00", "2026-07-10T10:59"]
    with pytest.raises(ValueError):
        lrn.record("a b", "a c", "ann", at="yesterday")


def test_a_text_written_anew_teaches_no_phrases():
    """Seen on real mail: when most drafts are thrown away, every phrase in them looks like one that is always cut."""
    words = ["river", "stone", "maple", "cloud", "amber", "violet", "harbor", "meadow", "copper", "lantern", "willow"]
    rng = random.Random(5)
    for lrn, found in ((Learner(), False), (Learner(min_kept=0), True)):
        for i in range(8):
            lrn.record(f"Our gardens open whenever sunshine returns. {' '.join(rng.choices(words, k=12))}",
                       f"Quick note: {' '.join(rng.choices(words, k=9))} thanks", f"p{i % 3}@kite.test")
        assert any(r.phrase for r in lrn.propose()["proposed"]) is found
    with pytest.raises(ValueError):
        Learner(min_kept=1.5)
    assert T.kept(["blue", "kites", "fly"], ["blue", "kites", "fly"]) == 1 == T.kept(["dear", "blue", "kites"], ["blue", "kites"])
    assert T.kept(["blue", "kites"], ["red", "lanterns"]) == 0 == T.kept(["blue"], [])


@pytest.mark.parametrize("rule", ["Greet marisol first", "Greet Marisol first", "Name quillfeather in the subject"])
def test_an_address_in_the_text_does_not_hide_a_name(rule):
    lrn = Learner()
    lrn.record("Dear Marisol, write to marisol@quillfeather.test. Contact us.", "Marisol, marisol@quillfeather.test. Contact us.",
               "marisol@quillfeather.test")
    lrn.record("Contact us at noon", "Contact us", "contact@drum.test")
    assert lrn._gives_away(rule)
    assert not lrn._gives_away("Leave out contact us")
    lrn.record("Hi there", "Hi", "bo_k7@drum.test")
    assert lrn._gives_away("Greet bo_k7 first")
    by_account = Learner()                                      # an account number says nothing about the name
    by_account.record("Dear Marisol, write to marisol@quillfeather.test.", "Marisol, marisol@quillfeather.test.", "K1")
    assert by_account._gives_away(rule) or "quillfeather" in rule


# ---- ideas taken over from other tools ---------------------------------------------------------------------------
def test_two_opposite_learned_rules_cannot_both_be_in_use():
    lrn = Learner()
    ids = teach(lrn, ["ann"], 3)
    cut = next(r for r in lrn.propose()["proposed"] if r.type == "avoid")
    lrn.approve(cut.id, by="Ann")
    for pid in ids:
        lrn.store.delete("pairs", pid)
    for i in range(3):
        lrn.record(BODIES[i], f"{OPENER} {BODIES[i]}", "ann")
    put = next(r for r in lrn.propose()["proposed"] if r.type == "include" and r.phrase == cut.phrase)
    with pytest.raises(ValueError, match="opposite"):
        lrn.approve(put.id, by="Ann")
    lrn.retire(cut.id, by="Ann")
    lrn.approve(put.id, by="Ann")
    assert lrn.context("ann").learned == [put.text]


def test_review_looks_at_recent_chances_only():
    lrn = Learner()
    teach(lrn, ["ann"], 3)
    rule = next(r for r in lrn.propose()["proposed"] if r.type == "avoid")
    lrn.approve(rule.id, by="Ann")

    def later(kept, n):
        for _ in range(n):
            lrn.record(f"{OPENER} {BODIES[0]}", f"{OPENER if kept else ''} {BODIES[0]}", "ann")
    later(True, 2)
    later(False, 3)
    assert lrn.review() == []                                      # gone against twice, but followed since
    later(True, 3)
    assert [(len(x["against"]), x["followed"]) for x in lrn.review()] == [(3, 2)]


def test_rejected_forever_stays_away_also_with_new_edits_and_other_length():
    for forever in (True, False):
        lrn = Learner()
        teach(lrn, ["ann"], 3)
        for r in lrn.propose()["proposed"]:
            lrn.reject(r.id, by="Ann", forever=forever)
        teach(lrn, ["ann"], 6)
        teach(lrn, ["ann"], 6, opener="I hope this message finds you well today.")
        assert bool(lrn.propose()["proposed"]) is not forever


def test_best_proven_rules_come_first_and_what_is_cut_is_counted():
    lrn = Learner(window=500)
    teach(lrn, ["ann"], 3, opener="Weak opener phrase stands here.")
    lrn.min_rate = 0.05
    first = lrn.propose()["proposed"]
    teach(lrn, ["ann"], 30, opener="Strong opener phrase goes there.")
    for r in first + lrn.propose()["proposed"]:
        lrn.approve(r.id, by="Ann")
    ctx = lrn.context("ann")
    order = [i for i, t in enumerate(ctx.learned) if "strong" in t], [i for i, t in enumerate(ctx.learned) if "weak" in t]
    assert order[0] and order[1] and max(order[0]) < min(order[1])
    assert ctx.text() and ctx.dropped == 0
    short = ctx.text(max_chars=170)
    assert ctx.dropped > 0 and "weak" not in short


# ---- found by the second independent check -----------------------------------------------------------------------
def test_a_phrase_quoted_by_hand_blocks_every_learned_rule_about_it():
    for hand in ('Always end with "warm regards".', "Always end with “warm regards”.", "Always end with 'warm regards'."):
        lrn = Learner(model=answer(rule="Do not write warm regards at the end."))
        lrn.add_rule(hand, by="Ann")
        for i, w in enumerate("abc"):
            lrn.record(f"Draft about topic {w} closing one", f"Draft about topic {w} closing", f"{w}@kite.test")
        assert [r for r in lrn.propose()["proposed"] if "regards" in r.text] == []
    lrn = Learner()
    lrn.add_rule('Always write "thank you".', by="Ann")
    teach(lrn, ["ann", "bo"], opener="Thank you for choosing our farm.")
    assert not any(r.phrase for r in lrn.propose()["proposed"])
    teach(lrn, ["ann", "bo"])
    other = next(r for r in lrn.propose()["proposed"] if r.phrase)
    with pytest.raises(ValueError):
        lrn.approve(other.id, by="Ann", text="Never write thank you.")


def test_different_domains_stay_apart_and_odd_ends_are_stable():
    assert recipient_key("ann@faß.test") != recipient_key("ann@fass.test")
    assert recipient_key("<C001>") == "C001" and recipient_key("\udc80a") is None is recipient_key("\udc80@kite.test")
    rng = random.Random(9)
    for _ in range(20000):
        key = recipient_key("".join(rng.choice("ab@.'\" <>:;-ßİ\u200b") for _ in range(rng.randint(1, 9))))
        assert key is None or recipient_key(key) == key
    lrn = Learner()
    lrn.record("a b", "a c", "a@kite.test'.")
    assert lrn.forget("a@kite.test'.") == 1 and lrn.store.all("pairs") == []


@pytest.mark.parametrize("ids", [["0", "1", "2"], [0, 1, 99], "all"])
def test_wrong_line_numbers_from_the_model_count_as_failed(ids):
    lrn = Learner(model=answer(ids=ids))
    teach(lrn, ["ann"], 3)
    assert lrn.propose()["failed"] > 0


def test_opposites_are_seen_across_kinds():
    lrn = Learner(share=False)
    teach(lrn, ["ann"], 3)
    lrn.approve(next(r for r in lrn.propose()["proposed"] if r.phrase).id, by="Ann")
    for i in range(3):
        lrn.record(BODIES[i], f"{OPENER} {BODIES[i]}", "ann", kind="mail")
    put = next(r for r in lrn.propose()["proposed"] if r.type == "include")
    with pytest.raises(ValueError, match="opposite"):
        lrn.approve(put.id, by="Ann")


def test_forget_finds_rows_from_before_identify_and_by_account():
    lrn = Learner()
    lrn.record("a b", "a c", "ann@kite.test")
    lrn.identify = {"ann@kite.test": "K1"}.get
    lrn.record("a d", "a e", "ann@kite.test")
    assert lrn.forget("ann@kite.test") == 2
    lrn.record("a d", "a e", "ann@kite.test")
    assert lrn.forget("K1") == 1


@pytest.mark.parametrize("texts_", [[("ได้ค่ะ", "ได้ครับ"), ("มีค่ะ", "มีครับ"), ("ใช่ค่ะ", "ใช่ครับ")],
                                    [("Ok. Cheers", "Ok. Thanks"), ("Fine. Cheers", "Fine. Thanks"), ("Yes. Cheers", "Yes. Thanks")]])
def test_one_word_swapped_in_a_very_short_text_is_an_edit(texts_):
    lrn = Learner()
    for d, s in texts_:
        lrn.record(d, s, "ann")
    assert {r.type for r in lrn.propose()["proposed"]} >= {"avoid", "include"}


def test_invisible_signs_hide_nothing():
    lrn = Learner(model=answer(rule="The \u200bheron \u200bnests \u200bbehind \u200bour \u200bmill"))
    for who in ("ann", "bo", "ann"):
        lrn.record("Dear friend, kites", "The heron nests behind our mill, kites" if who == "ann" else "Kites", who)
    assert [r for r in lrn.propose()["proposed"] if "heron" in r.text and r.recipient is None] == []
    assert lrn._gives_away("he\u200bron ne\u200bsts be\u200bhind o\u200bur mi\u200bll")
    lrn = Learner(model=answer(rule="Leave out \u200boffers"))
    teach(lrn, ["ann"], 3)
    assert "Leave out offers" in texts(lrn.propose()["proposed"])
    with pytest.raises(ValueError):
        lrn.add_rule("Be brief", by="\u200b")


def test_broken_characters_dates_and_punctuation(tmp_path):
    st = SQLiteStore(str(tmp_path / "s.db"))
    lrn = Learner(st)
    lrn.record("a \udc80 b", "a c!", "ann", at=datetime(2026, 7, 10).date())
    lrn.record("a c", "a c!", "ann")
    assert lrn.trend()["unedited"] == 0 and lrn.pairs("ann")[0].at.startswith("2026-07-10T00:00")
    with pytest.raises(TypeError):
        lrn.record("a", "b", "ann", at=5)
    st.close()


# ---- 0.2.0: edits, refused drafts, notes ------------------------------------------------------------------------
def mine(store, **kw):
    lrn = Learner(store, sent_by_person=True, **kw)
    lrn.record("The kite is red. It costs 500 today.", "The kite is blue. It costs 700 today.", "ann@kite.test", id="a", at="2026-01-01")
    lrn.record("Choir secret draft words.", "Choir secret sent words.", "bo@choir.test", id="b", at="2026-01-02")
    return lrn


def test_edits_reach_the_same_recipient_only_and_numbers_are_masked(store):
    lrn = mine(store)
    got = lrn.context("ann@kite.test", max_edits=5)
    assert len(got.edits) == 1 and "red" in got.edits[0] and "blue" in got.edits[0] and "#" in got.edits[0]
    assert not any(c.isdigit() for c in got.text()) and "Choir" not in got.text() and "changed in earlier drafts" in got.text()
    for nobody in (None, "unknown@kite.test", "@kite.test", "cy@new.test"):
        assert lrn.context(nobody, max_edits=5).text() == ""
    assert lrn.context("ann@kite.test").edits == []


def test_edits_and_examples_need_the_word_that_a_person_sent_them(store):
    mine(store)
    got = Learner(store).context("ann@kite.test", max_edits=5)
    assert got.edits == got.examples == []
    assert len(Learner(store, sent_by_person=True).context("ann@kite.test").examples) == 1


def test_an_edit_of_a_number_only_is_no_edit():
    lrn = Learner(sent_by_person=True)
    lrn.record("Ready at 9.", "Ready at 10.", "ann@kite.test")
    assert lrn.context("ann@kite.test", max_edits=5).edits == []


def test_a_note_stands_for_the_edit_and_an_empty_note_hides_it(store):
    lrn = mine(store)
    lrn.note("a", "Name the colour first")
    assert lrn.context("ann@kite.test", max_edits=5).edits == ["Name the colour first"]
    lrn.note("a", "")
    assert lrn.context("ann@kite.test", max_edits=5).edits == []
    with pytest.raises(ValueError):
        lrn.note("a", "Always ask for 500")
    with pytest.raises(KeyError):
        lrn.note("none", "x")


def test_a_refused_draft_is_shown_once_and_teaches_nothing_else(store):
    lrn = Learner(store, sent_by_person=True)
    ids = [lrn.refuse(f"{OPENER} {BODIES[i]}", "already told by phone", "ann@kite.test", at=f"2026-01-0{i + 1}") for i in range(4)]
    got = lrn.context("ann@kite.test", max_edits=1)
    assert len(got.edits) == 1 and "already told by phone" in got.edits[0] and got.examples == []
    assert lrn.context("bo@choir.test", max_edits=5).edits == [] and lrn.pairs("ann@kite.test") == []
    assert lrn.propose()["proposed"] == [] and lrn.trend()["pairs"] == 0
    with pytest.raises(ValueError):
        lrn.approve_example(ids[0], by="Ann")
    with pytest.raises(ValueError):
        lrn.refuse("x", " ", "ann@kite.test")
    assert lrn.forget("ann@kite.test") == 4 and lrn.context("ann@kite.test", max_edits=5).edits == []


def test_a_hand_rule_beats_an_edit(store):
    lrn = mine(store)
    lrn.add_rule("Never say blue", "Ann", avoid=["blue"])
    assert lrn.context("ann@kite.test", max_edits=5).edits == []


def test_a_long_block_drops_examples_then_edits_never_hand_rules():
    lrn = mine(MemoryStore())
    lrn.add_rule("Be kind", "Ann")
    ctx = lrn.context("ann@kite.test", max_edits=5)
    assert "Be kind" in ctx.text(max_chars=10) and "→" not in ctx.text(max_chars=10)


def test_is_private():
    lrn = Learner()
    lrn.record("x", "Deliver to the silver river depot please", "ann@kite.test")
    for who in ("ann@kite.test", "bo@choir.test"):
        lrn.record("x", "keep the answer short and clear", who)
    lrn.refuse("The golden harbour offer stands", "no", "ann@kite.test")
    assert lrn.is_private("Always name the silver river depot") and lrn.is_private("Mention the golden harbour offer")
    assert not lrn.is_private("Keep the answer short and clear")


def test_shared_rules_read_the_texts_once(monkeypatch):
    from ownersedit import core
    built = []
    real = core._Seen
    monkeypatch.setattr(core, "_Seen", lambda pairs: built.append(1) or real(pairs))
    lrn = Learner()
    teach(lrn, ["ann@kite.test", "bo@choir.test"], n=6)
    teach(lrn, ["ann@kite.test", "bo@choir.test"], n=6, opener="Please do not hesitate to call.", start=1)
    assert len(lrn.propose()["proposed"]) >= 2 and len(built) == 1


def test_the_same_edit_is_shown_once():
    lrn = Learner(sent_by_person=True)
    for n in (1, 2):
        lrn.record(f"The kite is red {n}.", f"The kite is blue {n}.", "ann@kite.test")
    assert len(lrn.context("ann@kite.test", max_edits=5).edits) == 1


def test_your_own_finder_of_names():
    def split(text):
        return text.replace("เกาะว่าว", " เกาะว่าว ").split()

    def fill(lrn):
        lrn.record("ส่งของวันนี้", "ส่งของวันนี้ที่เกาะว่าว", "ann@kite.example")
        lrn.record("send it today", "send it to sandytown today", "ann@kite.example")
        lrn.record("ส่งของวันนี้", "ส่งของวันนี้ที่ท่าเรือ", "bo@choir.example")
        lrn.record("send it today", "send it now", "bo@choir.example")
        return lrn
    own, plain = fill(Learner(names=split)), fill(Learner())
    for name in ("ไปเกาะว่าว", "Go to Sandytown"):
        assert own.is_private(name) and not plain.is_private(name)
    assert not own.is_private("ส่งของวันนี้") and not own.is_private("send it") and not own.is_private("unheard of")
    own.record("x", "sandytown", "cy@drum.example")
    assert not own.is_private("Go to Sandytown")                  # two recipients: no longer one's own word

    def broken(_text):
        raise RuntimeError
    assert fill(Learner(names=broken)).is_private("ส่งของวันนี้")      # cannot tell = private
