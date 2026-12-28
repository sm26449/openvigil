# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/) and [Conventional
Commits](https://www.conventionalcommits.org/).

Entries up to 2.3.0 were translated from Romanian; the original is kept in
[docs/ro/istoric-schimbari.md](docs/ro/istoric-schimbari.md).

## [Unreleased]

### Added
- **An alarm for detection itself.** Once a day every camera is compared with its own last week; you get
  one message when a camera reports far more than usual (a parked car, a decorated tree taken for a
  person) or has seen nothing for two days. Also shown in Health.
- **The first start shows what to do.** With no camera yet, Live offers three steps (scan the network,
  enter an address, try it with the demo cameras) instead of an empty screen; an account without access
  to any camera is told to ask the administrator.
- **Detection is chosen when a camera is added**, in the form and after a network scan (ticked by
  default). Until now it stayed off, without saying so. New demo cameras have it on.
- **The installer speaks English** (Romanian on a Romanian system, or `--lang ro`) and asks which disk
  should hold the recordings; `--recordings DIR` does the same from a script.
- **A new manual**, organized by what you want to do, with screenshots from the demo mode; and
  [Cameras](docs/cameras.md), the models in daily use and what works on each.

### Fixed
- A parked car that the detector saw only now and then at night was announced again at every sighting,
  hundreds of times. After a few announcements in exactly the same place it is now treated as parked.
- The page that checks a clip showed the interval as `20261227T094530Z`, which reads as UTC although it is
  local time; it now shows date and time. It also mentioned a date from the author's own installation.
- The README and the manual said a case file holds pictures and a signed list. It holds clips, notes and
  their SHA-256 fingerprints.
- On the AI and Settings screens the page title covered the main menu when scrolling.
- The default camera group kept its Romanian name in the English interface.
- The "Add camera" form showed the ONVIF port for Hikvision cameras too, and could run off a short screen.

### Changed
- The documentation is in English, with an [index](docs/README.md) and a
  [getting started](docs/getting-started.md) guide. The README, the manual and the what's-new pages
  are also in Romanian. The old manual, a log of design decisions, is now
  [Design notes](docs/en/design-notes.md). The Node-RED example is `docs/node-red-example.json`,
  with English names.

## [2.3.0] — 2026-12-27

### Added
- **Host hardware health.** From inside the container, OpenVigil now reads ECC memory errors, the
  memory the kernel has taken out of use and the temperatures (CPU, NVMe, graphics card), and a
  timer on the host writes the SMART state of the disks, including those behind a RAID controller
  (`scripts/gazda_smart.py`). They are shown in the health centre (the "Hardware" card) and
  announced through the new `nvr_gazda` alert (`gazda` = host): uncorrectable errors immediately,
  corrected errors and retired memory when they grow (at most once a day), temperatures above the
  threshold for 15 minutes, every SMART deterioration. A last successful backup older than 36 hours
  also opens an alert. A faulty memory module had piled up billions of corrected errors before
  anyone noticed.
- **Metrics for Prometheus.** `GET /metrics` provides the history that the health centre does not
  have: cameras, the tracking pass, frame readers, AI models, graphics card memory, host hardware
  and the backup. Off until a dedicated token is generated in Settings → Detection →
  Automations (it allows nothing else). A ready-made Grafana dashboard is in `docs/grafana/openvigil.json`.
- **The tracking test bench** (`scripts/banc.py`, `docs/tracking-benchmark.md`): real clips cut from
  recordings, with what should come out of them (objects, crossings, episodes), run in isolation
  through exactly the production tracking code; a score per clip and a comparison with an earlier
  run. The AI → "Test bench" screen: the clip with the lines and the "in" direction drawn over it,
  the fields for what actually happened, the differences from the last run and the "Run the bench"
  button (a job).

- **Check before export:** if something is missing from the interval, a dialog shows the gaps, the
  protection, the recompressed segments and those without a fingerprint, and offers only the
  continuous parts; the same for a case file's ZIP. The manifest and the evidence sheet say which
  segment each part of the clip comes from.
- **Tracking frames per second, per camera** (the camera panel): 2.5 (usual), 5 or 7.5, with the
  rate actually achieved written underneath. Above 2.5, matching is also done on enlarged boxes, so
  that fast cars are counted; the other cameras slow down a little. On the test bench: 72 of 87
  checks exact at 4 real frames per second, against 52 at the usual rate.
- **Investigation on a common interval:** when playing several cameras, each has its own coverage
  band and they all run on the same clock. A camera without footage says until when it is missing
  and comes back by itself; the address keeps the whole group. From the event record, search or the
  map, "Back" reopens exactly the place you left.
- **The shift report:** "While you were away" also shows recording gaps, cameras left without AI
  analysis, events recovered late and the last backup; each one leads to playback, to the filtered
  event log or to Settings. The viewer account sees it too, only for its own cameras.
- **Old minor incidents can close by themselves** (Settings → "How alarms are grouped"; off by
  default). Critical ones are always left to a person; whatever was closed automatically can be
  reopened and does not teach the filter.
- **Automatic "Away", based on phones** (off by default): everyone enrols their phone from "My
  account", and when all of them have been missing from the Wi-Fi for 15 minutes (adjustable) the
  mode switches to "Away", then switches back when the first one returns. A mode chosen by a person
  stays, and the weekly schedule does not disarm an empty house.
- **Sound recognition, on trial** (off by default): the alarm of a smoke detector, by the rhythm of
  its beeps, and breaking glass, with a local model. During the trial it only takes notes, with the
  sound attached, and you say what was real. It also tells you which cameras report a microphone but
  hear nothing.
- **Demo mode shows a house, not test bars.** The four demo cameras film a house drawn in 3D, where
  a person comes home and a car drives past; detection really does find them. Demo cameras added
  earlier stay as they were.
- **The camera panel.** Next to a camera's image you see what has happened since your last visit,
  with snapshots and with crossings close together gathered into a single row, plus what detection
  sees right now and why it ignores something. A click takes you to that moment in the recording. On
  a phone it is a bottom sheet, with the number of new items on the button. From the same place you
  give the "Real" / "False" verdict and see how the camera is set up.
- **Evaluation set for detection.** In AI → Annotation you label frames taken at random from the
  recordings, and `scripts/set_proba.py masoara` says how many objects the model finds, how many it
  misses and how many it invents.
- **Fixed things mistaken for a person.** Whatever always appears in the same place (a decorated fir
  tree, a post) is shown as such in the panel; a "False" stops the announcements from that box, and
  the spot can be removed at any time.
- **Fire and smoke in the picture, on trial** (off by default): a dedicated detector looks at the
  tracked cameras every few seconds and notes, with a snapshot, what it sees several times in the
  same place; if AI descriptions are on, their model gives a second opinion. "False" raises the
  threshold in that place. The model is trained locally, from public images
  (`scripts/foc_antreneaza.py`).
- **Home Assistant over MQTT** (off by default): the cameras appear there by themselves (person,
  vehicle, animal, connection), together with the home / away / night mode and the number of open
  incidents. Changing the mode over MQTT can be turned off, and an old command retained on the
  broker no longer changes the mode on reconnect.
- **Clip link that expires**: from playback or from an event's record, the administrator gives
  someone without an account a copy of at most 10 minutes, for one hour, one day or 7 days. The page
  shows nothing else, the link can be withdrawn at any time, and on expiry the copy is deleted.
- **The alert explained:** the event record shows the mode at the time, the severity, the rules that
  fired or were stopped (and why), the AI check, the channels tried and whether the verdict reached
  the filter or is waiting for approval. The history is kept for 30 days.
- **Notifications:** a Telegram outage no longer stops the email, and the bot token no longer
  appears in the server log on a sending error.
- **Retention simulation:** Settings → Recording shows, per camera, what would stay, be moved and be
  deleted with the values in the form. Saving asks only when the change would delete something
  extra; the same goes for a camera's own retention period or for switching it to "on motion".
- **The backup status** now also says "no backup after the deadline" or "the directory is not
  available", not just "old" (alert and the `backup_state` metric).
- **Falls:** the alert says whether the AI check confirmed, was unavailable or is disabled.

- **The graphics card does less wasted work.** Crops go to the model at a fixed shape: every new
  size cost ~1 s of preparation (now ~25 ms), which meant almost every search on the enlarged image.
  4:3 and 16:9 cameras are no longer padded to match each other: the tracking pass over 18 cameras,
  244 → 169 ms.

### Fixed
- **Calibration on the map** rejected ("the points do not give a valid transformation") any camera
  whose frame showed the horizon at a small tilt. Points on the ground are now accepted, and the sky
  stays outside the plan.
- **The watermark time was ahead** (MP4 exports, the event record, the case file ZIP), by up to 17
  seconds on cameras with infrequent full frames. The watermarked clip now starts exactly at the
  requested second. For evidence, export old watermarked clips again.
- **Recordings with events deleted before their time** on "on motion" cameras: the cleanup compared
  old segments with the snapshots from the last few days. When the events or the archive cannot be
  read, the segments are kept. Times take the switch to daylight saving time into account.
- **Case files and evidence:** the entry in the case file and the protection of the material are
  written together or not at all; protected material can no longer be re-encoded, and the report
  shows the fingerprint of the original and of the re-encoded copy. Case files with unprotected
  material are flagged.
- **Tracking** lost the second object in the frame (the identity counter was reset on every frame).
- **Events:** those received while the database is down wait on disk and enter the event log only
  once; a duplicate no longer goes out a second time over MQTT or webhook; rules judge by the time
  and mode at the moment the event happened, and the siren, the relay and the announcement no longer
  start for old events.
- **A job cancelled** before it starts no longer runs.
- **Triage:** the recalculated severity feeds the filters, "Critical" shows the whole queue, not
  just the first page; the group buttons say how many incidents they affect, show up to three frames
  and can be undone.
- **Playback:** changing the camera or the day clears everything that belonged to the old one;
  errors appear as errors, with "Retry"; the time takes gaps and the real speed into account; the
  segment that crosses midnight appears in both days.
- **Live:** the dot is neutral until the first frame, the status also appears as text, and filtering
  no longer restarts the streams. **The map** without a plan is visible on a phone and has "Create
  the first plan". On a phone, Settings and AI have a selector with all the sections.
- **Hidden gaps on export:** an interrupted segment was counted as whole, so the watermark could
  show a wrong time after it. Its real duration is now measured.
- The recordings' codec is read again after it is changed on the camera itself.
- **A parked car** is no longer announced at every movement around it: the search on the enlarged
  crop now asks the parking register, including when only half the car is visible or it had been
  lost from view at dusk. A small car passing behind it is still announced.
- **False departures from parking:** a car cut off by the edge of the frame, whose box changes
  height, had "left" and "parked" again dozens of times a day. It now leaves only when it no longer
  covers the spot.
- **Licence plates** are searched for on the crop of the car, not on the whole reduced frame, and on
  up to four HD frames of the crossing. On real recordings, the plate is found in all 42 crossings
  tested, against 4 before; reading it still depends on how clear the image is.
- **"Learn the scene"** no longer fills the event log with rain, shadows, leaves and "nothing": one
  example per spot is kept every three hours, the rest are counted and appear in the camera panel.

### Changed
- Webhooks and rule actions go through bounded queues, not through one thread per delivery.
- Graphics card memory in the health centre is read with `nvidia-smi`, not through `torch`: the
  `web` service no longer keeps a CUDA context open (~90 MiB of VRAM) just to display it.

## [2.2.1] — 2026-11-30

Preparation for smaller machines (6 cores, 32 GB): a nightly backup without memory spikes, full
recovery from a backup, services that stop within seconds, heavy jobs that no longer steal the CPU
from tracking, and signals that show early when something can no longer keep up.

### Upgrade note (existing installations)
- **New Compose file:** the services get `cpu_shares` and `oom_score_adj` (the order when memory
  runs out, with negative values for recording and the database). Docker without privileges
  (rootless, unprivileged LXC) may refuse the negative values and not start the services: put
  `OOM_ADJ_INREGISTRARE=0` and `OOM_ADJ_DB=0` in `.env`. The memory limits (`*_MEM`) are optional,
  with no limit by default. On upgrade, all services are recreated (recording stops for a few
  seconds).
- **The nightly backup format is new (v2).** Old backups can still be restored with the new version;
  a new backup can **not** be restored with 2.2.0 or older. Keep the old backups until you have
  successfully restored a new one. The backup temporarily uses space in `DATA_DIR` (as much as the
  largest table in the database; on an installation with 18 cameras, ~3 GB).
- **The "slow tracking" alert is sent from a pass of 0.8 s** (previously 1.2 s): an installation
  that constantly runs at about 0.9 s will receive it after the upgrade, without anything having
  broken.
- **New alert types for the external service:** `nvr_video_gpu` → `nvr_video_gpu_revenit`, plus the
  `fara-cadre` (no frames) and `cititoare` (frame readers) episodes of `nvr_urmarire_lenta` (slow
  tracking) (`docs/alerts.md`). Without their templates on the service, they are sent through the
  fallback bot.
- **The `go2rtc` log no longer shows stream interruptions** (and masks the credentials in
  addresses); they are now read from the `ai` log: `[ai-read] camN: fluxul s-a intrerupt` (the
  stream was interrupted).
- `web`, `ai` and `record` stop within seconds on `docker compose stop` (previously, as PID 1
  processes, they ignored the signal and were killed after 25 s).

### Added
- **Signals in the health centre** (the "Intelligence" card): video encoding on the graphics card,
  the tracking pass, the cameras from which tracking receives no image, the streams decoded too
  slowly, the visual index vectors whose snapshots are missing. The backup card (Settings → Tools)
  says when a backup is in progress and warns when the last good backup is older than 36 hours.
- **New alerts:** video encoding on the graphics card (NVENC) down, after 3 failed probes in a row
  (`nvr_video_gpu`, closed on recovery; `/healthz` shows `video_gpu`); a camera from which tracking
  no longer receives an image although it responds (the `fara-cadre` episode); frame readers that
  decode below 90% of real time (the `cititoare` episode). `/health` on `ai` shows
  `cititoare_lente`, `fara_cadre`, `ritm_necunoscut`, `scena_aruncate`, `emit_coada` and the time of
  the last semantic reconciliation.
- **Log of long passes:** a tracking pass of more than 1 s is written to the `ai` log with the time
  per stage (frames, waiting for the graphics card and who was holding it, inference, the rest), the
  number of boxes and the host load. Status → AI has the duration of the detection cycle
  (`detect_ciclu`).
- **The backup also contains the locally trained detector** (`data/yolo11n.pt`, the labels in
  `data/finetune`) and the examples learned by "Learn the scene"; the training set pictures, on
  request ("Include the training set pictures", Settings → Tools).
- `scripts/restaureaza-backup.py --inlocuieste-cheia`;
  `scripts/semantic_migrate.py reconcile [--forteaza]`.
- New optional settings in `.env` (the "Resurse" (resources) section of `.env.example`, with the
  values for 32 GB): `WEB_MEM`, `AI_MEM`, `DB_MEM`, `RECORD_MEM`, `GO2RTC_MEM`; `AI_CPU`,
  `RECORD_CPU`, `GO2RTC_CPU`, `DB_CPU`, `WEB_CPU`; `OOM_ADJ_INREGISTRARE`, `OOM_ADJ_DB`;
  `OPENVIGIL_JOB_FIRE`; `PG_SHARED_BUFFERS`, `PG_EFFECTIVE_CACHE`, `PG_WORK_MEM`,
  `PG_MAINTENANCE_MEM`.

### Changed
- **The nightly backup is built as a stream, not in memory.** The whole archive sat in RAM three
  times (built, copied, encrypted): for a ~2.6 GB backup, ~20 GB in `web` at backup time — on a 32
  GB machine, enough for the system to kill a service. The tar now goes straight through encryption
  into the file in 8 MB chunks (under 500 MB of memory however large the backup is, measured), and
  the database tables go through temporary files in `DATA_DIR` (encrypted if the host encrypts it),
  not in `/tmp`. The v2 format: each chunk carries the backup id, its index and the end marker, so a
  chunk that is missing, moved or taken from another backup, or a truncated backup, is refused
  before anything is written; the manifest is written atomically; the backup leaves the file cache
  as it is being written. A write error, an interrupted backup (resumed automatically once, with an
  alert), two backups from different processes (file lock), a file deleted or a link broken while
  the backup runs are handled without a falsely "successful" backup and without stopping what should
  not be stopped.
- **Video encoding on the graphics card (NVENC) is checked again.** The probe ran only once, when
  `web` started: if the driver was not ready or failed after an update, HD, playback and exports
  stayed on the CPU until a restart. It is now repeated every 2 minutes while NVENC is missing and
  every 30 while it works; switching to the CPU takes 2 failed probes in a row. Export with a
  watermark or privacy mask decodes on the graphics card (measured: ~7 times less CPU, 2 times
  faster; the filters stay on the CPU, the output is `yuv420p` with limited range), and on a
  graphics card error it is retried once on the CPU.
- **The order when memory runs out.** Compose sets the order (`oom_score_adj`): first `web`, then
  `ai` and the database, with recording (`record`, `go2rtc`) last; heavy jobs (exports, training)
  die before the service that started them (`choom` +500). Optional limits per service; for 32 GB,
  only on `web` and `ai` (on the database and on recording, the limit would squeeze the file cache).
- **Heavy jobs yield the CPU.** Between services, the weights in Compose decide (`cpu_shares`:
  tracking, recording and go2rtc 3 times ahead of `web`, where exports run); inside a service,
  export, clips, time-lapse and training run with `nice` and a thread limit, and the frame
  extractions of time-lapses share a common budget, with one thread each (`ionice` only on disk
  schedulers that honour it, e.g. bfq). The "Learn the scene" classification holds the graphics card
  only for the model it shares with tracking.
- **Training makes room for itself on the graphics card:** it unloads the description model (VLM, ~7
  GB), which is not loaded again until training ends, and refuses clearly if ~6 GB are still not
  free.
- **Tracking no longer depends on a slow `web`.** Events from the tracking loop were sent to `web`
  through a synchronous HTTP call (up to 5 s): a busy `web` stopped tracking on all cameras. They
  now go through a queue with its own thread, in order; `web` stopped or slow = spool on disk,
  delivered in order, including after a restart. `detect.json` is read again only when it changes
  (it was 45 times per second).
- **Startups no longer keep the services busy.** The snapshot cleanup when `web` starts no longer
  requires the full reconciliation of the semantic index; `record` starts recording immediately, and
  retention runs in parallel. The size of the recordings in Settings → System is reused for one
  minute, and the chain of custody reads only the fingerprints in its window (not ~97,000 every
  minute).
- **Grid playback on Auto comes at 720p**, not at the camera's resolution; a stream requested
  without a quality level and the same level requested explicitly no longer start two transcodes.
- Face ID loads only detection and recognition from `buffalo_l`; models that fall back to the CPU
  respect the `OPENVIGIL_AI_FIRE` thread limit instead of 8 fixed threads.
- **PostgreSQL memory is set from `.env`**; `jit` off, WAL compressed, `/dev/shm` of 512 MB for
  parallel queries.

### Fixed
- **Restoring from a backup also restores the database.** `scripts/restaureaza-backup.py` only
  unpacked the archive (the tables would have ended up in `data/pg/`, over the database directory)
  and failed at startup anyway (it could not find `config.py`). It now first checks that the
  database responds, verifies the whole backup, unpacks it separately, creates the schema, loads the
  tables in a single transaction verified against the manifest and only then puts the files in
  place, including over the separate Compose mounts; an error before that leaves the installation
  untouched and without temporary directories. The key you supply becomes the installation's key;
  the procedure also stops `go2rtc`, so that it regenerates its configuration. Tested end to end on
  an empty Compose installation with a real backup: all tables, identical values. The steps:
  `docs/operations.md`.
- **Visual search vectors are no longer deleted en masse while the snapshots are missing.** The
  reconciliation at `ai` startup deleted from the index any vector whose snapshot was missing; on a
  rebuilt or moved machine, started before the snapshots were copied, that meant ~900,000 lost
  vectors. Now nothing is deleted from a day or a camera where almost all snapshots are missing
  (more missing than present, from 200 up): the vectors stay, `/health` on `ai` shows them
  (`semantic_reconciliere.amanate`), and once the snapshots are copied they reconcile by themselves;
  for a deliberate deletion: `semantic_migrate.py reconcile --forteaza`.
- **`web`, `ai` and `record` stop within seconds** (as PID 1 they ignored SIGTERM and were killed
  after 25 s). `record` stops the ffmpeg processes first, so that the segments in progress close
  cleanly; `ai` moves its event queue to the spool.
- **Camera passwords no longer reach the `go2rtc` log.** go2rtc wrote the source address, with the
  camera's user and password, on stream interruptions and on errors of `ffmpeg:` sources. The
  container log now goes through a filter (`sed`) that replaces them with `***`, and the `streams`
  module writes only errors; go2rtc remains PID 1.
- **Privacy mask without a graphics card:** without NVENC, HD and playback showed the unmasked
  image, while the Live grid and tracking of the masked camera had no image; they all now have a CPU
  variant (playback up to 2×).
- "Back up now" pressed while the nightly backup is running immediately answers "already running",
  instead of waiting and making another whole backup.

## [2.2.0] — 2026-11-28

**Highlights** — Faster triage, a calmer and more accessible interface, a persistent
semantic search index, system alerts that are not forgotten, and a property map that shows
where things happen. **Where to find each feature and how to use it, with screenshots:**
[What's new in 2.2.0](https://github.com/sm26449/openvigil/blob/main/docs/en/whats-new-2.2.0.md)
· [Ce e nou în 2.2.0](https://github.com/sm26449/openvigil/blob/main/docs/ro/noutati-2.2.0.md).
- **Triage that scales.** Repeated incidents from the same camera are grouped into one card with
  "confirm all / all false"; every incident shows the nearest saved frame; on a phone you swipe
  right to confirm or left for a false alarm, with Undo. A "While you were away" card on Live
  summarises what happened since you last looked.
- **A learning filter you control.** A "false" or "confirmed" in triage teaches the camera's
  filter; operators' verdicts wait for an administrator's approval (*To approve*). A known face no
  longer clears a stranger next to it, a frozen or repeated frame no longer confirms a person, and
  a car seen by several cameras of the same *served area* is one incident, not one per camera.
- **Triage that tells the truth under load.** A server error says "could not be loaded" with Retry
  instead of "All quiet"; the incident list loads several times faster; the critical alarm names the camera,
  opens the incident and rings only for new criticals.
- **Choose the stream in HD**, like a commercial NVR: Auto, the camera's small stream (fast, little
  data), or HD 720p / native — only one stream on screen at a time.
- **Accessible and usable on every screen.** WCAG AA contrast, real tabs and landmarks, keyboard
  focus that never gets lost, 24 px minimum targets; the bottom navigation now also covers tablets
  and phones in landscape; multi-selects became checkboxes that work on touch screens.
- **Connect Telegram in three steps** — paste the bot token, send the bot a message, done; the chat
  ID is found automatically.
- **Semantic search in PostgreSQL (optional).** The index can move from per-day files to pgvector,
  with a persistent indexing queue, a "teach the search" workflow and binary backup of vectors.
- **System alerts through an external alert service (optional).** Camera/NVR down, disk full,
  recording stopped, failed backups and the daily summary can go to a service speaking
  `POST /v1/fire`, which owns SMS, rate limits and acknowledgement; the built-in bot stays as the
  fallback. A camera that is down now gets reminders (4, 8, 16, 32 min, 1–16 h, then daily) until
  it comes back, and recording problems are announced once instead of every two minutes.
- **A property map that knows where things are.** Click a camera on the plan to see its live
  image next to its view cone; set the mounting height and tilt, measure the plan's scale with
  two clicks or trace the property boundary with the side lengths you know (the scale is checked,
  and corrected per direction for a stretched sketch; angles and area come with it), and each
  camera draws the ground area it really sees. Calibrate a camera with 4+
  matching ground points and its detections appear live as dots on the plan, plus a heat map of
  where people walk across the whole property.
- **Know how often incidents are right.** Events → ⋯ → 🎯 Precision shows, over 7/14/30 days,
  confirmed, false and unjudged incidents per type and camera; Telegram ✓ / ✕ now count as triage.
- **Lighter on the machine.** The AI service runs with a fraction of the threads and stable memory,
  detection reuses the tracking result, and `go2rtc` no longer spawns an `ffmpeg` per frame.
- **Each large folder on the disk you choose** (`SNAPSHOTS_DIR`, `PG_DIR`, `SEMANTIC_DIR`, …),
  all optional; unset, everything stays in `DATA_DIR`.

### Upgrade note (existing installations)
- No changes are needed in Compose: the database already uses the `pgvector/pgvector:pg16` image,
  and the `vector` extension is created by itself at startup.
- The database image is now pinned by digest (`pgvector/pgvector:pg16@sha256:484e…579f`), the same
  in Compose and in CI: a rebuild of the `pg16` tag no longer changes the database underneath an
  installation. If you had another build of `pg16`, this one is downloaded on upgrade (still
  PostgreSQL 16, the data stays compatible).
- Semantic search stays on the per-day files (`data/semantic/*.npz`) until you move it explicitly:
  `scripts/semantic_migrate.py` (prepare → import → verify → activate). The import resumes after an
  interruption and verifies every vector, and `export`/`rollback` take you back to files without
  recomputing on the GPU. Details: `docs/semantic-search.md`.
- If the interface is installed as an app on your phone, close it completely once after the upgrade.
- The heat map on the plan uses only episodes recorded after the upgrade (old paths do not have the
  ground point) and only cameras calibrated on the plan: it is empty at first and fills up in a few
  days.
- **Operators' verdicts** still change the state of the incident, but enter the learned filter only
  after an administrator approves them (Events → Open → *To approve*). Administrators' verdicts go
  in directly, as before.
- **Parking duplicates** (the same car seen by several cameras) are now merged only between cameras
  with the same *Served area* (camera panel → AI detection). Without it, each camera keeps its own
  incidents: fill in the field on the cameras that see the same parking spaces.
- New optional settings in `.env` (the "Resurse" (resources) section of `.env.example`):
  `OPENVIGIL_AI_FIRE`, `OPENVIGIL_AI_ARENE`, `GO2RTC_PROCS`. The default values also suit a PC with
  4–6 cores.
- If the recordings disk and the data disk are different, each now gets its own space alert: at the
  first start you may receive two alerts instead of one.

### Added
- **How often incidents are right.** Events → ⋯ → 🎯 Precision shows, over 7, 14 or 30 days, how
  many incidents were confirmed, how many were false and how many got no verdict, per type and per
  camera.
- **Verdicts given on Telegram also handle triage.** ✓ / ✕ under a detection notification now also
  marks the incident from that moment (the presence episode, the intruder, the unknown face on the
  same camera): any ✓ makes it confirmed, only ✕ marks make it false. A decision made in triage is
  not overwritten. Verdicts from the last 30 days are applied at startup, so the report has data
  from day one.
- **Each large folder on the disk you choose.** Besides recordings, archive and backups, the alarm
  snapshots (`SNAPSHOTS_DIR`), the training examples and runs (`DATASET_DIR`, `FINETUNE_DIR`),
  "Learn the scene" (`SCENA_DIR`), the visual search index (`SEMANTIC_DIR`), the faces (`FACES_DIR`)
  and the PostgreSQL database (`PG_DIR`) can now each sit on another disk, with their own variable
  in `.env`. Unset, everything stays in `DATA_DIR`, as before. The list, with what fits on the large
  disk and what on the fast one: `.env.example` and `docs/operations.md`.

- **Triage teaches the filter.** A "false" or "confirmed" given in triage on an episode or an
  intruder now enters the memory of the learned filter, like ✕ / ✓ under Telegram notifications: the
  location comes from the episode's path (or, for an intruder, from the confirmation box, now kept
  in the event; for older incidents, from the nearest frame with boxes), and a change of mind
  replaces the old verdict. The filter is turned on from the camera panel ("Learned filter") or from
  the recommendation that appears when a camera has many incidents marked false. Until now it could
  only be turned on from the configuration file, and triage verdicts did not feed it at all.

- **The "Home" triage.** A new filter in triage shows the people that only the "home" mode lowered
  below "warning" (in "away" mode they would be incidents). Until now they dropped out of triage
  while you were at home, so a repeated false alarm (a fixed object mistaken for a person) could not
  be marked and did not reach the learned filter — and then it went off the first time you left.
- **Map: the camera image on the plan.** Clicking a camera opens a card next to it (below the map on
  a phone), with its image refreshed every 5 s, the mounting and the "Open HD" / "Recordings"
  buttons; the card sits on the side opposite the cone, so you can compare the image with the place
  on the plan. Esc or a click outside closes it.
- **Map, editing: the thumbnail and the mounting geometry.** The side panel shows the selected
  camera's image, the slider values and two optional fields: height (m) and tilt (° below
  horizontal), saved in `data/harta.json` (`inaltime`, `inclinare`; validated 0–50 m, 0–90°). From
  them the panel estimates the stretch of ground the camera sees.
