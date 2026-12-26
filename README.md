# OwnersEdit

**Learns lasting writing rules from the edits a person makes to AI drafts. Kept apart per recipient, used only once approved.**

Your AI writes a draft, you change it and send it. The next draft has the same faults. OwnersEdit keeps the pairs
(draft, text really sent), finds the changes you make again and again, and proposes them as short rules. You approve
or refuse each one; approved rules go into the next draft prompt.

`pip install ownersedit` · Python 3.10+, standard library only, MIT licensed. English and Thai. Works without a model; with one it also finds
habits that never use the same words twice.

## Use

```python
from ownersedit import Learner, SQLiteStore

learner = Learner(SQLiteStore("edits.db"), model=my_model)   # model: prompt -> text, optional

# after every send
learner.record(draft, sent, recipient="ann@example.com", kind="mail")

# now and then
for rule in learner.propose()["proposed"]:
    print(rule.recipient or "everybody", rule.text, len(rule.evidence))
    if input("Use this rule? ") == "yes":
        learner.approve(rule.id, by="Sam")         # or approve(..., text="my wording"), reject(...)

# before every draft
prompt += learner.context("ann@example.com", kind="mail").text()
```

| Call | Does |
|---|---|
| `add_rule(text, by, recipient=, keep=, avoid=, topic=)` | a rule set by hand, in force at once |
| `approve_example(pair_id, by)` | lets one sent text be shown as an example, to the same recipient only, numbers masked |
| `refuse(draft, why, recipient)` | keeps a draft you threw away, with the reason |
| `note(pair_id, text)` | your own one-line summary of an edit |
| `is_private(text)` | does a text repeat words found with one recipient only? For shared rules you keep elsewhere |
| `reject(rule_id, by, forever=)` | not a rule; it can come back on new edits, with `forever=True` never |
| `retire(rule_id, by)` | takes a rule out of use, history stays |
| `forget(recipient)` | deletes that recipient's texts and rules; shared rules left without enough evidence are deleted too |
| `trial(rule_id, write)` | drafts old requests with and without the rule and compares both with what was really sent |
| `review()` | approved rules the person goes against lately: at least 2, and at least half, of the last 5 chances |
| `trend()` | median share of the draft that had to change, now and before |

## What the code guarantees

1. **Texts of one recipient never reach another.** No recipient, a stand-in such as `unknown` or `n/a`, several addresses
   at once, or a robot such as `noreply@` gets shared rules only. `Ann <ann@example.com>` and `ANN@example.com` are one
   recipient. The learner checks every row itself, also when your store returns too many rows or the wrong one.
2. **Nothing learned is used before a named person approved it.** One exception, off by default: with
   `Learner(sent_by_person=True)` you say that the person sends every text themselves. Then their own texts, and with
   `context(..., max_edits=n)` their latest edits, are shown to that same recipient without another approval.
3. **A rule set by hand wins**, also when it is written after the learned one. It is checked when a rule is proposed,
   approved and read.
4. **A failed model call is counted as failed**, never as "nothing to learn".

A rule needs 3 different pairs, 75% of the chances, and for a rule for everybody 2 different recipients. All three can
be changed, not switched off. A phrase is learned only from texts that were edited, not written anew: at least half of
the shorter text must be found in the other one (`min_kept=0.5`; 0 = learn from every pair, with many weak proposals). A short
text with several small changes can count as written anew. For a rule written by a model, the 75% counts the edits the model itself lists for and
against it. At most 10 proposals come out of one run.

## What it cannot guarantee

- A clash **in meaning** between a hand rule and a learned one is only seen through `keep`, `avoid`, `topic="length"`, a
  phrase quoted in the hand rule, or your own `conflicts(hand_text, learned_text)`. Without these the prompt says the
  hand rule comes first, and that is up to the model.
- A shared rule that a **model** wrote is checked for text, names written with a capital, and ids that belong to one
  recipient. A reworded secret, or a Thai name inside a sentence, can pass. For names, pass your own finder as
  `names`. Read shared rules before approving them, or use `share=False`.
