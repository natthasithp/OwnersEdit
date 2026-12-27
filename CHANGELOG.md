# Changelog

## 0.3.0

One set: only what its owner's system runs every day. **Not compatible with 0.2.0.**

- New: `own`, `examples`, `one_recipients` and `mask_numbers`, plain functions over the rows you hand in.
- Removed: `Learner`, the stores, proposing and approving rules, hand rules, model calls, `forget`, `trial`, `review`, `trend`.
- `recipient_key` and the checks for one recipient's words are the same as in 0.2.0.

## 0.2.0

- `context(..., max_edits=n)`: the person's latest edits to the same recipient, as a note or as before → after, numbers masked.
  Only with `Learner(sent_by_person=True)`, which also shows sent texts as examples without `approve_example`. Off by default.
- `refuse(draft, why, recipient)`: a draft that was thrown away, with the reason.
- `note(pair_id, text)`: your own one-line summary of an edit.
- `is_private(text)` and `recipient_key(value)` are public: the checks for shared words and for "this is nobody".
- `Learner(names=...)`: your own finder of words that may be a name. A shared rule may hold none that is found with one recipient
  only. Without it a Thai name or a name in small letters can slip through: only capitals and copied text are noticed.
- Checking shared rules reads the texts once per run, not once per rule.
- Stored data of 0.1.0 is read as it is. Pairs written by 0.2.0 have one more field, so 0.1.0 cannot read them.

## 0.1.0

First release.

- `record`, `propose`, `approve`, `context`: rules learned from (AI draft, text really sent) pairs, used once a person approved them.
- Texts and rules of one recipient stay apart from all others; an unclear recipient gets shared rules only. `identify=` plugs in
  your own register.
- Hand rules beat learned ones; failed model calls are counted; `forget`, `trial`, `review` and `trend`.
- English and Thai, no dependencies, works without a model.
- Alpha: tried on made-up texts and on one company's mail. Whether drafts really need fewer edits is not proven yet; `trend()`
  shows it for yours.