- **Map: the plan's scale and the ground area seen.** "Scale" in editing: two clicks on a known
  distance + the real metres (`scara` on the plan in `data/harta.json`, validated; a new image
  deletes it). Once the scale is set, a scale bar appears, and cameras with height and tilt draw
  their real ground area (the frame outline projected onto the ground, with the blind spot under the
  camera, cut at 60 m / the horizon) instead of the symbolic cone. The camera card avoids the
  drawing.
- **Map: calibrating cameras on the plan (homography) and live detections as dots.** "Calibrate on
  the plan": pairs of points on the ground, in the frame and on the plan (4–12), with the projected
  ground grid and the error of each pair in the preview; the server computes the homography
  (`app/omografie.py`, normalised DLT, validation: points spread out, no collinear triple). The map
  then shows the person / vehicle at the spot where they touch the ground
  (`GET /api/harta/<plan>/live`, every 2 s, only while it is open). The calibration survives moving
  the marker and is deleted with a new image.
- **Map: the property boundary and the scale from known sides.** "Boundary" in editing: the corners
  of the property, in order, and the real length of the sides you know. From them
  `app/plan_metrica.py` computes the plan's measure: a single scale from 1–2 sides, and with 3+
  sides in different directions, corrected per direction when the plan is a stretched sketch (only
  when the deviations are not measurement noise). The panel shows each side on the plan, with its
  deviation, the corner angles, the perimeter, the area and warnings. The ground area, the scale bar
  and the calibration error use the same measure. The corners can be dragged; the boundary sits
  above the cameras, so that it can still be grabbed.
