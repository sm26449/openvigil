# Cameras

What works on which camera, and how well it has been checked. Missing your model? It may still work:
[open an issue](https://github.com/sm26449/openvigil/issues) with the model and what works, and it will be added.

## Checked in daily use

These Hikvision models run around the clock on a real installation: live view, continuous recording of the
main stream, playback and AI detection work on all of them. The table shows what else each one offers, as
OpenVigil finds it when the camera is added.

| Model | Sound | Siren, strobe | Relay output | Optical zoom and focus | Rotates | Detections in the camera |
|---|---|---|---|---|---|---|
| DS-2CD1A43G0-IZU | listen, talk | – | – | yes | yes | motion |
| DS-2CD2655FWD-IZS | input and output, with an external microphone and speaker | – | yes | yes | – | motion, line, intrusion, scene change¹ |
| DS-2CD2T43G0-I5 | – | – | – | – | – | motion, line, intrusion |
| DS-2CD2T46G2-ISU/SL | listen, talk | yes | yes | – | – | motion, line, intrusion, zone enter and exit, scene change |
| DS-2CD2T65FWD-I8 | – | – | – | – | – | motion, line, intrusion, scene change |
| DS-2CD2T86G2-4I | – | – | – | – | – | motion, line, intrusion, zone enter and exit, scene change |

¹ Scene change is reported only by some units of this model.

The camera's own detections can be switched from OpenVigil. They are separate from the AI detection on the
server, which works the same on every camera.

## Other Hikvision cameras

They should work if ISAPI is enabled and the account may use RTSP. OpenVigil asks the camera what it has and
shows only the buttons that apply.

## Other makes, over ONVIF

| Works | Does not exist over ONVIF |
|---|---|
| live, recording, playback, AI detection, pictures, rotation and presets, relays | siren, strobe, talk, changing the stream quality, the camera's own detections |

**ONVIF support has been tested only against a simulated camera so far**, not on a real one. Reports are very
welcome, good or bad.

When you add one, choose the ONVIF option and check the ONVIF port (usually 80). On many cameras ONVIF is off
by default or needs its own user.

## Before you buy

- **H.265** saves disk space. The server converts it for the browser, which goes much better with a graphics card.
- **A second, small stream in H.264** keeps the live grid light.
- **For faces and plates** the distance matters more than the megapixels: a plate must be large in the picture.
- **Give cameras a fixed address** and no access to the internet.
