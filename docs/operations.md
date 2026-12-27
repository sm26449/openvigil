# Day-to-day operation (the Docker installation)

All commands are run from the installation directory (where `docker-compose.yml` is). On a host with
an NVIDIA card always add `-f docker-compose.yml -f docker-compose.gpu.yml`; below we write `dc`
for that:

```bash
alias dc='docker compose -f docker-compose.yml -f docker-compose.gpu.yml'   # with GPU
alias dc='docker compose'                                                    # without GPU
```

## Status, logs, restart

```bash
dc ps                          # the five services (web, record, ai, go2rtc, db) and their state
dc logs -f web                 # interface + API; likewise: record, ai, go2rtc
dc logs --since 1h record      # what recording did in the last hour
dc restart ai                  # restarts only the inference (the models reload, ~1 min)
dc down && dc up -d            # the whole stack (recording stops for ~20 s)
curl -s http://127.0.0.1:8079/healthz   # {"ok": true, ...} when everything is fine
```

The services are `restart: unless-stopped`: after a host reboot they start by themselves.

## Updating

```bash
sudo ./install.sh --update
```
It runs `git pull`, pulls the new image from GHCR (or rebuilds it, if the installation uses
`OPENVIGIL_IMAGE=openvigil`, that is `install.sh --build`) and recreates the containers.
Recording stops while they are being recreated (under 30 s). The running version is shown in
Settings → Status and in `/healthz`.

