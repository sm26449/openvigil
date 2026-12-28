# Getting started

From an empty Linux machine to a camera that records, detects people and sends you a message.
The full manual is in [en/manual.md](en/manual.md); this page is only the shortest path.

## 1. Before you install

- **Disk.** Plan about 1 GB per camera per hour for a 4 MP H.265 stream. Four cameras kept for two
  weeks need roughly 1.3 TB. The Docker image itself needs about 11 GB, on the disk where Docker
  keeps its data.
- **Graphics card.** Recording, live view and playback work without one. Detection also runs on the
  processor, but slowly. Faces, descriptions and semantic search are only useful on an NVIDIA card
  with driver 580 or newer; check that `nvidia-smi` works on the host first.
- **Cameras.** They must be reachable from the server. Have the address, user and password at hand.
  Hikvision cameras need ISAPI enabled; other makes need ONVIF enabled, which many cameras ship
  with turned off, sometimes with a separate ONVIF user.

The exact requirements are in the [README](../README.md#requirements).

## 2. Install

```bash
git clone https://github.com/sm26449/openvigil.git /opt/openvigil
cd /opt/openvigil
sudo ./install.sh
```

The installer goes through five steps: Docker, graphics card, configuration, download and start,
check. On the first run it lists your disks and asks **where to keep the recordings**; press Enter to
keep them next to the application. From a script, use `sudo ./install.sh --recordings /mnt/disk`.
Recordings can also be moved later, see [operations.md](operations.md).

It creates `.env` with the host's time zone, your user and a random database password, and ends with
the address of the interface. Messages are in English, or in Romanian on a Romanian system
(`--lang en` or `--lang ro` to choose).

On a machine with an NVIDIA card, every `docker compose` command you type later needs
`-f docker-compose.yml -f docker-compose.gpu.yml`; without them the services restart without the card.

## 3. First account

Open `http://<server-ip>:8079`. The first visit asks you to create the administrator account. The
interface follows your browser's language; you can fix it in **My account**.

## 4. Add a camera

As long as there is no camera, **Live** shows three buttons: scan the network, enter an address, or try
it without a camera.

**No camera at hand?** **Try it without a camera** gives you four cameras around a drawn house. They
record, play back and detect like real ones. Remove them in **Settings → Tools → Demo mode**.

**With real cameras:** press **Scan network** (also in **Cameras**). Enter the address range (for example
`192.168.1.0/24`), the user and the password, press **Scan**, tick what was found and press
**Add checked cameras**. If the scan finds nothing, use **Add camera** at the top and type the
address yourself; for anything that is not Hikvision choose *Other manufacturer (ONVIF: stream, snapshot, PTZ, relays)*.

The camera appears in **Live** and starts recording by itself within a few seconds.

## 5. Check that it records

**Settings → Status → Are we recording right now?** looks at the files themselves, not only at whether the
service is running. On the same page, *Does the retention fit on the disk?* tells you whether the days you want to
keep fit on the disk. Change them in **Settings → Recording → How long we keep recordings**.

After five to ten minutes, open **Recordings**, choose the camera and click on the timeline.

## 6. Detection

When you add a camera, **Turn on detection: people, animals, vehicles** is ticked. On a server without a
graphics card, leave it on for a few cameras only. You can change it any time: in **Cameras** open the
camera and use the button under *AI detection (on the server)*. What is found shows up in **Events**.

Start with one or two cameras and look at the results for a day before you turn on alerts. If
something fixed is taken for a person, [known-issues.md](known-issues.md) explains what to do.

## 7. Get a message on your phone

**Settings → Notifications → Telegram notifications → Connect Telegram (step by step)** walks you through creating a bot
and finding your chat. Finish with **Send test Telegram message**. Push notifications work too, but only when the
interface is opened over HTTPS.

## 8. Before you rely on it

- **Save the backup key.** **Settings → Tools → Encrypted nightly backup → Show encryption key**. Without the key the
  nightly backups cannot be opened. Keep it in a password manager, and keep the backups on another disk.
- **Do not open the ports to the internet.** Use a VPN, or a reverse proxy with TLS as described in the
  [README](../README.md#reverse-proxy-and-remote-access).
- **Check the law where you live**: signs, how long you may keep recordings, what your cameras may see
  beyond your property, and face recognition in particular.

## When something does not work

| What you see | Look at |
|---|---|
| Black tile, or no thumbnail | user and password, RTSP port 554, `docker compose logs go2rtc` |
| "Recordings directory is not writable" banner | the owner of the directory must be `PUID:PGID` from `.env` |
| Live works, no events | detection is off for that camera (step 6) |
| AI features missing | the graphics card is not visible in the containers: [README, Troubleshooting](../README.md#troubleshooting) |

If you are still stuck, [open an issue](https://github.com/sm26449/openvigil/issues) with the camera model,
the version and the logs, without passwords.
