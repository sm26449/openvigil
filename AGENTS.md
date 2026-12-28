# AGENTS.md — OpenVigil

Guide for coding agents (Claude Code, Codex, Cursor, Copilot). Public: it contains nothing about any
particular installation. The details of a machine (paths, local ports, deploy commands) live in a
local `CLAUDE.md` / `CLAUDE.local.md`, ignored by git: **if it exists, read it after this one** — it
takes precedence for everything that concerns that machine.

## 1. What the project is, in 5 lines

Self-hosted NVR (AGPL): continuous recording, live/playback in the browser, AI detection on the GPU,
incident triage, a property map, semantic search. **A single Docker image**, five services in
Compose, `host` network: `web` (Flask, interface + API), `ai` (the models, GPU), `record`
(recording), `go2rtc` (video streams), `db` (PostgreSQL + pgvector).
The code is in Romanian (module names, functions, comments); the interface is ro + en.

## 2. Before you search: the map

**Read `docs/module.md` first** — every module, by domain, with its role and a "Where is…" table for
what is NOT where you would expect it. It is generated from the docstrings and checked in CI.
The first line of any module's docstring says what it does: `head -3 app/<modul>.py` is enough.

Proven traps (each one has cost entire sessions of searching):

| You are looking for | It is in | Does NOT exist |
|---|---|---|
| authentication, 2FA, sessions | `app/users.py`, `app/totp.py`, `app/routes_auth.py` | `app/auth.py` |
| who is allowed to do what | the `guard()` guard in `app/server.py` (`VIEWER_GET`, `OPERATOR_ACTIONS`), `app/scoping.py` | — |
| the version | `config.py` in the **root** | `app/version.py`, `pyproject.toml` |
| the go2rtc configuration | `gen_go2rtc.py` in the **root** | `app/gen_go2rtc.py` |
| case files | `app/cases.py` | `app/dosare.py` |
| the chain of custody (segments) | `app/lant.py` | `app/segmente.py` |
| archive, retention | `app/record.py` | `app/arhiva.py` |
| the event log | `app/jurnal.py` (PostgreSQL, the `events` table) | `data/events.jsonl`, `events.db` (leftovers) |
| schema migrations | `MIGRARI` in the module concerned + `db.aplica()` | `app/schema.py` |
| security tests | `tests/test_authz.py`, `test_auth_2fa.py`, `test_stream_proxy.py`, `test_audit.py` | `tests/test_security.py` |
| HTML / CSS | `app/static/index.html`, `app/static/style.css` (one of each) | `templates/`, `css/` |
| a Python package | `app/` is **flat**: `import jobs`, no `__init__.py` | — |
| HTTP routes | the `app/routes_*.py` blueprints; `/api/journal` is in `routes_automation.py`, the map + home/away mode in `routes_operare.py`, semantic search in `routes_analytics.py` | — |

The large files (1200–2200 lines: `style.css`, `index.html`, `js/60-setari.js`,
`js/50-camere.js`, `js/40-evenimente.js`, `server.py`, `semantic.py`): find the function or the
selector with `grep -n`, then read only that range. Do not read them whole.

## 3. Glossary (the code is in Romanian)

harta = property map · redare = playback · inregistrare = recording · jurnal = event log ·
incident / triaj = incident triage · dosar / cases = evidence case · probe = evidence holds ·
lant = chain of custody · marcaje = bookmarks · setari = settings · camere = cameras ·
mod acasa/plecat/noapte = home/away/night · escaladare = alert escalation (external service) ·
absenta = "While you were away" · omografie = homography camera→plan · plan_metrica = plan scale ·
scena ("Învață scena", Learn the scene) = change detection learned per camera · paznic = watchdog ·
masca = privacy mask · releu = authenticated stream relay (`stream_proxy.py`).

## 4. The architecture that matters

- **Web ↔ AI:** `web` does not load models; it talks to `ai` through `app/ai_client.py`
  (contract in `docs/ai-contract.md`). A script that imports `detect`/`semantic` directly in the
  `ai` service needs `detect.IS_HOST = True` (and `semantic.IS_HOST = True`), otherwise it
  delegates back to the service.
