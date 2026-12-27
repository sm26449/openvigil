# The web ↔ ai contract (v1)

> The idea (borrowed from the OpenNVR ai-adapter): we do not just move code, we define a stable
> contract. **nvr-web = consumer** (UI, output plane), **nvr-ai = inference provider** (the models,
> once only). The contract version appears in `/capabilities` → `contract`; it goes up ONLY on
> incompatible changes.

## Transport & authentication

- HTTP on **127.0.0.1** (nvr-ai listens on loopback only, port **8077**).
- A token shared on disk: `data/ai_token` (0600, created by web at startup).
  - Requests with a **JSON** body: `{"token": ...}` in the body.
  - Requests with a **binary (JPEG)** body: `?token=` in the query.
- Only these cross the boundary: small events (JSON), **fallback** frames (JPEG, a few per minute) and
  file paths on the shared filesystem. The continuous flow of frames NEVER goes over HTTP; each service
  pulls its own (go2rtc / ISAPI picture).

## Ownership (who owns what)

| What | Owner | Why |
|----|-----------|-------|
| Rules, event log (PostgreSQL, the `events` table), MQTT, webhook | **nvr-web** | in-memory state (cooldowns) that cannot exist in two processes |
| Telegram notifications for face/plate (`notify.face/plate`) | **nvr-ai** | the only caller after step 1; the cooldowns have a single owner |
| The models: shared YOLO, verify, InsightFace + anti-spoof, ALPR, Qwen VLM, SigLIP | **nvr-ai** | VRAM: one instance of each |
| The semantic index | **nvr-ai computes the vectors**; by default it writes `data/semantic/`; optionally vectors and jobs in PostgreSQL | with `semantic_persistent`, web can record the durable job directly; the model stays in AI |
| The face library (`data/faces/*`): embeddings, crops, log | **nvr-ai writes** (enroll/delete/process); web only **reads** (lists, photos, history) | writing needs the model |
| `data/settings.json`, `cameras.json`, `rules.json` | **nvr-web writes**, nvr-ai reads (mtime) | the UI is in web |
| Snapshots (`data/snapshots/`) | both write JPG files (shared filesystem); web does the indexing | independent files, no conflict |

**In the nvr-ai process**, `hooks.emit` and `semantic.enqueue` are REDIRECTED
(`ai_main._shim_output_plane`) to web; the moved modules do not know which process they run in.

## nvr-ai → nvr-web

| Endpoint | Body | Role |
|----------|------|-----|
| `POST /api/internal/emit` | `{token, tip, cam, date}` | any inference event → `hooks.emit` (log + rules + MQTT + webhook) |

(`/api/internal/index` existed only while the index was in web; since #9 step 3 indexing flows the
other way, web → nvr-ai `/semantic/index`.)

## nvr-web → nvr-ai

| Endpoint | Request | Response | Notes |
|----------|--------|---------|------|
| `GET /health` | – | `{ok, cams, urmarite, scene, bucla_track, bucla_detect, reid}` | no token (loopback only) |
| `GET /state` | – | the tracking state | proxied in `/api/track` |
| `GET /capabilities` | – | see below | the live contract |
| `POST /detect_clip` | JSON `{token, path, fps, imgsz}` | `{fps, frames}` | boxes on a clip; the path is on the shared filesystem |
| `POST /face/process?cam=` | JPEG (fallback) | `{gasiti: [nume]}` | full Face ID, with effects (crop, log, notify; events through web) |
| `POST /face/known` | JPEG | `{nume}` | intruder gating (camctl) |
| `POST /face/enroll?name=` | JPEG | the enroll result | 400 + `{error}` for a photo without a face |
| `POST /face/auto_enroll` | – | `{rezidenti}` | slow (rebuild) |
| `POST /face/delete?name=&photo=` | – | `{ok}` | may rebuild the embedding (model) |
| `POST /face/rename` (JSON: vechi, nou) | – | `{ok, nume}` | no model, but the library has a single writer |
| `POST /lpr/process?cam=` | JPEG (fallback) | `{numere}` | LPR with effects |
| `POST /describe/person?cam=&boxes=` | JPEG | `{ok}` | fire-and-forget (slow VLM); the result comes as an event |
| `POST /describe/vehicle?cam=&boxes=&moment=` | JPEG | `{ok}` | same |
| `POST /sunet/clasifica` | PCM s16le mono 16 kHz, 1–10 s | `{geam, top}` | `geam` (glass) = the sum of the AudioSet classes "Shatter", "Breaking", "Smash, crash"; 503 while the models load |
| `POST /warmup` | JSON `{token, face?, lpr?, describe?, semantic?}` | `{ok}` | preloads asynchronously |
| `POST /model/verifica` | JSON `{token, path}` | `{ok, clase, sha256}` or 422 `{error}` | pre-flight on a CANDIDATE (on the CPU): does it load? does it have person + a vehicle? does it infer? |
| `POST /model/reincarca` | JSON `{token}` | `{ok, amprenta, clase}` | forced reload + confirmation after a swap |
| `POST /semantic/index` | JSON `{token, day, fn}` | `{ok}` | a new snapshot (shared filesystem) enters the index |
| `POST /semantic/prune` | JSON `{token}` | `{ok}` | cleans the shards of the days deleted by retention |
| `POST /semantic/search` | JSON `{token, q, days, limit, visible}` | `{results}` | `visible` = the cameras allowed for the session, computed by web |
| `POST /ask` | JSON `{token, q, visible, cam_names, cam, days?}` | the `ask.answer` response, including `period`, `coverage`, `cover_cam`, `cover_t`, `weak` | reads the PostgreSQL event log; `days` defaults to 30, an explicit period in the question takes priority |
| `GET /semantic/status` | – | `{enabled, indexed, days, backfill}` | |
| `POST /semantic/backfill` | JSON `{token}` | `{ok, started, ...}` | |

