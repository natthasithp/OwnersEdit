# OwnersEdit

**Which past edits may the next AI draft see?** Your AI writes a draft, you change it and send it. The next draft should learn
from that, without showing one customer's text to another. OwnersEdit picks the rows that are safe to show.

Built for a one-person company run with AI agents. It is shaped by how one owner really uses it every day; if you work
the same way, it should fit you too.

`pip install ownersedit` · Python 3.10+, standard library only, MIT licensed. English and Thai. No model, nothing stored: you hand
in the rows from your own database.

## Use

```python
from ownersedit import examples, mask_numbers, one_recipients, own

# the edits made for this same customer: rows = (recipient, draft, text sent, anything of yours)
mine = own(rows, ["ann@example.com", "C-1042"])          # every key this customer is stored under

# texts you sent to this customer unchanged, newest first, numbers masked: rows = (recipient, text, when)
shown = examples(sent_rows, ["ann@example.com", "C-1042"], limit=2)

# a rule for everybody: may it go out by itself? rows = (recipient, draft, text sent)
if not one_recipients("Leave out the closing offer of help", all_rows, learned_from=["C-1042", "C-7"]):
    adopt()                                               # two customers taught it, and it repeats nobody's own words
```

| Call | Answers |
|---|---|
| `own(rows, recipients)` | your `anything` of the rows that belong to one of `recipients`, in the order given |
| `examples(rows, recipients, limit, usable=)` | the newest different texts, one line each, at most 300 characters, numbers as `#` |
| `one_recipients(rule, rows, learned_from, names=)` | `True` = keep it from everybody: fewer than two known recipients taught it, or it holds text, an address or a name found with one recipient only |
| `mask_numbers(text)` | numbers, dates and times as `#` |
| `recipient_key(value)` | one spelling per recipient, `None` = nobody |

## What the code guarantees

- **Nobody gets nothing.** `None`, a stand-in such as `unknown` or `n/a`, several addresses at once, or a robot such as `noreply@`
  is not a recipient: no row is given to it and none is taken from it.
- **One mailbox is one recipient.** `Ann <ann@example.com>` and `ANN@example.com` are the same.
- **It raises when it cannot tell.** Catch it on your side and show nothing.

## What it cannot guarantee

- It cannot know that two addresses belong to one customer, or that two customers share one. Hand in all keys of a customer, and
  one id per customer in `learned_from`.
- Names are known by their capital letter. For Thai, and for names in small letters, pass `names`: a function that gives the words
  of a text that may be a name, without everyday words. A reworded secret can still pass: read a rule before it goes to everybody.
- `mask_numbers` hides digits, not numbers written as words.

Learning rules, storing pairs and asking a model were part of 0.2.0 and are gone. Pin `ownersedit==0.2.0` if you use them.

Part of the same family: [OwnersWord](https://github.com/natthasithp/OwnersWord) (the person's yes before an agent acts) and
[OwnersNumbers](https://github.com/natthasithp/OwnersNumbers) (is that figure in your data?). None needs another.
