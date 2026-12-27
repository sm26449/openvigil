# Automations with Node-RED

The system does not try to be the rules engine itself. It sends events out in a stable form and takes
commands back; what happens between them you decide in Node-RED.

## What we send

Every event arrives as a JSON `POST` at the addresses in **Settings → Detection → Automations**.
Delivery runs on a separate thread, with three attempts (pauses of 1 and 2 seconds). A stopped
Node-RED never slows down detection or recording.

| Event | When it is sent |
|---|---|
| `detectie` | the AI found an object (person, dog, cat, bird...) |
| `alarma_camera` | the camera reported something (motion, line crossed, zone entry) |
| `zgomot` | the noise threshold was exceeded |
| `camera_offline` / `camera_online` | a camera went down or came back |
| `gol_inregistrare` | recording was lost, or retention no longer fits on the disk |
| `sirena` | the siren was triggered (automatically or from the API) |

The shape of the message:

```json
{
  "id": "8cf1086df9234860",
  "eveniment": "detectie",
  "moment": "2026-08-04T10:33:46+0300",
  "sursa": "openvigil",
  "camera": { "id": 4, "nume": "Curte", "grup": "Intrari", "ip": "192.168.1.105" },
  "eticheta": "person",
  "eticheta_ro": "om"
}
```

(`eveniment` = event, `moment` = time, `sursa` = source, `nume` = name, `grup` = group, `eticheta` =
label, `eticheta_ro` = the label in Romanian.)

Event names and keys stay stable: we add fields, we do not rename them. Every delivery has a unique
`id` — if we retry after a network error, you can ignore the duplicate.

### Verifying the signature

If you set a secret, every request carries the header `X-Semnatura: sha256=<hex>` (signature),
computed with HMAC-SHA256 over the raw body. In Node-RED, in a `function` node placed right after
`http in` (with **Body: a parsed JSON object** disabled, so that you have the raw body):

```javascript
const crypto = global.get('crypto') || require('crypto');
const astept = 'sha256=' + crypto.createHmac('sha256', 'SECRETUL_TAU')   // YOUR_SECRET
                                 .update(msg.req.rawBody).digest('hex');
if (msg.req.headers['x-semnatura'] !== astept) return null;  // not from us
msg.payload = JSON.parse(msg.req.rawBody);
return msg;
```

## What we accept

Commands go to `/api/v1/...` with the token from the same page, sent as the `X-Token` header. The token
is separate from the interface password and you can change it at any time — flows that used the old one
stop working, which is exactly what you want if it leaked somewhere.

| Command | Body | What it does |
|---|---|---|
| `POST /api/v1/camera/<id>/sirena` | `{"sunet":1,"volum":100,"repetari":1}` | starts the siren |
| `POST /api/v1/camera/<id>/strobo` | `{"secunde":10}` | turns on the strobe |
| `POST /api/v1/camera/<id>/releu` | `{"pornit":true,"port":1}` | switches the relay output |
| `POST /api/v1/camera/<id>/anunt` | `{"text":"Buna ziua","repetari":1}` | speaks the text through the speaker |
| `GET /api/v1/camere` | — | the list of cameras and what each one can do |
| `GET /api/v1/stare` | — | who is recording, active detections, space, noise |
| `GET /api/v1/camera/<id>/poza` | — | the current frame, as JPEG |

Each camera only answers to what it can do: a siren command to a camera without a siren returns `400`
with the reason, it does not fail silently. Read `poate` (can) from `/api/v1/camere` and you know in
advance what you may ask for.

## Three starter flows

Import `flux-exemplu.json` from this directory (Node-RED → menu → Import), then replace `JETONUL_TAU`
(your token) and the server address. It contains:

1. **Greeting at the gate** — on `detectie` with `eticheta: person` on the entrance camera, it sends a
   spoken announcement. It has a 60-second pause per camera, otherwise whoever stands at the gate is
   greeted on every frame.
2. **Light on motion at the back** — on `alarma_camera` on the cameras in the "Spate" (back) group, it
   switches the relay. Filtering is done on `camera.grup`, not on ids: add a camera to the group and it
   joins the flow automatically.
3. **Announcement when an animal appears** — on `detectie` with an animal label, it takes the picture
   through `/poza` and passes it on.

## Why not MQTT (for now)

Node-RED consumes HTTP natively, so webhooks need no extra service. An MQTT broker would bring
automatic reconnection and retained messages — useful if the flows become many or if you want direct
integration with Home Assistant. It can be added on top of what exists now, without changing the shape
of the messages.
