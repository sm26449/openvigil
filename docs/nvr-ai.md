# nvr-ai — the inference service

> Status: **MIGRATION #9 COMPLETE (2026-09-02)** — the contract (`docs/ai-contract.md`),
> Face ID/LPR/VLM (step 1), the detection loop (step 2) and SigLIP/semantic (step 3)
> all run in nvr-ai; nvr-web no longer keeps any model on the GPU. Only features remain
> (phase 6: marking/overlay, metrics, formal hot-swap).
>
> This is the design document of that move. "Why" describes the situation **before** it, and the
> phases are kept as they were planned. `nvr-ai` and `nvr-web` are today's `ai` and `web` services
> in `docker-compose.yml`.

## Why

Before the move, all inference (YOLO, Face ID, LPR, SigLIP, Qwen VLM, tracking) lived in the `nvr-web` process,
on a single 16 GB GPU. Two problems:

1. **VRAM.** Each ByteTrack worker keeps **its own instance** of the YOLO model; 5 street cameras =
   5 models → GPU at 97%, cuDNN errors. That is why tracking moved to the CPU. A service with **one
   shared model + per-camera state** solves this.
2. **Coupling.** Restarting the web service (settings, new model) reloads all the models. A separate
   service (like `nvr-record`, `nvr-go2rtc`) decouples inference from the UI.

## Principles

- **One process holds the models, once.** `nvr-ai` is a sibling of `nvr-record`: autonomous, a
  service of its own, it pulls its own frames.
- **A single owner of the output plane.** The rules engine + the event log + MQTT + webhook have
  in-memory state (cooldowns, `_last_fire`, the MQTT client) that **cannot exist in two processes**
  without duplicating sirens/notifications. It stays in `nvr-web`. `nvr-ai` **produces** events and
  **sends** them to web; web passes them through `hooks.emit` as today.
- **No IPC for frames.** `nvr-ai` pulls RTSP/HD by itself; only small events (JSON) and state
  (counters) cross the process boundary — not 900 KB images.
- **Extensible.** An analytics layer (zones, lines, speed…) sits on top of tracking and is added
  without touching the core.

## Architecture

```
  cameras (RTSP/HD)
        │  (nvr-ai pulls its own frames)
        ▼
┌─────────────────────────  nvr-ai  ─────────────────────────┐
│  Model registry (one instance each, bf16 order):           │
│    YOLO · InsightFace · anti-spoof · fast-alpr · SigLIP ·  │
│    Qwen-VL                                                 │
│  Pipeline:  motion-gate → detect (batch) → tracking        │
│    (1 model + N ByteTrack states) → analytics → sub-tasks  │
│    (face/LPR/VLM on crops) → events                        │
│  Local API :8077  (control · state · on-demand)            │
└───────────────┬─────────────────────────┬──────────────────┘
                │ events (POST)            │ state (GET), on-demand
                ▼                          ▲
┌─────────────────────────  nvr-web  ────────────────────────┐
│  Output plane: hooks.emit → log + rules + MQTT + webhook   │
│  UI, config on disk (rules/settings/cameras.json), snapshot│
│  /api/internal/emit  ← events from nvr-ai                  │
│  /api/track, /api/system  → proxy to nvr-ai (state)        │
└────────────────────────────────────────────────────────────┘
```

**Internal transport:** HTTP on `127.0.0.1` with a shared token (`data/ai_token`). The event rate is
low (tens/min) → HTTP is enough; frames never cross.

**Config shared on disk:** `data/settings.json`, `data/cameras.json`, `data/detect.json`,
`data/rules.json` — written by web (UI), read by nvr-ai (it watches mtime, like `nvr-record`). The
event log (PostgreSQL, the `events` table) has **a single writer** (web).

## The event flow (the critical decision)

`nvr-ai` does **not** call `rules`/`mqtt` locally. It produces an event and sends it:

