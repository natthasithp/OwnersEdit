# Changelog

## 0.1.0

First release.

- `record`, `propose`, `approve`, `context`: rules learned from (AI draft, text really sent) pairs, used once a person approved them.
- Texts and rules of one recipient stay apart from all others; an unclear recipient gets shared rules only. `identify=` plugs in
  your own register.
- Hand rules beat learned ones; failed model calls are counted; `forget`, `trial`, `review` and `trend`.
- English and Thai, no dependencies, works without a model.
- Alpha: tried on made-up texts and on one company's mail. Whether drafts really need fewer edits is not proven yet; `trend()`
  shows it for yours.
