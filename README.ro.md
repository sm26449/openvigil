# OpenVigil

[![CI](https://github.com/sm26449/openvigil/actions/workflows/ci.yml/badge.svg)](https://github.com/sm26449/openvigil/actions/workflows/ci.yml)
[![Imagine Docker](https://github.com/sm26449/openvigil/actions/workflows/imagine.yml/badge.svg)](https://github.com/sm26449/openvigil/actions/workflows/imagine.yml)

NVR auto-găzduit pentru camere IP (Hikvision în primul rând, ONVIF în al doilea): înregistrează
totul local, rulează AI pe GPU-ul tău și nu vorbește cu niciun cloud. Un singur stack Docker,
o singură comandă de instalare.

**Site: [openvigil.dev](https://openvigil.dev)** · *English: [README.md](README.md) · manualul complet: [docs/ro/manual.md](docs/ro/manual.md)*

> **Stare.** Scris pentru o instalație reală (18 camere Hikvision, un RTX 2000 Ada, în
> funcțiune non-stop din 2026) și publicat așa cum e, sub AGPL-3.0. E un sistem care merge,
> nu un produs: pe alt hardware pot apărea colțuri netăiate. Licențele modelelor descărcate
> sunt în [NOTICE.md](NOTICE.md).

## Capturi

Făcute în modul demo: o casă desenată în 3D, deci fără imagini reale și fără casa cuiva.

| Live | O cameră, cu ce s-a întâmplat acolo |
|---|---|
| ![Live](site/img/ro/live.webp) | ![O cameră, cu ce s-a întâmplat acolo](site/img/ro/panou.webp) |

| Redare cu axa zilei | Triaj (incidente grupate) |
|---|---|
| ![Redare cu axa zilei](site/img/ro/redare.webp) | ![Triaj (incidente grupate)](site/img/ro/triaj.webp) |

![Harta proprietății cu harta de căldură pe o săptămână](site/img/ro/harta.webp)

<p align="center"><img src="site/img/ro/tel-live.webp" width="240" alt="Live pe telefon"> <img src="site/img/ro/tel-triaj.webp" width="240" alt="Triaj pe telefon"></p>

## Ce e nou în 2.3.0

- **Panoul camerei**: ce s-a întâmplat pe o cameră de când te-ai uitat ultima oară, ce vede detecția
  acum și de ce ignoră ceva, cu butoanele Adevărat / Fals lângă imagine.
- **Probe pe care te poți baza**: verificarea golurilor înainte de export, link de clip care expiră și
  ora exactă în filigran (putea fi în avans cu până la 17 secunde; exportă din nou clipurile vechi
  folosite ca probe).
- **„Plecat” automat** când toate telefoanele au ieșit din Wi-Fi, **Home Assistant** prin MQTT și 5
  sau 7,5 cadre pe secundă la urmărire, pe camerele care au nevoie.
- **În probă, oprite implicit**: focul și fumul în imagine, alarma de fum și geamul spart după sunet.
- **Sănătatea gazdei**: erori de memorie, temperaturi, discuri și vechimea copiei de siguranță, cu
  alerte și metrici Prometheus.
- **Modul demo** cu o casă desenată, în care detecția găsește un om și o mașină.

Lista completă e în [CHANGELOG.md](CHANGELOG.md). Pentru versiunea dinainte (harta, triajul,
Telegram) vezi [docs/ro/noutati-2.2.0.md](docs/ro/noutati-2.2.0.md).

## Ce face

- **Înregistrează continuu** fluxul mare al fiecărei camere în segmente MP4 de 5 minute, cu
  retenție pe zile și pe spațiu liber, mod „doar la mișcare” per cameră și lanț de custodie
  (SHA-256 pe segment) pentru probe.
- **Live** în browser prin go2rtc (MSE/WebRTC, audio bidirecțional unde camera are difuzor),
  cu un releu autentificat în față: go2rtc nu ascultă niciodată pe LAN.
  Pe tot ecranul alegi fluxul: Auto, fluxul mic al camerei sau doar HD.
- **Redare** cu timeline cu zoom, marcaje de evenimente, viteze 0,5–8× (pe GPU), exporturi cu
  chenare, time-lapse, heatmap, căutare pe regiune.
- **AI local**: detecție YOLO11 (persoane, animale, vehicule, cu fine-tuning pe cadrele tale),
  recunoaștere de fețe, re-identificare după corp, numere de înmatriculare, descrieri în
  limbaj natural (Qwen2.5-VL) și căutare semantică (SigLIP). Fără GPU (driver ≥ 580) rămâne
  detecția; restul merge pe CPU, dar mult prea încet ca să fie util.
- **Operare**: moduri acasă/plecat/noapte cu reguli, alerte Telegram și rezumat zilnic,
  alertele de sistem trimise opțional printr-un serviciu extern de alerte (SMS, confirmare,
  limite de repetare; botul propriu rămâne rezervă), mementouri până revine o cameră căzută, Web
  Push, punte MQTT (Home Assistant, Node-RED), webhook-uri, hartă, sirenă/strobo/difuzor pe
  camerele care le au, verificarea sănătății camerelor.
- **Conturi**: admin și vizitatori restrânși pe camere, 2FA, sesiuni revocabile, CSRF, CSP
  strict, audit, pagina publică `/verifica` pentru confirmarea unei probe după amprentă.

### Și încă

- **Întrebi în cuvinte**: căsuța de căutare răspunde la întrebări ca „când a venit mașina
  de gunoi?” din indexul semantic (ținut în PostgreSQL/pgvector) și din jurnal; rezultatele
  marcate corect sau greșit învață căutarea.
- **Accesibil**: navigare din tastatură, etichete pentru cititorul de ecran și contrast WCAG AA,
  pe desktop, tabletă și telefon (în picioare și culcat).
- **Audio**: măsurarea continuă a zgomotului pe camerele cu microfon, profiluri orare pentru
  calibrarea pragurilor, alarme de zgomot și anunțuri vocale (TTS) prin difuzorul camerei.
- **Incidente și dosare**: panou de triaj (netratate / confirmate / false) cu sunet și pop-up
  la critic, miniaturi, incidentele repetate grupate într-un card, tratare prin glisare pe
  telefon, rezumatul „Cât ai lipsit” și dosare de caz care adună clipuri, poze și un manifest
  semnat.
- **La redare**: marcaje pe înregistrări, mai multe camere redate din același moment,
  vizualizări salvate și mod perete pentru grila live, panou I/O pentru relee.
- **Evenimente mai deștepte**: episoade de prezență (o poveste în loc de cincizeci de cadre),
  episoade de vehicul parcat, obiect nou sau dispărut pe camere statice, a doua opinie cu un
  model stock înainte de alerta de „intrus”, linii de numărare și zone trimise camerelor ca
  evenimente smart.
- **Învață scena**: detecție pe schimbare, per cameră, care învață fundalul și clasifică doar
  ce e nou, cu vocabular deschis editabil (SigLIP + YOLO) și analiză adâncă la cerere (YOLO-World
  + Qwen2.5-VL). Butoane de verdict în fișa camerei și pe Telegram — pentru candidații scenei și
  pentru detecțiile YOLO deopotrivă — antrenează modelul și construiesc exemple învățate per cameră.
- **Conștient de vreme**: vremea de afară (Open-Meteo, fără cheie) și cea estimată din camere
  (ploaie, vânt, ceață) pe fiecare eveniment, cu un prag de detecție opțional pe vreme rea.
- **Recomandări per cameră**: din ce a văzut, sistemul propune detecție pe regiuni HD, zonă de
  detecție sub banda instabilă, prag de noapte mai mare, zonă fierbinte, urmărire sau vocabular —
  fiecare aplicabilă cu un clic și auditată.
- **Asistent / MCP**: un server MCP (`POST /mcp`) și o punte stdio lasă un asistent să întrebe
  evenimente, episoade, poze și recomandări și să comute modurile casei; modelul de limbaj e
  configurabil (Qwen local sau orice server compatibil OpenAI).
- **Bucla de antrenare**: coadă de cadre nesigure, unealtă de adnotare, dataset din camerele
  tale și fine-tuning din interfață, cu metrici per model. Verdictele scenei alimentează același
  dataset, iar numele noi din vocabular cu destule exemple devin clase noi.
- **Operare**: comenzi prin botul Telegram (/acasa, /plecat, /noapte, /stare), API de
  automatizare cu jeton propriu (`/api/v1`) pentru Node-RED sau Home Assistant, forward-auth
  pentru alte unelte în spatele aceluiași login, verificarea ceasului camerelor, test de viteză
  care alege rezoluția de redare, calitatea fluxului pe camerele Hikvision, măști de
  confidențialitate, nivel de arhivă care recomprimă înregistrările
  vechi, grafice de acoperire și continuitate, PWA instalabilă pe telefon.

## De ce OpenVigil

- **Camerele tale, discul tău, placa ta video.** Nimic nu iese din casă: fără cont în cloud,
  fără abonament, fără licență pe cameră, fără „telefon acasă”. Accesul din afară e prin
  reverse proxy-ul în care ai deja încredere.
- **Merge cu camerele pe care le ai.** Hikvision prin ISAPI (inclusiv sirenă, stroboscop,
  vorbit, PTZ și setările camerei din aceeași pagină) și orice vorbește ONVIF/RTSP. O cameră
  se adaugă cu o scanare de rețea și un click, nu dintr-un fișier de configurare.
- **AI care trece de „s-a detectat o persoană”.** Cine a fost (fețe), aceeași persoană pe mai
  multe camere chiar fără față (re-ID), ce s-a întâmplat în cuvinte (descrieri în care poți
  căuta), numere de înmatriculare cunoscute/necunoscute și un detector pe care îl antrenezi
  pe cadrele tale, din interfață.
- **Făcut pentru probe, nu doar pentru privit.** Fiecare segment are SHA-256 într-un lanț de
  custodie, fiecare export e înregistrat și se poate verifica pe o pagină publică fără cont,
  iar incidentele intră în dosare de caz pe care le predai ca ZIP.
- **Un sistem complet dintr-o instalare.** Moduri (acasă/plecat/noapte) cu reguli, alerte
  Telegram și rezumat zilnic, Web Push, MQTT și webhook-uri, conturi cu roluri pe camere și
  2FA, jurnal de audit, verificări de sănătate și recordere care se repară singure, copii
  nocturne criptate. Un stack Docker, un script.
- **Sincer despre ce este.** Scris pentru o singură instalație reală și publicat așa cum e:
  vrea o placă NVIDIA pentru modelele grele, are un singur autor activ și va avea colțuri
  nefinisate pe hardware pe care nu l-a văzut. Tot ce e în `data/` sunt fișiere simple și
  SQLite, deci nu ești niciodată legat de el.

## Instalare

```bash
git clone https://github.com/sm26449/openvigil.git /opt/openvigil
cd /opt/openvigil
sudo ./install.sh
```

Scriptul explică fiecare pas: Docker, toolkit-ul NVIDIA dacă există placă, `.env` (fus orar,
porturi, directorul de date, utilizatorul care deține fișierele), apoi trage imaginea publicată
(`ghcr.io/sm26449/openvigil`, ~11 GB, cea mai mare parte PyTorch cu CUDA) și pornește
serviciile. `sudo ./install.sh --build` construiește imaginea local din codul descărcat (~20 min,
~6 GB de biblioteci); la fel se întâmplă automat când `PUID`/`PGID` nu sunt 1000, pentru că
imaginea publicată rulează ca 1000:1000. Când interfața
răspunde, deschide `http://<ip-server>:8079`, creează primul cont pe `/setup` și adaugă
camerele din **Camere → Adaugă camera** (există și un scanner de rețea).

Ce se schimbă de mână stă în `.env` (vezi `.env.example`); restul se setează din interfață și
ajunge în `data/settings.json`.

```bash
docker compose logs -f web            # pe gazde cu GPU adaugă -f docker-compose.gpu.yml
sudo ./install.sh --update            # git pull, imaginea nouă (sau rebuild), repornire
docker compose run --rm --no-deps web test      # pytest
```

## Limba

Interfața e în **română și engleză**. Urmează implicit limba browserului; fiecare cont își
poate fixa limba din *Contul meu → Limba*, iar pagina de login are un comutator (`?lang=en`).
`NVR_LANG` din `.env` e limba implicită a serverului, folosită și pentru notificările
Telegram/e-mail și pentru rezumatul zilnic.

O limbă nouă sau o corectură nu cere cod: textul românesc e cheia, deci un dicționar e un
JSON plat de la textul românesc la traducere. Un fișier `data/i18n/<cod>.json` lângă
înregistrări suprascrie orice text sau adaugă o limbă
(`{"_meta": {"nume": "Deutsch"}, "Adaugă camera": "Kamera hinzufügen", ...}`);
`app/static/i18n/en.json` e referința completă, iar `python3 scripts/i18n_check.py` arată
ce lipsește.

## Mod demo

N-ai camere încă? **Setări → Unelte → Mod demo** adaugă patru camere sintetice în jurul unei case
desenate în 3D: intrare, alee, grădină și stradă. Transmit, înregistrează și se redau ca cele reale,
iar după ce le pornești detecția, ea găsește omul care vine acasă și mașina care trece. Le scoți din
același card.

## Acces din afară

Ține interfața în LAN și pune-o în spatele unui reverse proxy cu TLS (Traefik, Caddy, nginx),
cu `HTTPS=true` și `TRUSTED_PROXIES` în `.env`. Proxy-ul trimite `/api/ws` și
`/api/frame.jpeg` spre `STREAM_PORT`, restul spre `WEB_PORT`.

## Criptare, copii, date

`data/` e un director al gazdei: fă-i backup, iar dacă vrei criptare la rest pune-l pe un
volum LUKS sau fscrypt. Copiile nocturne (configurație, baze de date) sunt criptate cu cheia
din `data/backup_key`; fără ea nu valorează nimic, noteaz-o în altă parte. Înregistrările,
nivelul de arhivă, copiile, pozele de alarmă și ceilalți directori mari pot sta fiecare pe alt
disc (`RECORDINGS_DIR`, `SNAPSHOTS_DIR`, … în `.env`; lista în [docs/operations.md](docs/operations.md)).

## Depanare

- **Primul build durează sau cade cu „no space left”**: imaginea are ~11 GB, build-ul descarcă
  ~6 GB. Ține 20 GB liberi unde stă Docker (`docker system df`).
- **`hwaccel GPU (h264_nvenc): NU` în jurnalul web sau `torch cuda: False`**: containerele nu
  văd placa. `nvidia-smi` pe gazdă, apoi `docker info | grep -i runtimes` trebuie să conțină
  `nvidia`; rulează din nou `sudo ./install.sh` și pornește cu `-f docker-compose.gpu.yml`.
- **Banner galben „nu se poate scrie în directorul de înregistrări”**: `DATA_DIR` nu e al lui
  `PUID:PGID` din `.env` (`chown`) sau volumul e read-only.
- **Port ocupat**: schimbă `WEB_PORT`, `STREAM_PORT`, `AI_PORT`, `WEBRTC_PORT` sau adresele
  go2rtc în `.env`, apoi `docker compose up -d`.
- **Camera adăugată, dar cadru negru / miniatură 502**: gazda nu ajunge la RTSP-ul camerei
  (port 554) sau contul nu are drept de RTSP; `docker compose logs go2rtc` arată eroarea.
  Camerele Hikvision au nevoie și de ISAPI pornit pentru evenimente, sirenă, difuzor.
- **Lipsesc funcțiile AI**: fețele, descrierile și căutarea semantică cer profilul GPU; pe CPU
  rulează doar detecția. Re-ID cere fișierul OSNet (vezi NOTICE.md).

Operarea de zi cu zi (jurnale, actualizare, copii, porturi, dezinstalare): [docs/operations.md](docs/operations.md).
Alarme false, ratări și defecțiuni cunoscute, cu semnul după care le recunoști: [docs/known-issues.md](docs/known-issues.md).

## Documentație

[docs/ro/noutati-2.2.0.md](docs/ro/noutati-2.2.0.md): ce aduce 2.2.0, unde găsești fiecare lucru
și cum îl folosești, cu capturi.

[docs/ro/manual.md](docs/ro/manual.md) este jurnalul deciziilor, scris pe măsură ce sistemul a
fost construit pentru instalația de origine; unele secțiuni descriu varianta de dinainte de
Docker (servicii systemd, criptare pe gazdă) și nu se mai aplică ca atare. În engleză, manualul
complet e la [docs/en/manual.md](docs/en/manual.md) (traducere a celui românesc). Apoi
[docs/nvr-ai.md](docs/nvr-ai.md), [docs/ai-contract.md](docs/ai-contract.md),
[docs/node-red.md](docs/node-red.md), [docs/mcp.md](docs/mcp.md) (serverul MCP și modelul de
limbaj extern), [SECURITY.md](SECURITY.md), [CONTRIBUTING.md](CONTRIBUTING.md).

În română se țin README-ul, manualul și noutățile versiunilor mari; restul documentației e în
engleză, cu cuprinsul în [docs/README.md](docs/README.md). Lista de schimbări în română, până la
2.3.0 inclusiv, e păstrată în [docs/ro/istoric-schimbari.md](docs/ro/istoric-schimbari.md).

## Licență

AGPL-3.0 ([LICENSE](LICENSE)). Componentele terțe și licențele modelelor sunt în
[NOTICE.md](NOTICE.md). Două dintre modelele descărcate sunt licențiate **doar pentru uz
necomercial**: modelele de fețe InsightFace și Qwen2.5-VL-3B (descrierile). O instalare
comercială trebuie să dezactiveze fețele și descrierile sau să obțină licențe de la autorii lor.
Proiectul nu este afiliat cu Hikvision, NVIDIA sau ONVIF.

**Notă legală.** OpenVigil poate face recunoaștere facială, re-identificare de persoane și
citire de numere de înmatriculare. Aceste funcții prelucrează date personale și, în cazul
fețelor, date biometrice. Răspunderea pentru folosirea lor legală, pe proprietatea ta și conform
legilor care ți se aplică (de exemplu GDPR în UE pentru date biometrice, temei legal și
drepturile persoanelor, reglementările naționale privind supravegherea video și obligația de a
semnaliza zonele supravegheate) îți aparține în întregime. Programul e oferit „așa cum este”,
fără nicio garanție și fără răspundere pentru daune, conform secțiunilor 15 și 16 din AGPL-3.0.

## Autori

OpenVigil a fost făcut de **Stefan Maldaianu** ([@sm26449](https://github.com/sm26449)), care
l-a gândit în jurul instalației lui și îl folosește zi de zi, împreună cu **Claude** (modelul
Claude Fable 5.1 de la Anthropic), care a scris cea mai mare parte a codului în sesiuni de
programare în pereche conduse, testate pe hardware real și revizuite de Stefan.
Contact: stefan@openvigil.dev.
