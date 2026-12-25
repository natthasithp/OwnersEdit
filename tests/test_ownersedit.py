"""All texts, names and addresses here are made up."""
import json
import random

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