- **Map: a calibrated camera's ground area comes from the calibration** (the image outline projected
  onto the plan, cut at the horizon / 60 m), not from the height and tilt estimated by eye; the
  panel says what tilt follows from the calibration at the height entered. In the calibration
  screen, the camera position and the area estimated from the mounting appear on the plan as a
  reference when you pick the points.
- **Map: the heat map on the plan.** The "No heat / Today / 7 days / 30 days" selector in the map
  bar gathers the feet of the people in the episodes of all calibrated cameras into a single heat
  map of the property (`GET /api/harta/<plan>/heatmap`). The path points of new episodes also keep
  half of the box height (`[x, y, jumătate]`, the last value being the half-height; compatible with
  old readers), from which the ground point is computed; old paths are only counted.
- **System alerts through the external alert service** (optional, the `POST /v1/fire` contract):
  camera or NVR down/back, disk full, recording stopped/resumed, recording gaps and loops, failed
  cleanup and backup, missing streams, noise, the rules' "notification" action and the daily summary
  go out as `nvr_*` types, with episodes (`idempotency_key` + `resolved`) for states that close by
  themselves. The service decides the channels (SMS, Telegram, email), the pauses and the
  acknowledgement; the built-in bot stays as the fallback when the service does not respond or does
  not know the type. Confirmed intruders (a person) and unknown people get a copy (`nvr_intrus` in
  away/night mode, `nvr_intrus_acasa` otherwise). New card in Settings → Notifications, with a test.
  See `docs/alerts.md`.
- **A camera that is down is no longer forgotten:** the first alert when it goes down, then
  reminders at 4, 8, 16, 32 minutes, 1, 2, 4, 8, 16 hours, 1 day and then daily, until it comes
  back; on recovery, "after how long". The schedule survives restarts (`data/camere_cazute.json`),
  and a camera already down when the server starts is announced (previously it was silently moved to
  the offline state).
- **Triage by groups:** 3+ incidents from the same camera, of the same type, at most 30 minutes
  apart, become one card with "✓ confirm all", "✕ all false" and "Show all"
  (`POST /api/incidents/stare-bloc`, the same per-camera visibility rule as for a single incident;
  also allowed for the guard, i.e. the operator role). "Load more incidents" brings up to 480.
- **A thumbnail on every incident:** the saved frame nearest to the moment (for an episode, from the
  interval in which the person was there); a click opens the event record.
- **Swiping in triage on a phone:** right confirms, left marks a false alarm, with "Cancel".
- **"While you were away":** when you return after more than 2 hours, a card on Live with the
  grouped incidents and snapshots, who came (known faces and plates) and the cameras that went down
  (`GET /api/rezumat/absenta`).
- **Choosing the stream in HD:** Auto / Small stream (camera) / HD 720p / HD native, with a single
  stream on screen; in Recordings, "Small stream" means 720p.
- **"Connect Telegram (step by step)":** the token is checked, the chat is found by itself after a
  message sent to the bot, and saving sends a test message (it also works when the bot is already
  listening).
- **Semantic search in PostgreSQL (optional):** pgvector vectors, a persistent queue with leases and
  retries, a resumable import with full verification, export and return to files without a GPU,
  binary backup of the vectors with transactional restore.
- **"Teach search"** from the interface: verdicts per concept and image, examples kept in PostgreSQL
  and in the backup, browsing through the archive, recovery of confirmed examples below the
  threshold.

### Security
From the code and security audit of the 2.2.0 candidate, for public exposure:
- **The stream relay** gives the browser only the published streams (live, HD, playback), by full
  name: the internal stream `cam<id>_main` (the raw mainstream, without the privacy mask) is no
  longer accessible. Anyone not allowed to talk through the camera (viewer) receives live without
  the talk channel.
- **Through the relay, not even the administrator can reach the go2rtc administration API any more**
  (the configuration with the camera passwords, rewriting it, restarting, the list of sources): only
  streams and frames. The "go2rtc" link is gone from the interface; stream status is in Health.
- **Open streams are closed** when the session is revoked, the account deleted or the camera
  withdrawn (rechecked every 20 s); they no longer run until the browser closes them.
- **2FA:** activation requires the account password, does not replace a factor that is already
  active and signs out the other sessions; the ticket between password and code does not survive a
  revocation.
- **The audit log** no longer keeps tokens and keys (Telegram, the alert service, the language model
  — any field that looks like a secret, at any level) and is readable only by its owner (0600).
- **Exported case files** can be downloaded only if all the cameras in the ZIP are still allowed for
  the account.
- **Push notifications** go only to the browsers' push services (Google, Mozilla, Apple, Microsoft),
  not to an arbitrary address (SSRF).
- **A new installation** generates a random password for PostgreSQL; `changeme` is flagged at
  installation and at startup.
- **The plan image** is opened only as PNG/JPEG/WebP and is fully decoded before saving; a test
  makes sure that Pillow's FlashPix module stays inaccessible (advisory GHSA-5x8w-8jj5-q52h, which
  requires `olefile`, absent from the image).
- The GitHub actions in CI and release are pinned by SHA.

### Changed
- **Navigation:** on a tablet (≤ 1100 px) and on a phone in landscape (≤ 500 px high) navigation is
  in the bottom bar with "More"; a new screen opens from the top; nothing widens the page on a phone
  any more; a phone in landscape folds the tools so that the video has room.
- **Unified controls:** selects, fields, buttons and "Choose file" have the theme's style; multiple
  selections (Ctrl+click) are checkboxes; numeric fields no longer stretch across the full width;
  the Live bar has a single toggle style; the active mode shows its name ("🏠 Home"); the tabs in
  Settings and AI sit on one scrollable row on a phone.
- **Less visual noise:** plain motion is orange (red stays for real alarms); the IP is gone from the
  Live tiles (the admin sees it on mouse hover and in Cameras); the camera name replaces "cam N";
  Snapshots load in pages of 60.
- **One name for each thing:** the header button is "Health" (the health centre), the change log in
  Settings is "Audit".
- **Numbers that match:** the badge and "open" show the same number (with "99+"); Playback shows the
  recorded duration and the interruptions; Vehicles explains readings older than 7 days.
- `/api/incidents` computes the queue only once for the list and the count.

### Accessibility
- WCAG AA contrast everywhere (`--link`, `--alarm-text`, the incident badge, no link in the default
  blue).
- `<main>` landmark, "Skip to content", the window title says the current screen.
- Titles on cards, bars and windows (HD, Settings, overlays, my account, adding a camera) use the
  theme's text colour, not fixed white (UX-01).
- Correct ARIA roles: real tabs with arrows and Home/End; the timeline is no longer a "slider" with
  buttons inside it; labels on the scrollable areas, the search and the camera checkboxes.
- The camera panel receives focus, closes with Esc and returns focus to the row.
- Targets of at least 24 px (32 px on touch screens), text of at least 12 px, dark `color-scheme`
  for native controls and a focus outline in the Windows "high contrast" mode.

### Fixed
- **Triage no longer declares "All quiet" when the server does not respond.** An error in the
  incident list showed "0 open · No open incidents. All quiet.", exactly like an empty queue. It now
  says that the incidents could not be loaded, with *Retry*; on automatic refresh it keeps the list
  you saw, with its time. The badge no longer disappears on an error, and on recovery the same
  critical incident does not ring a second time. The same for the map: an error no longer appears as
  "no plan".
- **Detection no longer runs the model a second time on the same frames.** Tracking and detection
  ran the same model on the same stream of each camera, separately; detection now takes the result
  of the last tracking pass (same model, same classes and thresholds — the alarm decision is the
  same) and runs inference itself only for cameras without a fresh result (measured: 95% of frames
  reused).
