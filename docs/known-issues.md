# Known issues and how to recognize them

Patterns of false alarms, misses and infrastructure failures found on real installations, with the
sign that gives them away, the cause and what OpenVigil does now. When you find a new pattern, add
it here: symptom, how it shows, cause, what the system does, what you do.

Contents:
[slow tracking](#1-slow-tracking-people-no-longer-become-episodes) ·
[a fixed object taken for a person](#2-a-fixed-object-taken-for-a-person-who-lingered) ·
[intruder = car on the road](#3-intruder-vehicle-on-the-road-beyond-the-fence) ·
[the same car on several cameras](#4-the-same-car-on-several-cameras) ·
[the parked car "left" at dusk](#5-the-parked-car-left-at-dusk-or-with-the-sun-in-the-lens) ·
[the learned filter does not help at night](#6-the-learned-filter-does-not-help-at-night) ·
[the host watchdog is stopped](#7-the-host-watchdog-died-after-docker-was-stopped) ·
[all streams drop at once](#8-all-streams-drop-at-once-periodically-open) ·
[LPR does not read plates](#9-lpr-runs-but-does-not-read-plates) ·
[running out of resources on a small machine](#10-a-smaller-machine-what-gives-way-first) ·
[recordings of events that vanished](#11-the-recording-of-an-event-disappeared-early) ·
[the second person is not counted](#12-the-second-person-in-the-frame-is-not-counted) ·
[the playback time does not match](#13-the-playback-time-does-not-match-the-picture) ·
[the watermarked export](#14-the-watermarked-export-shows-a-wrong-time-or-is-refused) ·
[a microphone that hears nothing](#15-a-camera-with-a-microphone-recognizes-no-sound) ·
[a parked car announced all night](#16-a-parked-car-is-announced-all-night)

---

## 1. Slow tracking: people no longer become episodes

**Symptom.** Detection snapshots show people, but no episodes ("passed through the frame", "lingered
in place") appear in the event log, and no tracks on the map. Parked cars are still tracked.

**How it shows.** Status → AI → "Tracking rounds": normally ~90–150 per minute (one tracking pass
every 0.4–0.7 s, all cameras in one batch). Below ~50/min, tracking is being held back. The system
alert `nvr_urmarire_lenta` (slow tracking) goes out after 5 minutes above 0.8 s per pass (since
2.2.1; before that, 1.2 s). The same type, with the episode `cititoare` (frame readers), goes out
when the stream readers decode below 90% of real time. `GET :8077/health` shows `tura_s` (seconds
per pass), `cititoare_lente` (slow readers), `fara_cadre` (no frames) and `emit_coada` (event queue).

**Cause (fixed in 2.2.0).** A slow step inside the shared tracking loop: "Learn the scene" asked
go2rtc for the HD frame (sometimes taking seconds) for every candidate. A pass grew to ~1.5 s, and a
person crossing the frame no longer collected enough frames to be confirmed. Scene classification
now runs on a separate thread, and an object is also confirmed by time (3 frames over 2.4 s).

**If it comes back.** Start with the log of `ai`: any pass longer than 1 s is logged there by stage,
`[ai-track] tura 2.4 s: cadre …, asteptare placa … (a tinut-o: …), predict …, dupa …; N camere,
M cutii, incarcarea gazdei L/nuclee` (pass time: frames, waiting for the GPU and who held it,
predict, after; N cameras, M boxes, host load/cores). A host load close to the number of cores, with
`predict` and `dupa` both stretched at the same time, means other work is choking the machine. That
explained the episodes on a workstation that also ran other services: OpenVigil used ~2.5 of 56
cores, but the host was getting saturated. The remedy is isolation, not code. A large
`asteptare placa` shows who held the GPU. Otherwise, see where the loop is stuck without stopping
the service (a stack dump taken from outside):

```bash
docker run --rm --user root --pid=container:openvigil-ai-1 --cap-add SYS_PTRACE \
  --entrypoint /opt/openvigil/venv/bin/py-spy <ai-image> dump --pid 1 --nonblocking
```

The `ai-batch` thread should almost always be in `predict` (inference). If it is caught in something
else (an HTTP request, a disk write), that step has to be moved out of the loop.

## 2. A fixed object taken for a person who "lingered"

**Symptom.** Dozens of episodes on the same camera, "lingered in place" for anything from tens of
seconds to hours, by day or by night, with the box always in the same place: a dry stem, the top of
a shrub in infrared, a post, a shadow.

**Cause.** The detector sees a "person" there. The learned filter (the places a human marked as
false) applied only to detection; the tracker bypassed it. Fixed in 2.2.0: a tracked person who
stays still in a place learned as false does not enter an episode; if they move, they count as a
person from then on.

**What you do.**
1. Mark the episodes **false** in triage (by group: "✕ false, all"). Since 2.2.0 the triage verdict
   goes into the filter's memory, like the ✕ on Telegram. **In home mode you will not find them in
   the usual list:** the mode lowers an unknown person to "info", and by day that drops out of
   triage. They are in the **"Home"** filter of triage. In away mode they would become incidents
   again (critical ones at night), so mark them from there while you are at home.
2. Turn on **Learned filter** in the camera panel (or apply the "Turn on the learned filter"
   recommendation, which appears when the camera has many incidents marked false). A place marked
   false at least three times no longer raises person alarms; a ✓ in the same place cancels it.
3. If the object is at an edge of the frame, leave it out of the detection zone.

The filter also remembers the lighting regime: false alarms marked by day only cut daytime ones. If
the object raises alarms at night too (it looks different in infrared), mark a few night ones as well.

**The short way (since 2.3.0).** In the camera panel (☰ "What happened"), anything that always
appears in the same place has its own row and the message "Always appears in the same place". A
single **False** stops detection, episodes and the intruder alarm inside that box, day and night, for
any label, without turning on the learned filter. You undo it from "Ignored places". Typical case: a
decorated Christmas tree, taken for a person by day and for a car at night. Why it does not happen by
itself: on small silhouettes, neither a second model nor comparing the image with a description
separates the tree from people reliably. The place does, but a human has to confirm it.

A real person who stands still is not cut automatically: at night, someone standing still in the
yard is exactly what must be caught. Only the memory of the place (your verdicts) can say that there
is no person there.

## 3. "Intruder: vehicle" on the road beyond the fence

**Symptom.** "Intruder" incidents with a car passing on the road, usually high in the frame, often at
dusk, on cameras with a perimeter alarm (line / zone entry) in strict mode.

**Cause.** The alarm zone set *in the camera* covered the whole frame, and the AI confirmation
accepted a vehicle anywhere in the image.

**What the system does (2.2.0).** Confirmation takes into account the **detection zone** drawn in
OpenVigil (the ▣ button): only an object that *steps* into the zone counts (the middle of the box's
bottom edge: feet, wheels). **What you do:** draw the zone over the yard only, without the road.
With no zone drawn, the old behavior stays.

## 4. The same car on several cameras

**Symptom.** A single real departure or arrival raises one incident on every camera that sees the
parking spot.

**What the system does (2.2.0).** A transition of the same kind on another camera **in the same
parking group**, at most 5 minutes after the first, is logged as a duplicate ("… — the same one seen
on Camera X", no incident). **What you do:** in the panel of every camera that sees the parking
spots, write the same name under "Served area" (for example "yard"). Without a group, cameras are not
merged: two real departures from different places stay two incidents.

## 5. The parked car "left" at dusk or with the sun in the lens

**Symptom.** False "departures" and "arrivals" around sunset and sunrise; in the morning, a camera
with the sun in its lens "loses" the car.

**Cause.** The camera switches to infrared and the detector no longer sees the car; the sun blinds
the model.

**What the system does.** Lost from sight ≠ left: a departure is checked on the image (HD frame,
general model, several scales) and requires the place to look different from when the car was
certainly there. A car that is only lost from sight is logged, without an incident.

**The same car, announced at every movement.** Hundreds of "car" detections a day, mostly at sunrise
and dusk, with `sursa=regiune` (source: region) and the box on the parking spot (often only half a
car). The search on the enlarged crop did not consult the parking register; since 2.3.0 it does.

**"Parked / left" dozens of times a day, in the same spot.** The car is cut off by the edge of the
frame or half hidden, and its box keeps changing height. Up to 2.3.0, the jump of the center was taken
for a departure (on one installation, 155 of 215 departures in 14 days). What counts now is how much
of the spot it still covers.

## 6. The learned filter does not help at night

**Symptom.** You marked the night-time false alarms, but they keep coming.

**Cause (fixed in 2.2.0).** The filter's memory split verdicts into day/night by the hour you gave
them, not by the hour of the detection: a ✕ given in the morning on a night-time false alarm went
into the daytime memory. The hour of the detection now counts. Older verdicts stay on the hour of the
verdict; if a place is still not cut, mark a few recent false alarms again.

## 7. The host watchdog died after Docker was stopped

**Symptom.** A container goes down and no notice arrives. `systemctl list-timers 'openvigil*'` shows
`openvigil-paznic.timer` (the watchdog) without a "NEXT"; `systemctl status` shows
`failed (Result: resources)`.

**Cause.** The watchdog unit had `Requires=docker.service`. While Docker was stopped or masked (for
example when moving `/var/lib/docker` to another disk), the timer could not start the service and
stayed `failed`. A failed timer does not resume by itself.

**What you do.** `systemctl reset-failed openvigil-paznic.timer && systemctl start openvigil-paznic.timer`.
The unit now uses `Wants=`, and the watchdog itself reports that Docker does not answer and when a
container stays stopped for more than 10 minutes. **After any planned Docker stop**, check
`systemctl list-timers 'openvigil*'`.

## 8. All streams drop at once, periodically (open)

**Symptom.** In the recording log, all cameras lose their stream in the same second, at almost equal
intervals (on the order of hours), and come back by themselves within a few seconds.

**What we know.** It is not one particular camera (all of them drop), so the cause is shared: the
network (switch, DHCP, a router refreshing itself), go2rtc or the host. It shows up as short recording
gaps. **To check:** the exact time of the drops against the host log (`journalctl`) and the switch
log. Per-camera drops are in the log of `ai`
(`docker logs openvigil-ai-1 | grep 'fluxul s-a intrerupt'`, "the stream was interrupted"); go2rtc no
longer writes them, so that it does not put the camera passwords in its log. If the interval is
constant, look for a periodic process. A `go2rtc` restarted with code 2 and no error in the log means
that the filter masking its log died (go2rtc dies with it, so that it never writes unfiltered).

## 9. LPR runs, but does not read plates

**Symptom.** Status → AI shows LPR calls, but very few plates appear.

**Cause (fixed in 2.3.0).** The plate detector shrinks any image to 384 px. On a whole frame of
2688–3840 px, the plate was left with a few pixels and could not be seen. Now the car is found first,
then the plate on the car's crop, over up to four frames. Measured on 42 crossings: the plate was
found in 42, compared with 4.

**What remains.** Found does not mean read: a plate number is accepted only at high confidence or when
read identically on two frames. If a camera still gives no plates, the plate is blurred, and a larger
reading model does not help (tested). What helps is a short exposure time (1/500 s or less, by day),
an angle below 30° and a plate at least ~80 px wide in the main stream.

## 10. A smaller machine: what gives way first

Found by a performance audit before moving from a large workstation (56 threads, 251 GB) to a PC with
6 cores and 32 GB. They did not show on the large machine: its free cores and memory hid them.

**The nightly backup needed ~8 times its size in memory.** The archive was built, copied and encrypted
whole in RAM: for 2.6 GB of data, ~20 GB in `web` at backup time. *Fixed in 2.2.1:* the backup is
written as a stream, in encrypted chunks (under 200 MB of memory). Sign, on an old version: `web`
disappears from `docker ps` at `backup_ora` (the backup hour), and Settings → Tools shows the backup
as failed.

**Without NVENC, everything moves to the CPU without a notice.** The GPU encoding probe ran once, when
`web` started; if the driver was not ready yet, HD and playback stayed on libx264 (~2 cores per native
stream) until a restart. *Fixed:* the probe is repeated, there is an `nvr_video_gpu` alert, and
`/healthz` shows `video_gpu`.

**Heavy jobs stole CPU from tracking.** An export with a watermark decoded on all cores. *Fixed:*
export, time-lapse and training run at low priority with a thread cap (`OPENVIGIL_JOB_FIRE`), and
export decodes on the GPU.

**When memory ran out, the kernel chose by size.** *Fixed:* the order is set in Compose (`web` first,
recording last), with optional caps (`WEB_MEM`, `AI_MEM`…) and the PostgreSQL memory set from `.env`.
The values for 32 GB are in `.env.example`. A cap on the database or on recording does more harm than
good: it also counts the file cache, so the database loses its vectors from memory (sign: a `max` that
keeps growing in the container's `memory.events`, while its own memory is small).

**Mixed and ever-new image shapes.** The GPU paid ~1 s for every crop size seen for the first time, and
the 4:3 and 16:9 cameras in one batch were all padded to a square. *Fixed in 2.3.0:* a fixed shape for
crops and one batch per shape (18 cameras: 244 → 169 ms). Sign, on an old version: Status → AI shows
"regions" at 2 s instead of ~0.1 s.

**Still open.** More cameras or more frames per second need either a faster model (TensorRT FP16) or
substreams with fewer frames per second. Sign: an average pass above 0.4 s and the alert above.

## 11. The recording of an event disappeared early

**Symptom.** The incident and the snapshot exist, but playing the moment says there is no recording,
although retention for events is several weeks.

**How it shows.** Only on "on motion" cameras, for events older than 2–4 days; continuous cameras have
the footage.

**Cause (up to 2.2.2).** The motion cleanup read the snapshots of the last 3 days but judged all
segments: anything older looked as if it had no events and was deleted. Deleted footage cannot be
recovered.

**What it does now.** The motion cleanup touches only the last 2 days, and daily retention reads the
events back to the oldest segment. A day that cannot be read, or whose snapshots have expired, means
"unknown" and is kept as an event. If the archive does not answer, the segment stays on the main disk
and an alert goes out.

## 12. The second person in the frame is not counted

**Symptom.** Two people come in a few seconds apart, but only one crossing or one episode appears,
mostly with many tracked cameras.

**Cause (up to 2.2.2).** A new spare tracker was built at every frame, and its constructor reset the
shared identity counter: the second object got the identity of the first. The benchmark showed
nothing, because there the tracker was built only once.

**What it does now.** One tracker per camera, built once, with identities that only increase; the
benchmark uses the same factory. Counts from before and after the fix are not comparable.

## 13. The playback time does not match the picture

**Symptom.** After a recording gap, or at 4×/8×, the time under the player differs from the clock in
the picture.

**Cause (up to 2.2.2).** The files are played back joined together, so the gap was skipped without the
time accounting for it. Also, without video acceleration the server played at 2× while the interface
calculated with the requested speed.

**What it does now.** `/api/play` returns the real speed and the mapping between footage and time, and
the interface uses them for the cursor, bookmarks and links. If the requested moment falls in a gap,
it says where playback starts from.

## 14. The watermarked export shows a wrong time or is refused

**Symptom.** In the exported clip the burned-in time does not match the camera's clock, or the export
with a watermark says that the interval contains gaps.

**Cause (up to 2.2.2).** A segment was always taken as 300 seconds long. When recording stopped in the
middle of one, the gap after it was not seen and the watermark went on as if time were continuous.

**What it does now.** The length of segments before a gap is measured. If something is missing from the
interval, the check before the export shows what and offers the continuous parts, each with the correct
time.

**The second cause (up to 2.3.0).** Cutting also brings in the frames from the last full frame before
the requested start. The clip began with them, but the watermark gave them the requested time, so the
burned-in time ran ahead for the whole clip. The effect grew the more rarely the camera sends full
frames (H.265+ spaces them out; measured: 17 seconds). In old watermarked exports, the correct time is
the one the camera wrote in the picture; for evidence, export again while the recording still exists.
The watermarked clip now starts exactly at the requested second. The plain export, without a
watermark, stays an untouched copy of the recording, so it may start a few seconds earlier.

## 15. A camera "with a microphone" recognizes no sound

**Symptom.** Sound recognition or the noise alarm never report anything on a camera, and the noise
graph is a straight line, around −70 dBFS.

**Cause.** The camera announces a microphone because it has an audio input, even if nothing is
connected to it. The stream has an audio track, but it contains only the electrical noise of the input.

**What it does now.** If the level has not moved at all for at least 12 hours, Settings → Detection →
"Sound recognition" says that the camera hears nothing. Connect a microphone or turn it on from the
camera's own interface.

## 16. A parked car is announced all night

**Symptom.** The event log fills with the same vehicle detection on one camera, every 30–60 seconds,
mostly at night, in fog or on infrared. The car has not moved.

**How it shows.** Hundreds of `detectie` events with almost the same box. In one measured night, a single
car gave 275 of them.

**Cause.** A vehicle enters the register of parked cars only after it has been tracked without a break for
two minutes. At night the detector loses it and finds it again, so no track lasts that long, and every new
sighting looked like an arrival.

**What OpenVigil does now.** A place announced three times over at least two minutes, with almost the same
box, is treated as parked: it stays quiet until nothing has been seen there for 10 minutes. On the recorded
events this stops about half of the vehicle detections and none on the cameras that watch a road. The
confirmation of intruders does not use this memory. The daily comparison (`nvr_detectie`,
[Alerts](alerts.md)) reports the pattern if it comes back in another form.

**What you do.** Nothing. If another vehicle takes exactly the same place within 10 minutes, it is not
announced as a detection; the parking events still show the change when the car is tracked.
