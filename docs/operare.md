# Operare de zi cu zi (instalarea Docker)

Toate comenzile se dau din directorul instalării (unde e `docker-compose.yml`). Pe o gazdă cu
placă NVIDIA adaugă mereu `-f docker-compose.yml -f docker-compose.gpu.yml`; mai jos scriem
`dc` pentru asta:

```bash
alias dc='docker compose -f docker-compose.yml -f docker-compose.gpu.yml'   # cu GPU
alias dc='docker compose'                                                    # fără GPU
```

## Stare, jurnale, repornire

```bash
dc ps                          # cele cinci servicii (web, record, ai, go2rtc, db) și starea lor
dc logs -f web                 # interfața + API; la fel: record, ai, go2rtc
dc logs --since 1h record      # ce a făcut înregistrarea în ultima oră
dc restart ai                  # repornește doar inferența (modelele se reîncarcă, ~1 min)
dc down && dc up -d            # tot stack-ul (înregistrarea se oprește ~20 s)
curl -s http://127.0.0.1:8079/healthz   # {"ok": true, ...} când totul e în ordine
```

Serviciile sunt `restart: unless-stopped`: după un reboot al gazdei pornesc singure.

## Actualizare

```bash
sudo ./install.sh --update
```
Face `git pull`, trage imaginea nouă din GHCR (sau o reconstruiește, dacă instalația e pe
`OPENVIGIL_IMAGE=openvigil`, adică `install.sh --build`) și recreează containerele.
Înregistrarea se oprește cât durează recrearea (sub 30 s). Versiunea care rulează e în
Setări → Stare și în `/healthz`.

