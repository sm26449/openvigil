# Interface tests

Two main Playwright suites, with different purposes. CI also runs `ui-semantic.js`, the isolated suite
of the semantic search screens.

## 1. Isolated regression — `ui-regresie.js` (runs in CI)

Starts a static server for `app/static` and intercepts all of `/api/*` with synthetic data
(`ui-fixtures.js`). **No live instance, database, GPU or cameras** — it runs on any runner with
Chromium. It tests the real JS modules (not a mock-up): the page is the raw `index.html`, and the
key of each text is the Romanian text itself (`app/i18n.py`), so the source is valid Romanian.
(The labels quoted below are the English ones.)

It reproduces exactly the states that the fifth audit flagged as dangerous and that the fixes in
2.0.16 resolved — so that they stay resolved with every change:

| Scenario | What it checks |
|---|---|
| A1 | the AI configuration does not confirm "Saved ✓" after an HTTP 500 |
| A2 | editing a rule that is **off** does not turn it back on (`activ` stays `false`) |
| S1 | a section that did not load **blocks** the global save (it does not write defaults over the configuration) |
| S2 | `0 dBFS` is sent as `0`, not replaced with `-25` |
| C2 | missing telemetry = "checking", never a green "all good" |
| L2 | Enter on a control inside a tile does **not** open HD (only the tile itself does, when focused) |
| T1 | "My account" is a real button, focusable from the keyboard |
| C4 | the camera list at 390px does not overflow the screen |
| P0 | the installable app: manifest, iOS meta tags, icons, the install block |
| M0 | phone, 390 px: no overflow, the playback tools collapsed, the sub-tabs in Settings |
| HD, FL | HD on the phone: swiping between cameras, leaving; a single stream after "Quality" |
| OV | full-screen windows: scrollable content, "Close" within reach |
| BF | multiple selections become checkboxes |
| GR | repeated incidents become a group; the button says how many it affects and can be undone |
| TE | triage on error: "unavailable", not "All quiet"; the alarm only for new critical incidents |
| RD | playback: a new camera clears the context, an error is not "No evidence yet", the real speed is stated |
| VX | export: direct when the footage is complete; with gaps it shows what is missing and offers the continuous parts |
| SR | the retention simulation; saving asks only when it would delete something extra |
| IN | several cameras on a common clock: bands, gaps on the tile, waiting, "Back to the event card" |
| CS | the frames per second for tracking: requested, achieved, failed save |
| TU | the shift report in "While you were away": links, unread parts, the viewer account |
| EX | the alert history in the event card: reasons, channels, error; requested only when opened |
| LV | Live does not rebuild the grid when filtering; the map without a plan; the sub-tab selector |
| UG | the "While you were away" summary and swiping in triage |
| NV, W | links by role, Back, "Next" in the event card; the critical incident outside the page |
| PR, BC | the precision report; the test bench |
| AX | axe-core (WCAG 2.1 AA) on the main screens: desktop, phone, landscape |
| PI | the app installed on a phone (`display-mode: standalone` + the safe areas of an iPhone emulated over CDP), portrait and landscape: no control under the notch, the status bar or the home bar, on the screens, the "More" sheet, HD and a full-screen modal |

```bash
cd tests
npm ci
npx playwright install --with-deps chromium
npm run test:ui      # === node ui-regresie.js
```
Playwright needs Node ≥20. On a host with an older version, run it in a container:
```bash
docker run --rm -v "$PWD/..":/app -w /app/tests \
  -v ov-pw-cache:/ms-pw -e PLAYWRIGHT_BROWSERS_PATH=/ms-pw \
  node:24-slim bash -c \
  'npx --yes playwright@1.65.0 install --with-deps chromium && node ui-regresie.js'
```
It exits with a code ≠0 if any scenario fails. New scenarios are added in `ui-regresie.js`; the
shapes of the `/api/*` responses live in `ui-fixtures.js` (`apiDefaults`), overridden per test.

## 2. Check on a real instance — `ui-test.js` (manual)

Walks through a **live installation** in a real browser: navigation between tabs, Settings, the save
bar, the camera list, the filters, the timeline, keyboard accessibility, the layout on a phone. It
also tests authentication: mandatory login, then a test *viewer* account (restricted to 2 cameras) —
that the UI hides what it should and that the server refuses any change with a 403. The test account
is deleted automatically at the end.

```bash
cd tests && npm install
NVR_BASE=http://127.0.0.1:8079 NVR_TEST_USER=admin NVR_TEST_PASS=your-password npm run test:ui-live
```

## The backend tests
```bash
python -m pytest tests/ -q
```

## What they have caught so far
- the Settings section stayed visible underneath the other pages (`#set` with `display:grid`, an id
  selector, beat `.hidden`, which is a class)
- the header and the filter bars stuck out 170px beyond the screen on a phone
- the same specificity trap was repeated in the rule for narrow screens
- (isolated) false save confirmations after a 500 and a false green without telemetry — see the table
