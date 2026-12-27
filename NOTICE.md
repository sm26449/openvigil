# Licences and third-party components

*Summary.* OpenVigil is AGPL-3.0. The Docker image installs or downloads the
third-party components below; their licences belong to their authors. Two models are
**non-commercial only**: the InsightFace face models (`buffalo_l`) and Qwen2.5-VL-3B-Instruct
(Qwen Research License). Everything else is MIT, BSD, Apache 2.0, LGPL/GPL (ffmpeg, espeak-ng,
smartmontools, as packaged by Ubuntu) or AGPL-3.0 (Ultralytics YOLO11). `app/static/video-rtc.js`
is vendored from go2rtc (MIT, Alexey Khit).

OpenVigil is published under the **GNU Affero General Public License v3.0** (see `LICENSE`).
The choice is not only a matter of principle: the detection model used by default (YOLO11,
Ultralytics) is AGPL-3.0, and a project that redistributes it must be compatible with that licence.

The components below are not part of this repo: the Docker image installs them or downloads them at
first start. Their licences belong to their respective authors.

## Engines and libraries

| Component | Role | Licence |
|---|---|---|
| [go2rtc](https://github.com/AlexxIT/go2rtc) | streaming (RTSP, WebRTC, MSE), binary downloaded at build time | MIT |
| FFmpeg (Ubuntu package) | recording, transcoding, thumbnails | LGPL 2.1+ / GPL 2+ (the distribution's build) |
| Flask, waitress | web server | BSD-3 / ZPL 2.1 |
| PyTorch, torchvision | inference | BSD-3 |
| Ultralytics | YOLO11 detection, fine-tuning | AGPL-3.0 |
| Transformers (Hugging Face) | VLM, SigLIP | Apache 2.0 |
| ONNX Runtime | faces, re-ID | MIT |
| InsightFace (code) | face recognition | MIT |
| OpenCV (headless) | image processing | Apache 2.0 |
| paho-mqtt | the MQTT bridge | EPL 2.0 / EDL 1.0 |
| pywebpush, cryptography | push notifications, encrypted backups | MPL 2.0 / Apache 2.0 + BSD |
| Playwright | the interface tests | Apache 2.0 |
| `app/static/video-rtc.js` (VideoRTC, from go2rtc) | the MSE/WebRTC player in the browser, copied unchanged | MIT (Alexey Khit) |
| fast-alpr, open-image-models, fast-plate-ocr | licence plate reading | MIT |
| uniface | face anti-spoofing (code) | MIT |
| espeak-ng (Ubuntu package) | voice announcements (TTS) through the camera's speaker | GPL-3.0 |
| smartmontools (Ubuntu package) | disk health | GPL-2.0 |

## Models downloaded at first start

| Model | Role | Licence | Notes |
|---|---|---|---|
| YOLO11m (Ultralytics) | detection of people, animals, vehicles | AGPL-3.0 | can be replaced with your own model, trained locally |
| InsightFace `buffalo_l` (SCRFD + ArcFace) | face detection and recognition | **research / non-commercial use only** | commercial use requires a licence from InsightFace; you can turn faces off in Settings |
| Qwen2.5-VL-3B-Instruct | natural-language descriptions of detections | **Qwen Research License — non-commercial use only** | optional, GPU only; commercial use requires a licence from Alibaba or another model (Qwen2.5-VL-7B-Instruct is Apache 2.0, but needs ~15 GB of VRAM) |
| YOLO11x (Ultralytics) | the "teacher" when building the labelled dataset | AGPL-3.0 | only when you build the dataset from Settings |
| yolo-v9-t-384-license-plate-end2end + cct-xs-v1-global-model (ankandrew) | plate detection and reading | MIT | downloaded by fast-alpr at the first reading |
| MiniFASNet V1SE / V2 (yakhyo/face-anti-spoofing) | anti-spoofing: a photo or a screen shown to the camera | Apache 2.0 | downloaded by uniface |
| MIT/ast-finetuned-audioset-10-10-0.4593 (AST) | recognition of breaking glass | BSD-3-Clause | optional; downloaded when you turn on sound recognition |
| foc-fum-v1 (YOLO11m trained with `scripts/foc_antreneaza.py`) | fire and smoke in the picture | AGPL-3.0; images: D-Fire and ISFire-4, CC-BY-4.0 | optional; not distributed, trained locally |
| google/siglip-base-patch16-256-multilingual | semantic search | Apache 2.0 | optional |
| OSNet x0.25 (torchreid, ONNX export) | re-identification of people by body | MIT (weights trained on MSMT17, a research dataset) | the file `data/osnet_x0_25_msmt17.onnx` is obtained separately; without it re-ID is off |

Brand names (Hikvision, NVIDIA, ONVIF) belong to their owners; the project is not affiliated with
any of them.
