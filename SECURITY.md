# Security

## Reporting

If you find a vulnerability, **do not open a public issue**. Use "Report a vulnerability" on the
repository's Security tab (github.com/sm26449/openvigil) or write to **stefan@openvigil.dev**. You
get an answer within 7 days; fixes are published with a note in `CHANGELOG.md`.

## The threat model, in short

OpenVigil is a home NVR: it sits on the LAN, and access from outside goes only through a reverse
proxy with TLS. What it is designed to withstand:

- **go2rtc is not exposed**: its API and RTSP listen on `127.0.0.1`; the browser receives streams
  only through the application's authenticated relay (`STREAM_PORT`), with a session and with the
  list of cameras the account is allowed to see.
- **Accounts with roles** (admin / operator / viewer, the last two can be restricted to certain cameras), hashed passwords, TOTP
  2FA, revocable sessions, CSRF protection on every mutation, rate limiting at login, an audit log
  with the user.
- **Strict CSP**, no inline scripts; all generated HTML is escaped.
- **Camera passwords** do not appear in the `ps` process list: recording reads from go2rtc, and
  ffmpeg errors are stripped of `user:password@` before they are logged.
- **Verifiable evidence**: exports have a SHA-256 fingerprint in a register, raw segments go into a
  chain of custody; `/verifica` (verify) confirms them without an account.

What it does **not** cover and remains up to you:

- Encryption at rest. With Docker it is done at host level (LUKS, or fscrypt on the `data/`
  directory); the application only notices when the directory is not writable.
- The camera network. Cameras speak unencrypted RTSP/ISAPI; keep them in a VLAN without internet
  access.
- The reverse proxy. Set `HTTPS=true` and `TRUSTED_PROXIES` correctly, otherwise the client address
  in the audit log can be forged.

## Dependencies

`requirements.lock` pins the versions. Updates are made deliberately, with the tests passing; there
is no auto-update in the containers.