- With `share=True` one prompt to your model holds the one-line preferences of several recipients. Each call that reads
  whole texts holds one pair. **Your model provider sees the texts**: choose one you may send them to.
- Texts are stored as they are, unencrypted. Protect the database file.
- Thai is cut into written clusters, not words, so a proposed phrase can start or end inside a word. Pass a word
  segmenter as `tokenizer` for cleaner phrases, or fix the wording when approving.
- `recipient` should be a stable id: a string, an int or a UUID; anything else counts as unknown. An id with an `@` must
  be a mail address, and one with `,` `;` `<` or `>` counts as unknown. Many stand-ins for "unknown" are recognised, not
  all: pass `None` when you do not know. Capitals count, except in mail addresses.
- The package cannot know that two addresses belong to one customer, that two customers share an address, or which
  mailboxes are your own. Tell it: `Learner(..., identify=my_register)`, a function from address to account id, or `None`
  for nobody. Set it from the start and keep it: pairs are stored under the answer it gave then. `forget()` looks under that
  answer today, the plain address and an account id. When it fails, `context()` gives shared rules only and the other calls raise.
- A pair recorded without a recipient cannot be found by `forget()`.
- Numbers, months and weekdays are never learned. Other facts can be: a name you always correct for one recipient is
  proposed for that recipient. Reject it if it is not a rule.
- Without a model, very short changes are not learned, except Thai polite words (ค่ะ, ครับ, ดิฉัน, ผม).
- 200 pairs of 300 words took 2 to 20 seconds without a model on a small ARM server, depending on the texts. Run `propose()` in the
  background, not in front of a user.

## How this differs

- **Style tools for one voice** (edit-learner, mannerism, Gradata) also turn edits into rules. We found none of them keeping
  every person you write to apart. If you only want one voice, they are a good choice.
- **Mail assistants** (inbox-zero) learn from your replies too, inside a whole mail application. This is a small part for
  your own.
- **Agent memory** (Mem0, Letta, LangMem) stores far more than writing rules. This does one thing, and a person approves it.
- **Prompt optimisers** (GEPA) rewrite a prompt against a score. This adds short rules you can read and take out.

Seen in December 2026, from their public pages.

## Your own storage

Four methods: `put(table, key, doc)`, `get(table, key)`, `all(table)`, `delete(table, key)`. `doc` is a plain JSON dict.
See `store.py`.

## Ideas taken from others

Ideas only; no code was copied.

- [PRELUDE / CIPHER](https://github.com/gao-g/prelude) (MIT): one line of preference per edit, the edit distance as the measure
- [GEPA](https://github.com/gepa-ai/gepa) (MIT): a change must prove itself on examples (`trial`)
- [Mem0](https://github.com/mem0ai/mem0) (Apache-2.0): write in the language of the texts, do not repeat known rules
- [Letta](https://github.com/letta-ai/letta-code) (Apache-2.0): rules the learner cannot change, a size limit, history
- Writer's Loop by xxsang (MIT): a corrected fact is not a style, explicit beats inferred
- Gradata (Apache-2.0): show rules the person has gone against
- [edit-learner](https://github.com/migueluisoliveira/edit-learner) (MIT): two opposite rules cannot both be in use, recent edits
  count, say what was left out of the prompt
- [mannerism](https://pypi.org/project/mannerism/) (Apache-2.0): the best proven rules first
- skill-smith by niiutaa: "not now" and "never" are different answers
- [inbox-zero](https://github.com/elie222/inbox-zero) (AGPL-3.0): "would this still be right in a later message?", mail text is data
- draftdiff by blakehallisey-arch (MIT): count against every chance, a moved phrase is not a change
- decision-context-memory by NimaVahdat (MIT): a few short rules beat many raw examples

Part of the same family: [OwnersWord](https://github.com/natthasithp/OwnersWord) (the person's yes before an agent acts) and
[OwnersNumbers](https://github.com/natthasithp/OwnersNumbers) (is that figure in your data?). None needs another.