```
nvr-ai:  POST 127.0.0.1:8079/api/internal/emit  {tip, cam, ...date, token}
nvr-web: hooks.emit(tip, cam, **date)  →  log + rules + MQTT + webhook
```

This way: one event log, one rules engine, one siren. Camera alarm events (camctl), noise and
online/offline are still emitted directly in web — not duplicated.

## Future features (we design room for them now)

**Analytics from tracking** (separate layer, consumes tracks):
- Counting lines / directional tripwire (in/out) defined in the UI
- Zones/polygons ("entry into the yard") defined in the UI
- Loitering (object > N seconds), vehicle speed, trajectory
- Re-ID between cameras (hard; we leave the interface ready)

**Marking/annotation:** boxes+labels+track overlay on live and on clips; attributes (colour/type —
exists), vehicle make (specialised model).

**Operation/scaling:** per-model metrics (fps, latency, queue depth), health; model hot-swap; a second
GPU / remote node called through the same API; graceful degradation (GPU busy → lower fps, no crash).

## New/missing object detector (`ai_scene.py`) — implemented

On a **static** camera, an object left behind or taken away changes a small region and keeps it
changed for a long time — unlike a car/person passing by. `SceneWatcher`:

- keeps a **slow median** of the scene (motion disappears from it) and compares it with a reference;
- reports the **small regions that persist** beyond a threshold, **ignoring** what the tracker sees as
  a moving object (the mask of boxes) and **global** light changes (clouds, day↔night); slow light
  drift is followed with an EMA only in the stable areas;
- tells **new** from **missing** by the edge density in the region;
- emits `obiect_nou` (new object) / `obiect_disparut` (missing object) → the incident feed (time +
  clip), severity "warning".

It runs in the nvr-ai batch loop (which already has the frames + detections), **opt-in per camera** and
only for cameras that are also tracked (it takes the frames from there).

**Config (runtime, in `data/settings.json` — gitignored, specific to the installation):**
- `scene_cams`: the list of watched cameras. Set from the UI: Live → the camera's line/zone editor →
  the **"new/missing object"** checkbox.
- `scene_persist_min`: minutes of persistence before reporting (default 30).
- `scene_roi_top`: the top fraction of the frame that is ignored (default 0.35). On yard cameras
  tilted downwards, the top is sky/trees/roofs — the main source of false positives (clouds, sun,
  wind). The useful area (the ground) is at the bottom.

**Severity `info`** (not `atentie`, warning): at the 2026-08-31 review, the detector was producing
~330 events/1.5 days, most of them light false positives at the top edge of the frame, flooding the
incident panel (like the old VMD). Fix: ROI top + 30 min persistence + severity `info` → they appear in
the log + search, NOT in incident triage.

**Active now:** a few yard and street cameras. It is a runtime setting, so it does not appear in git;
it survives a restart (nvr-ai re-reads `settings.json`).

**Verification:** `tests/test_scene.py` — appearance, disappearance, moving object ignored, global
light ignored, threshold, throttle (synthetic frames + simulated time).

## The second opinion on 'person' (`verify.py`) — implemented

The fine-tuned model curte-v1 is good by day, but in low light/at dusk it is biased towards `person`
on ambiguous shapes (dogs, distant vehicles). `verify.py` asks **stock yolo11m** (80 COCO classes,
robust, `data/yolo11m_stock.pt`) for a second opinion: for each `person` box below 0.85 confidence, it
crops the region and asks stock; if stock clearly sees a vehicle/animal (≥0.45), it corrects the label.

- The stock model is **lazy** (GPU, ~516MB) — it loads only when an uncertain `person` actually
  appears, so it costs no VRAM while it is not needed.
- Integrated in `clip_detect` (the boxes on clips) — it runs only on frames with `person`, on demand.
  It does not touch a very confident `person` and is not on the live tracking loop (hot path). It can
  be extended to intruder confirmation (`confirm_alarm`).
