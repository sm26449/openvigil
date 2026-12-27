# What's new in OpenVigil 2.2.0

*Română: [docs/ro/noutati-2.2.0.md](../ro/noutati-2.2.0.md)*

This guide is for the people who use the interface: what 2.2.0 brings, **where** to find each
feature and **how** to use it. Technical details (formats, API, decisions) are in
[CHANGELOG.md](../../CHANGELOG.md) and in the [manual](manual.md).

In short: faster triage, a property map that knows where things happen, stream choice in HD,
an accessible interface on every screen, Telegram set up in three steps, system alerts that are
not forgotten and, optionally, a persistent semantic search index in PostgreSQL.

The screenshots are taken in demo mode (synthetic cameras), so they show nobody's house.

- [Triage: grouped incidents, thumbnails, swipe](#triage-grouped-incidents-thumbnails-swipe)
- ["While you were away"](#while-you-were-away)
- [Choosing the stream in HD](#choosing-the-stream-in-hd)
- [The property map](#the-property-map)
- [Telegram step by step](#telegram-step-by-step)
- [System alerts through an external service, and cameras that are down](#system-alerts-through-an-external-service-and-cameras-that-are-down)
- [Persistent semantic search and "Teach search"](#persistent-semantic-search-and-teach-search)
- [Interface: navigation, controls, accessibility](#interface-navigation-controls-accessibility)
- [How often incidents are right: Precision](#how-often-incidents-are-right-precision)
- [Lighter on the machine, and each folder on the disk you choose](#lighter-on-the-machine-and-each-folder-on-the-disk-you-choose)
- [Upgrading from 2.1.x](#upgrading-from-21x)

---

## Triage: grouped incidents, thumbnails, swipe

**Where:** Events → **Open**.

![Triage: a group of incidents and thumbnails](../img/2.2.0/en/triaj-1366.png)

- **Groups.** When a camera raises 3 or more incidents of the same type no more than 30 minutes
  apart, they show up as a single card. From the card: **✓ confirm all**, **✕ all false** or
  **Show all (n)** (unfolds them so you can handle them one by one). The guard (operator role) can
  handle groups too, on their own cameras.
- **A picture on incidents.** An incident has a thumbnail of the saved frame closest to the
  moment, when there is one (otherwise the sheet says there is no saved picture and offers the
  clip); clicking it opens the event sheet.
- **More incidents.** The list shows critical incidents first, then the rest, each newest first;
  **Load more incidents** brings up to 480.
- **On a phone: swipe.** On an open incident, swipe **right** to confirm it or **left** for a
  false alarm. **Cancel** stays on screen for a few seconds in case you got it wrong. The
  buttons are still there; swiping is only a shortcut.
- **The incident sheet, in the order you work.** The verdict first (**✓ Acknowledged** / **✕ False alarm**),
  then **Next ›**, which opens the following untreated incident; **▶ Play the moment** and **Clip**
  for evidence; export, case file, search on all cameras and **🖨 Print** live in the
  **Evidence and more** menu.
- **The "Home" filter.** Shows the people that only "home" mode lowered below the incident threshold
  (in "away" mode they would have been incidents), so you can mark them early and the filter learns.
- **Verdicts teach the filter, with approval.** A "false" or "confirmed" on an episode or an
  intruder goes into the camera's learned filter. Operator verdicts wait for an administrator's
  approval in the **To approve** filter (shown only to the admin, when there is something to
  approve); the batch buttons say how many proposals they approve.
- **When the server does not answer,** the list says the incidents could not be loaded, with
  **Retry**, instead of "All quiet". The critical alarm names the camera and has **View incident**.
- **The same car, several cameras.** Cameras that see the same parking spots get the same
  **Served area** (camera panel → AI detection): an arrival or departure seen by several of them is a
  single incident. Without an area, each camera keeps its own incidents.

<p align="center"><img src="../img/2.2.0/en/triaj-telefon.png" width="260" alt="Triage on a phone"></p>

## "While you were away"

**Where:** at the top of **Live**, on its own, when you come back after more than 2 hours.

![The "While you were away" card](../img/2.2.0/en/absenta-1366.png)

The card summarises what happened since you last looked on that device: grouped incidents with
pictures, who came (known faces and number plates) and the cameras that went down. **Got it**
closes it and moves the marker to "now". Each device keeps its own marker.

## Choosing the stream in HD

**Where:** open a camera in HD (click its tile) → the selector next to **Boxes** / **Bookmark**.

![HD with the stream selector](../img/2.2.0/en/hd-1366.png)

| Option | What you see | When to choose it |
|---|---|---|
| **Auto** | starts on the small stream and switches to HD when ready | default |
| **Small stream (camera)** | only the camera's second stream | slow network, mobile data |
| **HD 720p** | the main stream, scaled to 720p | phone, weak Wi-Fi |
| **HD native** | the main stream at the camera's resolution | details (plate, face) |

Only one stream plays at a time, so a phone no longer shows overlapping pictures. In
Recordings, "Small stream" means 720p.

## The property map

**Where:** the **Map** tab. Setup is done by an admin, with **Edit**.

Until now the map was a sketch with cameras and cones. In 2.2.0 it can show what each camera
sees, exactly where people are right now and where people usually walk.

### Click a camera: its picture on the plan

![The camera card next to its cone](../img/2.2.0/en/harta-card-1366.png)

Clicking a camera opens a card with its picture (refreshed every 5 seconds) next to its cone on
the plan, so you can check that what it films matches its place. From the card: **Open HD** or
**Recordings**. Esc or a click outside closes it. On a phone the card appears below the map.

### Setup, in order (admin)

1. **The plan.** **Edit** → **New plan** → **Upload image**: a sketch of the yard, a satellite
   screenshot or an architectural plan (PNG, JPEG or WebP, up to 8 MB).
2. **The cameras.** In the right-hand panel, clicking a camera under "Unplaced cameras" puts it
   in the middle; drag it into place. With it selected: **Viewing direction** and **Cone angle**.
3. **Mounting (optional).** In the same panel, under the camera's picture: **Height (m)** and
   **Tilt (° below horizontal)**: 0 = looking straight ahead, 90 = straight down. The panel
   tells you which stretch of ground the camera sees ("from ~2.4 m to ~42 m").

   ![Editing: camera picture, mounting, scale](../img/2.2.0/en/harta-editare-1366.png)

4. **Property boundary and scale (optional, recommended).** **Boundary** in the edit bar →
   click the property corners in order; close on the first corner (or press Enter). Backspace
   removes the last corner, Esc cancels. In the right-hand panel, enter the real length of the
   sides you know (at least one, ideally two or more); corners can be dragged afterwards.
   From them OpenVigil computes:
   - **the plan scale**: from one side, a single scale; from several, also a check (next to each
     side you see its length on the plan and the deviation; above 10% a warning appears). If the
     plan is a sketch stretched in one direction and the lengths clearly show it (at least 3 sides
     in different directions), the scale is **corrected per direction** and the panel tells you
     how much the plan is stretched;
   - **the corner angles**, **the perimeter** and **the area**, correct even on a distorted sketch.

   ![Property boundary: sides, angles, area](../img/2.2.0/en/harta-limita-1366.png)

   With a scale set, a scale bar appears in the corner, and cameras with a height and tilt draw
   **the ground area they actually see**, with the blind spot under them, instead of the symbolic
   cone. The quick option, without a boundary: **Scale** → click two points of a distance you
   know → how many metres it is.
5. **Calibration on the plan (optional, for live dots and the heat map).** With the camera
   selected → **Calibrate on the plan**. The camera frame and the plan open side by side:
   - click a point **on the ground** in the frame (a path corner, the base of a gate post, the
     corner of the house at ground level), then **the same spot** on the plan;
   - repeat for **4 to 12 pairs**, spread over the whole visible area, not along a line;
   - points can be dragged afterwards; **Undo last point** removes the last pair; **New frame**
     takes a fresh picture;
   - from 4 pairs, **the frame's ground grid** appears on the plan: if it lines up with reality,
     the calibration is good. Each pair's error shows up straight away (in metres if you set a
     scale); a bad pair turns red;
   - **Save**.

   ![Calibration: point pairs and the projected grid](../img/2.2.0/en/harta-calibrare-1366.png)

After calibrating, **the camera's area on the map comes from the calibration** (the image edges
projected onto the plan), not from the height and tilt you entered; the camera panel tells you
which tilt the calibration implies, so you can fix a height you guessed wrong. In the calibration
screen, the dashed orange outline on the plan is the area estimated from the mounting, only as a
guide.

The calibration survives moving the camera's marker. A new plan image clears the scale, the
boundary and the calibrations, because a different plan means different measurements.

### What you get after calibrating

- **Live detections as dots on the plan:** a person (orange) or a vehicle (blue) appears where it
  touches the ground; a faded dot is a detection older than 4 seconds.
- **A heat map of the property:** in the map bar, **No heat / Today / 7 days / 30 days**. It
  combines where people walked across all calibrated cameras: blue where people rarely pass,
  yellow on paths, red where people linger. The choice is remembered.

![Heat map on the plan](../img/2.2.0/en/harta-caldura-1366.png)

> The heat map only uses visits recorded after upgrading to 2.2.0 (older ones have no ground
> point), so it starts empty and fills up over a few days. Calibration is correct for things on
> the ground: a person on a ladder or a bird shows up in the wrong place.

## Telegram step by step

**Where:** Settings → **Notifications** → **Connect Telegram (step by step)**.

![The Telegram assistant](../img/2.2.0/en/telegram-1366.png)

1. **Create the bot:** in Telegram, at @BotFather, send `/newbot`, pick a name and paste the
   token you receive. The token is checked on the spot.
2. **Send the bot a message** (anything). The chat is found automatically.
3. **Save.** You get a test message, so you know it works.

## System alerts through an external service, and cameras that are down

**Where:** Settings → **Notifications** → **Alert service** (optional, admin).

If you run an alert service that accepts `POST /v1/fire` (SMS, Telegram, email, with pauses and
acknowledgement), OpenVigil can send it the system alerts: camera or NVR down and back, disk
full, recording stopped or resumed, failed backup, the daily summary. Fill in **Service
address** and **API key**, then **Test the alert service**. If the service does not answer,
alerts go out on the built-in Telegram bot, as before. The full contract:
[docs/alerts.md](../alerts.md).

**With no setup at all**, two things changed for everyone:

- **A camera that is down is no longer forgotten.** The first alert comes when it goes down, then
  reminders at 4, 8, 16, 32 minutes, 1, 2, 4, 8, 16 hours, then daily, until it comes back. When
  it does, you learn how long it was gone. The schedule survives a server restart.
- **Recording problems are announced once**, when they start, and closed when they go away
  (before, a dead camera logged a "recording gap" every 2 minutes).

## Persistent semantic search and "Teach search"

**Where:** Events → **Snapshots** → the search box and the **Teach search** button; search also
works from the top bar.

- **Better questions.** "When did the bin lorry come?", "how many times did someone pass the
  gate?": the period and camera are applied before results are limited, and the answer shows the
  period covered, the evidence pictures and the first appearance.
- **Teach search.** Pick a description ("white car"), the camera and the period, then mark the
  results **Correct**, **Wrong** or **Uncertain**. Correct examples come first next time, even if
  the model scored them low; wrong ones no longer appear for that description. Details:
  [docs/semantic-feedback.md](../semantic-feedback.md).

![Teach search: two confirmed examples for "colourful circle"](../img/2.2.0/en/invata-cautarea-1366.png)

- **Index in PostgreSQL (optional, admin).** The search index can move from per-day files to
  PostgreSQL (pgvector), with an indexing queue that does not lose days on a restart and with the
  vectors included in the backup. The move is explicit, from the command line, and reversible:
  `scripts/semantic_migrate.py` (prepare → import → verify → activate). Steps:
  [docs/semantic-search.md](../semantic-search.md).

## Interface: navigation, controls, accessibility

<p align="center"><img src="../img/live-telefon.png" width="220" alt="Live on a phone"> <img src="../img/meniu-telefon.png" width="220" alt="The More menu on a phone"></p>

- **The bottom bar on tablets and on phones in landscape too**, with **More** for the other
  screens. In landscape the tools fold away so the video fits. Nothing widens the page any more.
- **Checkboxes instead of Ctrl+click** in every multiple-choice list (they work on touch screens).
- **Less red:** plain motion is orange, red stays for real alarms. The camera's name replaces
  "cam N"; the IP address is no longer on the Live tiles.
- **New names:** the header button is **Health**, the change log in Settings is **Audit**.
- **Numbers that match:** the badge and "open" show the same number; Playback shows the recorded
  duration and the interruptions.
- **Accessibility:** WCAG AA contrast, "Skip to content", real tabs (arrows, Home/End), focus
  that never gets lost, targets of at least 24 px (32 px on touch screens), Esc closes any
  window. The window title tells you which screen you are on.

## How often incidents are right: Precision

**Where:** Events → **⋯** → **🎯 Precision**.

- Over 7, 14 or 30 days: how many incidents were confirmed, how many were false and how many got
  no verdict, per type and per camera. A camera with many false incidents is the first one to
  look at (a zone, a learned filter, a different threshold).
- **Telegram verdicts count too.** ✓ / ✕ under a detection notification now also marks the
  incident from that moment (any ✓ confirms it, only ✕ make it false); a decision taken in triage
  is never overwritten. Verdicts from the last 30 days are applied at startup, so the report has
  data from day one.

## Lighter on the machine, and each folder on the disk you choose

- **The AI service uses far fewer resources:** a few hundred threads instead of ~1900 on a large
  workstation, memory that no longer grows over hours, the GPU wait no longer keeps a core busy,
  and detection reuses the tracking result instead of running the model a second time.
  `go2rtc` no longer starts an `ffmpeg` for every detection frame (from ~2.4 to ~0.5 cores).
- **The incident list loads several times faster,** and semantic search no longer slows tracking
  every 5 minutes.
- **Each large folder on its own disk (admin, optional).** Alarm pictures (`SNAPSHOTS_DIR`),
  datasets and training runs (`DATASET_DIR`, `FINETUNE_DIR`), "Learn the scene" (`SCENA_DIR`), the
  visual search index (`SEMANTIC_DIR`), faces (`FACES_DIR`) and the PostgreSQL database
  (`PG_DIR`) can each live on another disk, set in `.env`. Unset, everything stays in `DATA_DIR`.
  What fits on the big disk and what on the fast one: `.env.example` and
  [docs/operations.md](../operations.md).

## Upgrading from 2.1.x

```bash
sudo ./install.sh --update     # git pull, the new image, restart
```

- **No changes to Compose or `.env` are required.** The database already uses the
  `pgvector/pgvector:pg16` image (now pinned by digest, so a rebuilt `pg16` tag no longer changes it
  under you), and the `vector` extension is created automatically. New optional settings:
  `OPENVIGIL_AI_FIRE`, `OPENVIGIL_AI_ARENE`, `GO2RTC_PROCS` ("Resources" in `.env.example`) and the
  `*_DIR` folders above.
- **Operator verdicts** still change the incident, but feed the learned filter only after an
  administrator approves them (**To approve**). Fill in the **Served area** on cameras that see the
  same parking spots, otherwise each camera keeps its own parking incidents.
- **Semantic search stays on the per-day files** until you move it explicitly
  (see [docs/semantic-search.md](../semantic-search.md)); nothing is recomputed on its own.
- **Map:** existing plans, cameras and cones stay. Mounting, scale and calibration are optional;
  the heat map only fills up with visits after the upgrade.
- **The phone app (PWA):** close it completely once after upgrading, so it picks up the new
  interface.
