# Working in this repo

Rules for anyone changing Hesper, AI assistants included.

## Nothing from real meetings in the repo

Hesper is tuned on real meetings, and those stay private. Nothing taken from them goes into the repo, in any form:
not in tests, code comments, examples in docstrings, evaluation generators, demo data, commit messages or pull
requests.

- No names of real people, companies, products, clients or sites that come from a meeting, not even a first name.
- No sentence or phrase copied from one, even a short one, even reworded only a little.
- Invent them instead: names like Ana, Ben, Lucas, Mia; wording like "send the deck", "book the room".
- Evaluation on real meetings is done from a private folder outside the repo; only the numbers (found 52/68…) may
  appear in a commit message.

A local git hook can check staged lines and commit messages against a private word list kept outside the repo. When
it flags a word, rename it; don't skip the check.