A specific version: `OPENVIGIL_VERSION=1.0.0` in `.env`, then `docker compose pull && docker
compose up -d` (with `-f docker-compose.gpu.yml` on GPU). Going back to an earlier one: the same
way, with the old version; the published images are at
[github.com/sm26449/openvigil/pkgs/container/openvigil](https://github.com/sm26449/openvigil/pkgs/container/openvigil).

## Data and backups

Each large directory can live on a different disk from the rest of the data, through its own variable
in `.env`. If the variable is not set, the directory stays in `DATA_DIR`, as before. The full list,
with advice, is in `.env.example`:

| Variable | What it holds | Where it fits |
|---|---|---|
| `RECORDINGS_DIR` | continuous recording (TB) | large disk, slow is fine |
| `ARHIVA_DIR` | the archive tier (in Settings → Recording: `arhiva_dir = /opt/openvigil/data/arhiva`) | large disk |
| `BACKUP_DIR` | the nightly backups | a different disk from the data |
| `SNAPSHOTS_DIR` | alarm snapshots (hundreds of MB per day, kept for `retention_snapshots_days`) | large disk |
| `DATASET_DIR`, `FINETUNE_DIR` | training examples, training runs | large disk |
| `SCENA_DIR`, `SEMANTIC_DIR`, `FACES_DIR` | "Learn the scene", the visual search index, faces | fast disk (read often) |
| `PG_DIR` | the PostgreSQL datadir | fast disk |
| `MODELS_DIR` | downloaded models | any |

Moving a directory: copy it while running with `rsync -a`, stop the stack, run rsync once more for
the difference, set the variable and start (`docker compose up -d`). The new directory must belong
to `PUID:PGID` (`install.sh` creates the missing ones by itself; at startup, a directory the
application cannot write to shows up as a warning in the service log). The chain of custody stores
relative paths, so nothing is lost. A directory moved outside `DATA_DIR` is no longer covered by its
encryption, if `DATA_DIR` is encrypted on the host.

- `data/` (or `DATA_DIR` from `.env`) contains everything: recordings, the PostgreSQL datadir
  (`data/pg/`), settings, cameras with passwords, accounts, local AI models. A backup of `data/`
  without `recordings/` is small and enough to rebuild the installation.
- The nightly backup (Settings → Tools) writes to `data/backup/` an archive encrypted with the key
  in `data/backup_key`. Without the key the backup is useless: write it down in a password manager.
- **Restoring from a backup**, on a new machine or after a failure:

  ```bash
  ./install.sh                                   # empty installation, same version or newer
  docker compose stop web ai record go2rtc       # the database (db) stays up
  docker compose up -d db                        # if you ran `down`: the database must respond
  docker compose run --rm --no-deps web venv/bin/python scripts/restaureaza-backup.py \
      data/backup/nvr-backup-<data>.tar.gz.enc data --cheie '<cheia>'
  docker compose up -d                           # go2rtc regenerates its configuration from the restored cameras
  ```

  (`<data>` is the date of the backup, `<cheia>` is the key.)

  `go2rtc` is stopped too: it writes its configuration (the cameras, with their passwords) at
  startup, so restarted after the restore it picks up the restored cameras; left running, it would
  stay on the empty installation's configuration (no cameras: Live empty, recording from the direct
  source). Restoring is meant for an empty installation: over an existing one, whatever is not in the
  backup stays. The key given with `--cheie` becomes the installation's key (`data/backup_key`) if the
  installation does not already have one, so that all backups made after the restore can be opened with
  the same key; if the empty installation has already generated one (Settings → Tools was opened), add
  `--inlocuieste-cheia` (replace the key; the old one stays next to it, with the date in its name).
  **Before `up -d`, put the pictures back** (`SNAPSHOTS_DIR`, `SCENA_DIR`), if you have them: the
  backup contains the visual search vectors, not the pictures, and the reconciliation that runs when
  `ai` starts removes from the index the vectors whose pictures are missing. A day or a camera with
  almost all pictures missing (more missing than present, from 200 up) is left alone and appears in
  `semantic_reconciliere.amanate` (postponed) in the `/health` of `ai`; after you copy the pictures,
  it reconciles by itself (the list in `/health` is updated at the next full reconciliation: when `ai`
  starts or every 6 hours). If they are missing on purpose (you deleted the pictures), `docker compose
  exec ai venv/bin/python scripts/semantic_migrate.py reconcile --forteaza` removes those vectors too.
  A partial copy, with more pictures present than missing, is cleaned up normally. If the database is
  not running, the command stops before unpacking anything.

  The script verifies the whole backup (every chunk, the order, the end, the SHA-256 in the
  manifest), unpacks it into `data/.refacere-<ora>` (`<ora>` is the time), creates the database schema,
  loads the tables in a single transaction and compares the rows with the manifest **before** the
  commit, then moves the files into place. An error before the commit leaves `data/` and the database
  untouched. **After the commit** comes the moving of the files: if it fails here (disk full,
  permissions), the database is already restored, while the files are only partly in place. The message
  names the `data/.refacere-<ora>` directory where the rest was left. To resume: (1) leave `web`,
  `ai` and `record` stopped; (2) fix the cause given in the message; (3) run the same command again,
  with the same backup: loading the database and moving the files are repeatable, and the old directory
  is deleted automatically at the start; (4) start the services only after "files restored". Do a trial
  restore a few times a year, on another `DATA_DIR` and another database, not over the live
  installation. At the end it lists the rows per table.
  Backups in the old format (before 2.2.1) need ~2.5 × their size in memory; if they do not fit under
  the `web` limit, the script says so, and the command is run with `WEB_MEM=0 docker compose run …`.
  The backup format (for a restore without the application): `OVBK2\n`, 16 bytes of id, then for each
  chunk its length (uint32 big-endian) and a Fernet token; in the token's plaintext `>16sQB` = id, the
  index starting at 0, 1 on the last chunk, then the data; concatenated, the data is a tar.gz, and the
  SHA-256 in the manifest is of that tar.gz. The tables: `pg/<tabel>.csv` (COPY CSV with header) and
  `pg/semantic_vectors.bin` (binary COPY) + `pg/semantic_vectors.columns.json`.
- Disk space: `RECORD_MIN_FREE_GB` in `.env` is the floor below which the oldest segments are
  deleted; `RECORD_KEEP_DAYS` is the retention you want. Settings → Recordings shows how much
  actually fits.

