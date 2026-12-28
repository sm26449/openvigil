#!/usr/bin/env bash
# OpenVigil installer for a Linux host with Docker.
#
#   sudo ./install.sh            # installs Docker and (with an NVIDIA card) the toolkit, creates
#                                # .env, data/ and models/, pulls the published image
#                                # (ghcr.io/sm26449/openvigil, ~11 GB) and starts everything
#   sudo ./install.sh --recordings /mnt/disk   # keep the recordings there (first install only)
#   sudo ./install.sh --build    # build the image locally from this checkout (~20 min, ~6 GB)
#   sudo ./install.sh --no-gpu   # ignore the graphics card even if there is one
#   sudo ./install.sh --update   # git pull + new image (or rebuild) + restart, with the existing .env
#   sudo ./install.sh --lang ro  # mesajele in romana (implicit: limba sistemului, altfel engleza)
#
# It explains every step and touches nothing outside this directory, the recordings directory you
# choose, Docker and, optionally, nvidia-container-toolkit. It can be run again at any time.
set -euo pipefail

AICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$AICI"
GPU=auto
UPDATE=0
BUILD=0
DIR_INREG=""
case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in ro*) LIMBA=ro ;; *) LIMBA=en ;; esac
# L "text in romana" "text in engleza" — mesajul in limba aleasa
L() { if [ "$LIMBA" = ro ]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }
while [ $# -gt 0 ]; do
  arg="$1"; shift
  case "$arg" in
    --lang) LIMBA="${1:-}"; shift || true
            case "$LIMBA" in ro|en) ;; *) echo "--lang: ro | en" >&2; exit 2 ;; esac ;;
    --recordings) DIR_INREG="${1:-}"; shift || true
            [ -n "$DIR_INREG" ] || { L "--recordings cere un director" "--recordings needs a directory" >&2; echo >&2; exit 2; } ;;
    --no-gpu) GPU=no ;;
    --gpu) GPU=yes ;;
    --update) UPDATE=1 ;;
    --build) BUILD=1 ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "$(L "argument necunoscut" "unknown argument"): $arg" >&2; exit 2 ;;
  esac
done

spune() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
gata() { printf '   \033[32m%s\033[0m\n' "$*"; }
avert() { printf '   \033[33m%s\033[0m\n' "$*"; }

if [ "$(id -u)" -ne 0 ]; then
  echo "$(L "Ruleaza cu sudo: instalarea Docker si a toolkit-ului NVIDIA cer root." "Run it with sudo: installing Docker and the NVIDIA toolkit needs root.")" >&2
  exit 1
fi
UTILIZATOR="${SUDO_USER:-root}"
if [ "$UTILIZATOR" = root ]; then
  # rulat direct ca root (VPS): fisierele nu pot fi ale lui uid 0 in container (useradd -u 0
  # esueaza), deci folosim un utilizator de sistem dedicat pe gazda
  # uid 1000 daca e liber: imaginea publicata ruleaza cu 1000:1000 (alt uid cere --build)
  if ! id openvigil >/dev/null 2>&1; then
    if ! getent passwd 1000 >/dev/null; then
      groupadd -g 1000 openvigil 2>/dev/null || true
      useradd -u 1000 -g 1000 --no-create-home --shell /usr/sbin/nologin openvigil
    else
      useradd --system --no-create-home --shell /usr/sbin/nologin openvigil
    fi
  fi
  UTILIZATOR=openvigil
fi
PUID_IMPLICIT="$(id -u "$UTILIZATOR")"
PGID_IMPLICIT="$(id -g "$UTILIZATOR")"