O versiune anume: `OPENVIGIL_VERSION=1.0.0` în `.env`, apoi `docker compose pull && docker
compose up -d` (cu `-f docker-compose.gpu.yml` pe GPU). Revenire la una anterioară: aceeași
cale, cu versiunea veche; imaginile publicate sunt pe
[github.com/sm26449/openvigil/pkgs/container/openvigil](https://github.com/sm26449/openvigil/pkgs/container/openvigil).

## Date și copii

Fiecare director mare poate sta pe alt disc decât restul datelor, cu variabila lui din `.env`.
Nesetată, directorul rămâne în `DATA_DIR`, ca înainte. Lista completă, cu sfaturi, e în `.env.example`:

| Variabila | Ce ține | Unde se potrivește |
|---|---|---|
| `RECORDINGS_DIR` | înregistrarea continuă (TB) | disc mare, lent e în regulă |
| `ARHIVA_DIR` | nivelul de arhivă (în Setări → Înregistrare: `arhiva_dir = /opt/openvigil/data/arhiva`) | disc mare |
| `BACKUP_DIR` | copiile nocturne | alt disc decât datele |
| `SNAPSHOTS_DIR` | pozele de alarmă (sute de MB pe zi, păstrate `retention_snapshots_days`) | disc mare |
| `DATASET_DIR`, `FINETUNE_DIR` | exemplele pentru antrenare, rulările de antrenament | disc mare |
| `SCENA_DIR`, `SEMANTIC_DIR`, `FACES_DIR` | „Învață scena”, indexul căutării vizuale, fețele | disc rapid (citite des) |
| `PG_DIR` | datadir-ul PostgreSQL | disc rapid |
| `MODELS_DIR` | modelele descărcate | oricare |

Mutarea unui director: copiezi din mers cu `rsync -a`, oprești stack-ul, mai rulezi o dată rsync
pentru diferență, pui variabila și pornești (`docker compose up -d`). Directorul nou trebuie să fie
al lui `PUID:PGID` (`install.sh` le creează singur pe cele lipsă; la pornire, un director pe care
aplicația nu-l poate scrie apare ca avertisment în jurnalul serviciului). Lanțul de custodie ține
căi relative, deci nu se pierde nimic. Un director mutat în afara lui `DATA_DIR` nu mai e sub
criptarea lui, dacă `DATA_DIR` e criptat pe gazdă.

- `data/` (sau `DATA_DIR` din `.env`) conține tot: înregistrări, datadir-ul PostgreSQL (`data/pg/`), setări,
  camere cu parole, conturi, modele AI locale. Backup-ul lui `data/` fără `recordings/` e mic
  și suficient pentru a reface instalarea.
- Copia nocturnă (Setări → Unelte) scrie în `data/backup/` o arhivă criptată cu cheia din
  `data/backup_key`. Fără cheie copia e inutilă: noteaz-o într-un manager de parole.
- **Refacerea dintr-o copie** („Restoring from a backup”), pe o mașină nouă sau după o pană:

  ```bash
  ./install.sh                                   # instalare goală, aceeași versiune sau mai nouă
  docker compose stop web ai record go2rtc       # baza (db) rămâne pornită
  docker compose up -d db                        # dacă ai dat `down`: baza trebuie să răspundă
  docker compose run --rm --no-deps web venv/bin/python scripts/restaureaza-backup.py \
      data/backup/nvr-backup-<data>.tar.gz.enc data --cheie '<cheia>'
  docker compose up -d                           # go2rtc își regenerează configurația din camerele refăcute
  ```

  `go2rtc` se oprește și el: își scrie configurația (camerele, cu parolele lor) la pornire, deci
  repornit după refacere ia camerele refăcute; lăsat pornit, ar rămâne pe configurația instalării
  goale (fără camere: Live gol, înregistrarea pe sursa directă). Refacerea e gândită pentru o
  instalare goală: peste una existentă, ce nu e în copie rămâne. Cheia dată cu `--cheie` devine cheia
  instalării (`data/backup_key`) dacă instalarea nu are deja una, ca toate copiile de după refacere să
  se poată deschide cu aceeași cheie; dacă instalarea goală și-a generat deja una (s-a deschis
  Setări → Unelte), adaugă `--inlocuieste-cheia` (cea veche rămâne alături, cu data în nume).
  **Înainte de `up -d`, pune la loc pozele** (`SNAPSHOTS_DIR`, `SCENA_DIR`), dacă le ai: copia
  conține vectorii căutării vizuale, nu și pozele, iar reconcilierea de la pornirea lui `ai` scoate
  din index vectorii ale căror poze lipsesc. O zi sau o cameră din care lipsesc aproape toate pozele
  (mai multe decât sunt, de la 200 în sus) e lăsată în pace și apare în `semantic_reconciliere.amanate`
  din `/health` al lui `ai`; după ce copiezi pozele, se reconciliază singură (lista din `/health` se
  actualizează la următoarea reconciliere completă: la pornirea lui `ai` sau la 6 ore). Dacă lipsa e voită (ai
  șters pozele), `docker compose exec ai venv/bin/python scripts/semantic_migrate.py reconcile
  --forteaza` scoate și vectorii aceia. O copiere parțială, cu mai multe poze prezente decât lipsă,
  se curăță normal. Fără baza pornită, comanda se oprește înainte să despacheteze ceva.

  Scriptul verifică toată copia (fiecare bucată, ordinea, finalul, SHA-256 din manifest), o
  despachetează în `data/.refacere-<ora>`, creează schema bazei, încarcă tabelele într-o singură
  tranzacție și compară rândurile cu manifestul **înainte** de commit, apoi mută fișierele la loc.
  O eroare înainte de commit lasă `data/` și baza neatinse. **După commit** urmează mutarea
  fișierelor: dacă pică aici (disc plin, drepturi), baza e deja refăcută, iar fișierele sunt doar
  parțial la loc. Mesajul spune directorul `data/.refacere-<ora>` în care a rămas restul. Reluarea:
  (1) lasă `web`, `ai` și `record` oprite; (2) rezolvă cauza din mesaj; (3) rulează din nou
  aceeași comandă, cu aceeași copie: încărcarea bazei și mutarea sunt repetabile, iar directorul vechi
  se șterge singur la început; (4) pornește serviciile abia după „fișiere puse la loc”. Fă o refacere
  de probă de câteva ori pe an, pe alt `DATA_DIR` și altă bază, nu peste instalarea vie. La sfârșit listează rândurile pe tabel.
  Copiile în formatul vechi (dinainte de 2.2.1) cer ~2,5 × mărimea lor în memorie; dacă nu încap sub
  plafonul lui `web`, scriptul spune, iar comanda se rulează cu `WEB_MEM=0 docker compose run …`.
  Formatul copiei (pentru o refacere fără aplicație): `OVBK2\n`, 16 octeți id, apoi pe fiecare
  bucată lungimea (uint32 big-endian) și un jeton Fernet; în clarul jetonului `>16sQB` = id, indexul
  de la 0, 1 pe ultima bucată, apoi datele; concatenate, datele sunt un tar.gz, iar SHA-256 din
  manifest e al lui. Tabelele: `pg/<tabel>.csv` (COPY CSV cu antet) și `pg/semantic_vectors.bin`
  (COPY binar) + `pg/semantic_vectors.columns.json`.
- Spațiul pe disc: `RECORD_MIN_FREE_GB` din `.env` e garda sub care se șterg cele mai vechi
  segmente; `RECORD_KEEP_DAYS` e retenția dorită. Setări → Înregistrări arată cât încape de fapt.

## Mutarea pe altă mașină

Stack-ul e complet descris de depozit + `.env`; tot ce e al instalației stă în directoarele din
`.env`. Pe mașina nouă ai nevoie de:

| Ce | De unde |
|---|---|
| codul | `git clone` (aceeași versiune: `OPENVIGIL_VERSION` din `.env`) |
| `.env` | copiat ca atare (0600); conține porturile, `DATA_DIR`, `RECORDINGS_DIR` etc. |
| `DATA_DIR` | copiat cu `rsync -a` **cu stack-ul oprit** (datadir-ul PostgreSQL din `data/pg/` nu se copiază la cald); dacă directorul e criptat pe gazdă (fscrypt), copiezi conținutul descuiat sau duci și cheia |
| directoarele mutate (`RECORDINGS_DIR`, `SNAPSHOTS_DIR`, … — tabelul de mai sus) | copiate dacă vrei istoricul; altfel directoare goale, ale lui `PUID:PGID` (`PG_DIR` și `SCENA_DIR`/`SEMANTIC_DIR`/`FACES_DIR` țin starea: copiază-le) |
| `MODELS_DIR` | opțional; se descarcă din nou la prima pornire (~15 GB) |
| Docker + Compose, `nvidia-container-toolkit` pe GPU | `install.sh` le pune |
| accesul din afară | regula din reverse proxy-ul tău (nu e în depozit): `/api/ws` și `/api/frame.jpeg` → `STREAM_PORT`, restul → `WEB_PORT` |

Ordinea contează:

1. **Oprește complet instalarea veche** (`docker compose down` și eventualele timere de pe gazdă):
   două instanțe pornite deodată se bat pe botul Telegram, pe camere și pe serviciul de alerte.
2. Copiază tot, **inclusiv `SNAPSHOTS_DIR` și `SCENA_DIR` înainte de prima pornire**: indexul
   căutării vizuale (în PostgreSQL) se reconciliază cu pozele la pornirea lui `ai`, iar vectorii
   pozelor lipsă se șterg (refacerea lor înseamnă ore de placă video).
3. O imagine construită local (nu din registru) se mută cu
   `docker save <imagine> | ssh <gazda-noua> docker load`.
4. După pornire: `/healthz`, segmente noi pe fiecare cameră, numărul de vectori față de cel dinainte
   (`SELECT count(*) FROM semantic_vectors`), adresele serviciilor externe din Setări (alerte, MQTT)
   și regula din reverse proxy, dacă s-a schimbat adresa.

Copierea la rece (`rsync -aH --numeric-ids` cu stack-ul oprit, ca root pentru `pg/`) e drumul cel
mai simplu; refacerea dintr-o copie (mai sus) e repetiția și calea după o pană.

Secretele instalației nu sunt în `.env`, ci în `DATA_DIR`: parolele camerelor (`cameras.json`,
`go2rtc.yaml`), conturile (`users.json`), Telegram, jetonul API și cel al nvr-ai
(`settings.json`, `ai_token`), cheia copiilor (`backup_key`), cheile push. Pornirea:
`sudo ./install.sh` (ia `.env`-ul existent), apoi verifici `/healthz` și că apar segmente noi.

## Sănătatea hardware-ului (memorie, temperaturi, discuri)

Centrul de sănătate (cardul „Hardware”) și alertele `nvr_gazda` citesc direct din container erorile
de memorie ECC, memoria scoasă din uz de nucleu și temperaturile (procesor, NVMe, placă video).
Starea SMART a discurilor cere root pe gazdă: un timer o scrie o dată pe oră în `DATA_DIR`:

```bash
sudo apt install smartmontools
sudo cp scripts/gazda_smart.py /usr/local/sbin/openvigil-smart
# unitate oneshot + timer orar (exemplu):
#   ExecStart=/usr/bin/python3 /usr/local/sbin/openvigil-smart <DATA_DIR>/gazda_smart.json --uid <PUID>
```

Scriptul găsește și discurile din spatele unui controler RAID (`/dev/sgN`), sare volumele logice și
scrie, pe disc, testul de sănătate, sectoarele realocate / în așteptare / necorectabile și
temperatura. Fără el, cardul nu are rândul SMART, iar restul merge.

## Metrici în timp (Prometheus + Grafana)

`GET /metrics` dă, în formatul Prometheus, starea camerelor (online, înregistrează, vârsta ultimului
segment), a urmăririi (tura, cititoare lente / fără cadre), a modelelor AI (apeluri, latență), memoria
plăcii video, hardware-ul gazdei (procesor, memorie, disc, ECC, temperaturi, SMART) și copia de
siguranță. E oprit (404) până generezi un jeton în Setări → Integrări → „Metrici pentru Prometheus”;
jetonul permite doar citirea metricilor.

```yaml
# prometheus.yml
  - job_name: openvigil
    scrape_interval: 30s
    authorization:
      credentials: <jetonul din Setări>
    static_configs:
      - targets: ['<gazda>:8079']
```

O strângere durează sub o secundă; 30 s e un interval potrivit. Panoul Grafana gata făcut e în
`docs/grafana/openvigil.json` (Import → alege sursa Prometheus).

## Porturi și acces

| Port | Serviciu | Expus în LAN? |
|---|---|---|
| `WEB_PORT` (8079) | interfața și API-ul | da |
| `STREAM_PORT` (8076) | releul video autentificat (WS/MSE) | da, doar prin interfață |
| `WEBRTC_PORT` (8555) | media WebRTC | da (UDP+TCP) |
| 1984, 8554 | go2rtc API și RTSP | nu, doar 127.0.0.1 |
| `AI_PORT` (8077) | nvr-ai | nu, doar 127.0.0.1 |

Din afară: reverse proxy cu TLS în fața lui `WEB_PORT` și `STREAM_PORT`, cu `HTTPS=true` în
`.env` (vezi README). Nu publica niciodată 1984/8554.

## Limba

`NVR_LANG=ro|en` în `.env` (apoi `docker compose up -d`) e limba serverului: notificările,
rezumatul zilnic și interfața când browserul nu cere o limbă disponibilă. Browserul și
preferința contului (Contul meu → Limba) au prioritate. Un text care nu-ți place se
suprascrie fără a atinge aplicația: `data/i18n/en.json` (sau `ro.json`) cu
`{"textul românesc": "textul tău"}`; cheile sunt textele din `app/static/i18n/en.json`.
După ce schimbi fișierul: `docker compose restart web`.

## Două instalări pe aceeași gazdă

Numele de proiect Compose e `openvigil`; o a doua instalare din alt director ar prelua
containerele primei. Pornește-o cu alt nume și alte porturi: `COMPOSE_PROJECT_NAME=ovtest` în
`.env` (sau `docker compose -p ovtest …`) și `WEB_PORT`, `STREAM_PORT`, `AI_PORT`,
`WEBRTC_PORT`, `GO2RTC_API`, `GO2RTC_RTSP` diferite.

## Ce e de știut despre secrete

`.env` (cu `NVR_PASS`, `TELEGRAM_TOKEN` dacă le pui acolo) ajunge în mediul tuturor
containerelor, deci oricine poate rula `docker inspect` le vede; grupul `docker` e echivalent
cu root pe gazdă. Dacă vrei să nu stea în mediu, folosește `NVR_PASS_FILE=` / `TELEGRAM_TOKEN_FILE=` cu calea unui
fișier 0600 (sau un secret Docker). Parolele camerelor stau în `data/cameras.json` și `data/go2rtc.yaml` (0600),
jetoanele în `data/` (0600). Copiile nocturne sunt criptate cu `data/backup_key`.

## Camere

- Adăugare: Camere → Adaugă camera (IP, cont, parolă) sau scanner-ul de rețea. Parola rămâne
  în `data/cameras.json` și `data/go2rtc.yaml` (0600), nu apare în jurnale sau `ps`.
- Un cont dedicat pe cameră (operator cu RTSP + ISAPI) e mai sigur decât `admin`.
- Când camera e indisponibilă, înregistrarea reîncearcă singură (go2rtc, apoi direct) și revine.

## GPU

```bash
docker run --rm --runtime=nvidia -e NVIDIA_VISIBLE_DEVICES=all openvigil:local \
  venv/bin/python -c "import torch; print(torch.cuda.is_available())"
```
`True` înseamnă că driverul și toolkit-ul sunt în regulă. În jurnalul `web` caută
`hwaccel GPU (h264_nvenc): DA`, în `ai` caută `yolo pe GPU`.

## Dezinstalare

```bash
dc down
docker rmi openvigil:local
rm -rf <directorul instalării>      # data/ e înăuntru, dacă nu ai mutat DATA_DIR
```