## Moving to another machine

The stack is fully described by the repository + `.env`; everything that belongs to the installation
is in the directories from `.env`. On the new machine you need:

| What | Where from |
|---|---|
| the code | `git clone` (same version: `OPENVIGIL_VERSION` in `.env`) |
| `.env` | copied as is (0600); it holds the ports, `DATA_DIR`, `RECORDINGS_DIR` etc. |
| `DATA_DIR` | copied with `rsync -a` **with the stack stopped** (the PostgreSQL datadir in `data/pg/` cannot be copied while running); if the directory is encrypted on the host (fscrypt), copy the unlocked content or take the key along too |
| the moved directories (`RECORDINGS_DIR`, `SNAPSHOTS_DIR`, … — the table above) | copied if you want the history; otherwise empty directories, owned by `PUID:PGID` (`PG_DIR` and `SCENA_DIR`/`SEMANTIC_DIR`/`FACES_DIR` hold state: copy them) |
| `MODELS_DIR` | optional; downloaded again at first start (~15 GB) |
| Docker + Compose, `nvidia-container-toolkit` on GPU | `install.sh` installs them |
| access from outside | the rule in your reverse proxy (not in the repository): `/api/ws` and `/api/frame.jpeg` → `STREAM_PORT`, the rest → `WEB_PORT` |

The order matters:

1. **Stop the old installation completely** (`docker compose down` and any timers on the host):
   two instances running at once fight over the Telegram bot, the cameras and the alert service.
2. Copy everything, **including `SNAPSHOTS_DIR` and `SCENA_DIR` before the first start**: the visual
   search index (in PostgreSQL) is reconciled with the pictures when `ai` starts, and the vectors of
   missing pictures are deleted (rebuilding them means hours of GPU time).
3. An image built locally (not from the registry) is moved with
   `docker save <imagine> | ssh <gazda-noua> docker load` (image name, new host).
4. After starting: `/healthz`, new segments on every camera, the number of vectors compared with the
   one before (`SELECT count(*) FROM semantic_vectors`), the addresses of external services in
   Settings (alerts, MQTT) and the reverse proxy rule, if the address changed.

A cold copy (`rsync -aH --numeric-ids` with the stack stopped, as root for `pg/`) is the simplest
way; restoring from a backup (above) is the rehearsal, and the way back after a failure.

The installation's secrets are not in `.env` but in `DATA_DIR`: camera passwords (`cameras.json`,
`go2rtc.yaml`), accounts (`users.json`), Telegram, the API token and the nvr-ai one
(`settings.json`, `ai_token`), the backup key (`backup_key`), the push keys. Starting:
`sudo ./install.sh` (it uses the existing `.env`), then check `/healthz` and that new segments
appear.

## Hardware health (memory, temperatures, disks)

The Health center (the "Hardware" card) and the `nvr_gazda` (host) alerts read directly from the
container the ECC memory errors, the memory taken out of use by the kernel and the temperatures (CPU,
NVMe, GPU). The SMART state of the disks needs root on the host: a timer writes it once an hour into
`DATA_DIR`:

```bash
sudo apt install smartmontools
sudo cp scripts/gazda_smart.py /usr/local/sbin/openvigil-smart
# oneshot unit + hourly timer (example):
#   ExecStart=/usr/bin/python3 /usr/local/sbin/openvigil-smart <DATA_DIR>/gazda_smart.json --uid <PUID>
```

The script also finds disks behind a RAID controller (`/dev/sgN`), skips logical volumes and writes,
for each disk, the health test, the reallocated / pending / uncorrectable sectors and the
temperature. Without it, the card has no SMART row and the rest works.

## Metrics over time (Prometheus + Grafana)

