# Contributing

Bug reports and ideas are the biggest help. For a problem, make a report first: **Settings > About > Make a diagnostics report**. It leaves out names, addresses and keys.

Especially useful: channels other than email and ntfy, large Immich servers, and phones that behave oddly.

## The parts

| Folder | What it is |
|---|---|
| `server/` | Python, FastAPI and SQLite. `rules.py` decides, `watcher.py` checks every 15 minutes, `sender.py` sends, `messages.py` holds the wording |
| `web/` | The admin panel: SvelteKit and `@immich/ui`, built into static files the server hands out |
| `docs/` | Phone help, and the README's pictures |
| `scripts/` | The Immich API check, the README's buttons and screenshots |

## Run it

The panel with made-up people, no server needed:

```bash
cd web
npm install
npm run dev
```

Then open http://127.0.0.1:5199. To work against a real server instead, start it with `python -m immissing` (it uses `IMMISSING_DATA_DIR`, default `/data`) and run `npm run dev:live`.

## Test

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -e '.[test]'
.venv/bin/python -m pytest
.venv/bin/mypy --strict immissing
```

In `web/`, run `npm run check` and `npm run build`. To try the image: `docker build -t immissing .`

## Dependencies

`server/requirements.txt` and `web/package-lock.json` hold the exact versions the image is built with. Dependabot opens pull requests to update them once a month, and each one runs the tests and builds the image.

A weekly job checks that the newest Immich still offers what immissing reads. By hand, for a certain release: `python scripts/check_immich_api.py v4.0.1`

## Send a change

If you'd like to send code, open an issue first, so we can agree on it before you put work into it.

**Code is only merged after its author has signed a contributor agreement.** You keep the copyright to your part, immissing stays available under the AGPL 3.0 or later, and HomeLabineer may also offer it under other licenses. There's no agreement to sign yet: it will be written when the first change needs one. Until then, pull requests are read but not merged.

- immissing only ever reads from Immich. Changes that write to it won't fit.
- Nobody gets a message by surprise: a person is only messaged on a channel the admin verified for them.
- Wording lives in both `server/immissing/messages.py` and `web/src/lib/messages.ts`. Keep them the same.
- On-screen text is plain American English: short, for home users, and buttons say what happens.
- Add a test for what you fix.
- Don't put real names, addresses or keys into code, tests or issues.
- Don't copy code or styles from Immich's main repository. `@immich/ui` is fine.

## Release

The version is written once, in `server/pyproject.toml`; the panel reads it from there.

1. Bump the version there, run `python3 scripts/badges.py`, and add a section to [CHANGELOG.md](CHANGELOG.md), grouped as Added, Changed, Fixed, Removed and Security.
2. Merge, then tag the commit `v<version>` and push the tag. The build checks that the tag matches, and publishes the image as `<version>` and `latest`.

For new screenshots, run `node scripts/screenshots.mjs` with the panel (`npm run dev`) running.
