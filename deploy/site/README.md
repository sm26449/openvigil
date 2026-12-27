# openvigil.dev

The page in `site/` runs on our projects' public machine, behind its Traefik (Let's Encrypt TLS
through Cloudflare DNS-01, with the Cloudflare proxy in front), as an unprivileged nginx container
on the `web` Docker network, with no published ports.

To update, on the machine:

```bash
cd /path/to/openvigil
git pull --ff-only
docker compose -f deploy/site/docker-compose.yml up -d --build
```

To check: `curl -sI https://openvigil.dev | head -5` and `/healthz`.