`GET /metrics` returns, in Prometheus format, the state of the cameras (online, recording, age of the
last segment), of tracking (the pass, readers that are slow / without frames), of the AI models
(calls, latency), GPU memory, the host hardware (CPU, memory, disk, ECC, temperatures, SMART) and the
backup. It is off (404) until you generate a token in Settings → Detection → "Automations (Node-RED, Home Assistant)" (tick "advanced" to see it),
under "Metrics for Prometheus"; the token only allows reading the metrics.

```yaml
# prometheus.yml
  - job_name: openvigil
    scrape_interval: 30s
    authorization:
      credentials: <the token from Settings>
    static_configs:
      - targets: ['<host>:8079']
```

A scrape takes under a second; 30 s is a suitable interval. The ready-made Grafana dashboard is in
`docs/grafana/openvigil.json` (Import → choose the Prometheus source).

## Ports and access

| Port | Service | Exposed on the LAN? |
|---|---|---|
| `WEB_PORT` (8079) | the interface and the API | yes |
| `STREAM_PORT` (8076) | the authenticated stream relay (WS/MSE) | yes, only through the interface |
| `WEBRTC_PORT` (8555) | WebRTC media | yes (UDP+TCP) |
| 1984, 8554 | go2rtc API and RTSP | no, 127.0.0.1 only |
| `AI_PORT` (8077) | nvr-ai | no, 127.0.0.1 only |

From outside: a reverse proxy with TLS in front of `WEB_PORT` and `STREAM_PORT`, with `HTTPS=true` in
`.env` (see the README). Never publish 1984/8554.

## Language

`NVR_LANG=ro|en` in `.env` (then `docker compose up -d`) is the server language: notifications, the
daily summary and the interface when the browser does not ask for an available language. The browser
and the account preference (My account → Language) take priority. A text you do not like can be
overridden without touching the application: `data/i18n/en.json` (or `ro.json`) with
`{"textul românesc": "textul tău"}` (Romanian text: your text); the keys are the texts in
`app/static/i18n/en.json`. After changing the file: `docker compose restart web`.

## Two installations on the same host

The Compose project name is `openvigil`; a second installation from another directory would take over
the first one's containers. Start it with another name and other ports: `COMPOSE_PROJECT_NAME=ovtest`
in `.env` (or `docker compose -p ovtest …`) and different `WEB_PORT`, `STREAM_PORT`, `AI_PORT`,
`WEBRTC_PORT`, `GO2RTC_API`, `GO2RTC_RTSP`.

## What to know about secrets

`.env` (with `NVR_PASS`, `TELEGRAM_TOKEN` if you put them there) ends up in the environment of all
containers, so anyone who can run `docker inspect` sees them; the `docker` group is equivalent to root
on the host. If you do not want them in the environment, use `NVR_PASS_FILE=` /
`TELEGRAM_TOKEN_FILE=` with the path of a 0600 file (or a Docker secret). Camera passwords are in
`data/cameras.json` and `data/go2rtc.yaml` (0600), tokens in `data/` (0600). The nightly backups are
encrypted with `data/backup_key`.

## Cameras

- Adding: Cameras → Add camera (IP, account, password) or the network scanner. The password stays in
  `data/cameras.json` and `data/go2rtc.yaml` (0600); it does not appear in logs or `ps`.
- A dedicated account on the camera (operator with RTSP + ISAPI) is safer than `admin`.
- When a camera is unavailable, recording retries by itself (go2rtc, then direct) and recovers.

## GPU

```bash
docker run --rm --runtime=nvidia -e NVIDIA_VISIBLE_DEVICES=all openvigil:local \
  venv/bin/python -c "import torch; print(torch.cuda.is_available())"
```
`True` means the driver and the toolkit are fine. In the `web` log look for
`hwaccel GPU (h264_nvenc): DA` (DA = yes), in `ai` look for `yolo pe GPU` (YOLO on GPU).

## Uninstalling

```bash
dc down
docker rmi openvigil:local
rm -rf <installation directory>      # data/ is inside, unless you moved DATA_DIR
```