- **`go2rtc` no longer starts an `ffmpeg` for every detection frame.** Detection requested a JPEG
  capture every 1.5 s per camera, and `go2rtc` started a new process for each one (~9 per second):
  ~2 cores consumed by `go2rtc`, almost all in the system kernel. The frame now comes directly from
  the tracking frame reader, already decoded (measured: `go2rtc` from ~2.4 to ~0.5 cores).
- **The AI service's memory no longer grows over time.** Freed frame buffers stayed in the process
  memory (from ~4 to 17 GB in a few hours); they now go back to the system.
- **The AI service uses far fewer resources.** Every camera stream opened for tracking started ~71
  decoding threads, every ONNX session (Face ID, plates) a pool as large as the number of cores, and
  the compute libraries the same: on a workstation with 56 cores, ~1900 threads. The decoders now
  have 2 threads and the other pools 4 (`OPENVIGIL_AI_FIRE`). Frames are converted to an image only
  as often as needed (at most 10/s, instead of all of the camera's 25/s). Memory no longer grows
  over time because of allocator fragmentation (`OPENVIGIL_AI_ARENE`). `go2rtc` runs on 4 cores
  (`GO2RTC_PROCS`).
- **Semantic search no longer slows tracking down every 5 minutes.** The reconciliation of the
  persistent index re-read the whole index (~900,000 rows), ran `stat` on every snapshot and went
  through all the scene events every 5 minutes: ~2 minutes of work during which the tracking pass
  doubled (up to 2.6 s). Now only today and yesterday are checked every 5 minutes, and the full
  reconciliation runs at startup and once every 6 hours, with pauses that let tracking run.
- **The incident list is several times faster.** The per-day snapshot index was emptied completely
  when open incidents covered more than 8 days, so it was rebuilt on every request, and the settings
  were re-read from disk three times per event. The interface makes a single request at a time (the
  "open" list also feeds the badge), and a late response no longer overwrites a new one.
- **The critical alarm names the camera** and has the *View incident* button, which opens the event
  record. It rings only for critical incidents that appeared after the app was opened (those already
  open are shown by the badge), with the date when it is not today's; after it disappears it no
  longer catches taps, and a tap on it closes it.
- **Messages also appear above windows:** with the event record open, an error is visible in the
  record, not under the overlay. Errors stay for 6 s; on validation, focus goes to the wrong field.
  A hung incident request expires after 20 s and appears as "unavailable", instead of stopping the
  polling without a sign.
- **"N open" says since when:** when the queue exceeds the window of 800 incidents, the number shows
  the date from which it is computed.
- **Errors no longer open the browser's `alert()` windows:** they appear as messages in the app.
- **Playback on a phone in landscape:** the image occupied a strip of ~55 px under the bars. The
  controls now sit on a single row, the image on the left as large as the screen allows, the
  transport controls and the timeline on the right.
- **The camera list on a phone:** next to the thumbnail, the name (at most two lines) and the
  recording mode on top, the recording status across the whole row below; the rows are much shorter
  (more cameras on screen); the address and the model stay in the camera panel.
- **Direct links respect the role:** an administration link (Settings, AI, Cameras) opened by an
  operator or a viewer leads to Live, with an explanation, instead of empty forms; a playback link
  to a camera the account cannot see says why it did not open.
- **Back returns to the previous screen** (in the installed app too): screen changes go into the
  history, the playback position and the filters do not.
- **The incident record:** the verdict first, then *Next* (the next open incident), a single main
  viewing action, the evidence and the rest in the *Evidence and more* menu; the record opened from
  triage shows the snapshot; *Print* outputs only the camera, the time, the image and the verdict.
- **Calibration and the property boundary also work from the keyboard:** a target moved with the
  arrows, Enter / Space places the point, the list of pairs (you pick one and move it, or delete
  it).
- **The public verification page** says exactly what is missing when you choose neither a file nor a
  fingerprint.
- **Finishing touches after the second audit pass:** *Next* in the record also goes through groups
  and says when the list is finished; the record's menu closes on a click outside and on Escape;
  Back closes the record. `#hd/…` to a camera you cannot see and `#program` for non-admins say why
  they did not open. Calibration: the list of pairs can be walked through with Tab, Escape first
  deselects, and closing with unsaved points asks for confirmation; for the property boundary, focus
  moves by itself to the next step. Playback in landscape: *Tools* opens over the image, and with *+
  cameras* the image fits the screen (the multi-camera grid scrolls inside the player). On a phone,
  very long names in the camera list stop at two lines.
- **A single set of colours, shadows and heights in the interface.** The text on buttons and over
  video, the video background, the overlays under windows (5 shades → 2), the shadows (3 roles) and
  the control heights (24 / 32 / 36 / 44 px) come from variables; four variables used without ever
  being defined are gone (the critical red had two shades). On a phone in landscape, the critical
  alarm appears at the top right, not over the timeline, and closes with one tap.
- **Approving proposals:** the batch buttons say how many they approve ("all 5", "the first 120 of
  300") and are absent when there is a single proposal; the buttons are locked while the request is
  in flight, and an unconfirmed approval stays in place, with the message next to it. The verdict
  buttons are 44 px on touch screens. The *Served area* field shows next to it whether it is
  unsaved, being saved or saved.
- **An operator's verdicts enter the learned filter only with the admin's approval.** Triage taught
  the filter from any account with triage rights, so an operator could make the system blind in one
  spot of their cameras. Their verdict now changes the state of the incident, and the admin approves
  or rejects it from triage's new *To approve* filter.
- **A known face no longer clears a stranger.** On a perimeter alarm, a family face recognised
  anywhere in the frame cancelled the alarm, even if the unknown person in the zone was someone
  else. Now every person in the zone must have their own face recognised; otherwise it is an
  intruder. One face covers a single person: with two people overlapping, the face of one no longer
  covers the other as well.
- **The same capture no longer confirms a person.** While a camera's stream was slow, the same frame
  reached tracking on every pass and a single observation became a "confirmed" person. Each capture
  is now used only once.
- **Learning from triage no longer loses decisions.** An error (database unavailable) or a server
  stop lost the decisions not yet learned, including a cancellation that lifted a suppression.
  Decisions now stay on disk until they enter the filter and are retried by themselves. The admin
  approves exactly the verdict they see: if the operator changes it in the meantime, the old
  approval is refused. *To approve* shows only the incidents the filter learns from (episodes and
  intruders).
- **Separate disks each have their own alert.** With recordings and data on different disks, the
  recovery of one closed the alert of the other, which was still full.
- **The stall alerts for tracking and for "Learn the scene" are more accurate:** no false alarm at
  startup, while the model is loading, or after a restart of the AI service; a hung scene job and
  repeated errors are now visible too.
- **An old detection zone with no area no longer cuts all the camera's alarms**: it is ignored (the
  whole frame counts) and appears in the service log, so that it can be redrawn.
- **The detection zone is validated on save.** A zone with no area (corners on the same line, the
  same point, corners outside the image) was saved and then cut all the camera's intruders.
- **The "Home" triage also handles groups** ("all false" gave "not found").
- **Parking duplicates stay duplicates** also when triage, the summary or "While you were away"
  recalculates the severity (they became incidents again).
- **Telegram verdicts find their incident on a busy camera too** (they were looked up among the last
  200 raw events, not among the person incidents).
- **Learning from triage keeps the order of decisions.** "False" followed quickly by "Cancel" could
  reach the filter in reverse: triage showed "new", while the filter kept cutting that spot. A
  single thread now learns in order and rebuilds the filter once per camera for a batch of
  decisions.
- **Stalled tracking no longer looks healthy.** The AI status showed the last good duration of a
  pass even while the loop was stuck; it now also shows how long it has been since a pass finished,
  and the alert is sent for a stall too. A stalled "Learn the scene" has its own alert
  (`nvr_scena_blocata`).
- **A frozen frame no longer "confirms" a person.** When a camera's stream stopped without closing,
  the same frame was analysed on every pass and a single observation became an episode.
- **"Learn the scene" no longer crops a different moment.** With a full queue, the HD frame
  requested at classification was from a different moment than the one in which the object was seen;
  an object that has disappeared in the meantime is no longer classified.
- **A tracking loop that crashes stops its threads**, instead of leaving the stream frame readers
  alive next to the new loop.
- **Camera supervision no longer dies from an unreadable configuration**, and a stopped supervision
  thread makes the service "unhealthy" (the host's watchdog sees it).
- **Every disk in use is checked**, not only the data disk: a separate disk for snapshots, scene or
  index has its own alert.
- **Security: a session without a CSRF token no longer passes the check.** The guard compared the
  header with the session token, and two empty values were equal. Today every login sets the token,
  so it was not exploitable, but the protection no longer depends on that.
- **The learned filter uses the time of the detection, not the time of the verdict.** A ✕ given in
  the morning on a false night alarm went into the daytime memory and did not help at night.
- **Phone in landscape (iPhone):** the header, the bottom bar, the HD view, the "More" sheet and the
  full-screen windows no longer go under the notch / Dynamic Island when the phone is held
  horizontally, neither in the app installed on the home screen nor in Safari. Nothing changes on
  desktop or in portrait.
- **A camera that is down no longer fills the log.** Recording retried every 10 s, endlessly, on
  each source (and go2rtc also dialled the camera on every attempt): a single camera removed from
  the network produced 85% of the recording log. Now, after each round of failed attempts, the pause
  doubles (up to 5 minutes), with a single line in the log. A silent check of the camera's port,
  every 10 s, ends the pause as soon as the camera responds again, so resuming does not wait for the
  whole pause. The "recording is failing in a loop" alert is unchanged.
- **False episodes from the object tracker.** The filter learned from your verdicts (the places
  where a "person" turned out to be false, per camera and day/night) applied only to detection; the
  tracker bypassed it and made "lingered in place" episodes at night, in the rain (on one camera:
  253 false incidents in four nights). Now a tracked person who stands still in such a place does
  not enter an episode; if they move, they count as a person from then on. Only on cameras with the
  filter turned on.
- **Object tracking is no longer held back by "Learn the scene".** Classifying the scene's
  candidates requested the HD frame from go2rtc (sometimes taking seconds) right inside the loop
  that tracks all the cameras: the loop had come down to one pass every ~1.5 s instead of ~0.4 s,
  and people crossing the frame no longer became tracked objects (no episodes, path or re-ID).
  Classification now runs on a separate thread, with a limited queue. In addition, an object is also
  confirmed by time (3 frames over 2.4 s), not only after 6 frames, so that tracking holds even when
  the system is loaded.
- **Slow tracking is announced.** If a tracking pass takes more than 1.2 s for five minutes in a
  row, a system alert is sent (`nvr_urmarire_lenta`, then `nvr_urmarire_revenita`); the rate is also
  visible in Status → AI ("Tracking rounds").
- **A car on the road beyond the fence is no longer an "intruder".** Confirming a perimeter alarm
  now takes the camera's detection zone into account: only a person or vehicle that *steps* into the
  zone counts (the middle of the bottom edge of the box). Until now, if the zone set in the camera
  covered the whole frame, any car passing on the road became an intruder. With no zone drawn,
  nothing changes.
- **A car seen by several cameras no longer gives one incident on each.** Cameras that see the same
  places are put in the same group in the camera panel ("Served area"). The same arrival or
  departure announced by another camera in the group within 5 minutes of the first is recorded as a
  duplicate ("… — the same one seen on Camera X", with no incident); the incident stays on the first
  camera. In a yard seen from five angles, one real departure gave five incidents. Without a group,
  each camera has its own incidents: two real departures from different places are not merged.
- **New installation: directories mounted separately belonged to root.** Docker created the missing
  directories (for example `data/recordings`) by itself as root, and the application could not write
  to them. `install.sh` now creates them as the user from `.env`, and at startup a directory the
  application cannot write to appears as a warning, with the name of the variable.
- Preparing the training set copies the images when the examples and the runs are on different disks
  (a hard link does not cross the boundary).
- **False incidents at dusk:** a parked car that the camera no longer sees (the switch to infrared,
  darkness) no longer appears as "left". Before any departure, its spot is checked on the current HD
  frame (cropped, enlarged, through the detector): if it is still there, the parking continues
  without any event; if it is missing twice in a row on a clear daytime image, the departure is
  confirmed ("left between 23:40 and 07:31, checked on the image"); at night, on infrared, where the
  image does not settle it, the loss is only recorded ("departure not confirmed") and the spot is
  checked again every 10 minutes until it gets light. If it reappears in the same spot, the parking
  continues, without a new "parked". When the detector no longer finds it, the spot is also compared
  with the frame recorded when the car was certainly there: if it looks the same (sun in the lens,
  fog), the answer is "uncertain", not "left"; the "no longer visible" note is written only once per
  parking. Tampering and scene change alarms caused by the switch to infrared are judged by that
  day's sunset and sunrise (computed from the location in Settings, without internet), not by the
  night hours; the severity of a person at the perimeter stays on the night hours in Settings. The
  parking text appears in the interface language, with diacritics and with the duration in hours and
  minutes.
- **Too many incidents in "Home" mode:** an unknown person (episode, intruder at the perimeter,
  unrecognised face) drops one level while the system is on "Home": during the day it stays in the
  event log, at night it is "warning", not "critical". On cameras mounted high up, not even the
  people of the house are recognised, so coming home at 22–23 became a critical alarm. Nothing
  changes on "Away" and "Night". The mode is written into every event; old events take the one
  active at the time, if known.
- **Triage:** the incidents of an operator's cameras are no longer hidden by the traffic of other
  cameras (the restriction is applied before the limit), and a displayed incident can still be
  handled however many informational events come after it; "While you were away" also works for the
  operator and also shows cameras that went down before the last visit; the thumbnail of an episode
  that runs past midnight is found.
- **Alert service:** a response that is not part of the contract (a list, `null`, an unknown state)
  sends the alert through the built-in bot, instead of losing it.
- **Map:** a damaged plan image or a failed upload no longer deletes the existing plan; the heat map
  says when the result is partial.
- **Map:** the summary and the editing tools wrap onto several rows instead of running off the
  screen (on a phone), and the summary has its own row at any width, so that the plan does not jump
  when the text changes (for example while you trace the boundary).
- Recording continuity problems are announced only once, when they appear (event log + alert), and
  are closed when they go away; previously, a dead camera wrote a "recording gap" every 2 minutes
  (over 18,000 events in three weeks). Gaps of a camera that no longer writes at all are no longer
  announced separately.
- **Semantic search:** intervals and cameras are applied before the results are limited; questions
  also work from the global bar (first appearance, exact times, the camera's name); indexing no
  longer loses days and no longer makes duplicates (atomic files, periodic reconciliation); the
  label of a whole frame no longer hides other objects; answers show the coverage and the period.
- **HD on a phone:** the date and the camera name are no longer visible twice (the poster and the
  substream stayed under the HD stream with different proportions); sound starts on the stream that
  is playing.
- **Settings:** space and retention no longer give an error when the cleanup deletes a segment
  during measurement; System no longer appears empty when the advanced options are hidden; GPU
  memory appears as text, not "[object Object]".
- **Snapshots:** "Delete photo" asks for confirmation and sits apart from re-cataloguing.
- **Safari/iOS:** fallback HLS playback is no longer blocked by the content security policy.
- **Language:** ~230 texts get their Romanian diacritics; the episode summary appears in the
  interface language (and with diacritics for old ones); "1 camera is not writing to disk"; the
  Telegram commands hint shows `/acasa`.
- **Job tray:** with no connection to the server it says "retrying…" and spaces out the attempts;
  focus is no longer lost on refresh.
- **First start on a new database:** connections opened before the `vector` extension was created
  register its type on the next use (vectors no longer come back as raw bytes).

### Tests
- The interface regression also runs as an **app installed on a phone**: full screen, with an
  iPhone's safe-area margins emulated, in portrait and landscape (the PI scenario). Until now,
  problems of this kind were found only by a person, on a phone.

### Internal
- **Public release candidates:** a `vX.Y.Z-rcN` tag builds and publishes the `:X.Y.Z-rcN` image
  (without moving `:latest`) and a pre-release on GitHub, with the notes of the `[X.Y.Z]` section.
- New tests: automatic accessibility with axe-core on desktop, phone and phone in landscape
  (including squashed controls), triage and swiping, the absence summary, the Telegram assistant,
  the choice of HD stream, the checkboxes, the shared state contract (`state.js`), diacritics
  (`scripts/diacritice_check.py`).
- Screenshots from local audits (`tests/_audit`) no longer go into the Docker image.

## [2.1.2] — 2026-11-12

**Highlights** — Security and stability fixes on top of 2.1.1.
- **Fixed a freeze when editing from a camera.** Opening the detection-zone, counting-line or
  privacy-mask editor from a camera's HD view left it visible but dead to taps — neither drawing
  nor the Close button worked, so the whole app looked frozen and needed a page refresh. Fixed.
- **Per-camera access enforced on every read path.** The CSV journal, daily-digest text, licence-
  plate images, the status cache, incident/case actions and job downloads now all respect the
  cameras a restricted operator is allowed to see.
- **Patched dependencies and a stricter release.** Vulnerable transitive dependencies were raised
  to fixed versions, and the release pipeline now runs the full test suite — including the database
  tests — before publishing.

### Fixed
- **Freeze when opening an editor from HD** — the **zone**, **counting line** and **mask** editors,
  opened from a camera's HD view, stayed inactive: visible, but not responding to any tap (not even
  "Close"), as if everything had frozen and the page had to be reloaded. They now open, draw and
  close normally.
- **Keyboard-accessible timeline** — the event rows and pills in playback are real buttons
  (Tab + Enter/Space), with more readable text and a larger touch area.
- **Nothing cut off on phones in landscape** — the control bars scroll instead of cutting off
  options, and the page no longer widens horizontally.
- **Public forms on phones** — sign-in, the 2FA step and public verification have targets of at
  least 44px, 16px fields (no zoom on iOS) and persistent labels, in Romanian and English.

### Security
- **Per-camera authorization** applied to: the CSV export of the event log, the daily digest text,
  licence plate images, the status cache (`/api/pulse`), deleting a piece of evidence from a case
  file, handling an incident and downloading a job's file.
- **The "without passwords" export** now removes **all** secrets (including API keys and the
  2FA/TOTP secret), through an explicit list plus a heuristic, not just a few fixed fields.
- **Dependencies** raised to the fixed versions: `certifi`, `urllib3`, `pillow`, `Werkzeug`,
  `filelock`, `setuptools`.
- **Stricter release** — it builds the image and runs the full suite with Postgres before
  publishing; the `.env.pre-*`/`.bak` backup copies can no longer end up in git by mistake.

## [2.1.1] — 2026-11-12

**Highlights** — Mobile polish on top of 2.1.0.
- **Cleaner Live on phones.** With one or two cameras (Auto mode) the grid now uses a single column
  with large tiles instead of two tiny ones over empty space. Each tile shows just the live image
  (name + status) — all actions and PTZ moved to the camera's HD view (tap a tile).
- **Camera actions within thumb reach.** In a camera's HD view the action panel (siren, strobe,
  talk, zoom, snapshot, AI…) moved from the top bar down next to the timeline, easier to reach
  one-handed. Desktop unchanged.

### Changed
- **Live with few cameras looks better on phones** — when you have one or two cameras (in "Auto"
  mode), the grid now shows them in **a single column, with large tiles**, instead of two small
  tiles with a black gap underneath. With more cameras the grid fills the screen anyway (nothing
  changed). You can always choose 2 columns explicitly from the density selector.
- **Clean Live tiles on phones** — on small screens, each camera in the grid now shows **only the
  live image** (plus the name and the status dot), without the action buttons (siren, strobe, talk,
  zoom, snapshot, AI) and without the native video controls. All the actions and camera movement
  (PTZ) are on the camera opened in HD — tap the tile and you have them there. Nothing changes on
  desktop.
- **Camera actions within reach on phones** — in a camera's HD view, the action panel (siren,
  strobe, talk, zoom, snapshot, AI…) moved down from the top bar to next to the timeline, **in the
  thumb area**, easier to reach with one hand. The top bar keeps only the camera name and "Close".
  On desktop the actions stay at the top, next to the title.

