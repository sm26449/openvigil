# The tracking test bench

Any change to tracking (threshold, margin, the tracked point, the counting lines) is measured on real
clips before it reaches the cameras: "out of 40 crossings it counts 40 correctly, compared with 33
before".

The bench runs the clips through **exactly the production code**: the active detection model,
ByteTrack, `CamTrack` (lines, zones, speed), object confirmation, episodes, at the loop's rate
(`track.FRAME_INTERVAL`, or more often on a camera with a higher "Tracking frames per second",
together with the enlarged boxes) and at the width of the camera's substream. Deliberate differences
from production: it runs on the CPU (the GPU belongs to the `ai` service; `--gpu` only with free
memory), without re-ID, without fall detection and without "Learn the scene", and parked vehicles are
only counted (without the check on the live camera).

**Isolation.** The bench has no side effects: its events are collected in memory (nothing in the event
log, MQTT, webhooks or rules), the parking register is not written, episodes do not ask for an LLM
description.

## Usage

The clips and the expectations are in `DATA_DIR/banc/` (images from real cameras: they do not go into
git or into the backup). The commands run in the `web` container (`taie` = cut, `lista` = list,
`ruleaza` = run; `--salveaza` = save as, `--compara` = compare with):

```bash
docker compose exec web venv/bin/python scripts/banc.py taie --cam 14 --de "2026-12-08 14:05:00" --durata 60 --nume poarta-zi-1
docker compose exec web venv/bin/python scripts/banc.py lista
docker compose exec web venv/bin/python scripts/banc.py ruleaza --salveaza inainte
# ... the change ...
docker compose exec web venv/bin/python scripts/banc.py ruleaza --salveaza dupa --compara inainte
```

**From the interface:** AI → "Test bench" (administrator only): the clip with the camera's lines drawn
over it and the arrow of the "in" direction, the fields for what actually happened (Enter saves and
moves to the next one not filled in), the differences from the last run and the "Run the bench"
button, which starts the run as a job, in a separate process (the model is not loaded into the web
process).

`taie` writes `<nume>.mp4` (re-encoded at the substream width, cut exactly) and `<nume>.json` with the
camera's current lines and zones. What should come out is filled in by a person, after watching the
clip:

```json
"asteptat": {
  "obiecte": {"person": 2, "car": 1},
  "treceri": {"poarta": {"intra": 1, "iese": 1}},
  "episoade": 1
}
```

(`asteptat` = expected, `treceri` = crossings, `intra` / `iese` = in / out, `episoade` = episodes.)

`obiecte` = the objects that **left** the frame during the clip. Whatever was still in the frame at
the end (a parked car, someone still standing there) appears separately, under `la_final` (at the
end), and is not scored: the clip cut its story short, while production (which has been tracking it
for hours) knows it is parked.

Only what is filled in is scored (`null` or missing = not scored; `persoane_max`, `parcari` and `zone`
can also be requested). `ruleaza` prints the table per clip, the score (exact checks, the absolute
error, clips without any difference) and, with `--compara`, only what changed from an earlier run, with
"better / worse" (printed as "mai bine / mai rau"). Runs are kept in `DATA_DIR/banc/rezultate/`.

A good set has few clips, but hard ones: day and night, rain, two people crossing paths, a car that
stops, someone standing on the line. On the CPU, a one-minute clip takes about a minute.
