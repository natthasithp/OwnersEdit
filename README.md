# OwnersEdit

OwnersEdit selects which past edits of AI drafts may be shown to a model as examples, and separates the texts of different recipients.

Edits made by a person to an AI draft are useful as examples for later drafts. An edit made for one customer can contain prices, names or addresses that must not appear in a message to
another. OwnersEdit receives rows from an existing database and returns only those that are permitted for the given recipient.

## Features

- Selection of past edits by recipient, with normalization of addresses and identifiers
- Selection of examples from texts sent without modification, with masked numbers
- Test whether a learned rule is general or contains content of one recipient
- English and Thai
- No model calls, no storage, standard library only

## Install

```bash
pip install ownersedit
```

Python 3.10 or newer, standard library only. English and Thai. It calls no model and stores nothing.

## Quick start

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

## API reference

The package has no configuration file. All settings are arguments.

| Call | Returns |
|---|---|
| `own(rows, recipients)` | the fourth element of the rows that belong to one of `recipients`, in the order given |
| `examples(rows, recipients, limit, usable=)` | the newest different texts, one line each, 20 to 300 characters, numbers as `#`. `usable(text)` is an optional final filter |
| `one_recipients(rule, rows, learned_from, names=)` | `True` when fewer than two known recipients taught the rule, or when it holds text, an address or a name found with one recipient only |
| `mask_numbers(text)` | the text with numbers, dates and times as `#` |
| `recipient_key(value)` | one spelling per recipient, `None` = no recipient |

- `None`, placeholders such as `unknown` or `n/a`, multiple addresses in one value and automated senders such as `noreply@` count as no recipient.
  No rows are returned for them and none are taken from them.
- `Ann <ann@example.com>` and `ANN@example.com` are the same recipient.
- The functions raise an exception if the result cannot be determined. The caller must catch it and show no examples.

## Limitations

- It cannot know that two addresses belong to one customer, or that two customers share one. Hand in all keys of a customer, and one id per
  customer in `learned_from`.
- It knows a name by its capital letter. For Thai, and for names in small letters, pass `names`: a function that returns the words of a text
  that may be a name, without everyday words.
- Confidential content in paraphrased form is not detected. Rules should be reviewed before they apply to all recipients.
- `mask_numbers` hides digits, not numbers written as words.
- An effect on the number of edits has not been demonstrated. On the maintainer's system, the number was already decreasing before the package was introduced.

## Production use

The package is used on the maintainer's production system for every AI draft of an email or chat message to a customer or supplier:

- `own` and `examples` select the owner's previous edits for the same customer and texts sent to that customer without modification, with masked numbers.
- `one_recipients` classifies rules that the system derives from recurring edits. A rule is applied automatically, or, if it contains the wording of one customer, submitted to a person for review.

Derivation of rules, storage of texts and model calls are implemented in the surrounding system and are not part of this package.

## Migration from 0.2.0

0.3.0 is not compatible with 0.2.0: rule learning, storage of pairs and model calls were removed. They remain available in `ownersedit==0.2.0`.

## Releases

Every version is first published as a release candidate, numbered `rc1` and upwards. pip installs a candidate only if the exact version or `--pre` is
specified. The candidate is deployed on the maintainer's production system. If no fault occurs, the same code is published as the final version; otherwise a
corrected candidate follows. This procedure has been in effect since 29 December 2026; 0.3.0 was released before it.

Changes per version are listed in the [CHANGELOG](https://github.com/natthasithp/OwnersEdit/blob/main/CHANGELOG.md).

## The Owners packages

Each one installs and works on its own.

- [OwnersAsk](https://github.com/natthasithp/OwnersAsk): delegates a task to a lower-cost model and returns one size-capped, draft-only packet
- [OwnersEdit](https://github.com/natthasithp/OwnersEdit): selects which past edits the next AI draft may use, separated by recipient
- [OwnersFix](https://github.com/natthasithp/OwnersFix): checks a fix generated by an AI agent for weakened tests and protected paths before it is merged
- [OwnersMask](https://github.com/natthasithp/OwnersMask): replaces personal data in PostgreSQL and MariaDB dumps with consistent synthetic values
- [OwnersNumbers](https://github.com/natthasithp/OwnersNumbers): verifies that every figure in a text occurs in its sources
- [OwnersRead](https://github.com/natthasithp/OwnersRead): converts books and documents into source-checked, searchable notes
- [OwnersSecret](https://github.com/natthasithp/OwnersSecret): masks secret values in the tool output of an AI coding agent
- [OwnersTrace](https://github.com/natthasithp/OwnersTrace): counts the library functions that a test run executes
- [OwnersUpdate](https://github.com/natthasithp/OwnersUpdate): updates a Docker Compose service and restores version and data when a check fails
- [OwnersWord](https://github.com/natthasithp/OwnersWord): permits agent actions only on an order typed by the owner

MIT licensed.

## Development

```bash
pip install -e ".[test]"
pytest
```