## [2.1.0] — 2026-11-12

**Highlights** — OpenVigil is now an installable mobile app with push notifications, and
the whole interface has been reworked for phones.
- **Install it like an app, with push.** Add OpenVigil to your home screen (Android or iPhone) and
  it opens full-screen like a native app. Event notifications now show a camera thumbnail, a
  "View" button that jumps straight to the moment, and an app-icon badge. (On iPhone, push works
  once the app is added to the Home Screen — iOS 16.4+.)
- **Rebuilt for phones.** Every screen puts the content first and tucks power tools behind a "⋯":
  Recordings (player and timeline above the fold), Live (cameras first), Settings and the AI tab
  (sub-tabs wrap instead of being cut off), Cameras and Events. Text fields no longer make iOS
  zoom when you tap them.
- **Single-camera view.** Swipe left/right to move between cameras, swipe down to go back; edge
  arrows "‹ ›" show you can. The close button no longer hides under the iPhone notch.
- **Large dialogs scroll correctly** on phones (Schedule & automation, Health center, etc.).

### Added
- **Installable mobile app, with push notifications** — the interface can now be added to the home
  screen (phone or desktop) and starts as a standalone app, full screen. On Android/Chrome an
  **"Install app"** button appears; on iPhone/iPad (iOS 16.4+) push notifications work **after** you
  add it to the home screen from Safari (Share → "Add to Home Screen") — the notifications card
  explains the steps. Push notifications now show the **camera thumbnail**, a **"View"** button that
  jumps straight to the moment, and a **counter on the app icon**. (Manifest with Live / Events /
  Recordings shortcuts and a "maskable" icon for Android.)

### Changed
- **Recordings, much easier to use on phones** — on small screens, the export/analysis tools
  (Download MP4, My exports, Search by region, Heatmap, Time-lapse) fold under a **"Tools"** button,
  and the secondary playback controls (frame by frame, previous/next event, Snapshot, Bookmark, Link,
  quality) under **"⋯"**. The essentials stay in view — Pause, ±10s, speed — so **the player and the
  timeline are visible without scrolling**. Nothing changes on desktop. (Playwright mobile audit
  suite + regression in CI.)
- **Live, cameras first on phones** — on small screens, the secondary actions (Preview, Wall mode,
  I/O, Critical pop-up, Feed) fold under **"⋯"**, and the saved views bar (a desktop feature) is
  hidden. Only the cameras-per-row selector + search stay visible, so **the camera grid moves up**.
  Nothing changes on desktop.
- **Settings, all sections visible on phones** — on small screens, the sub-tabs (Status, Recording,
  Detection, Notifications, Users, Audio, System, Tools, Log) **wrap onto several rows** instead of
  being cut off on the right with no hint; search sits on its own row, full width. (The same goes
  for the tabs inside the AI tab.)
- **No more annoying zoom on iPhone** — when you tapped a field (date, search, settings), Safari
  automatically enlarged the page (because the font was under 16px). On phones the text fields are
  now 16px, so the page **no longer zooms in** when you type.
- **Cameras and Events, cleaner on phones** — in Cameras, the administration actions (Scan network,
  Select all visible) move under **"⋯"**, so search and the group filter stay in front and the camera
  list moves up. In Events, Digest and Cases move under **"⋯"**, so that the filter
  (Open / All / Critical) and the incident list come first. Nothing changes on desktop.
- **Single-camera view on phones: leave easily and move between cameras** — the "✕ Close" button
  ended up under the status bar / notch on iPhone (when the app is installed on the home screen), so
  it looked as if you could not get back to the grid; it now respects the safe area and is within
  reach. In addition, on a camera you can **swipe left/right to move to the next/previous camera**
  and **swipe down to close** and return to the grid. **"‹ ›" arrows** appear at the edges to show
  that you can change camera (and they can be tapped too). (The app header respects the top safe
  area on iPhone.)
- **Large windows scroll correctly on phones** — in "Schedule & automation" and "Health center" (and
  the other full-screen windows), content taller than the screen is no longer cut off: it now scrolls
  from top to bottom, the "Close" button stays within reach at the top, and their bar respects the
  top safe area on iPhone.

## [2.0.26] — 2026-11-08

### Added
- **Channel state per camera, in the Health center** — each camera now also shows whether the
  watchdog sees it as **disconnected** (red "disconnected" badge + highlighted row), not just the
  recording/gaps/tampering. The state comes from the watchdog that was already monitoring the cameras
  (ISAPI/ONVIF) and alerting on Telegram; now it is visible on screen too, per camera (`/api/pulse` →
  `online` field).
- **The "Configuration" panel in the AI tab** — all the AI configuration (Face ID, LPR, descriptions,
  semantic search: on/off, thresholds, alert cameras) now sits in one place, with the **save bar** at
  the bottom (changes accumulate; you save once, as in Settings — only the changed groups are sent).
  The *People* and *Vehicles* panels stay clean, with just their content (the library, unknown
  faces/plates, the log). Semantic search moved here from Settings → Detection. (Before, each switch
  was saved immediately, separately.)

## [2.0.25] — 2026-11-08

