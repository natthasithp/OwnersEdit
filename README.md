# OwnersEdit

Picks which of your past edits the next AI draft may see, and keeps every customer's text apart.

An AI writes a draft, you change it and send it. The next draft should learn from that change. But an edit made for one customer can hold
their prices, names or addresses, and those must not turn up in a mail to somebody else. OwnersEdit takes the rows from your own database
and returns only the ones that are safe to show.

In our own system it runs for every AI draft of a mail or a chat message to a customer or supplier:

- It picks the owner's earlier edits for that same customer, and texts he sent them unchanged, with the numbers masked.
- When the same kind of edit keeps coming back, our system proposes a rule for all drafts. OwnersEdit decides whether that rule may be used
  by itself, or holds one customer's own words and has to be read by a person first.

Finding the rules, storing the texts and asking the model are our own code and not in this package.

## Install

```bash
pip install ownersedit
```

Python 3.10 or newer, standard library only. English and Thai. It calls no model and stores nothing.

## Example

```python
from ownersedit import examples, mask_numbers, one_recipients, own

rows = [  # (recipient, draft, text sent, anything of yours)
    ("ann@example.com", "Dear Ann, ...", "Hello Ann, the truck comes on Monday.", "edit 1"),
    ("Bob <bob@example.com>", "Dear Bob, ...", "Hello Bob, no truck this week.", "edit 2"),
    ("C-1042", "Dear Ann, ...", "A shorter text for Ann.", "edit 3"),
]
ann = ["ANN@example.com", "C-1042"]        # every key this customer is stored under

own(rows, ann)
# ['edit 1', 'edit 3']

sent = [("ann@example.com", "Your 12 bags leave on 7 May at 09:30.", "2026-12-01")]    # sent unchanged: (recipient, text, when)
examples(sent, ann, limit=2)
# ['Your # bags leave on # May at #.']

pairs = [(who, draft, text) for who, draft, text, _ in rows]
one_recipients("Leave out the closing offer of help", pairs, learned_from=["C-1042", "C-7"])
# False: two customers taught it and it holds nobody's own words, so it may be used for everybody
one_recipients("Greet Bob first", pairs, learned_from=["C-1042", "C-7"])
# True: keep it from everybody

mask_numbers("12 bags on 7/5/2026 at 09:30")
# '# bags on # at #'
```

## Functions

There is no settings file. Everything is an argument.

| Call | Returns |
|---|---|
| `own(rows, recipients)` | your `anything` of the rows that belong to one of `recipients`, in the order given |
| `examples(rows, recipients, limit, usable=)` | the newest different texts, one line each, 20 to 300 characters, numbers as `#`. `usable(text)` is your own last check |
| `one_recipients(rule, rows, learned_from, names=)` | `True` when fewer than two known recipients taught the rule, or when it holds text, an address or a name found with one recipient only |
| `mask_numbers(text)` | the text with numbers, dates and times as `#` |
| `recipient_key(value)` | one spelling per recipient, `None` = nobody |

- `None`, a stand-in such as `unknown` or `n/a`, several addresses at once and robots such as `noreply@` are nobody. Nobody gets no rows, and
  no rows are taken from it.
- `Ann <ann@example.com>` and `ANN@example.com` are the same recipient.
- The functions raise when they cannot tell. Catch that on your side and show nothing.

## Limits

- It cannot know that two addresses belong to one customer, or that two customers share one. Hand in all keys of a customer, and one id per
  customer in `learned_from`.
- It knows a name by its capital letter. For Thai, and for names in small letters, pass `names`: a function that returns the words of a text
  that may be a name, without everyday words.
- A secret in other words can still pass. Read a rule before it goes to everybody.
- `mask_numbers` hides digits, not numbers written as words.
- Whether drafts need fewer edits because of it is not proven. In our own system the number was already falling before we started using it.

0.3.0 is not compatible with 0.2.0: learning rules, storing pairs and asking a model are gone. Pin `ownersedit==0.2.0` if you use them.

## Releases

A new version is published as a trial first, with a number that ends in `rc1`. pip gives you a trial only when you ask for it, by that exact number or
with `--pre`. We run the trial on our own server. If nothing breaks, the same code is published as the real version. If something does, we fix it and
publish the next trial. We started this on 29 December 2026; 0.3.0 came out before that.

What changed in each version is in the [CHANGELOG](https://github.com/natthasithp/OwnersEdit/blob/main/CHANGELOG.md).

## The Owners packages

Each one installs and works on its own.

- [OwnersAsk](https://github.com/natthasithp/OwnersAsk): hands a whole task to a cheaper model and returns one small packet
- [OwnersEdit](https://github.com/natthasithp/OwnersEdit): picks which past edits the next AI draft may see
- [OwnersFix](https://github.com/natthasithp/OwnersFix): checks a fix an AI made by itself before it goes in
- [OwnersMask](https://github.com/natthasithp/OwnersMask): turns a database dump into a copy with made-up people in it
- [OwnersNumbers](https://github.com/natthasithp/OwnersNumbers): checks that every figure in a text stands in its sources
- [OwnersRead](https://github.com/natthasithp/OwnersRead): turns books and documents into checked, searchable notes
- [OwnersSecret](https://github.com/natthasithp/OwnersSecret): hides secret values in what an AI coding agent reads back
- [OwnersTrace](https://github.com/natthasithp/OwnersTrace): counts the library functions your tests really call
- [OwnersUpdate](https://github.com/natthasithp/OwnersUpdate): updates a Docker Compose service, and rolls it back with its data when the check fails
- [OwnersWord](https://github.com/natthasithp/OwnersWord): lets an AI agent act only on an order the owner typed

MIT licensed.

## Development

```bash
pip install -e ".[test]"
pytest
```
