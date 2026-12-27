---
name: Bug
about: Something does not work as documented
labels: bug
---

*Romanian is welcome too.*

**What happens**
What you did, what you expected, what happened instead.

**Steps to reproduce**
1.
2.

**Environment**
- OpenVigil version (commit or tag):
- Install: Docker (`install.sh`) / manual
- Host: distribution + version, `docker --version`, GPU (`nvidia-smi`, or "none")
- Cameras: model + firmware (e.g. DS-2CD2T65FWD-I8, V5.6.2), Hikvision or ONVIF
- Interface language: en / ro

**Logs**
```
docker compose logs --since 30m web record ai go2rtc
```
Remove passwords and addresses you do not want public; `rtsp://user:pass@` must not appear.