# ---------------------------------------------------------------- 1. Docker + Compose
spune "1/5 Docker"
if ! command -v docker >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    avert "$(L "Docker lipseste: il instalez din pachetele distributiei (docker.io, docker-compose-v2)." "Docker is missing: installing it from the distribution packages (docker.io, docker-compose-v2).")"
    apt-get update -q
    apt-get install -y -q docker.io docker-compose-v2 curl ca-certificates
    systemctl enable --now docker
  else
    echo "$(L "Docker lipseste si distributia nu e bazata pe apt. Instaleaza Docker Engine + Compose v2" "Docker is missing and this distribution does not use apt. Install Docker Engine + Compose v2")" >&2
    echo "$(L "(https://docs.docker.com/engine/install/) si ruleaza din nou." "(https://docs.docker.com/engine/install/) and run this again.")" >&2
    exit 1
  fi
fi
if ! docker compose version >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    apt-get install -y -q docker-compose-v2
  else
    echo "$(L "Lipseste pluginul 'docker compose' (v2)." "The 'docker compose' plugin (v2) is missing.")" >&2; exit 1
  fi
fi
gata "$(docker --version) · $(docker compose version | head -1)"
if [ "$UTILIZATOR" != "root" ] && ! id -nG "$UTILIZATOR" | grep -qw docker; then
  usermod -aG docker "$UTILIZATOR"
  avert "$(L "$UTILIZATOR a fost adaugat in grupul docker (activ de la urmatoarea autentificare)." "$UTILIZATOR was added to the docker group (effective from the next login).")"
fi

# ---------------------------------------------------------------- 2. GPU NVIDIA (optional)
spune "2/5 $(L "Placa video" "Graphics card")"
FISIERE_COMPOSE=(-f docker-compose.yml)
ARE_GPU=0
if [ "$GPU" != "no" ] && command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi >/dev/null 2>&1; then
  ARE_GPU=1
  gata "NVIDIA: $(nvidia-smi --query-gpu=name,driver_version --format=csv,noheader | head -1)"
  if ! docker info 2>/dev/null | grep -q "Runtimes:.*nvidia"; then
    if command -v apt-get >/dev/null 2>&1; then
      avert "$(L "nvidia-container-toolkit lipseste: il instalez din depozitul NVIDIA (pasii oficiali)." "nvidia-container-toolkit is missing: installing it from NVIDIA's repository (official steps).")"
      curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
        | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg --yes
      curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
        | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
        > /etc/apt/sources.list.d/nvidia-container-toolkit.list
      apt-get update -q
      apt-get install -y -q nvidia-container-toolkit
      nvidia-ctk runtime configure --runtime=docker
      # runtimes din daemon.json se reincarca cu SIGHUP; restart-ul ar opri TOATE containerele gazdei
      systemctl reload docker
      sleep 2
      docker info 2>/dev/null | grep -q nvidia || systemctl restart docker
    else
      avert "$(L "nvidia-container-toolkit lipseste si nu-l pot instala automat; continui FARA GPU." "nvidia-container-toolkit is missing and cannot be installed automatically; continuing WITHOUT the GPU.")"
      ARE_GPU=0
    fi
  fi
  if [ "$ARE_GPU" = 1 ]; then
    gata "$(L "runtime-ul nvidia e configurat in Docker" "the nvidia runtime is configured in Docker")"
    FISIERE_COMPOSE+=(-f docker-compose.gpu.yml)
  fi
elif [ "$GPU" = "yes" ]; then
  echo "$(L "--gpu cerut, dar nvidia-smi nu merge." "--gpu requested, but nvidia-smi does not work.")" >&2; exit 1
else
  avert "$(L "fara placa NVIDIA: transcodare si detectie pe procesor (mai lente), fara descrieri AI." "no NVIDIA card: transcoding and detection on the CPU (slower), no AI descriptions.")"
fi

# ---------------------------------------------------------------- 3. .env, data/, models/
spune "3/5 $(L "Configurare" "Configuration")"
# Directorul inregistrarilor: cale absoluta, fara caractere pe care .env sau Compose le-ar interpreta.
cale_buna() { [[ "$1" =~ ^/[A-Za-z0-9._/-]*[A-Za-z0-9._-]/?$ ]] && [[ ! "$1" =~ (^|/)\.\.?(/|$) ]]; }
# Radacina unui disc e a lui root (si are lost+found): lucram intr-un subdirector al ei.
cale_inreg() { local d="${1%/}"; if mountpoint -q "$d" 2>/dev/null; then d="$d/openvigil/recordings"; fi; printf '%s' "$d"; }
intreaba_disc() {
  local d
  echo
  echo "   $(L "Unde tii inregistrarile? O camera ocupa cam 1 GB pe ora." "Where should the recordings go? One camera takes about 1 GB per hour.")"
  echo "   $(L "Discurile acestei masini:" "Disks on this machine:")"
  df -h --output=target,avail,size -x tmpfs -x devtmpfs -x efivarfs -x overlay -x squashfs 2>/dev/null \
    | awk 'NR==1 || $1 !~ "^/(boot|run|snap|dev|sys|proc)(/|$)"' | sed 's/^/     /'
  while :; do
    printf '   %s ' "$(L "Director (Enter = $AICI/data/recordings):" "Directory (Enter = $AICI/data/recordings):")"
    read -r d || d=""
    [ -z "$d" ] && return 0
    if cale_buna "$d"; then DIR_INREG="$d"; return 0; fi
    avert "$(L "Scrie o cale completa, de exemplu /mnt/disk (litere, cifre, . _ - /)." "Type a full path, for example /mnt/disk (letters, digits, . _ - /).")"
  done
}
if [ -n "$DIR_INREG" ] && ! cale_buna "$DIR_INREG"; then
  echo "$(L "--recordings: scrie o cale completa, de exemplu /mnt/disk" "--recordings: use a full path, for example /mnt/disk")" >&2; exit 2
fi
if [ ! -f .env ]; then
  cp .env.example .env
  TZ_GAZDA="$(timedatectl show -p Timezone --value 2>/dev/null || cat /etc/timezone 2>/dev/null || echo UTC)"
  # limba implicita (notificari + interfata cand browserul nu alege): din LANG-ul gazdei
  LIMBA_GAZDA="$LIMBA"
  sed -i "s#^TZ=.*#TZ=${TZ_GAZDA}#; s#^PUID=.*#PUID=${PUID_IMPLICIT}#; s#^PGID=.*#PGID=${PGID_IMPLICIT}#; s#^NVR_LANG=.*#NVR_LANG=${LIMBA_GAZDA}#" .env
  # parola bazei de date: aleatorie, niciodata cea din exemplu (publica in depozit)
  PG_PASS_NOU="$(head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 32)"
  sed -i "s#^PG_PASS=.*#PG_PASS=${PG_PASS_NOU}#" .env
  gata ".env: TZ=${TZ_GAZDA}, NVR_LANG=${LIMBA_GAZDA}, PUID=${PUID_IMPLICIT}, PGID=${PGID_IMPLICIT}; $(L "parola bazei de date generata" "database password generated")"
  # intrebam doar un om aflat la terminal; intr-un script raman valorile implicite (sau --recordings)
  if [ -z "$DIR_INREG" ] && [ -t 0 ] && [ -t 1 ]; then intreaba_disc; fi
  if [ -n "$DIR_INREG" ]; then
    DIR_INREG="$(cale_inreg "$DIR_INREG")"
    sed -i "/^RECORDINGS_DIR=/d" .env
    printf 'RECORDINGS_DIR=%s\n' "$DIR_INREG" >> .env
    # un director gol facut de root (mkdir de mana) n-ar putea fi scris de aplicatie
    if [ -d "$DIR_INREG" ] && [ -z "$(ls -A "$DIR_INREG")" ]; then chown "${PUID_IMPLICIT}:${PGID_IMPLICIT}" "$DIR_INREG"; fi
    gata "$(L "inregistrarile merg in $DIR_INREG" "recordings go to $DIR_INREG")"
  fi
  avert "$(L "Portul, numele si restul se schimba in .env, apoi rulezi din nou scriptul." "The port, the name and the rest can be changed in .env; then run this script again.")"
else
  gata "$(L ".env exista, il pastrez" ".env exists, keeping it")"
  if [ -n "$DIR_INREG" ]; then
    avert "$(L "--recordings e ignorat: instalarea exista deja. Mutarea inregistrarilor: docs/operations.md" "--recordings is ignored: this is an existing install. To move recordings, see docs/operations.md")"
  fi
  if grep -q '^PG_PASS=changeme$' .env; then
    avert "$(L "PG_PASS din .env e inca parola din exemplu (changeme), publica in depozit. Schimb-o:" "PG_PASS in .env is still the example password (changeme), which is public. Change it:")"
    avert "  docker compose exec db psql -U openvigil -d openvigil -c \"ALTER USER openvigil PASSWORD '<$(L "parola noua" "new password")>'\""
    avert "  $(L "apoi pune aceeasi parola in .env (PG_PASS=...) si:" "then put the same password in .env (PG_PASS=...) and run:") docker compose up -d"
  fi
fi
# citim doar cheile de care avem nevoie (valorile pot avea spatii, nu „sourcing")
env_val() { sed -n "s/^$1=//p" .env | tail -1 | tr -d '\r'; }
DATA_DIR="$(env_val DATA_DIR)"; MODELS_DIR="$(env_val MODELS_DIR)"
PUID="$(env_val PUID)"; PGID="$(env_val PGID)"; WEB_PORT="$(env_val WEB_PORT)"
DATA_DIR="${DATA_DIR:-./data}"; MODELS_DIR="${MODELS_DIR:-./models}"
mkdir -p "$DATA_DIR" "$MODELS_DIR"
chown "${PUID:-$PUID_IMPLICIT}:${PGID:-$PGID_IMPLICIT}" "$DATA_DIR" "$MODELS_DIR"
# Directoarele montate separat (docker-compose.yml): daca lipsesc, Docker le creeaza ca root si
# aplicatia nu mai poate scrie in ele. Le facem noi, ale lui PUID:PGID — si cele implicite din
# DATA_DIR, si cele mutate pe alt disc prin variabila lor din .env. Doar directorul insusi, nu
# continutul (un director existent, plin, nu se re-chown-uieste recursiv).
for var_sub in RECORDINGS_DIR:recordings ARHIVA_DIR:arhiva BACKUP_DIR:backup SNAPSHOTS_DIR:snapshots \
               SCENA_DIR:scena SEMANTIC_DIR:semantic DATASET_DIR:dataset FINETUNE_DIR:finetune FACES_DIR:faces; do
  d="$(env_val "${var_sub%%:*}")"; d="${d:-$DATA_DIR/${var_sub#*:}}"
  if [ ! -d "$d" ]; then
    mkdir -p "$d" && chown "${PUID:-$PUID_IMPLICIT}:${PGID:-$PGID_IMPLICIT}" "$d"
  fi
done
chown "$UTILIZATOR" .env; chmod 600 .env
gata "$(L "date in $DATA_DIR, modele in $MODELS_DIR (ale lui uid ${PUID:-$PUID_IMPLICIT})" "data in $DATA_DIR, models in $MODELS_DIR (owned by uid ${PUID:-$PUID_IMPLICIT})")"

# ---------------------------------------------------------------- 4. build + pornire
spune "4/5 $(L "Descarcare si pornire (~11 GB la prima instalare)" "Download and start (~11 GB on the first install)")"
if [ "$UPDATE" = 1 ] && [ -d .git ]; then
  # fara acces la depozit (privat, fara credentiale pentru acest utilizator) nu ne oprim:
  # construim din codul local si spunem clar ce s-a intamplat
  PROPRIETAR="$(stat -c %U .git)"
  if ! sudo -u "$PROPRIETAR" git -c safe.directory="$PWD" pull --ff-only; then
    avert "$(L "git pull a esuat (depozit inaccesibil sau modificari locale): continui cu codul de pe disc" "git pull failed (repository unreachable or local changes): continuing with the code on disk")"
  fi
fi
# imaginea publicata ruleaza ca 1000:1000; alt PUID/PGID inseamna constructie locala
if grep -qE '^OPENVIGIL_IMAGE=openvigil$' .env; then BUILD=1; fi
if [ "$BUILD" = 0 ] && { [ "${PUID:-1000}" != 1000 ] || [ "${PGID:-1000}" != 1000 ]; }; then
  avert "PUID/PGID=${PUID:-1000}/${PGID:-1000}: $(L "nu sunt 1000, imaginea publicata nu se potriveste, construiesc local (~20 min)" "not 1000, the published image does not fit, building locally (~20 min)")"
  BUILD=1
fi
if [ "$BUILD" = 1 ]; then
  grep -qE '^OPENVIGIL_IMAGE=' .env || printf 'OPENVIGIL_IMAGE=openvigil\nOPENVIGIL_VERSION=local\n' >> .env
  OPENVIGIL_BUILD_VERSION="$(git describe --tags --always --dirty 2>/dev/null || echo local)"
  export OPENVIGIL_BUILD_VERSION
  spune "$(L "construiesc imaginea local (versiunea $OPENVIGIL_BUILD_VERSION)" "building the image locally (version $OPENVIGIL_BUILD_VERSION)")"
  docker compose "${FISIERE_COMPOSE[@]}" up -d --build --remove-orphans
else
  docker compose "${FISIERE_COMPOSE[@]}" pull
  docker compose "${FISIERE_COMPOSE[@]}" up -d --remove-orphans
fi
printf 'COMPOSE_FILE=%s\n' "$(IFS=:; echo "${FISIERE_COMPOSE[*]//-f /}")" > .compose-files
chown "$UTILIZATOR" .compose-files 2>/dev/null || true
gata "$(L "containerele ruleaza" "containers running"): $(docker compose "${FISIERE_COMPOSE[@]}" ps --services --status running | tr '\n' ' ')"

# ---------------------------------------------------------------- 5. verificare
spune "5/5 $(L "Verificare" "Check")"
PORT="${WEB_PORT:-8079}"
for _ in $(seq 1 60); do
  if curl -sf "http://127.0.0.1:${PORT}/healthz" >/dev/null 2>&1; then break; fi
  sleep 3
done
if curl -sf "http://127.0.0.1:${PORT}/healthz" >/dev/null 2>&1; then
  IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
  gata "$(L "interfata raspunde" "the interface answers"): http://${IP:-<server-ip>}:${PORT}"
  echo
  echo "   $(L "Deschide adresa in browser: acolo faci primul cont, apoi adaugi camerele." "Open that address in a browser: create the first account there, then add your cameras.")"
  echo "   $(L "Jurnal:     " "Logs:       ") docker compose ${FISIERE_COMPOSE[*]} logs -f"
  echo "   $(L "Oprire:     " "Stop:       ") docker compose ${FISIERE_COMPOSE[*]} down"
  echo "   $(L "Actualizare:" "Update:     ") sudo ./install.sh --update"
else
  avert "$(L "interfata nu a raspuns in 3 minute; vezi:" "the interface did not answer within 3 minutes; see:") docker compose ${FISIERE_COMPOSE[*]} logs web"
  exit 1
fi