### Added
- **The "Schedule & automation" page** (new tab, admin only) — two things in one place:
  - **Mode schedule** — a weekly timetable of modes (timeline): on each day you place changes, "at
    time X → mode Y" (home / away / night). At the time of each change the system switches
    automatically; between changes, a manual switch stays until the next one (edge-triggered, with
    catch-up after a restart). When active, it replaces the old single "night window"
    (`mod_auto_noapte`), which remains as a fallback. "Away" is no longer set by itself from the night
    window, but you can put it explicitly in the timetable.
  - **Rules** — the list of rules with on/off in place and **"last fired"** (until now nowhere in the
    interface); "edit" leads to the form in AI → Rules.

## [2.0.24] — 2026-11-08

### Changed
- **Case files move to PostgreSQL** (`dosare` + `dosar_probe`), from the file `data/cases.json`. Like
  the event log, bookmarks and evidence, case files are now part of the **encrypted nightly backup**
  (the logical dump of the database) and benefit from real atomic writes — no more read-modify-write
  over a JSON file. Old cases in `cases.json` are **imported once** at startup (the file is renamed to
  `.migrat`), with no manual steps. Visible behaviour is unchanged: the same case files, the same
  evidence, the same verifiable ZIP export.

## [2.0.23] — 2026-11-08

### Added
- **"Keep as evidence"** — you select an interval on the timeline (in Recordings) and press
  *🔒 evidence*: the interval is **exempt from cleanup**. Retention no longer deletes it — neither by
  age, nor through the space guard when the disk fills up (in that case it **raises an alarm** instead
  of cutting it). Evidence holds show as a green band with a padlock on the timeline, have their own
  list (click = playback, ✕ = lift the protection) and can have an expiry date (otherwise they are
  indefinite). Footage added to a **case file protects itself automatically**, so a case file no
  longer loses its own material at cleanup. Evidence holds live in PostgreSQL (`app/probe.py`, API
  `/api/probe`); an operator can place them only on their own cameras. If the database does not
  respond, retention **postpones** the cleanup by an hour rather than risk a piece of evidence.

## [2.0.22] — 2026-11-08

### Added
- **Health center** (the "Status" tab in the header) — a single place for "is everything working?":
  the server (CPU, memory, free disk, size of the recordings, network traffic, uptime), the alert
  channels (Telegram / email / push, with a warning when there are none), the AI subsystems (service,
  GPU, faces / LPR / description / semantic — enabled vs. model loaded, MQTT, active rules), the state
  of the NVR and a grid with every camera (latest image, REC / alarm / motion badges, writing? / gaps
  today? / tampering?). Problem rows stand out. Four calls in parallel, redrawn on request; nothing is
  saved. Closes with Esc.

## [2.0.21] — 2026-11-08

### Added
- **The "My exports" page** (from Recordings) — the persistent history of exports (MP4, clip, case
  ZIP, evidence sheet, time-lapse): type, time, interval, camera, state (in progress / done / error /
  "partial X/Y"), with **re-download** as long as the file is on the server (~1 hour). You no longer
  depend on the transient tray in the corner or on a refresh to find an export again (audit R4).

## [2.0.20] — 2026-11-08

### Fixed / Improved
- **Navigation and accessibility (audit 5, Batch A).**
  - **T5** — the AI subpages (People / Vehicles / Rules) load lazily, only the active one, not all at
    once when entering AI.
  - **T2** — the AI and Settings sub-navigation now follows the ARIA tabs model
    (role=tablist/tab/tabpanel, aria-selected, aria-controls) — readable by screen readers.
  - **T3** — the AI and Settings subpages have their own address (`#ai/<section>`, `#set/<section>`):
    a direct link opens exactly that section, and navigation is predictable.

## [2.0.19] — 2026-11-07

### Added
- **The running version, visible in the header** (next to "OpenVigil") — useful mostly in
  development, so you know which build you are on.

### Fixed
- **Search (audit 5, E1–E5).**
  - Semantic search in the gallery respects the camera filter and states the time range explicitly
    ("all cameras, last 30 days"), so it does not look as if you are investigating only the selected
    day/camera.
  - Global search: partial results are flagged ("partial results — unavailable: …") instead of
    looking complete when a source fails; the same period applies to all sources (plates and people
    were not filtered by time); with the "Snapshots" filter the order is by relevance, not
    chronological.
  - The incident refresh also tracks the severity + the displayed detail, not just
    id/state/operator.
- **Cameras.** The camera administration panel closes when you leave the Cameras section; "select all
  visible" selects only the current page, not the cameras on other pages too.
- **Annotation.** Keyboard shortcuts are suspended while a dialog is open (they no longer confirm the
  frame in the background).
- **Settings.** A warning when closing/refreshing the page if there are unsaved changes.
- **Live.** Previews (refreshed images) no longer use traffic while you are on another screen.

## [2.0.18] — 2026-11-07

### Fixed
- **Usability: map, camera list, keyboard (audit 5, Top-5 #4).**
  - **Map:** dragging a camera now saves its position (the SVG is no longer rebuilt during the drag,
    which broke the gesture and lost the save); a loading error is told apart from "map not
    configured" and offers "Retry"; markers and unplaced cameras can be opened/positioned from the
    keyboard (focus + Enter/Space + accessible name).
  - **Camera list on mobile:** a dedicated two-row layout (thumbnail + name, then health + recording
    mode) — ten columns are no longer crammed onto a phone screen; `Enter` on the highlighted row
    opens the camera (it was missing, although promised).
  - **Live:** `Enter`/`Space` on a control in the camera tile no longer opens HD on top of the
    control's own action; "My account" in the header is now a button (focusable, usable from the
    keyboard).
  - **Robustness:** the stop handlers for held-down PTZ commands no longer accumulate `window.blur`
    listeners each time the controls are rebuilt — a single shared manager stops them when focus is
    lost.

## [2.0.17] — 2026-11-07

### Fixed
- **Correctness of displayed state and of saves (fifth audit round).** The interface can no longer
  confirm a failed save, show another camera's data or suggest that the system is working when
  telemetry is missing:
  - **Rules:** editing a rule that is **off** no longer reactivates it (it could have restarted
    sirens, relays or notifications) — the "active" state is kept, not forced on edit.
  - **Verified saves:** the AI configuration (faces/plates) and the switches in the camera panel
    (detection, automatic announcement, fall alert) confirm "Saved" **only** after a valid response
    and return to the previous state on failure; the control is locked while the request is in
    progress.
  - **Settings:** if a section did not load, the global save is **blocked** (otherwise it would have
    written default values over the real configuration); the `0 dBFS` threshold is no longer replaced
    with `-25`.
  - **Camera/day/moment context:** in Recordings, a late response from the previously selected camera
    no longer overwrites the timeline (segments, events, bookmarks) of the current camera; moving
    from HD → Recordings also keeps the second you were watching; annotation no longer replaces the
    current frame with a late response.
  - **Real health:** the status dot in Live is green only when the stream actually delivers frames
    (otherwise "connecting"); in the camera list, missing telemetry shows as "checking", not green;
    the status panel in Settings marks the data as stale when the update fails.

## [2.0.16] — 2026-11-07

### Fixed
- **Fall — contracted negations in the VLM confirmation.** An answer such as "the person hasn't
  fallen" (or "isn't on the ground") still came out positive, because the word "fallen" matched and
  the contracted negation "n't" was not recognised. Negations now also catch English contractions and
  the written-out forms, so such answers no longer trigger a false escalation.

## [2.0.15] — 2026-11-07

### Fixed
- **Integrity and concurrency (third audit round).** Consistency and evidence-integrity bugs, with
  regression tests:
  - **AI spool:** on late delivery of events to nvr-web, the queue rewrite started from an old
    snapshot and could lose events that appeared while sending. The queue is now re-read under lock
    and replaced atomically — no event lost.
  - **Case files:** two evidence additions at the same time could leave only one piece of evidence
    (with no error). The read-modify-write operation is now indivisible.
  - **Case export:** a case file whose clip(s) could not be rendered no longer produces an empty
    "done" ZIP — it fails explicitly, and when only some succeed the state says "partial — X of Y
    pieces of evidence".
  - **Fall:** the VLM confirmation no longer interprets a negation ("no, the person has not fallen")
    as a confirmation — a strict yes/no parser, so that it does not escalate falsely.
  - **Event log filtered by camera:** the visibility restriction is applied in the query (before the
    limit), so that a user with partial access does not get an empty list when the recent events are
    from cameras they cannot access.
  - **Jobs:** the same export requested by two users no longer returns someone else's job (which
    access control would then refuse them) — deduplication per requester.
  - **Interface — "last action wins" races:** playback (switching camera/moment quickly) and global
    search no longer mix in results from old requests; saving in Settings no longer declares saved an
    edit made during the save; and `Tab` works correctly when "My account" is open over the "More"
    menu.

## [2.0.14] — 2026-11-07

### Fixed
- **Edge cases from the frontend audit (second round).** The follow-up audit confirmed that the fixes
  in 2.0.13 hold; this batch closes five remaining edge cases:
  - **HD, historical playback:** if you close HD within the first half second after requesting a
    recording, the player no longer reappears in a hidden overlay (the timer checks the "generation"
    and is cancelled on close/change).
  - **"My account" from the "More" menu (mobile):** the dialog no longer stays inert — making the
    background inert skips native `<dialog>` elements, which handle their own modality.
  - **Arrow keys in live HD:** they rotate the camera only when focus is "neutral" (on the overlay),
    not when you are on a button/slider/timeline — they no longer steal the keyboard from the focused
    control.
  - **Settings:** the draft is no longer lost when leaving and re-entering the tab; the form reloads
    only on "Cancel" or after saving.
  - **Stopping the stream:** a player removed from the DOM whose long timer had already started (90 s,
    from a hidden tab) stops immediately, not after that timer expires.

## [2.0.13] — 2026-11-07

### Added
- **Analysis rules + the first rule: alert when a person falls.** A thin layer over perception
  (perception → candidate → confirmation → policy → escalation, see `docs/analysis-rules.md`). On
  cameras with "Fall alert" on (a switch in the camera card), for each tracked person it runs pose
  (`yolo11n-pose`) → a geometric fall score (how horizontal the torso is + bbox ratio + head
  position) → if they stay down ≥ `cadere_dwell_s` (persistence) → VLM confirmation (Qwen, in the
  background, so it does not block detection) → a `cadere` (fall) event (severity `critic`). nvr-web
  raises a critical incident + pop-up + its own Telegram message and **escalates** through a
  `POST /v1/fire` to the external alert service (fan-out to Telegram + SMS + email), decoupled and off
  without a key — the primary alert goes out anyway. Adjustable thresholds (`cadere_*`), pose only
  when a person is present (cost per event). The pure logic is tested without a model (keypoints/VLM
  injected).

