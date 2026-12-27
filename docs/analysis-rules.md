# Analysis rules (RFC, v1): the first rule, a person falling

> The idea: we already have perception (what is in the frame): YOLO + track + scene + VLM. What is
> missing is a thin layer of **rules**: "what does it mean and whom do I notify". A rule is not a new
> model but a small module with four steps on top of what exists:
>
> **perception → candidate → confirmation → policy → escalation.**
>
> Every future rule (speed, flame, loitering) attaches to the same skeleton, without rewriting
> anything. The first rule validates the skeleton: **a person falling**, with the alert escalated to
> a superior.

## Goals and non-goals

**Goal (v1):** a person who falls and **stays down** is detected, confirmed and escalated, with false
positives kept under control. Enabled per camera, with thresholds adjustable from the UI.

**Non-goal:** this is NOT a life-safety system (it does not replace a panic button or a medical
sensor); it is an assistive alert. Vehicle speed and flame/smoke are later rules, on the same skeleton
(see "The next rules").

## Where it lives (follows `ai-contract.md`)

| Step | Process | Why |
|-----|--------|-------|
| Perception + candidate (pose, the fall signals) | **nvr-ai** | needs a model (pose) + VLM: a single instance, in VRAM |
| Confirmation (VLM "fallen person?") | **nvr-ai** | Qwen is already loaded there |
| Policy (zone, cooldown, mode) + log + escalation | **nvr-web** | cooldowns and rules have ONE owner (like the rest) |

nvr-ai emits a `cadere` (fall) event through `emit_fn` (like `scena_candidat`, the scene candidate);
nvr-web applies the policy in `rules._journal` and decides on escalation. The hook in nvr-ai is
**exactly where `faces.process` is called now** (detect.py, when YOLO confirms a `person`): we reuse
the HD frame already fetched for faces, so the cost is per event, not per frame.

## The fall: how we detect it (3 filters in series, from cheap to expensive)

1. **Pose signal (cheap, on the HD frame).** YOLO-pose on the person's crop → 17 COCO keypoints. We
   compute a *fall score* from geometric signals that are pure and testable (`reguli.scor_cadere`):
   - the angle of the torso (the shoulders→hips line) close to **horizontal**;
   - the **bbox ratio** becomes wide (width > height);
   - the head lowered close to hip level / low in the frame.
   Below the threshold → nothing (we spend nothing more).
2. **Persistence (dwell).** A high score only once = bent over/crouching/dropped onto a chair. We
   require the person to be **down and almost motionless for ≥ `cadere_dwell_s`** (default 6 s),
   followed through the existing track. If they get up within the window → cancelled. This is where
   90% of the false positives are cut.
3. **VLM confirmation (expensive, only once).** On the best frame, one question to Qwen: "is a person
   fallen / lying on the ground?". If `cadere_vlm` is on and the VLM says no → we do not escalate (but
   we log it, as a tuning signal).

## Policy + escalation

- **Enabled per camera** (`cadere` in detect.json, like `scena_noapte`): a street camera does not want
  this; an indoor/yard one does. It respects the camera's detection zone.
- **Severity `critic`** (critical) → incident in the feed (the pop-up on critical already exists) +
  Telegram notification with the best frame + a link to playback.
- **Escalation to a "superior" = one `POST /v1/fire` to the external alert service (alertd).** We do
  not reimplement SMS/Telegram: nvr-web sends `{type: "nvr_cadere", context:{nume_cam, ora, link}}`
  through `escaladare.escaladeaza`, and alertd fans it out to its channels (Telegram + SMS + email),
  with throttling/retry/audit. Settings: `alert_service_url`, `alert_service_key` (empty = off),
  `alert_service_type`. It is decoupled and optional: OpenVigil stays self-sufficient, and the primary
  alert (its own Telegram + incident + pop-up) goes out anyway, even if alertd does not answer.
- **Cooldown** per camera (`cadere_cooldown_s`, default 120), so that one fall does not send ten
  messages.

## Thresholds (defaults, all adjustable from the UI)

| Setting | Default | Role |
|--------|----------|-----|
| `cadere_pose_conf` | 0.5 | minimum confidence on keypoints |
| `cadere_scor_prag` | 0.6 | the threshold of the geometric fall score |
| `cadere_dwell_s` | 6 | how long they must stay down |
| `cadere_vlm` | true | VLM confirmation before escalation |
| `cadere_cooldown_s` | 120 | between two alerts on the same camera |
| `cadere_persoana_min_px` | 60 | ignores people who are too small (far away) |

## Performance / VRAM

Pose runs **only when YOLO has already confirmed a `person`** (a few times an hour per camera, like
faces), on a crop, with a small model (yolo*-pose, tens of MB). The VLM is already loaded. GPU impact:
negligible compared with what runs now.

## Test plan

- **Unit (no model):** `reguli.scor_cadere(keypoints, bbox)` on cases (standing, bent over, lying) +
  the dwell state machine (`reguli.Cadere`): it enters "down", is cancelled on getting up, fires after
  the dwell, respects the cooldown. VLM and pose are monkeypatched.
- **Live:** an indoor camera, a fall simulated under control; we check candidate → dwell → VLM →
  critical incident → escalation, and that sitting/bending down does NOT fire.

## Delivery phases

1. **Skeleton + pure logic + tests** (`app/reguli.py`, `tests/test_reguli.py`): pure code, zero model,
   zero risk. *(This is the one deliverable now.)*
2. **Pose in nvr-ai + hook in `detect.py`** (needs an ai restart + downloading the model, ~2 min
   without detection; to be announced).
3. **VLM confirmation + escalation + UI (per-camera switch, thresholds) + i18n.**
4. **Live tuning** of the thresholds.

## The next rules (same skeleton)

- **Vehicle speed:** track on vehicles → px/time; without calibration = "fast/normal", with per-camera
  calibration (2 landmarks + distance) ≈ km/h. Needs per-camera geometry metadata first. Hook next to
  `plates.process`.
- **Flame/smoke:** a dedicated detector (trained from scratch on our own dataset) + multi-frame VLM
  confirmation. A safety feature → explicit disclaimer, it does not replace the sensors.
- **Loitering / crossed line / abandoned object:** simple rules on track + zones.