- The boxes on clips use `detect.CONF` (0.50), the same as incident detection — not 0.35 (which let
  weak guesses appear).

## "Learn the scene" → dataset → curte-vN (phase C, 2026-10-31)

The human verdicts on the "something new" candidates (`data/scena/feedback.jsonl`, from the camera
panel or from Telegram) are the raw material of the next training:

- `scripts/feedback_dataset.py` (the **feedback** job in `antrenare.py`, the "Add the “Learn the
  scene” verdicts to the dataset" button in Settings → Tools → Model): each HD crop with a verdict
  becomes an image `fb-<cam>-<poza>` in `data/finetune/images/{train,val}` (15% val, fixed by hash).
  ✓ / "it is actually X" with X a living being or vehicle → positive, with the box placed by
  YOLO-World for the chosen name (otherwise the box in the middle, without the context margin);
  "rain / shadow / leaves" → background without boxes; "Cannot tell" → not included. Romanian names
  are converted to English (`scena_clasa.engleza`); those that are not among the dataset's 11 classes
  become new classes only with ≥ `MIN_POZITIVE` examples, with stable ids in
  `data/finetune/clase.json`. The `fb-` files are rebuilt at every run.
- `scripts/antreneaza.py --baza m|l`: yolo11m (the curte-v1 recipe) or yolo11l; at the end it runs
  `scripts/evalueaza.py` on the fixed val set, per class, and writes `runs/<nume>/evaluare.json`
  (global + per-class P/R/mAP50). A model with classes other than the dataset's is evaluated on the
  common classes (the val labels are filtered into an `eval_tmp/`, with hardlinks).
- The `ai` container has `shm_size: 2gb`: the dataloaders pass batches through `/dev/shm`, and
  Docker's default 64 MB stop evaluation/training at the first batch.

## Rollout in phases (each testable, none breaks the previous one)

1. ✅ **nvr-ai skeleton + tracking with a shared model.** `ai_main.py` (service) + `ai_track.py`
   (1 YOLO model + N ByteTrack states). It pulls RTSP, counts, sends "obiect" (object) events to web.
   Web stops the local track workers; `/api/track` becomes a proxy. **Immediate VRAM gain.**
2. ✅ **Analytics layer** (zones, lines, loitering, speed) on top of tracking — additive.
3. ✅ *(#9 step 0+1, 2026-09-02 — order 3↔4 swapped)* **Contract + Face ID / LPR / VLM in nvr-ai,
   on demand.** The reason for the swap: the sub-tasks consume EXACTLY the detection frame; if the
   loop had moved first, the frames would have crossed between processes. Contract:
   `docs/ai-contract.md`; `/capabilities` with SHA-256 for the models; in nvr-ai
   `hooks.emit`/`semantic.enqueue` are redirected to web (shim). Fallback: any transport failure → the
   local (lazy) implementation in web. Web VRAM: 11.9 GB → 3.4 GB.
4. ✅ *(#9 step 2, 2026-09-02)* **Base detection + tiling in nvr-ai** (BatchLoop, motion-gate,
   CamState, intruder confirmation). `detect.IS_HOST` decides the host — the same module, web keeps the
   loop stopped while `ai_service` is on (fallback if it is off). The sub-tasks (face/LPR/VLM) are LOCAL
   calls in nvr-ai (`ai_client.remote` shimmed to False). The state (`/detect/state`) and the
   confirmation (`/detect/confirm`, Face ID gating included) are proxied; model hot-reload through
   mtime on `MODEL_PATH` (detect + the shared tracking model). The bf16 order is kept here too: Qwen
   loads BEFORE the loops start.
5. ✅ *(#9 step 3, 2026-09-02)* **SigLIP + the semantic index in nvr-ai.** `semantic.IS_HOST` (as with
   detect); in web, `enqueue`/`prune` are SENT to nvr-ai (`/semantic/index`, `/semantic/prune` — the
   files are on the shared FS, only day+name travel); `/api/search`, `/api/ask`, `/api/semantic/*` →
   proxy with local fallback. The complete bf16 order in nvr-ai: SigLIP → Qwen → the loops. **Web
   without GPU** — all models in a single process, migration #9 is complete.
6. **Marking/overlay + advanced features** — IN PROGRESS:
   - ✅ *(2026-09-03)* **Boxes on live HD** (the "Boxes" button): green = reported, dotted gray = seen
     but filtered, with the reason (size/margin/zone/unconfirmed) and the confidence.
     `CamState.last_boxes` → `snapshot()` → `/detect/state` → `/api/events?full=1`. They fade when the
     motion-gate holds the camera; live only. The diagnostic tool for "why did it not report / why did
     it get it wrong".
   - Remaining: the overlay on clips is already in the clip player (`/api/clip/boxes`); per-model
     metrics, formal hot-swap.

## Behaviour episodes (requested 2026-09-09; E1 implemented)

Frame detections → **episodes** (the life of an object): who, how long they stayed, where they went
through, which way they headed, what they did. Three phases:

- **E1 ✅ (2026-09-09) — Stationary** (`app/stationar.py` + the anchor in `track.py`): a vehicle in
  place for >2 min becomes PARKED — one `parcare_inceput` (parking started) event (severity warning),
  full suppression while it stays (detect + intruder confirmation, visible in the overlay as "parked
  (suppressed)", blue box with the duration), `parcare_sfarsit` (parking ended) with `durata_min` when
  it leaves. Persisted register (`data/stationar.json`) — a restart does not alert again; new track IDs
  are ADOPTED by overlap (IoU≥0.3), without duplicates. Lost from view for >10 min → closed with a
  note. The duration is measured from the STOP (the anchor), not from the confirmation. Only cameras
  with tracking.
- **E2 ✅ (2026-09-09) — Person episodes** (`app/episoade.py`): presence (≥1 person in the frame)
  becomes ONE `episod` event when it closes (GAP 45s): how many at once, the appearances, the UI zones
  crossed, the directions, the duration + the names (Face ID log) and the VLM descriptions (event log),
  with the finished `text` (the incident card shows it directly). Severity: known=info,
  unknown=warning/critical at night. Fed from the tracking loop (single thread).
- **E3 ✅ (2026-09-09) — "What they did"**: the person's trajectory is sampled in the tracker
  (~2s/point); `episoade.comportament()` (behaviour) derives the phrase ("stayed 75s at poarta" from
  the dwell time in the UI zones / "wandered around the frame" — path ≥0.5 with a small net
  displacement / "lingered in place" / "passed through the frame"), which goes into the text + the
  `comportament` field; the incident card has a mini-map of the path (SVG, green=entry, red=exit), and
  the path (≤40 points) travels in the event. The VLM descriptions were already linked in E2 (event
  log); extra VLM on key frames remains an idea for the future if the heuristic phrases are not enough.

## Phase 1 — what we build now

- `app/ai_track.py` — the core: one shared `YOLO`, a dict `{cam: BYTETracker}`, distinct counting +
  direction per camera (the logic from `track.py`, but with a single model).
- `app/ai_main.py` — the service: reads `settings.track_cams`, starts/stops tracking per camera
  (watches the settings mtime), exposes the local API.
- `app/ai_client.py` — a thin helper that web uses to ask for the state.
- `nvr-web`: internal endpoint `/api/internal/emit`; `/api/track` → proxy to nvr-ai; the local
  `track.py` workers stop when `nvr-ai` is active.
- the `ai` service in `docker-compose.yml` (in the classic installation it was a systemd unit, which no
  longer exists).

**Verification:** the same counters as local tracking (same accuracy), VRAM with a single tracking
model, "obiect" events reach the log through web, pytest + Playwright green.
