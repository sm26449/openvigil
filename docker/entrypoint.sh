#!/bin/sh
# Punctul de intrare al imaginii OpenVigil: acelasi container, patru roluri.
#   openvigil web      interfata + API (nvr-web)
#   openvigil record   inregistrarea continua (nvr-record)
#   openvigil ai       detectie, fete, re-ID, descrieri (nvr-ai)
#   openvigil go2rtc   motorul de streaming (config generat din camerele din data/)
#   openvigil test     testele pytest
#   openvigil <cmd>    orice alta comanda (ex. bash)
set -e
cd /opt/openvigil
mkdir -p data 2>/dev/null || true
if [ ! -w data ]; then
  echo "data/ nu e scriibil de utilizatorul $(id -u):$(id -g) din container." >&2
  echo "Pe gazda: chown PUID:PGID din .env pe DATA_DIR (sau ruleaza install.sh), apoi porneste din nou." >&2
  exit 1
fi
# directoarele montate separat (RECORDINGS_DIR, SNAPSHOTS_DIR... din .env): un director creat de
# Docker ca root nu e scriibil, iar aplicatia ar pierde in tacere pozele / exemplele de acolo
for d in recordings arhiva backup snapshots scena semantic dataset finetune faces; do
  if [ -d "data/$d" ] && [ ! -w "data/$d" ]; then
    echo "AVERTISMENT: data/$d nu e scriibil de $(id -u):$(id -g) (variabila $(echo "$d" | tr a-z A-Z)_DIR din .env sau subdirectorul din DATA_DIR): chown PUID:PGID pe gazda." >&2
  fi
done

case "${1:-web}" in
  web)    exec venv/bin/python app/server_main.py ;;
  record) exec venv/bin/python app/record_main.py ;;
  ai)
    venv/bin/python scripts/modele.py
    exec venv/bin/python app/ai_main.py ;;
  go2rtc)
    venv/bin/python gen_go2rtc.py
    # Jurnalul trece printr-un filtru care inlocuieste utilizatorul si parola din adrese
    # (rtsp://u:p@host -> rtsp://***@host): go2rtc le scrie la erorile surselor ffmpeg, la orice nivel
    # de jurnal. go2rtc ramane PID 1 (exec), deci primeste direct semnalele; `sed -u` e copilul lui
    # (~1 ms pe rand). Daca filtrul moare, go2rtc moare la urmatorul rand scris (SIGPIPE) si e
    # repornit: niciodata jurnal nefiltrat.
    exec bash -c 'exec /usr/local/bin/go2rtc -config data/go2rtc.yaml \
      > >(exec sed -u -E "s#://[^@/ ]+@#://***@#g") 2>&1' ;;
  test)
    shift
    exec venv/bin/python -m pytest -q tests "$@" ;;
  *) exec "$@" ;;
esac