- **The video stream:** the browser does **not** talk to go2rtc. go2rtc listens only on 127.0.0.1;
  the browser goes through the authenticated relay `app/stream_proxy.py`, which accepts only
  published stream names and rechecks access periodically.
- **An event:** `hooks.emit(tip, cam, **date)` → `rules.on_event` (log + rules + actions) →
  `mqtt.publish_event` → webhook. Notifications: `notify.py`, `push.py`, `escaladare.py`.
- **Long work = a job:** `jobs.submit(...)` → 202 + `/api/jobs/<id>`; in the UI through `runJob`.
- **Imports:** `server.py` registers the blueprints, and `routes_*` import from `server`
  (`current_user`, `_visible_ids`, `get_cameras`). Many imports are deferred into functions
  precisely to break cycles: do not move them to the top of the file.
- **The interface:** ES modules with no build step (`app/static/js/NN-ecran.js`, entry point
  `app.js`). A variable written from several modules → `state.js` (`S.x`). Explicit export/import,
  checked by `scripts/module_check.py`. Every `innerHTML` goes through the `` html`` `` template
  (strict CSP).

## 5. Non-negotiable rules

1. **Public repo.** Nothing about a real installation in git: camera names, IPs, domains,
   passwords, tokens, screenshots. Local reports go in `docs/audits/` (excluded from git).
2. **No image from real cameras** in the repo, documentation, site or release. Screenshots are
   taken on a demo instance with synthetic data, or blurred.
3. **New text in the interface:** `t("text românesc cu diacritice")` (the Romanian text, with
   diacritics) + a line in `app/static/i18n/en.json`. CI fails on missing keys (`i18n_check.py`) and
   on text without diacritics (`diacritice_check.py`).
4. **New Python module:** a docstring on the first line + a domain in `DOMENII` in
   `scripts/module_index.py`, then `python3 scripts/module_index.py --scrie`.
5. **A schema change** = a numbered migration in `MIGRARI`, never an ad-hoc `ALTER`.
6. **pytest does NOT run on the production database**: `tests/conftest.py` empties the `events`
   table. Run it only on a disposable PostgreSQL, marked with `OPENVIGIL_TEST_DB=1`
   (the protection and the reason are described at the top of `conftest.py`).
7. **Commits:** Conventional Commits in Romanian, with no references to AI assistants in the
   message. Push, PR, merge, tag **only at the explicit request** of the human; public releases are
   rare (at most once a week), development and testing are done locally.
8. **Do not restart `record` or `go2rtc` without announcing it**: it interrupts recording.
9. **Secrets come from the environment**, never from chat or from code; do not print them in output.
10. **Public documentation is written in English** (the README, the manual and the what's-new pages
    also in Romanian); `CHANGELOG.md` is in English only.

## 6. Domain logic that agents have got wrong

- **Camera geometry:** the height and tilt are entered by a human, approximately. When a
  calibration (homography) contradicts them, **do not overwrite the human's values**: show the
  difference and propose. The ground zone of a calibrated camera comes from the calibration.
- **The map plan is not uniformly scaled:** a single m/px factor is not enough. The scale comes from
  the property boundary with known side lengths (an anisotropic metric), with angles and area.
- **System alerts** go out through the external notification service (`escaladare.py`, contract in
  `docs/alerts.md`); the NVR's Telegram bot is the fallback. The real contract has more states than
  `ok`: handle all of them before falling back.
- **Everything is taught from the interface**, not from scripts: labels, semantic examples,
  verdicts. A new learning feature gets a UI.
- **The phone and the installed PWA are first-class platforms**: check at phone width and in
  full-screen mode, not just on the desktop.
- **Work is done in phases**: one phase, tested, verified, then the next; at the end an audit, then
  publication.

## 7. Checks before saying "done"

```
python3 -m compileall -q app scripts config.py gen_go2rtc.py
python3 scripts/module_check.py && python3 scripts/module_index.py
python3 scripts/i18n_check.py && python3 scripts/diacritice_check.py
python3 scripts/site_check.py            # only when site/ changed
# pytest only with OPENVIGIL_TEST_DB=1 on a test database; interface regression: cd tests && npm run test:ui
```

After changing an HTTP route: the backend tests do not touch the routes, so also check on a running
instance, authenticated. Report exactly what passed and what did not.