### Fixed
- **Frontend audit — 20 correctness and UX fixes** (independent report), in six batches:
  - **Player/HD:** no race when opening HD (two quick clicks no longer mix streams under another
    camera's title); digital zoom and snapshot work on the visible video, not on the substream under
    HD; the arrow keys rotate the camera only in **live** HD, not while you are watching a recording;
    the playback cursor no longer drifts with the clock over a frozen/dropped image; players removed
    from the DOM stop immediately (they no longer hold the stream and the HD transcoding for ~90 s for
    nothing).
  - **Roles and export:** the operator keeps their actions (I/O, mode, incident triage) and loses only
    configuration; the evidence export from the event card burns in the watermark (the `wm` parameter
    was ignored by the server) and lasts 30 s, as the label says.
  - **State that is no longer lost:** polling in Settings no longer overwrites edited, unsaved fields;
    jobs in progress return to the tray after a refresh and download when finished; incident triage is
    no longer rebuilt (and no longer loses scroll/pagination) when nothing has changed.
  - **Navigation and search:** deep links (`#set`, `#pb`, `#ai`, `#cams`) initialise the screen
    instead of just showing it empty; a failed search says "failed", not "nothing found".
  - **Accessibility and visuals:** the app's own overlays + HD + the "More" sheet have a focus trap,
    an inert background and focus return; the search field no longer disappears at 761–800 px; the
    scene image is no longer resized twice on phones; the green status text has enough contrast (AA).
  - **Action semantics:** the button that only deletes a snapshot says "Delete photo" (not "False",
    which mixed triage/feedback/deletion); optimistic commands (siren, strobe, relay, detection, I/O)
    return to the correct state if the request fails; video listeners no longer pile up when the grid
    is rebuilt.

## [2.0.12] — 2026-11-06

### Added
- **✓/✕ verdict buttons on the FACE and PLATE Telegram notifications** (like those on detections),
  with real actions. For a recognised face (`👤 <name>`): "✓ it is <name>" (a confidence signal) and
  "✕ not <name>" — the face crop, now saved at notification time (`faces.save_recognized`, in
  `data/faces/recent/`), **moves to `data/faces/unknown/`** for relabelling (the face stays for re-ID,
  but without the wrong label; the next regrouping puts it in its place). For a plate that was read
  (`🚗 <plate>`): "✓ correct" and "✕ wrong" — the reading **is removed from `data/plates/log.jsonl`**
  (it no longer counts as a real pass) and its crop is deleted. Every verdict is logged
  (`data/faces/feedback.jsonl`, `data/plates/feedback.jsonl`). New modules `fata_feedback.py` (face
  feedback, `fv|`) and `numar_feedback.py` (plate feedback, `nv|`), routed in `telegram_bot` next to
  `dt|` (detections) and `sc|` (scene).
- **Detection verdicts in the camera card**: verdicts given on YOLO detections from Telegram (source
  "detectie") now appear as cards with a verdict in the "Learn the scene" section of the camera card,
  next to the scene ones (the crop was already saved).

## [2.0.11] — 2026-11-06

### Fixed
- **Header — correction**: the nav compaction in 2.0.10 did not actually tighten the buttons (the
  padding it set was identical to the default), so on desktop the nav still scrolled horizontally. The
  nav buttons now really tighten below 1920px (smaller padding + smaller gap) — all the tabs fit
  without scrolling (checked at 1440-1920px on the live instance).

## [2.0.10] — 2026-11-06

### Fixed
- **Modals are accessible dialogs**: all the overlaid windows (mask, heatmap, region, zone, counting,
  case files, digest, clip, photo, add camera, HD) now have `role="dialog"`, `aria-modal="true"` and
  an accessible name (`aria-labelledby` pointing to their title), and on opening focus moves into the
  dialog — screen readers announce them correctly, and keyboard navigation starts in the modal (Esc
  already closed them).
- **Accessibility + UX (UI audit)**: the event thumbnails in Playback and the poster of the HD card
  now have `alt` (they had no attribute → screen readers read out the URL); fields without a visible
  label have an `aria-label` (the name when enrolling a face `#fc-name` + "who is it?", the search in
  the Log `#log-q`); and `/api/thumb/<cam>` for an offline camera returns a "no signal" SVG
  placeholder (200) instead of 502 — no more broken image and console error. (Playwright audit: 8 main
  screens + 9 Settings panels + AI + event card × desktop/mobile; zero overflow, zero console errors.)
- **The header fits without horizontal scrolling on desktop**: at widths below ~1920px, the header
  compacts slightly (the "Add camera" button becomes just "+", search is capped, the pulse bar
  disappears) so that all the main tabs (Live…Status) are visible without scrolling the nav; the
  tighter compaction now starts at 1550px (previously 1500px).
- **The `transformers` import race — complete fix**: the lazy names are now resolved in the MAIN
  thread, before the nvr-ai HTTP server starts (so before the first enqueue from the web can start the
  indexing worker). The fix in 2.0.9 did this in the models thread, concurrently with the worker, and
  still left an occurrence of `cannot import name 'AutoModel'` at startup. Benign (retried
  automatically), but now eliminated at the source.

## [2.0.9] — 2026-11-06

### Changed
- **Fewer "unknown" verdict requests on Telegram**: the "unknown" candidate (a request for a verdict,
  not an alarm) now goes out on a separate, longer cooldown (`scena_telegram_cooldown_necunoscut`,
  default 900 s), not on the one for named detections (300 s) — less spam, without delaying named
  alarms (person/car/…). (Neutral ones — rain/shadow/leaves — still do not go out; "unknown" at
  night/in rain is still skipped.)
- **Less scene noise in bad weather + at night**: scene candidates classified as "unknown" (mostly
  rain/reflection artefacts) are no longer logged and no longer notified in that regime — they are
  only counted (`necunoscut_tacut` in `stare.json`). Classification stays, so anything that turns out
  real (person/car/…) goes through normally, and YOLO catches people independently of scene-change.
  (One camera was writing ~1400 "unknown" entries per rainy night straight into the event log.)

### Fixed
- **The `transformers` import race at nvr-ai startup**: the lazy names (`AutoModel`, `AutoProcessor`,
  `AutoModelForImageTextToText`, CLIP) are now resolved eagerly, in a single thread, before the
  threads that import them concurrently (the semantic indexing worker, describe, scena_lume) — this
  eliminates `cannot import name 'AutoModel' from 'transformers'`. It was benign (retried 4× and
  self-recovered), but it delayed the semantic indexing of a batch by ~10s on restart. Classes only,
  no weights → it does not touch the bf16 model loading order.

## [2.0.8] — 2026-11-06

### Fixed
- **Recording gaps no longer hide the live edge** (Batch C C3): `goluri()` (gaps) now cuts the end of
  the segment being written at `now` (symmetrical with `coverage()`), not at `t + SEGMENT` (in the
  future) — an interval requested beyond the present no longer looks covered, and the
  watermark/timeline no longer goes out of sync past the live edge.
- **Invalid frames from go2rtc no longer enter detection** (Batch C C4): `_fetch_frame` returns a
  frame only if it can be decoded and has a reasonable size (≥ 32×32). go2rtc can answer 200 with a
  non-JPEG/truncated body when the stream is down (one camera loses its mainstream); before, such a
  "frame" went on to detection/LPR/faces.

## [2.0.7] — 2026-11-06

### Fixed
- **LPR (plates) is also triggered from tiling, not just from the substream**: street cameras see
  vehicles mostly through the tiling path (small/far in the frame), while LPR started only from
  `process` (substream), on a freshly confirmed vehicle. Since detections moved to tiling (~1-2 Nov),
  most cars no longer triggered any reading — hence "we no longer detect plates". A fresh vehicle
  caught through tiling now sends the same LPR job (the same `ACTIVE_TTL` throttle, shared with the
  substream → no duplication; `plates.process` has its own cooldown per plate). The ALPR model and the
  HD frame were intact (confirmed: 11/12 historical crops re-read) — the regression was the loss of
  reading opportunities.

## [2.0.6] — 2026-11-06

### Fixed
- **The scorer's semantic memory (B2) survives verdicts**: the positional re-synchronisation after
  each verdict (`scena_web._scorer_sync` → `incarca_din_feedback` without `embed_fn`) now keeps the
  embeddings already written (match on `(cam, poza)`), instead of deleting them together with the rest
  of the camera's memory. Without this, the semantic veto enabled on a camera (`scorer_semantic`)
  became inert again — purely positional — at the very next verdict. An embeddings backfill stays
  persistent; later verdicts update only the positional part, and new detections without an embedding
  stay positional.

## [2.0.5] — 2026-11-05

### Fixed
- **The false-positive scorer keeps up with its feedback** (B4/B5): after each verdict, the memory
  (`vectori_fp`) is re-synchronised from `feedback.jsonl` for that camera (in the background); before,
  nothing updated it automatically. Deduplication by `id` (a detection's last verdict counts), so that
  repeated verdicts do not inflate the count. The reload is atomic (one transaction, rollback on
  error), not deletes + inserts that could leave the memory empty.
- **Web↔AI event transport is idempotent and correctly dated** (Batch C): each event gets a stable id
  at the source (`_eid`), so a retry from the spool (or a lost HTTP response) no longer duplicates the
  event log and no longer repeats the actions (siren/MQTT/webhook/push/Telegram). The time of origin
  (`_origine`) dates the event when it was produced, not when it was received — events recovered after
  an outage no longer appear at the time of recovery, and the day/night severity is correct. The
  persistence error is no longer silently swallowed.

### Documentation
- Brought in line with PostgreSQL: the README, `docs/operations.md`, `docs/ai-contract.md`,
  `docs/nvr-ai.md` and the EN/RO manuals no longer describe SQLite (`events.db`/`segmente.db`);
  `data/` has the PG datadir in `data/pg/`. `server_main.py`: the file is run by the container
  entrypoint (Docker Compose).

## [2.0.4] — 2026-11-05

### Fixed
- **Tiling no longer bypasses the eligibility filters** (scorer/detection, Batch B): a single shared
  gate (night/weather/edge/**zone**/**learned**) on boxes normalised to the full frame, applied
  identically on the substream and on the tiling path (`sursa="regiune"`). Before, a false positive
  suppressed on the substream — or an object outside the zone — still produced an event + a
  notification through tiling.
- **A real new person can no longer be suppressed** in an IR cell learned as false: suppression = a
  positional candidate **and** no semantic veto. Evidence that the detection is real (it resembles an
  "ok" example, or resembles no learned false positive) **blocks** suppression (SigLIP embedding at
  live time, behind the per-camera flag `scorer_semantic`, off by default). Invariant: the new
  suppression is a strict subset of the old one, so no additional real detections can be missed.
- **The scorer no longer delays detection for all cameras** when PostgreSQL is degraded: a per-cell
  cache + circuit breaker + a short `statement_timeout`; on error, fail-open (it does not suppress). A
  fresh "ok" lifts the mute immediately (the cell is invalidated on write).

## [2.0.3] — 2026-11-05

### Fixed
- **Atomic restore** (`backup_nocturn`, the nightly backup): the restore validates all the CSVs first,
  then does TRUNCATE + COPY in a single transaction — a crash midway or an invalid CSV leaves the
  database untouched (rollback), not half restored.
- **The backup fails explicitly** on any PostgreSQL error, instead of rotating an incomplete archive
  over the good copies. A consistent dump from a single snapshot (`REPEATABLE READ READ ONLY`), ordered
  by the IDENTITY key; the manifest records the rows per table (`pg_randuri`) and `complet`.
- **The chain of custody stays valid after re-encoding**: `lant` (chain of custody) remembers the
  derivation (new columns `sha256_orig` + `recodat`, migration 2), and `reencode` updates the chain
  *before* deleting the original. When archiving, the registry is likewise written before the source
  is deleted.
- **A corrupt or empty `users.json` no longer opens `/setup`** (otherwise anyone could have created an
  admin without authentication): `setup_permis()` tells "file missing" apart from "corrupt" → a 503
  block, not first-time setup.
- **Schema migrations are no longer applied concurrently**: a PostgreSQL advisory lock per module, so
  that the four processes (go2rtc/web/record/ai) that start at once do not run the same migration in
  parallel.

## [2.0.2] — 2026-11-04

### Fixed
- The tests run in the Docker image (the "Teste in imagine" step of the release, without a Postgres
  server) blocked for ~30 s per test: `conftest` checked PostgreSQL through the pool on every test, and
  `.connection()` waited for the pool timeout. The PG check is now done once per session (cached), and
  `db.ping()` connects directly with a short `connect_timeout` (fail-fast); without Postgres the whole
  suite is skipped in a few seconds. The pool also gets `connect_timeout=10`.

## [2.0.1] — 2026-11-04

### Fixed
- The Docker image did not include the PostgreSQL driver: `psycopg` / `psycopg-binary` /
  `psycopg-pool` and `pgvector` were in `requirements.txt` and `requirements-ci.txt` (so CI passed),
  but were missing from `requirements.lock`, from which the image is built
  (`--no-deps --require-hashes`). Added with hashes; without them, services on 2.0.0 did not start
  (`No module named 'psycopg_pool'`).

## [2.0.0] — 2026-11-04

### Added
- The migration to **PostgreSQL + pgvector** (2.0.0) — the foundation (Phase 0): the `db` service
  (`pgvector/pgvector:pg16`, on `127.0.0.1` only, datadir under `DATA_DIR`), the `app/db.py` module
  (connection pool, `conn()`/`tx()`, `aplica()` following the pattern of `schema.py`) and a Postgres in
  CI with a smoke test. It does not move any table yet — full plan in `docs/postgres-migration.md`.
- PostgreSQL, Phase 1: `push` (subscriptions), `jobs` (the queue) and `marcaje` (bookmarks) moved from
  SQLite to PostgreSQL through `app/db.py` (they no longer share the `events.db` database with the
  event log). A one-shot data migration script (`scripts/migrare_pg.py`, idempotent) and tests on
  Postgres.
- PostgreSQL, Phase 2: **the event log** (`app/jurnal.py`, table `events`) moved to PostgreSQL. The
  `query()`/`insert()` contract is unchanged for the rest of the system. Text search now uses `ILIKE`
  (in PostgreSQL `LIKE` is case-sensitive), the order within the same second comes from the `seq`
  column (IDENTITY) instead of the `rowid`, and the old migration from `events.jsonl` was removed
  (historical data is moved with `scripts/migrare_pg.py`, which now also includes `events`).
- PostgreSQL, Phase 3: **the chain of custody** (`app/lant.py`, table `segmente`) moved to PostgreSQL —
  written by nvr-record, read by nvr-web, now over the same database (no WAL between processes).
  `scripts/migrare_pg.py` also moves `segmente` and **verifies** after the migration that every SHA-256
  fingerprint arrived unchanged (the chain stays valid); re-hashing the files on disk remains
  available through `verifica()`/the evidence sheet.
- PostgreSQL, Phase 4a: **the false-positive scorer** (`app/scorer_fp.py`) — a spatial + semantic
  memory of verdicts, in `pgvector` (table `vectori_fp`, SigLIP 768-dim). A two-term score (the false
  rate per grid cell+label+regime + cosine similarity to the "wrong" vs "ok" examples), with the
  `ok==0` safety net. The engine + tests; wiring it into the detection loop and migrating
  faces/re-ID/scene to pgvector come next.
- PostgreSQL, Phase 4b: the scorer **wired into the detection loop** (`detect.CamState._mut_invatat`,
  `filtru="invatat"` next to the zone filter) — opt-in per camera (`scorer_fp` in the config) and
  fail-safe (any error → it does not suppress, the alarm still sounds).
- PostgreSQL, Phase 5: **no more SQLite.** Zero `sqlite3` in the application code — `rules` catches
  generic event log errors (not `sqlite3.Error`), `backup_nocturn` writes the database into the archive
  as `pg/<table>.csv` (a logical dump through `COPY`, without `pg_dump`) and restores it with
  `incarca_pg()`, and `app/schema.py` (the SQLite migrator, unused) was deleted. Faces/re-ID/scene stay
  on files (they do not use SQLite). Migrating faces/re-ID/scene to `pgvector` (4c) remains optional,
  for when vector search at scale is needed. Data cutover: `scripts/migrare_pg.py`.

### Fixed
- Applying a locally trained model from the interface (`/api/train/apply`) returned 500: the route
  decorator sat on the helper function `_swap_formal(sursa)`, not on the handler. Moved to
  `api_train_apply`; reverting (`/api/train/revert`) was not affected.

## [1.1.0] — 2026-11-02

**Highlights.** "Learn the scene" — per-camera change detection that learns each
camera's background and classifies only what is new, with an editable open vocabulary
(SigLIP + YOLO), on-demand deep analysis (YOLO-World + Qwen2.5-VL), and verdict buttons both
in the camera card and on Telegram — for scene candidates *and* for YOLO detections — that feed
the training set and build per-camera learned examples. Outdoor and camera-estimated **weather**
on every event, with a bad-weather detection threshold. **Per-camera recommendations** applied
with one click. A configurable **language model** (the local Qwen or an OpenAI-compatible
server) and an **MCP server** so an assistant can ask the system what happened. Recordings,
the archive tier and the nightly backups can each live on a separate disk. The
detail follows.

### Added
- "Learn the scene" (on trial, per camera, from the camera card): the camera learns its background and
  classifies only what is new, on a crop from the HD stream, with an open vocabulary editable from the
  interface (SigLIP) plus YOLO; candidates appear in the card with ✓ / ✕ / ? / 🔍 buttons, and the
  verdicts are collected in `data/scena/feedback.jsonl` for the next training run. Optionally,
  candidates go to Telegram as a photo with buttons (✓ correct, ✕ what it really is, 🔍 reanalyse); 🔍
  requests a deep analysis (YOLO at 640, the whole vocabulary, the Qwen2.5-VL language model) and
  replies in the same chat. New events: `scena_candidat`, `scena_analiza`.
  The vocabulary also goes through YOLO-World (an open-vocabulary detector, `yolov8m-worldv2`,
  downloaded on first start into `data/modele/`): it sees the object in the crop, not the background,
  and wins when the trained YOLO is not sure. Romanian names get their English form for CLIP from the
  interface dictionary, from "nume = english name" written in the vocabulary, or through a memorised
  translation; the `scena_lume` setting turns it off. In the deep analysis, the language model's label
  is believed only if YOLO-World, SigLIP or the trained YOLO confirms it; otherwise it stays displayed
  as unconfirmed and the others decide.
  On Telegram, "unknown" goes out only during the day and in good weather (at night it is infrared
  grain, in rain it is droplets), and at night only labels given by a detector with a confidence of at
  least 0.5 go out; every decision to send or skip is in the system log. The deep analysis text shows
  only the vocabulary names that stand out, not three names regardless.
- Verdicts from "Learn the scene" enter the training dataset (Settings → Tools → Model): confirmed
  crops become positive examples, with the object's box placed by YOLO-World, and "it's just rain /
  shadow / leaves" become backgrounds without objects; new vocabulary names with enough examples
  become new classes (`data/finetune/clase.json` keeps the ids stable). Training can be started on
  yolo11m or yolo11l and is evaluated automatically per class, on the fixed validation set
  (`scripts/evalueaza.py`, `runs/<name>/evaluare.json`), and the results appear in the training card.
- Per-camera recommendations, in the camera card, inferred from what the system has seen (event log,
  candidates, verdicts, the instability map) and applied with one click: detection on HD regions when
  objects are small, a detection zone below the unstable band (trees, sky), a higher confidence
  threshold at night when you have rejected "person" several times (a new per-camera setting:
  `conf_noapte`), turning on tracking or the scene, new names in the vocabulary. Applied
  recommendations are audited. The "hot zone" recommendation notices when scene candidates crowd into a
  small patch of the frame (a bush in the wind, a branch in infrared, grain on the lawn) and proposes a
  detection zone that leaves it out.
- The camera's detection zone (drawn in its card) is also respected by "Learn the scene": what is
  outside it does not become a candidate and does not use up classifications.
- Scene crops enter the semantic search index, with the SigLIP vector already computed when comparing
  with the vocabulary (no extra GPU): "white car" or "person with umbrella" also finds what only the
  scene saw and YOLO did not; in the results they are marked 🧩. Rain, shadows and leaves do not enter.
  Scene crops have the retention of snapshots (`retention_snapshots_days`), except those with a
  verdict, which stay for training.
- The search in the header also searches text, ignoring diacritics: the language model's descriptions
  ("white car"), episode summaries, names, plates (`/api/journal?text=&zile=`). The human verdict on a
  candidate also reaches the search index (the new label, or the row is removed if it was only
  background). The night threshold for candidates sent to Telegram is a setting
  (`scena_telegram_noapte`, Settings → Location and weather) and can be per camera, from the
  recommendations (`scena_noapte`), when you have repeatedly rejected night labels. In bad weather the
  scene requires three times as many frames before classification and halves the classification budget.
- Examples learned from verdicts, per camera: any verdict with a name turns the candidate's crop into
  an example for that camera (the SigLIP vector, `data/scena/<cam>/fundal_invatat.*`). Background names
  ("nothing", "leaves", "shadow", "rain", "tree") match above 0.85 and beat any label: the candidate
  does not go to Telegram and does not enter the index. Object names (✓ on the proposed label or ✕ with
  the real name: "chicken", "car"…) match above 0.82 and replace only "unknown" and the vocabulary's
  small scores, not a detector's label (source "learned from verdicts"). The closest example that
  passes its threshold wins. The thresholds, measured on the installation: backgrounds resemble each
  other at ~0.88, unnamed chickens resemble the named ones at ~0.87, and the tarpaulin and the soil
  reach at most 0.82 against chickens. The examples are rebuilt from `feedback.jsonl` when nvr-ai
  starts. In the camera card, unknowns and background are hidden by default, with a switch.
- ✓ ✕ ∅ buttons also under the YOLO detection notifications on Telegram (🚨 person / dog / cat /
  bear), not just under scene candidates. The verdict goes into the same `feedback.jsonl`, with the
  crop from the detection box (the snapshot's sidecar) saved in `data/scena/<cam>/`: ✓ becomes an
  object example for the camera, ∅ a background example, ✕ opens the vocabulary; all of them enter the
  fine-tuning dataset and the night threshold recommendation. Messages without a snapshot (the photo
  cooldown) stay without buttons.
- MCP server (`POST /mcp`, with the API token as `X-Token` or `Authorization: Bearer`): an assistant
  can ask the system what happened (events with a text filter, episodes, candidates), search
  snapshots, request a camera's frame, see the recommendations and switch the mode. The stdio bridge
  `scripts/openvigil_mcp.py` for Claude Desktop / Claude Code; `docs/mcp.md`.
- Configurable language model (`llm.py`): the local Qwen in nvr-ai or, optionally, an
  OpenAI-compatible server (Ollama, LM Studio, vLLM) from Settings → Tools, with a test button.
  Presence episode summaries can be written by it (one sentence, from facts only; the template remains
  as `text_sablon`). The event log can be filtered by text.
- Weather (Settings → Tools → Location and weather): the town is searched by name (Open-Meteo
  geocoding, no key), the outdoor weather is read every 5 minutes and combined with what the cameras
  estimate (rain from the scene's skipped frames, wind from the unstable areas, fog from the
  background contrast). Every event in the log gets the `vreme` (weather) field; an optional confidence
  threshold (`vreme_prag`) applies to detection in rain, snow, fog or storms; in bad weather "unknown"
  candidates no longer go to Telegram (switchable). The MCP tool `vreme`; `data/vreme.json` is read by
  nvr-ai without network access.
- A new verdict in "Learn the scene": "∅ Nothing new (just background)", on Telegram and in the card;
  "tree" in the default vocabulary as a neutral name.
- Natural-language questions ("when did the garbage truck come?") also work in English, with answers in
  the interface language.
- `RECORDINGS_DIR`, `ARHIVA_DIR`, `BACKUP_DIR`: recordings, the archive tier and the nightly backups
  can sit on a different disk from the rest of the data (separate binds).

### Fixed
- The language model (person/vehicle descriptions, the "something new" analysis) failed in the Docker
  image with "Failed to find C compiler": torch 2.13 routed some operations through Triton kernels,
  which need a compiler. `TORCH_DISABLE_NATIVE_JIT=1` in the image keeps torch on the classic kernels.
- After the language model was unloaded, torch was left with ~8 GB of VRAM reserved but unused
  (fragmentation), and the next load failed with "VRAM insuficient" (not enough VRAM).
  `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` in the image (it had been lost in the move from
  systemd). The nvr-ai `/capabilities` report now shows VRAM per model and the fragmentation.

- The sidecar with boxes for detection snapshots (`<photo>.json`, used by "find them on all cameras" to
  crop the person exactly from the box at that moment) was never written: an import was missing in
  `snaps.py`, and the error was only in the log ("sidecar nescris: name 'store' is not defined").
  Regression test.

## [1.0.0] — 2026-10-26

The first published version.

### Added
- Releases with an image published in the GitHub Container Registry
  (`ghcr.io/sm26449/openvigil:1.0.0`, `:latest`; `:edge` from `main`); `install.sh` pulls the image
  instead of building it (`--build` for a local build). The version appears in Settings → Status, in
  the phone menu, in `/api/me` and `/healthz`.
- Schema version in the SQLite databases (`app/schema.py`, table `schema_versiuni`): future migrations
  run only once, in order. The secrets in `.env` can come from files (`NVR_PASS_FILE`,
  `TELEGRAM_TOKEN_FILE`).
- Multilingual interface: Romanian and English. The language follows the browser, can be fixed per
  account (My account → Language) or from `?lang=`; `NVR_LANG` sets the server language (notifications,
  digest). The key of a text is the Romanian text (`t()` in Python and JavaScript, `app/i18n.py`), the
  page is translated on the server; JSON dictionaries in `app/static/i18n/`, overrides in
  `data/i18n/`; `scripts/i18n_check.py` checks coverage.
- Demo mode: four synthetic cameras (vendor `demo`, go2rtc `ffmpeg:virtual`), from Settings → Tools; no
  actions, no network, recorded only through go2rtc.
- The project site: [openvigil.dev](https://openvigil.dev), served from our own public machine
  (`deploy/site/`), not from GitHub Pages.
- CI on GitHub Actions: pytest without a GPU (`requirements-ci.txt`), ES module checks, shellcheck,
  Compose file validation, secret scanning; the image build with the tests run in the container (weekly
  and on Dockerfile/lock changes). Issue and PR templates.
- `docs/operations.md`: logs, updating, backups, ports, GPU, uninstalling; troubleshooting sections in
  the README.
- The public OpenVigil repo, started from scratch from the original installation: configuration through
  environment variables (`config.py` + `.env`), a single Docker image for web, record, ai and go2rtc,
  `docker-compose.yml` (+ the `docker-compose.gpu.yml` overlay), `install.sh` with provisioning of
  Docker and nvidia-container-toolkit, model download on first start (`scripts/modele.py`), the
  AGPL-3.0 licence and `NOTICE.md` with the model licences.

### Changed
- The chain of custody stores paths relative to the project root (old rows are migrated).
- The Docker image is built in a single stage, with the lock file installed `--no-deps`; the tests are
  in the image (`docker compose run --rm --no-deps web test`).
- The system name is a setting (`NVR_NAME`), not fixed text.
- Disk encryption is no longer managed from the application: it is done at host level (LUKS /
  fscrypt). The application only notices and waits when the recordings directory is not writable.
- `ai_service` on by default: inference runs in the `ai` container.
