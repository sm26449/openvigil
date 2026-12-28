# Alerts through the external alert service

OpenVigil sends its own notifications on Telegram and email. Optionally, system alerts can go through
an external alert service that accepts `POST /v1/fire` (the contract below), and that service decides
the channels (Telegram, SMS, email, ntfy…), the pauses, the quiet hours, the escalation and the
acknowledgement.

It is configured in **Settings → Notifications → Alert service**: the address (`…/v1/fire`) and an API
key with the `fire` right. With an empty key everything stays as before (only the built-in bot). The
**Test the alert service** button sends a test alert (`test: true`, it bypasses the pauses) and shows
what the service answered.

## What goes where

| Type (`type`) | When | Episode (`idempotency_key`) |
|---|---|---|
| `nvr_camera_cazuta` → `nvr_camera_revenita` | the camera has not responded for ~2 min / is back; reminders (without an episode) at 4, 8, 16, 32 min, 1–16 h, then daily | `openvigil:cam-<id>` |
| `nvr_nvr_cazut` → `nvr_nvr_revenit` | the NVR does not respond / is back | `openvigil:nvr` |
| `nvr_disc_plin` → `nvr_disc_ok` | free space below 2× the deletion threshold / above it again | `openvigil:disc` |
| `nvr_inregistrare_oprita` → `nvr_inregistrare_reluata` | the recordings directory cannot be written to / recording resumed | `openvigil:rec-blocat` |
| `nvr_inregistrare_problema` | new continuity problem (once); "not writing any more" is closed by "writing again" | `openvigil:mut-<id>` |
| `nvr_inregistrare_bucla` | a camera's recording fails 5 times in under 60 s each | — |
| `nvr_spatiu_insuficient` | segments were deleted before the end of retention | — |
| `nvr_curatare_esuata` | the hourly cleanup failed | — |
| `nvr_backup_esuat` | the backup failed / did not go off-site; it was interrupted by a shutdown (it is retried once) / the retry succeeded; interrupted during the retry too (separate alert, without an episode) | `openvigil:backup-intrerupt` (only the interruption) |
| `nvr_fluxuri_lipsa`, `nvr_flux_regenerat` | cameras without a stream in go2rtc | — |
| `nvr_zgomot` | the noise alarm | — |
| `nvr_regula` | the "notification" action of a rule | — |
| `nvr_rezumat` | the daily summary, the weekly channel test, the test from Settings | — |
| `nvr_intrus` | confirmed intruder (person) or unknown person, in **away**/**night** mode | — |
| `nvr_intrus_acasa` | the same, critical (at night), in **home** mode | — |
| `nvr_cadere` | possible fall of a person (the `alert_service_type` setting) | — |
| `nvr_container_cazut` | the host watchdog: a container went down or is stuck | — |
| `nvr_urmarire_lenta` → `nvr_urmarire_revenita` | object tracking runs slower than one pass per 0.8 s, for 5 minutes in a row, or it is stuck (no pass finished) — people can go untracked / it recovered | `openvigil:urmarire` |
| same type, the `fara-cadre` (no frames) episode | a camera that responds (is not down) has given tracking no frame for 30 s, for 5 minutes in a row (masked stream without NVENC, stuck reader) / it recovered | `openvigil:fara-cadre` |
| same type, another episode | the tracking stream readers decode below 90% of real time on at least one camera, for 5 minutes in a row (overloaded CPU: tracking sees further and further behind) / they keep up again | `openvigil:cititoare` |
| `nvr_gazda` → `nvr_gazda_ok` | the host hardware (`app/gazda.py`, every 5 min): uncorrectable memory errors (critical), corrected errors above 100,000 per day or memory taken out of use (at most once a day while it keeps growing), a temperature above the threshold for 15 minutes in a row (episode, with recovery), a disk getting worse in SMART (every worsening) | `openvigil:temp-<senzor>` (temperatures only) |
| `nvr_detectie` | detection looks unusual (`app/deriva.py`, once a day after 09:00): a camera reports at least 80 people, vehicles or animals in 24 h and at least 3 times its usual day, or has seen nothing for 2 days although it normally does; one message for all cameras, not repeated while it lasts | — |
| `nvr_backup_esuat`, the `backup-vechi` (old backup) episode | the last successful backup is older than 36 hours / it works again | `openvigil:backup-vechi` |
| `nvr_video_gpu` → `nvr_video_gpu_revenit` | an NVIDIA card is visible, but video encoding on it (NVENC) fails 3 probes in a row (at startup: every 2 min, so ~6 min; if the card fails while `web` is running, the first probe comes after 30 min, so ~62 min): HD, playback and exports move to the CPU / it works again | `openvigil:video-gpu` |
| `nvr_scena_blocata` → `nvr_scena_revenita` | "Learn the scene" has work (queued or in progress), but has not finished any candidate successfully for more than 5 minutes, or fails 5 times in a row / it recovered | `openvigil:scena` |

## The contract

`POST <address>` with the header `X-API-Key: <key>` and the JSON body:

```json
{"type": "nvr_camera_cazuta", "source": "openvigil",
 "context": {"text": "⚠️ Camera OFFLINE: Poarta (192.168.1.103)", "link": "", "cam": "Poarta", "ip": "192.168.1.103"},
 "idempotency_key": "openvigil:cam-3", "resolved_type": "nvr_camera_revenita"}
```

On recovery, the same `idempotency_key` with `"status": "resolved"`. From the response OpenVigil reads
`status` (`sent`, `partial`, `pending`, `failed`, `suppressed`; when no notification describes the
call, the value of the episode itself), `suppressed_reason` and `episode` (`opened`, `repeat`,
`resolved`, `not_found`); `test: true` comes only from the test button. A response that is not a JSON
object or has another status is treated as a failure: the alert also goes out on the built-in bot.

## The context

The context of every alert has `text` (the finished message, in the installation's language) and
`link` (empty or the link to playback), plus, depending on the case, `cam`, `ip`, `liber` (free
space), `ora` (time), `serviciu` (service). A minimal template: any title you like, message
`{text}{link}`.

Detections with a picture (YOLO, Face ID, licence plates, "Learn the scene") stay on the built-in bot,
with the verdict buttons; the service receives no images. Intruders get a **copy** (history,
acknowledgement, SMS when nobody is home), without a fallback on the bot — the picture has already
gone there.

## Camera down: reminders

The first alert goes out when the camera drops (after two failed checks in a row, ~2 minutes), then a
reminder when the camera has been down for 4, 8, 16, 32 minutes, 1, 2, 4, 8, 16 hours, 1 day and then
once a day, until it comes back. Reminders are fires without an `idempotency_key` (an open episode
would treat them as `repeat`). On recovery the episode is closed, with the length of the outage in the
text. The schedule survives restarts (`data/camere_cazute.json`); a camera already down at startup is
announced with the duration from the event log, and one that came back while the server was stopped
gets the recovery message.

## The fallback

If the service does not answer, returns an HTTP error, does not know the type (`unknown_type`) or all
its channels failed (`failed`), the message goes out on the built-in bot, as before. A deliberate
suppression (`throttled`, quiet hours, snooze) does not trigger the fallback: it is the service's
decision. `pending` is a delivery in progress, not a failure.

## Templates in the service

The service must know the types above (otherwise it answers `unknown_type` and the alert goes out on
the fallback). An example of templates and routes, in the YAML import format of an alertd-type service
(channels are named according to your installation):

```yaml
version: '1.0'
templates:
- type: nvr_camera_cazuta
  severity: warning
  category: Cameras
  title_template: 'Camera down — {cam}'
  message_template: '{text}{link}'
  enabled: true
- type: nvr_camera_revenita
  severity: info
  category: Cameras
  title_template: 'Camera back — {cam}'
  message_template: '{text}{link}'
  enabled: true
routes:
- template: nvr_camera_cazuta
  channel: telegram
  severity_min: warning
  enabled: true
- template: nvr_camera_revenita
  channel: telegram
  severity_min: info
  enabled: true
```

The other types are added the same way. Which types get SMS is each installation's choice (usually:
`nvr_inregistrare_oprita`, `nvr_intrus`, `nvr_container_cazut`, `nvr_cadere`).
