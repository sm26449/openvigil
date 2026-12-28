# OpenVigil manual

*[În română](../ro/manual.md)*

How to use OpenVigil day to day: where each thing is, what it does and when to turn it on. To install it
and add the first camera, start with [Getting started](../getting-started.md). For servers, backups and
updates see [Operations](../operations.md). How things work inside, and why they were built that way, is
in the [design notes](design-notes.md).

The screenshots come from the demo mode: a drawn house, no real camera.

**Contents:**
[The screens](#the-screens) ·
[Live](#live) ·
[One camera, up close](#one-camera-up-close) ·
[Recordings](#recordings) ·
[Saving and handing over evidence](#saving-and-handing-over-evidence) ·
[Events](#events) ·
[Detection](#detection) ·
[Fewer false alarms](#fewer-false-alarms) ·
[Alerts](#alerts) ·
[Home, away, night](#home-away-night) ·
[Rules](#rules) ·
[Faces](#faces) ·
[Vehicles and plates](#vehicles-and-plates) ·
[Searching](#searching) ·
[The map](#the-map) ·
[Camera settings](#camera-settings) ·
[Disk space](#disk-space) ·
[Accounts and security](#accounts-and-security) ·
[Connecting other systems](#connecting-other-systems) ·
[Functions on trial](#functions-on-trial) ·
[Health and maintenance](#health-and-maintenance)

---

## The screens

| Screen | What it is for |
|---|---|
| **Live** | all cameras, now |
| **Map** | the property plan with the cameras and what they see |
| **Events** | what happened: things to handle, the full log, the pictures |
| **Recordings** | playback, export, bookmarks |
| **AI** | people, vehicles, rules, teaching the model |
| **Cameras** | adding and setting up cameras |
| **Settings** | everything else |
| **Health** | is everything working: server, channels, AI, each camera |
| **Schedule** | the weekly schedule of modes and the state of the rules |

On a phone the first ones are in the bottom bar and the rest under **More**. An account sees only the
screens and cameras it is allowed to see. The page address always says where you are, so you can bookmark
or send a link to an exact moment.

**On the phone**, open the interface in the browser and add it to the home screen: it then behaves like
an application. The interface is in English and Romanian; each account picks its language in **My account**.

## Live

![Live](../../site/img/en/live.webp)

- **Click a camera** to open it large.
- **Layout:** the number of columns, camera groups and the search field are above the grid.
  **Save view** keeps the current filter and layout under a name.
- **Preview** replaces video with pictures refreshed every few seconds: useful on a weak
  connection or with many cameras.
- **Wall mode** fills the screen, for a dedicated monitor. Esc leaves it.
- **Feed** opens the list of today's frames next to the grid, with filters for people, vehicles,
  animals, faces, plates and alarms. Clicking one plays that moment.
- **Critical pop-up** enlarges a camera for a few seconds when a critical incident starts on it.
- **I/O** gathers the siren, strobe, relay and voice announcement of all cameras that have them.

Buttons for microphone, talk, siren or strobe appear on a camera only if it really has them.

**"While you were away".** When you come back after more than two hours, the top of Live sums up what
happened: grouped incidents, known faces and plates, cameras that went down, recording gaps, events that
arrived late. It remembers when you last looked on that device.

## One camera, up close

![One camera with its panel](../../site/img/en/panou.webp)

- **Go back in time without leaving:** the 30 s, 5 min and 30 min buttons and the day's bar under the
  picture play the recording; **Live** brings you back.
- **Stream choice:** *Auto* starts on the small stream and moves to HD when it is ready. Choose the small
  stream on mobile data, *HD native* when you need detail.
- **Digital zoom:** mouse wheel or two fingers; drag to move, double-click to reset. It only changes what
  you see. The optical zoom buttons, on cameras with a motorised lens, change what is recorded.
- **Rotating cameras:** arrow keys, `+` and `-`, or the buttons over the picture.
- **Boxes** draws what detection sees: green = reported, dotted grey = seen but ignored, with the reason.

**The panel next to the picture** (**What happened**; on a phone, the ☰ button) shows what the camera sees
right now, what happened since your last visit and what you have already seen. A click plays the moment. The
administrator can answer *True* or *False* on each row, which teaches detection.

## Recordings

![Playback](../../site/img/en/redare.webp)

Choose the camera and the day; the bar shows where there is footage and where something happened. Click
anywhere to play.

- **Zoom on the bar:** 24 h, 6 h, 1 h, 15 min, or the mouse wheel.
- **Keyboard:** Space or K pauses, J and L jump, `,` and `.` go frame by frame, `[` and `]` change speed.
  4× and 8× need a graphics card.
- **Previous event / Next event** jump between events; the list on the right follows playback.
- **+ cameras** plays several cameras on the same clock. If one has no footage at that moment, its tile
  says until when, and it comes back by itself.
- **Bookmark** puts a flag with your note on the bar. **Link** copies the address of the exact moment.

Under **Tools ▾**:

- **Search by region**: draw a rectangle and see everything detected there that day.
- **Heatmap**: where people walked, over a day, 7 or 30 days.
- **Time-lapse**: the whole day in about a minute.

## Saving and handing over evidence

- **Export.** Set the interval, or drag on the bar, then **Download MP4**. If part of the interval is missing,
  a window shows the gaps first and offers only the continuous parts. Finished files are in
  **📁 My exports**.
- **Keep it from being deleted.** Drag over the interval and mark it as evidence (the padlock): automatic
  cleanup skips it until you remove the protection. If the disk fills up, you get an alarm instead.
- **Case files.** **🗂 Cases** in Events collects clips, pictures and notes about one happening and downloads
  them as a ZIP with a list of fingerprints. What you add is protected automatically.
- **Send a clip to someone without an account.** **🔗 Link** makes a copy of at most 10 minutes and an address
  that works for an hour, a day or 7 days. The address is shown once. Someone outside your network can open
  it only if the server is reachable from there.
- **Proving nothing was changed.** Every recorded file gets a SHA-256 fingerprint shortly after it is closed, and
  every export is registered. Anyone can check a file on the `/verifica` page of your server, without an account.

Before you hand over a clip, look at the time in the picture. If the camera's own clock is wrong, correct
it for all cameras in **Settings** → **System** → **Camera time** (tick **advanced** to see it).

## Events

![Things to handle](../../site/img/en/triaj.webp)

**Open** is the list to work through. Three or more similar incidents close together become one
card that you can answer at once. On a phone, swipe right to confirm, left for a false alarm.

Clicking an incident opens its sheet: your answer first, then playback, clip, export, case file, search for
the same person on other cameras. **Why the alert fired and where it went** tells you which rule fired, what held it back
and which channels it went out on.

**Log** is the permanent history, with filters and CSV download. **Snapshots** are the saved pictures,
with search by description. **📋 Digest** sums up a day, and **🎯 Precision** shows how often each camera was
right: the one with most false alarms is where to look first.

**Your answers matter.** *Confirmed* and *false alarm* teach the filter which places the detector gets
wrong. An operator's answers count for that only after an administrator approves them (**To approve**).

## Detection

When you add a camera you choose whether detection is on. Later: **Cameras** → the camera → **AI detection (on the server)**.
It recognises people, dogs, cats, birds, other animals and vehicles.

| Setting, per camera | When to use it |
|---|---|
| Detection zone (the ▣ button) | leave out the road, the neighbour, trees that move |
| **Tracking frames per second** | 5 or 7.5 only where cars pass; the other cameras slow down a little |
| **Served area** | the same name on every camera that sees the same parking spots, so one car is one incident |
| Fall alert | tells you when someone falls and stays down; needs a graphics card |
| **Recommendations** | suggestions from what the camera has seen, applied with one click |

**Tracking.** For the cameras ticked in **AI** → **Vehicles** → **Tracked cameras**, OpenVigil follows each person or
vehicle through the picture instead of looking at separate frames. You get one story ("a person, 40
seconds, towards the gate") instead of fifty pictures. Counting lines and entry zones, drawn on the camera
picture, need it.

**Distant objects.** If people are very small in the picture, turn on **Region detection (distant objects)**
in **Settings** → **Detection** for that camera. It costs more processing.

**Learn the scene** (in the camera's settings) learns what the picture normally looks like and points out
only what is new, even things the detector has no name for. It starts as a trial, without alarms: answer its
suggestions for a few days, then decide.

## Fewer false alarms

In this order:

1. **Draw the detection zone** over your yard only. It fixes most problems.
2. **Something fixed is taken for a person** (a post, a decorated tree): in the camera panel press *False* on
   it. Nothing in that exact spot is announced any more; people walking by still are. Undo it under *Ignored
   places*.
3. **Answer the incidents**, including the ones in the **Home** filter, which only the home mode kept quiet.
4. **Turn on the learned filter** on cameras that repeat the same mistakes.
5. **Mostly at night?** Apply the higher night threshold when **Recommendations** suggests it.

Once a day OpenVigil compares each camera with its own last week and tells you if it suddenly reports far
more, or has seen nothing for two days. The same line is in **Health**.

The known patterns, with the cause of each, are in [Known issues](../known-issues.md).

## Alerts

**Settings** → **Notifications**:

- **Telegram:** **Connect Telegram (step by step)** guides you. Pictures arrive with ✓ and ✕ buttons, and your
  answer counts the same as in the interface.
- **Email:** fill in the mail server and press **Send test email**.
- **On the phone:** each person turns it on in **My account** and receives only their own cameras. It needs the
  interface opened over HTTPS; on an iPhone, also installed on the home screen.
- **External alert service** (SMS, acknowledgement): optional, see [Alerts](../alerts.md).
- **Daily digest:** one message a day with what happened and what is not working.

Which detections send a message, and how often, is in **Settings** → **Detection** → **Which detections send a notification**.

A camera that goes down is announced, then repeated more and more rarely until it comes back.

## Home, away, night

The mode switch is at the top of every screen. It changes how serious things are: with *Home*, an unknown
person during the day only goes into the log; with *Away* and *Night* it is an alarm. Falls and cameras that go
down do not depend on it.

It can also change by itself:

- **on a schedule:** **Schedule**, hour by hour, for each day of the week;
- **by phones:** each person opens **My account** on the home Wi-Fi and presses **This is my phone**. The
  administrator then turns on **Automatic “Away”, based on phones**. When all phones have been gone for 15 minutes
  the mode becomes *Away*; the first one back switches it to *Home*. Someone at home without a registered phone
  is not noticed;
- **from Telegram:** `/acasa`, `/plecat`, `/noapte`, `/stare`, after you allow commands in the Telegram settings.

## Rules

![A rule](../img/manual/en/regula.webp)

**AI** → **Rules**. A rule has four parts:

1. **What happened:** a detection, a known or unknown person, a plate, a line crossed, a zone entered, noise, a
   camera that goes down.
2. **Where:** groups or individual cameras; empty means anywhere.
3. **When:** hours, days, mode, and the pause before it can fire again.
4. **What to do:** siren, strobe, spoken announcement, relay, message, webhook, MQTT, change of mode.

Two that are worth having: *unknown person, away and night, message*; and *camera down, any time, message*.
**⚙ Rule from this** on an event fills the form for you. Try a rule with its test button before you count on it:
the actions really run, siren included.

## Faces

**AI** → **People**. Off until you turn it on in **Configuration**; it needs a graphics card.

Unknown faces are grouped by person. Give a group a name and the person is known from then on; three to five
pictures from different angles are enough. For each person you see when and where they appeared. A photo or a
phone screen held up to the camera is recognised as such and reported.

**🔎 Find them on all cameras** on an event looks for the same person by clothes and build, without needing the
face. It works within a day, not after a change of clothes, and only on tracked cameras.

**Faces are biometric data.** Check what the law asks of you before you turn this on.

## Vehicles and plates

**AI** → **Vehicles**. Turn plate reading on in **Configuration** and choose only the cameras that see plates large
enough: usually one at the gate. Give your own cars a name; the rest can be reported as unknown. A doubtful
reading is accepted only when it repeats.

The same page counts passing objects for the cameras you track.

## Searching

- **From anywhere:** the field at the top, or the `/` key. It looks through pictures, plates, people and the log.
- **By description:** "white car", "person with a backpack", "dog near the gate". Turn on
  **Semantic search in alarms** in **AI** → **Configuration**; a graphics card is needed.
- **By question:** "when did the bin lorry come?"
- **Teach search:** mark results as right or wrong for a description, and the next search takes it into account.

## The map

![The map with the heat of a week](../../site/img/en/harta.webp)

**Map** → **Edit**:

1. **New plan**, then **Upload image**: a sketch or a satellite view.
2. Place each camera and set the direction it looks in and how wide it sees.
3. Optional: height and tilt, so the map can estimate the ground it covers.
4. Optional: **Boundary**, the corners of the property and the sides whose length you know. The map then measures
   in metres.
5. Optional: **Calibrate on the plan**. Click a point on the ground in the camera picture, then the same point on
   the plan, at least four times.

After calibration, people and vehicles appear on the plan as moving dots, and the heat map shows where people
usually walk. The steps, with pictures, are in [What's new in 2.2.0](whats-new-2.2.0.md#the-property-map).

## Camera settings

<img src="../img/manual/en/camera.webp" alt="The settings of a camera" width="380">

**Cameras**, then the camera:

- **Name and group.** Groups are also the zones used by rules and accounts.
- **Recording:** continuous, on motion (only the parts with events are kept) or off, and how many days.
- **Quality and space:** codec, bitrate and frames per second, with an estimate in GB per day. They are written
  to the camera. Only on Hikvision.
- **Detections in the camera:** what the camera itself recognises, such as line crossing or intrusion.
- **Privacy mask** (the padlock, with the camera open large): black rectangles over live view, playback and
  exports. The file on disk stays whole.
- **Maintenance:** restart, check again what the camera can do.

To change several cameras at once, tick them in the list. What works on which camera is in
[Cameras](../cameras.md).

## Disk space

- **How long to keep:** **Settings** → **Recording**. Parts with events can be kept longer than the quiet ones.
  **Simulate cleanup** shows what would be deleted with the new values, before anything is.
- **When the disk fills up,** the oldest recordings without events go first, whatever their age.
- **A second disk:** **Archive tier (second disk)** moves parts with events there instead of deleting them.
- **The biggest savings** come from the cameras: H.265, a reasonable bitrate, recording on motion where nothing
  happens.

**Does the retention fit on the disk?** in **Settings** → **Status** tells you whether the days you asked for really fit.

## Accounts and security

**Settings** → **Users**. Three roles:

| Role | Can |
|---|---|
| Administrator | everything |
| Operator | look, answer incidents, use the siren, talk, rotate, on their cameras |
| Viewer | only look, on their cameras |

In **My account** each person turns on two-step verification, signs out other devices and registers their phone.
Do it at least for administrators.

Do not open the server's ports to the internet. Use a VPN, or a reverse proxy with HTTPS, as shown in the
[README](../../README.md#reverse-proxy-and-remote-access). What is protected and what is up to you:
[Security](../../SECURITY.md).

## Connecting other systems

| To connect | Where | More |
|---|---|---|
| Home Assistant | **Settings** → **System** → **MQTT bridge** | cameras appear by themselves as devices, plus the mode switch; no pictures are sent |
| Node-RED, webhooks | **Settings** → **Detection** → **Automations (Node-RED, Home Assistant)** | [Node-RED](../node-red.md) |
| Prometheus, Grafana | the same card, **Metrics for Prometheus** | [Operations](../operations.md) |
| An AI assistant | **Settings** → **Tools** → **Language model and assistant** | [MCP](../mcp.md) |

Some of these cards show up only after you tick **advanced** in the settings menu.

## Functions on trial

Off until you turn them on in **Settings** → **Detection**. During the trial they only take notes; you answer what was
true, then decide whether they may raise alarms.

- **Sound recognition:** smoke alarms and breaking glass, on cameras with a working microphone.
- **Fire and smoke in the picture:** flames or smoke seen several times in the same place. The model does not come with
  the installation; it has to be trained locally.

**Neither replaces a certified smoke detector or burglar alarm.**

## Health and maintenance

- **Health** shows the server, the notification channels, the AI and every camera. Look here first when
  something seems wrong.
- **Settings → Status** checks the recorded files themselves and shows the coverage of the last days.
- **Backup:** **Settings** → **Tools** → **Encrypted nightly backup**. Save the key somewhere else and send the copies to
  another machine. The recordings are not included.
- **Teaching the detector:** **AI** → **Annotation** lets you correct what it saw; **Model / training** in
  **Settings** → **Tools** trains a new model from your own pictures and can go back to the previous one. Do it at
  night: detection is slower meanwhile.
- **Who changed what:** **Settings** → **Audit**.

Updates, restoring a backup, moving to another machine: [Operations](../operations.md).