Web: `/api/search` interprets questions through the same path as `/api/ask`. Responses keep `results`
and add `kind: images|question`; for questions, `raspuns` (answer) and `aparitii` (appearances) hold
the answer and the evidence. The optional `cam` filter is intersected with the access rights before
top-k. Intervals are local calendar ones, with an exclusive end; requested hours are applied
separately in each day. `coverage.scope=snapshots` refers to the saved snapshots, not to the whole
recording or to all scene crops.

The `files` backend uses `<day>.npz`, with vectors and metadata in the same atomic commit. Old NPY/JSON
files stay readable and are kept for going back to the previous image. The reconciliation every
5 minutes recovers snapshots and scene candidates from the event log; `backfill` separates successes,
image errors and a processing error. The `semantic_pg` prototype is available only for the test
database and does not switch the live index.

The optional production backend is `semantic_store`, separate from the prototype. Explicit activation,
the fully verified import and going back are described in [semantic-search.md](semantic-search.md).
`semantic_persistent` turns on durable jobs; `semantic_control.backend` selects `files` or `postgres`.
In PostgreSQL mode, `semantic/status` adds the state of the backend and of the jobs; the existing
fields for results and the camera authorization stay valid. The persistent worker starts after the
sequential warm-up of the models, to avoid concurrent loading at startup.

`POST /semantic/search` also accepts `review: true` on the authenticated web–AI channel: it returns the
model's candidates ahead of the explicit memory. Web uses this option only in the administrative
interface `/api/semantic/review`; ordinary search does not expose the private notes. Normal results and
groups can have `confirmed: true` for human-confirmed examples. They still respect the requested
cameras, period and hours. Verdicts are shared by the services through PostgreSQL; saving them needs no
AI call, no model reload and no reindexing. The contract and the limits of the memory are in
[semantic-feedback.md](semantic-feedback.md).

## Degradation & fallback

The switch is `settings.ai_service`, plus the live health (`ai_client.remote()`, 5 s cache). With
`ai_service` on, web **never** loads models (`ai_client.local_permis` refuses): a second set, loaded
while the service restarts, filled the GPU memory and brought both down.

| State | Automatic detection, tracking, Face ID, LPR | Requests from the interface (describe, search, recognize) |
|---|---|---|
| `ai_service` off | run in web, with local models | run locally |
| on, the service answers | run in `ai` | go through `ai` |
| on, the service does **not** answer | stop until it is back; events already produced wait in the `ai` spool | error: usually 503 with a message; some routes return an empty or partial result, with `error` |
| on, the service is warming up | start after the models load | the first call takes longer; past the deadline it behaves like "does not answer" |

Recording, Live, playback, triage and the cameras' own alerts do not depend on `ai` in any state. There
is no single HTTP code for all routes: the client also checks `error` in the body.

- Error responses: `{error: ...}` + HTTP code (400 request, 401 token, 403 non-local, 404 missing,
  500 inference).

## /capabilities (fingerprinting)

```json
{"serviciu": "nvr-ai", "contract": 1, "pornit_de_s": 123,
 "permisiuni": ["cadre:go2rtc+isapi", "evenimente:web:/api/internal/emit", ...],
 "modele": {"yolo": {"activ": true, "incarcat": true, "cale": "...", "sha256": "..."},
            "face": {"activ": true, "incarcat": true, "antispoof": true, ...},
            "lpr": {...}, "describe": {...}, "verify": {...}}}
```

SHA-256 on the model files (cached on mtime+size) = **the fingerprint of the model that produced a
detection**: stronger evidence + a verifiable hot-swap (after a fine-tune, the new hash confirms that
the service really runs the new model).

**Per-event fingerprinting** (since 2026-09-10): events produced by the YOLO model, `detectie`
(detection, including the "regiune" source), `intrus` (intruder) and `obiect` (object), carry the field
`model: "<file>@<sha12>"` (`detect.amprenta()`, cached on mtime). The short hash is checked against the
full one in `/capabilities`; after a fine-tune applied from the UI, events visibly show the new
fingerprint.

## Formal hot-swap (phase 6, 2026-09-10)

Changing the YOLO model (activate/revert from the UI) is a **verified transaction**:
1. **pre-flight**: the candidate is validated in nvr-ai (`/model/verifica`, on the CPU): it loads,
   covers the contract's classes (person + a vehicle), infers;
2. **swap** on disk (with a `.bak`);
3. **confirmation**: `/model/reincarca` forces loading in the process that serves and returns the new
   fingerprint (the same one that then appears on events);
4. **automatic rollback**: if the reload fails, the old model is put back and confirmed again; the UI
   gets the reason.
Either it lands completely and verified, or nothing changes. With nvr-ai stopped, activation stays on
the local fallback (noted in the response).

## Evolution rules

1. New fields are ADDED, never renamed (as with webhooks).
2. A new endpoint = minor (contract unchanged); a change of meaning = `contract+1`, and web refuses the
   mismatch (to be implemented when the case comes up).
3. The shared modules (faces/plates/describe) stay importable in BOTH processes; the local fallback is
   part of the contract.
