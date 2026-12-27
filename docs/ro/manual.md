# Interfata OpenVigil — un singur sistem pentru toate camerele

**Ce e nou în 2.2.0, unde găsești fiecare lucru și cum îl folosești, cu capturi:
[noutati-2.2.0.md](noutati-2.2.0.md).**

> **Document istoric.** Scris pe parcurs, in timp ce sistemul a fost construit pentru instalatia
> de origine (18 camere Hikvision, un NVR Hikvision, servicii systemd, criptare fscrypt pe
> gazda). Varianta publica ruleaza in Docker: vezi [README](../../README.ro.md) si
> [docs/operare.md](../operare.md). Sectiunile „Servicii (systemd)”, „criptare” si referintele
> la NVR-ul Hikvision, la Traefik sau la cai de pe gazda descriu etape vechi si nu se aplica
> instalarii din Docker; sunt pastrate ca jurnal al deciziilor.

**Serverul e recorderul principal**: toate cele 18 camere sunt inregistrate local, iar
live-ul si inregistrarea se trag **direct de pe camere**, prin go2rtc (`camN` = substream,
`camN_main` = mainstream brut; parolele camerelor stau doar in data/go2rtc.yaml, 0600, nu
in linia de comanda a vreunui ffmpeg). Daca go2rtc nu raspunde, nvr-record cade pe camera
directa. **NVR-ul Hikvision e scos din functiune** (Setari -> Sistem -> „NVR retras”, din
2026-10-25): nu mai e supravegheat si nimic nu mai incearca sa-l contacteze; comutatorul e
reversibil, caz in care playback-ul cade pe el pentru zilele dinainte de migrare (2026-08-03).
Ritm de scriere masurat: ~303 GB/zi toate 18 (mainstream copiat,
fara transcodare) -> retentie setata pe doua niveluri din Setari (acum 7 zile
normale / 7 zile cu evenimente) cu garda de spatiu automata.

## Acces
- Interfata web: **http://<ip-server>:8079** (LAN) sau **https://nvr.exemplu.ro** prin
  Traefik-ul stack-ului fotovoltaic (certificat Let's Encrypt, nume rezolvat la IP-ul
  privat — nimic expus public). Vezi „Acces din afara casei" mai jos.
- Tab **Live** = grila celor 18 camere (substream H.264, usor)
- Tab **Inregistrari** = alegi camera + data, apesi *Cauta*, vezi timeline-ul cu
  segmentele inregistrate (motion) si dai click oriunde ca sa redai de la acel moment.
- Buton **➕ Adauga camera** = camere Hikvision accesate **direct pe IP** (nu prin NVR).
  Completezi IP/port/user/parola; backend-ul testeaza conexiunea, citeste modelul si daca
  are stocare (playback). Camerele standalone apar in grila cu badge (IP) + buton de stergere.
  Persistate in `data/cameras.json` (chmod 600, contine parole), id-uri de la 101 in sus.
  Live = substream H.264 102 (copiat); HD = mainstream transcodat la H.264, ca la NVR.
  Playback doar daca au SD/HDD propriu (cele fara stocare apar "fara inregistrari").

## Actiuni camere standalone (microfon, difuzor, sirena, stroboscop)
La adaugare (si o singura data pentru cele existente), backend-ul detecteaza prin ISAPI ce
stie camera (`features` in `data/cameras.json`) si o pregateste automat: porneste audio pe
streamuri (AAC unde se poate) si linkage-ul stroboscopului pe IO-1. Butoane pe tile
(camerele standalone) si in bara HD:
- **🔈 asculta** microfonul camerei (unmute; AAC vine prin MSE, G.711 prin WebRTC)
- **🎤 vorbeste** (tine apasat) — merge prin go2rtc backchannel `isapi://` in difuzorul camerei
- **📢 sirena** — reda sunetul de alarma o data (in HD alegi sunetul + volumul; atentie:
  setarile raman si pentru alarma declansata de evenimente)
- **💡 stroboscop** on/off — nu exista endpoint de test in firmware; folosim trucul standard:
  linkage whiteLight pe IO-1 + comutarea intrarii de alarma (nefolosita) NO<->NC prin ISAPI.
  Siguranta: backend-ul il stinge singur dupa 60s.
- **⚡ releu** (doar in HD) — iesirea de alarma a camerei
- **badge rosu pe tile** la evenimente active (miscare, intruziune, linie trecuta etc.) —
  un thread per camera tine deschis `alertStream` si frontend-ul face polling la `/api/events`.

API: `POST /api/cam/<id>/siren|strobe|output|volume`, `GET /api/events`.
Camerele de pe NVR (1..16) nu au aceste actiuni (NVR-ul nu le expune direct).

## Detectie animale/persoane (YOLO)
Buton **🐾** pe orice tile (si in bara HD): porneste/opreste detectia pe camera respectiva.
Un worker per camera ia un cadru din go2rtc (`/api/frame.jpeg`, substream 640px) la ~1.5s si
ruleaza modelul din slotul activ `data/yolo11n.pt` — **yolo11m** (COCO) din 2026-08-15,
ales dupa masuratoare pe 240 de cadre proprii (a eliminat fantoma "person" de pe stalpul
portii vazuta 3 nopti la rand de yolo11n, plus ursii inexistenti; 19ms/cadru pe GPU,
revert intr-un click din Setari → Unelte). Detectiile apar
ca badge verde pe tile: om, caine, pisica, pasare, cal, oaie, vaca, urs, plus
vehicule (masina, motocicleta, autobuz, camion) pentru LPR.
**Gainile si porumbeii apar amandoi ca "pasare"** — modelul standard nu distinge specii;
pentru asta ar trebui un model fine-tuned (posibil pas viitor).
Stare persistata in `data/detect.json`; model in `data/yolo11n.pt`;
API: `POST /api/cam/<id>/detect {on, auto_siren}`, etichete live in `GET /api/events`.
Dincolo de clasele COCO, camera poate invata singura ce e „nou" pe cadrul ei — vezi
„Invata scena" mai jos.

### Sirena automata la caine (🚨)
Buton **🚨** pe camerele cu sirena: cand e pornit **si** detectia 🐾 e activa, un caine
detectat declanseaza sirena (3 repetari, cooldown 60s). Etichetele care declanseaza:
`AUTO_SIREN_LABELS` in `app/detect.py` (implicit doar `dog`).

## Tabul ⚙ Setari (totul din UI, fara terminal)
- **Notificari Telegram + Email (SMTP)**: completezi datele, buton "Trimite test" pe
  fiecare canal. Persistate in `data/settings.json` (chmod 600); `config.py` ramane doar
  fallback. Mesaj cu poza la detectiile alese + text cand o camera standalone cade/revine.
- **Ce detectii notifica** (implicit caine/pisica/om/urs — NU pasare, spam la gaini) si
  **ce detectii declanseaza sirena automata** (implicit caine) — checkbox-uri, fara restart.
- **Model / antrenament**: vezi cate cadre curate s-au strans si cate sunt in datasetul
  etichetat; "📥 Aplica ultimul model antrenat" — gaseste cel mai nou
  `best.pt` din `data/finetune/runs`, face backup la `data/yolo11n.pt.bak`, inlocuieste si face **hot-reload**
  (detectia foloseste noul model de la urmatorul cadru, fara restart). Butonul
  "↩ Revino la modelul anterior" (apare doar daca exista backup) **comuta** modelul
  activ cu backup-ul — apasat din nou, revii la cel nou; nimic nu se pierde.

## Recatalogare detectii (tabul Alarme)
In lightbox, sub poza: bara "Corecteaza" — click pe eticheta corecta (redenumeste
snapshot-ul, actualizeaza galeria si pill-urile) sau "🗑 Fals / sterge". Util si pentru
triajul pozelor inainte de antrenament.

## Inregistrare locala (camerele standalone, fara SD)
`app/record.py`: cate un ffmpeg per camera standalone — mainstream **copiat** (fara
transcodare, audio AAC) in segmente MP4 fragmentate de 5 min, in
`data/recordings/cam<id>/YYYY-MM-DD_HH-MM-SS.mp4` (ora locala). Retentie:
pe doua niveluri, configurata din Setari (`retention_days` / `retention_event_days`,
cu override per camera) + garda de spatiu (`retention_min_free_gb`, sterge cele mai vechi).
Playback-ul lor apare normal in tabul Inregistrari (segmente "continuous" pe timeline);
redarea face concat cu `inpoint` prin template-ul go2rtc `vodcat` + transcodare la nevoie.

## Export MP4
In tabul Inregistrari: interval **Export** (de la / pana la, max 30 min) + buton **⬇ MP4**.
Exportul (ca si fisa probatorie, clipurile, chenarele, ZIP-ul de dosar si adaugarea unei
camere) ruleaza in **coada de joburi** (`app/jobs.py`, 3 lucratori, tabelul `jobs` din
PostgreSQL): ruta raspunde 202 + job, interfata urmareste `/api/jobs/<id>` in tava
din dreapta-jos (progres din ffmpeg, anulare) si descarca fisierul din
`/api/jobs/<id>/fisier` (pastrat o ora). Firele web nu mai stau blocate dupa ffmpeg.
Click pe timeline pre-completeaza intervalul (+2 min). Local = taiere instant (`-c copy`);
NVR = pull RTSP in timp real (dureaza ~cat clipul; HEVC, tag hvc1). `GET /api/export`.

**Link de clip care expira** (`app/partajare.py`, doar administratorul): butonul *🔗 Link* de langa export
sau din fisa unui eveniment face o copie a intervalului (cel mult 10 minute, H.264, fara sunet daca nu il
ceri) si da o adresa `/p/<jeton>` care merge o ora, o zi sau 7 zile, fara cont. Pagina arata doar clipul
acela, nu si numele camerei. Adresa se vede o singura data; in baza ramane doar amprenta ei. Linkurile
active se vad si se retrag din *Exporturile mele* → *Linkuri active*; la expirare copia se sterge. Cine e in
afara retelei il poate deschide doar daca aplicatia e accesibila din internet; in proxy ajunge publicata
calea `/p/`. Baza adresei e „Adresa interfetei” din Setari sau, daca lipseste, cea din browser.

**Verificarea dinaintea exportului** (`app/verificare_export.py`, `GET /api/export/verificare`): cand
intervalul e complet, fisierul se descarca direct. Daca lipseste ceva, un dialog arata golurile,
protectia de retentie, segmentele recomprimate si cele fara amprenta, si ofera bucatile continue (peste
un gol filigranul ar arata o ora gresita). Butonul *Verifică* il deschide oricand, iar *Verifică
amprentele* recalculeaza SHA-256 pe fiecare segment-sursa. La dosare (`GET /api/cases/<id>/verificare`),
ZIP-ul cu `?bucati=1` contine cate un clip pe bucata continua; manifestul listeaza pentru fiecare clip
segmentele-sursa si starea lor.

## Evenimente pe timeline
Punctele de pe bara de playback = detectiile (verde) si alarmele (rosu) din ziua cautata
(din snapshot-uri); click pe punct = redare de la acel moment.

**Marcaje (bookmarks):** butonul *Marcaj* (in Inregistrari, in timpul redarii, sau in
overlay-ul HD) pune un steag auriu cu eticheta ta la momentul redat; marcajele raman pe
timeline (ambele bare), au lista proprie in dreapta (click = redare, *dosar* = proba de
±15 s intr-un dosar de caz, ✕ = stergere) si stau in PostgreSQL (tabelul `marcaje`,
`app/marcaje.py`, API `/api/marcaje`). Operatorul le pune doar pe camerele lui.

**Probe („pastreaza ca proba"):** selectezi un interval pe timeline (tragere) si apesi
*🔒 proba* — intervalul e scutit de curatare: retentia nu-l mai sterge (nici de varsta, nici
garda de spatiu la disc plin), iar daca discul chiar se umple se alarmeaza in loc sa-l taie.
Probele se vad ca o banda verde cu lacat pe timeline si au lista proprie in dreapta (click =
redare, ✕ = ridica protectia). Pot avea un termen (`pana_la`, altfel pe termen nedefinit).
Footage-ul pus intr-un dosar de caz se auto-protejeaza (sursa `dosar:<id>`). Stau in
PostgreSQL (tabelul `probe`, `app/probe.py`, API `/api/probe`); operatorul doar pe camerele
lui. Retentia (`app/record.py`) citeste protectiile active o data pe tura; daca baza nu
raspunde, amana curatarea o ora in loc sa riste o proba.

**Simularea retentiei** (`app/simulare_retentie.py`, `GET /api/retention/simulare`, doar admin): in
Setari → Inregistrare, *Simulează curățarea* arata pe fiecare camera ce ar ramane, s-ar muta in arhiva si
s-ar sterge la urmatoarea curatare cu valorile din formular, plus ce s-ar sterge doar din cauza
schimbarii. Foloseste aceleasi functii de decizie ca stergerea reala. La salvare, daca se pierde ceva in
plus, se cere confirmarea; la fel pentru termenul propriu al unei camere si trecerea pe „la mișcare”.

### Tabul "Alarme" (snapshot-uri + clipuri)
La fiecare detectie YOLO (cu chenarele desenate) si la fiecare alarma de camera (miscare,
intruziune etc.) se salveaza o poza in `data/snapshots/YYYY-MM-DD/` (cooldown 60s per
camera+tip, stergere automata dupa `retention_snapshots_days`, implicit 90 zile).
Tabul **Alarme** din UI le arata pe zile,
cu filtru pe camera si **filtre pill pe tip** (cu contor); click pe poza = viewer integrat
(lightbox) cu navigare stanga/dreapta (sageti/swipe/Escape). Butonul **▶ Clip** din viewer
reda 20s de video in jurul evenimentului (`/api/clip`, -5s..+15s): instant din inregistrarile
locale (H.264 copiat / HEVC transcodat), mai lent la camerele NVR (pull RTSP + transcodare).
Clipurile se tin in cache in `data/tmp/`. Orele sunt in fusul orar al instalarii
(`TZ` din `.env`, de exemplu `TZ=Europe/Bucharest`; implicit UTC).

## Identificare utila in practica: LPR cu alerta la masini straine, fete grupate pe persoana
(2026-10-23 seara; pornit de la constatarea ca Face ID avea 29 de recunoasteri in doua luni,
LPR 39 de citiri si zero numere cu nume — piesele existau, dar nu produceau.)
- **LPR, citiri confirmate**: `lpr_min_conf` e pragul de jos (acum 0,80), `lpr_sure_conf`
  pragul de sus (0,90). Peste cel de sus, o citire ajunge; intre praguri, numarul e acceptat
  doar daca a fost citit de doua ori pe aceeasi camera in 30 s (`plates.confirmata`). Asa
  pragul coborat prinde mai multe placute reale fara OCR-ul aiurea de pe o singura trecere.
- **Alerta la masini necunoscute** (`lpr_notify_unknown`, doar pe `lpr_alert_cams`; gol =
  toate): orice numar FARA nume -> Telegram „🚗⚠️ masina necunoscuta, numar X”, cu poza.
  Configurat pe camerele de poarta (13, 14), unde se si citeste. Masinile familiei se
  inroleaza din tabul AI -> LPR („Adauga” sau „da-i un nume” pe o citire) si tac.
- **Statistici** in acelasi ecran: citiri azi / 7 zile / fara nume (`plates.stats`), ca sa
  se vada daca pragul si camerele dau ceva.
- **Fete grupate pe persoana** (`faces.unknown_groups`, buton „✨ Grupeaza pe persoana”):
  fetele necunoscute capturate sunt grupate pe similaritate (acelasi prag ca recunoasterea),
  fiecare grup arata cateva mostre distribuite in timp, cate poze / in cate zile, si — daca
  seamana cu cineva din biblioteca — sugestia cu procent. Confirmi cu un click: „e X”,
  o persoana existenta din lista, un nume nou, sau „ignora”. Se inroleaza cel mult 8 poze
  (distribuite in timp), tot grupul iese din necunoscute. Nimic nu se inroleaza singur:
  inrolarea automata („Auto-detecteaza rezidenti”) a dublat poze si a amestecat persoane in
  septembrie, de aceea butonul ei a disparut (API-ul `/api/faces/auto-residents` ramane).
  Embedding-urile crop-urilor se tin in cache in nvr-ai (pe mtime), deci gruparea se poate
  cere oricand.
- **Necunoscutii ca persoane** (treapta 2, 2026-10-24): gruparea nu se mai cere, se face
  singura in nvr-ai la doua minute dupa orice fata noua (`faces.programeaza_regrupare`) si
  se scrie in `data/faces/grupuri.json` cu **id-uri stabile** intre regrupari
  (`potriveste_ids`: un grup nou ia id-ul grupului vechi cu centroidul cel mai apropiat,
  cosinus >= 0,60). In tabul AI -> Persoane apar ca „Necunoscut N": poze, de cate ori si in
  cate zile, ultima aparitie (zi, ora, camera), sugestia din biblioteca; ii dai nume, il
  unesti cu o persoana existenta sau il ignori. Pe cardurile persoanelor cunoscute apare
  „pare aceeasi cu X — uneste" cand doua persoane din biblioteca seamana peste 0,50
  (`perechi_persoane`; `POST /api/faces/person/<b>/uneste {in: a}` muta pozele si reface
  embedding-urile). Butonul „Alerta la fata necunoscuta cand sunt plecat" creeaza regula
  (declansator `persoana_necunoscuta`, modurile plecat + noapte, notificare, cooldown 2 min).
- **O singura cautare** (`app/static/js/48-cauta.js`, campul din antet sau tasta `/`): textul
  merge in paralel la cautarea semantica in poze (`/api/search`, cu perioada 7-90 de zile), la
  istoricul LPR (`/api/plates?q=`), la istoricul persoanei (`/api/faces/history?name=`) si la
  jurnalul de evenimente (ultimele 400, filtrate pe cuvinte, fara diacritice). Rezultatele vin
  intr-o singura grila, cele mai noi primele, cu chips care arata numarul pe sursa (Toate /
  Poze / Numere / Persoane / Jurnal); click pe un rezultat deschide fisa evenimentului.
- **Sanatatea camerei in lista** (tabul Camere): sub starea fiecarei camere, un rand mic
  din `/api/continuity?days=1`: „scrie, ultimul segment acum 12 s", reporniri, „2 goluri azi
  (17 min)" (galben). Un singur apel pentru toata lista, dupa ce randurile exista.
- **Reguli „smart"** (treapta 3): motorul de reguli are declansatoare noi — `trecere`
  (linie de numarare trecuta; valoarea: `poarta`, `poarta:intra`, `iese`, optional
  `@person` pentru eticheta), `intrare_zona` (numele zonei, optional `@eticheta`), `intrus`,
  `obiect_nou`, `obiect_disparut`, `parcare_inceput` (eticheta sau gol). Liniile si zonele se
  deseneaza ca inainte (Live → butonul de linii/zone al camerei; nvr-ai le urmareste cu
  directie), iar fiecare linie/zona din editor are „⚙ regula" care deschide AI → Reguli
  precompletat (`regulaDin` in 70-ai.js, folosit si de fisa evenimentului); formularul
  sugereaza liniile si zonele desenate, cu sens. Asta e echivalentul „Smart Event"
  (tripwire cu directie, intruziune) de la Hikvision/Dahua, dar legat de modurile casei.
- **„Gaseste-l pe toate camerele"** (AcuPick-ul nostru; `app/reid_arhiva.py`): fiecare
  esantion de corp pe care re-ID-ul il calculeaza oricum (la ~3 s, pe oamenii urmariti de pe
  camerele urmarite) se pastreaza pe disc, pe zile: embedding OSNet (512 x float16) + un crop
  de 128 px, in `data/reid/<zi>.jsonl` si `data/reid/<zi>/`. In fisa unui eveniment cu poza,
  „🔎 Gaseste-l pe toate camerele" taie cel mai mare om din poza (sau box-ul dat), il
  embed-uieste in nvr-ai (`POST /reid/cauta`) si intoarce aparitiile din ultimele 1 / 7 / 30
  de zile pe toate camerele vizibile contului, cu similaritatea (prag 0,50; pe aceeasi camera,
  intr-un minut, doar cea mai buna); click pe o aparitie deschide fisa/redarea, „cauta dupa
  acesta" continua lantul de la acea aparitie. Limita metodei: aceleasi haine — a doua zi, cu
  alta geaca, nu se mai regaseste. Retentia arhivei = cea a pozelor (curatare zilnica din
  `snaps.prune`). Doar camerele din `track_cams` alimenteaza arhiva.
- **Sabotaj pe camera** (obiectiv acoperit `shelteralarm`, `tamperdetection`, scena
  schimbata, defocalizare): evenimentele vin deja de pe camere (ISAPI); acum au categoria
  „Sabotaj" in flux (chip propriu), severitate „atentie" ziua (incident de triat) si „info"
  noaptea — cam3 si cam4 dau ~30 de „obiectiv acoperit" pe noapte din IR/insecte
  (2026-10-24), deci triajul nocturn ar fi fost zgomot; `/api/sabotaj` numara alarmele de
  sabotaj pe camera azi, iar lista de camere le arata (cu nota „probabil IR/insecte" peste 10);
  in reguli, `alarma_camera` sugereaza si `shelteralarm` / `tamperdetection` (cu cooldown).
  De reglat pe camerele cu zgomot: sensibilitatea „video tampering" din interfata camerei.
- **Biciclisti fara model nou**: pentru fiecare om urmarit (`obiect`), nvr-ai calculeaza
  viteza in inaltimi de corp pe secunda (`ai_analytics.inaltimi_pe_s`: px/s / inaltimea
  cutiei; omul e propria rigla, fara calibrare in metri). Peste 2,2 inaltimi/s cel putin o
  secunda (mersul ~0,8, alergarea ~1,8, bicicleta 2,4-4) evenimentul primeste `biciclist`
  (jurnal: „🚲 biciclist (3,1 inaltimi/s)"), iar regulile pe `obiect` accepta valoarea
  `biciclist`. Doar pe camerele urmarite (`track_cams`).
- **Revizia de cod a lotului** (2026-10-25, 21 de constatari, toate aplicate): golurile
  din lista de camere citeau cheia gresita (`goluri_azi`); listarile „cele mai noi primele" din
  Adnotare si din coada de nesigure sortau dupa id-ul camerei, nu dupa data; clientul nvr-ai
  intoarce acum si raspunsurile 4xx cu motivul lor (inainte „nvr-ai nu raspunde" pentru
  „ruleaza deja un job" sau „niciun om in poza"); unirea persoanelor nu mai cade pe o a doua
  rulare locala cand nvr-ai a picat la mijloc; jobul de antrenament nu mai ramane „activ"
  daca procesul nu porneste si oprirea nu mai apare ca esec; coada de nesigure are lacat intre
  procese (nvr-ai scrie, nvr-web scoate); programarea regruparii nu mai asteapta regruparea;
  regulile pe `obiect_nou`/`obiect_disparut` nu mai au valoare (evenimentele n-au eticheta);
  viewerii si operatorii pot folosi fluxul, cautarea, jurnalul, citirile LPR, istoricul
  persoanei si „gaseste-l pe toate camerele" (acum GET), toate filtrate pe camerele lor;
  „Regula din asta" asteapta formularul sa se incarce; reconstruirea datasetului inlocuieste
  split-urile (fara scurgere train/val) si pastreaza mereu cadrele verificate in esantion;
  arhiva re-ID adauga esantionul in cache in loc sa-l arunce; fluxul tine listarea zilei in
  cache pe mtime-ul directorului.
- **Rezumatul zilei pe Telegram** (2026-10-25): Setari -> Notificari -> „Rezumatul zilei":
  pornit/oprit si ora (implicit 21:00; `digest_telegram`, `digest_ora`); un fir din nvr-web
  (`digest.start`, ca la copia nocturna: la pornire nu trimite „pentru ca a trecut ora")
  trimite o data pe zi, pe canalele configurate, textul din `digest.text`: evenimente si
  incidente, interval de activitate si ora de varf, camerele cele mai active, cine a fost
  vazut (Face ID), masini necunoscute, goluri de inregistrare si camere care nu scriu, sabotaj
  raportat, titlurile zilei (criticele). Fiecare sursa e independenta: o eroare intr-una nu
  taie mesajul. „Trimite rezumatul acum" il trimite pe loc; `GET /api/digest/text?day=` il
  arata fara sa-l trimita.
- **Canalele de notificare, la vedere** (Setari -> Stare, randul „Notificari"; `/api/system`
  -> `notificari`): Telegram / email / push cu numarul de dispozitive; rosu cand nu exista
  NICIUN canal (atunci toate alertele raman doar in jurnal — asa a fost pana pe 2026-10-25,
  fara ca nimic sa semnaleze). Cand rezumatul zilnic e oprit, lunea la `digest_ora` pleaca o
  proba „canalul functioneaza", ca drumul sa fie verificat saptamanal.
- **Verificarea publica a probelor** (`/verifica`, fara login; `app/verificare.py`): urci un
  MP4 exportat (pana la 2 GB; amprenta se calculeaza pe flux, fisierul nu se pastreaza) sau
  lipesti SHA-256; raspunsul spune daca e un export produs de acest NVR (cand, de pe ce
  camera, ce interval, cine l-a cerut) sau un segment brut din lantul de custodie, si ca nu a
  fost modificat de atunci. Registrul exporturilor e `data/exporturi.jsonl` (scris la fiecare
  export, din 2026-10-25); segmentele se cauta dupa hash in tabelul `segmente` din PostgreSQL
  (`lant.cauta_hash`).
  Fiecare verificare publica intra in audit (doar primele 16 caractere ale amprentei).

## Fluxul de evenimente langa Live (treapta 1 din analiza de interfata, 2026-10-24)
In dreapta grilei Live (butonul „Flux" in bara; implicit pornit pe ecrane late, oprit pe
telefon; alegerea ramane in browser) stau ultimele cadre salvate azi — detectii, fete, numere,
alarme — cu miniatura, ce/unde/cand, si chips de filtru (Oameni, Masini, Animale, Fete,
Numere, Alarme). Click pe un cadru = redarea momentului (`#pb/cam/zi/sec`). Se
reimprospateaza la 10 s doar cat grila e vizibila si doar incremental (`/api/flux?dupa=`);
cadrele noi pulseaza o clipa. Miniaturile vin din `/api/flux/thumb/<zi>/<fn>` (200 px, cache
in memorie, aceleasi reguli de acces ca `/snapshots`); 40 de poze intregi ar fi fost ~4 MB.
Logica in `app/static/js/15-flux.js`, categoria in `routes_analytics._flux_categorie`.

**Cadre pe secunda la urmarire** (fisa camerei → „Detecție AI”): 2,5 (obisnuit), 5 sau 7,5. O masina rapida se
muta prea mult intre doua cadre la ritmul obisnuit si nu e numarata; peste 2,5 camera primeste cadre mai des si
o potrivire mai larga. Sub alegere scrie cate cadre ies de fapt: placa video poate da mai putin decat s-a cerut,
iar celelalte camere incetinesc putin. Se aplica imediat. Ridica-l doar unde trec masini.

**Mai multe camere pe un interval comun** (`js/31-investigatie.js`): cu *+ camere*, sub linia de timp apare
cate o banda de acoperire pe camera (clic = muta redarea). Ceasul comun e al camerei celei mai din urma;
celelalte o asteapta. Unde o camera n-are material, dala ei spune pana cand, fluxul se opreste si reporneste
singur la primul material. Adresa e `#pb/<camera>/<zi>/<secunda>/<alte camere>`. *Înapoi la fișă / căutare /
hartă* (sau Inapoi pe telefon) redeschide ecranul de unde s-a pornit, cu filtrele lui.

**Raportul de tura** (`app/absenta.py`, `app/acoperire_ai.py`): cardul „Cât ai lipsit” arata si golurile
de inregistrare (camerele continue), camerele din care urmarirea n-a primit imagine (peste 3 minute, din
`data/fara_analiza.json`), evenimentele ajunse in jurnal cu peste 2 minute intarziere (filtrul *Doar
recuperate târziu* din Jurnal) si, pentru admin, ultima copie. O parte care nu s-a putut citi e spusa ca
atare. Istoricul analizei si intarzierile se noteaza de la aceasta versiune incolo.

**Explicatia alertei** (`app/explicatie.py`, `GET /api/incidents/<id>/explicatie`): in fisa, *De ce și
unde a plecat alerta* arata modul de atunci, gravitatea, regulile pornite sau oprite (pauza, mod, zi,
ora), verificarea AI a alarmelor de perimetru, canalele incercate (push, Telegram, email, serviciul de
alerte, webhook) si efectul verdictului asupra filtrului invatat. Pasii se scriu cand se petrec, in
tabelul `alerta_pasi`, si se tin 30 de zile; evenimentele de dinainte de aceasta versiune nu au canale.
Mesajele cu poza ale detectiei pleaca din serviciul `ai` si nu sunt urmarite aici.

**Fisa evenimentului** (`app/static/js/45-fisa.js`, dialog nativ `#fisa`): un singur loc pentru
orice eveniment, deschis din flux (click pe cadru), din jurnal si din incidente (butonul
„fisa") — poza, ce / unde / cand / cine, severitatea, si actiunile: „Reda momentul"
(`#pb/cam/zi/sec`), Clip, Export 30 s (MP4 cu filigran), La dosar, Confirmat / Fals (cand
evenimentul e incident), „Regula din asta" (deschide AI -> Reguli precompletat cu tipul,
valoarea si camera). Orice element cu `data-fisa='{json}'` o deschide (delegare pe document).

**Setari mai usor de parcurs** (aceeasi zi): camp de cautare in meniul Setarilor (arata, din
toate sectiunile, doar cardurile al caror titlu sau text contine cuvintele, fara diacritice)
si bifa „avansate" (implicit oprita, tinuta in browser) care ascunde cardurile rar atinse:
MQTT, ora camerelor, fluiditatea grilei, automatizarile si jetonul, detectia pe regiuni,
legaturile rapide (`data-avansat` pe card); un panou care are doar optiuni avansate (Sistem)
explica ce e ascuns si are un buton care le arata. Butonul „Sănătate" din antet deschide
Centrul de sanatate (serverul, canalele, AI-ul si fiecare camera); panoul „Audit" din Setari
este jurnalul modificarilor (cine si cand a schimbat ceva). Tabul AI: fiecare sectiune are intrebarea sub nume („cine intra?", „ce
masini vin?") si o fraza de stare din date (persoane, recunoasteri in 30 de zile, citiri
LPR, reguli active, cadre etichetate), ca sa vezi dintr-o privire ce produce fiecare.

## Triaj, „Cât ai lipsit” si conectarea Telegram (2026-11-14)
- **De tratat** grupeaza incidentele repetate: 3+ de pe aceeasi camera, de acelasi tip, la cel
  mult 30 de minute unul de altul, devin un card cu miniatura, „✓ confirmă toate”, „✕ fals
  toate” si „Arată toate”. Fiecare incident are cadrul salvat cel mai apropiat; un clic pe el
  deschide fisa. „Încarcă mai multe incidente” cere pana la 480 de la server.
- **Pe telefon**, un card (sau un grup) se trateaza glisand: spre dreapta = confirmat, spre
  stanga = alarma falsa; 6 secunde ramane butonul „Anulează”. Butoanele merg in continuare.
- **„Cât ai lipsit”**: cand revii dupa mai mult de 2 ore (pagina deschisa sau adusa in fata),
  sus pe Live apare rezumatul de la ultima privire pe acel dispozitiv — incidentele grupate cu
  poza, cine a venit (fete si numere cunoscute), camerele cazute. „Am văzut” il inchide.
  Reperul e tinut in browser, pe dispozitiv si cont (pe telefon si pe PC separat).
- **Setari → Notificari → „Conectează Telegram (pas cu pas)”**: lipesti jetonul de la
  @BotFather, ii scrii botului orice mesaj, iar chat-ul apare singur; un clic salveaza si
  trimite o proba. Campurile de mana (jeton, chat ID) raman pentru cazurile avansate.

## Serviciul de alerte extern și mementourile pentru camere căzute (2026-11-15)

- **Setări → Notificări → „Serviciul de alerte”** (opțional): adresa (`…/v1/fire`) și o cheie
  API cu dreptul `fire`. Cu cheia goală totul merge ca înainte, doar pe botul propriu.
  „Testează serviciul de alerte” trimite o alertă de test și arată ce a răspuns serviciul.
- Cu serviciul configurat, **alertele de sistem** pleacă acolo ca tipuri `nvr_*`: cameră sau NVR
  căzut/revenit, disc plin, înregistrare oprită/reluată, probleme de continuitate, curățare și
  copie de siguranță eșuate, fluxuri lipsă, zgomot, acțiunea „notificare” a regulilor, rezumatul
  zilei. Serviciul decide canalele (SMS, Telegram, email), pauzele și confirmarea.
- **Detecțiile cu poză** (YOLO, Face ID, numere, „Învață scena”) rămân pe botul propriu, cu
  butoanele ✓/✕. Intrușii confirmați (om) și persoanele necunoscute primesc o copie în serviciu:
  `nvr_intrus` cu modul plecat/noapte (de obicei cu SMS), `nvr_intrus_acasa` noaptea, acasă.
- **Rezerva**: dacă serviciul nu răspunde, dă eroare, nu cunoaște tipul sau toate canalele lui
  au eșuat, mesajul pleacă pe botul propriu. O suprimare voită (pauză, ore de liniște) nu.
- **Camera căzută nu e uitată**: prima alertă la cădere, apoi mementouri la 4, 8, 16, 32 de
  minute, 1, 2, 4, 8, 16 ore, 1 zi și apoi zilnic, până revine; la revenire mesajul spune după
  cât timp. Programul ține peste reporniri, iar o cameră deja căzută la pornire e anunțată.
  Merge și fără serviciul extern, pe botul propriu.
- **Problemele de înregistrare** se anunță o singură dată, când apar, și se închid când dispar
  („scrie din nou”); golurile unei camere care nu mai scrie deloc nu se mai anunță separat.
- Tipurile, contractul și un exemplu de șabloane: `docs/alerte.md`.

## Recunoastere persoane (Face ID)
Cand detectia YOLO confirma un om, `app/faces.py` cere camerei un cadru la rezolutie
mare (ISAPI picture — pe substreamul de 640px fetele sunt inutilizabile) si cauta fete
cu InsightFace buffalo_l (SCRFD + ArcFace, ONNX local, pe GPU). Similaritate cosinus
fata de biblioteca `data/faces/persons/<nume>/`: peste prag (implicit 0,45) = persoana
recunoscuta — snapshot cu numele ca eticheta (apare ca pill in Alarme si badge live),
notificare cu nume, webhook `persoana`. Sub prag = crop-ul se strange in Setari →
Detectie ("Fete nerecunoscute"), unde etichetarea lui E inrolarea; o persoana devine
sigura de la 3-5 poze din unghiuri diferite. Totul se administreaza din cardul
"Recunoastere persoane": pornire, prag, notificari, persoane, upload de poze.
**Anti-spoofing** (pornit implicit): fiecare fata trece prin ansamblul MiniFASNet
V1SE+V2 (uniface, ONNX pe GPU) inainte de potrivire — o poza sau un ecran aratat
camerei e respins (nu se potriveste, nu se inroleaza) si emite evenimentul
`fata_falsa`, care poate declansa reguli (tentativa in sine e un semnal de alarma).
Respingerea cere ca AMBELE modele sa spuna "fals" cu incredere peste prag
(`face_antispoof_conf`, implicit 0,7) — o fata reala vazuta prost nu pierde
recunoasterea. Inrolarea din poze incarcate nu trece prin verificare (e legitima
prin natura ei).
`data/faces/` (biometrie) nu intra in git; modelul (~280 MB) se descarca singur la
prima folosire.

## Numere de inmatriculare (LPR)
Acelasi tipar ca Face ID, pentru vehicule (masina/motocicleta/autobuz/camion — acestea
se confirma dintr-un singur cadru, ca sa nu scape masinile in mers): la aparitia unui
vehicul, cadrul HD trece prin `app/plates.py` (fast-alpr: detector YOLOv9 de placute +
OCR CCT, ONNX local). Citirile peste pragul de incredere (implicit 0,85) intra in
jurnalul din Setari → Detectie, cu crop-ul placutei; acelasi numar nu se jurnalizeaza
de doua ori in 120s. Placutele pot primi nume ("duba lui Ion") — masinile cunoscute
notifica cu numele lor, si orice citire pleaca pe webhook-ul `numar` (Node-RED poate
deschide poarta). `data/plates/` nu intra in git.

## Cautare semantica in alarme
Fiecare poza din Alarme primeste o "amprenta" de sens (SigLIP base multilingual,
`app/semantic.py`, local, pe GPU) intr-un index pe zile (`data/semantic/<zi>.npy` +
meta JSON, sters automat odata cu pozele de retentie). Campul de cautare din tabul
Alarme gaseste poze dupa descriere libera **in romana** — "masina alba", "om cu
rucsac", "caine langa poarta" — ordonate dupa potrivire; click = acelasi vizualizator,
cu clip si "vezi in context". Pozele noi se indexeaza pe masura ce apar (coada
asincrona, detectia nu asteapta); istoricul se indexeaza in fundal la activare sau cu
butonul din Setari → Detectie. Merge si pentru vieweri (rezultatele se filtreaza pe
camerele lor). Din 2026-10-27 intra in index si decupajele „Invata scena" (marcate 🧩),
cu vectorul SigLIP deja calculat la clasificare — vezi sectiunea „Invata scena".

## Tabul AI: persoane, masini, reguli, adnotare, configurare
Tab dedicat cu cinci sectiuni (sidebar, ca la Setari): Persoane, Masini, Reguli, **Adnotare**
(editorul de etichete pentru antrenarea modelului) si **Configurare** (ce porneste si cat de
strict: Face ID, LPR, praguri, camere de alerta). Jurnalul de evenimente descris mai jos s-a
mutat in tabul **Evenimente**.
- **Persoane** — biblioteca Face ID, etichetarea fetelor necunoscute, si „istoric” per
  persoana: toate aparitiile ei recunoscute (`data/faces/log.jsonl`) — raspunsul la
  „cand a mai venit X pe la noi?".
- **Masini** — LPR: masini cunoscute si jurnalul citirilor, plus **numararea exacta**
  (ByteTrack pe camerele alese: fiecare obiect primeste un ID urmarit la ~4 cadre/s
  din substream; la iesirea din cadru devine evenimentul `obiect` cu eticheta, durata
  si directia de mers — "cate masini au trecut" se numara bucata cu bucata).
- **Reguli** — motorul de reguli (`app/rules.py`), pe modelul familiar din NVR-uri
  (Detectie → Unde → Program → Iesire): declansator (persoana anume/necunoscuta,
  numar cunoscut/necunoscut/anume, detectie, alarma camera pe subtip, zgomot, camera
  cazuta) + unde (zone = grupurile de camere, si/sau camere individuale, combinate cu
  SAU) + program (interval orar cu trecere peste miezul noptii, zilele saptamanii,
  cooldown) + iesire (sirena, strobo, anunt TTS, releu, notificare, webhook „regula",
  mesaj MQTT pe orice topic). Actiunile ruleaza in thread separat si se jurnalizeaza
  cu rezultatul fiecareia; buclele sunt imposibile (evenimentul „regula" nu
  declanseaza reguli). Buton „testeaza" = ruleaza actiunile acum.
- **Evenimente** — jurnalul permanent (tabelul `events` din PostgreSQL, retentie
  pe zile din Setari → Retentie, implicit un an): TOATE
  evenimentele trec prin `hooks.emit()` si ajung aici, cu filtre pe tip/camera/zi,
  descarcare CSV si legatura „clip" catre inregistrarea momentului. Vederea implicita
  e pe **episoade cu durata**: evenimentele de acelasi fel, pe aceeasi camera, la sub
  5 minute distanta (`incident_gap_sec`) devin un rand cu inceput/sfarsit/durata/de
  cate ori, iar butonul „MP4" descarca exact intervalul respectiv din inregistrare
  (`/api/journal?grup=1`, export -5s/+10s in jurul episodului). Butonul „raport"
  emite **fisa probatorie** (`/api/export/report`): metadate camera/interval/moment +
  **SHA-256** al fisierului MP4 — ce se preda politiei alaturi de video ca sa i se
  poata dovedi integritatea (verificare: `sha256sum`).

## Puntea MQTT
`app/mqtt.py` (Setari → Sistem → Puntea MQTT; broker implicit 192.168.1.2): toate
evenimentele se publica JSON pe `nvr/evenimente/<tip>` si `nvr/camera/<id>/<tip>`,
iar `nvr/stare` tine online/offline (retained, cu Last Will — brokerul anunta singur
caderea serverului). Actiunea „MQTT" a unei reguli publica orice mesaj pe orice topic
— ex.: „om necunoscut, zona Curte, 23–06 → topic `lumini/curte`, mesaj `ON`" aprinde
lumina din Home Assistant/Zigbee2MQTT/Tasmota. Conexiunea reconecteaza singura; un
broker cazut nu opreste nimic (evenimentele raman in jurnalul local).

**Home Assistant** (`app/mqtt_ha.py`, oprit implicit): cu bifa „Arată camerele în Home Assistant”, fiecare
camera apare singura acolo ca dispozitiv (om, vehicul, animal, conexiune), iar sistemul are comutatorul
acasa / plecat / noapte si numarul incidentelor netratate. Senzorii de miscare se sting singuri dupa 60 s.
Camerele adaugate, redenumite sau sterse se actualizeaza intr-un minut; la debifare, totul dispare din Home
Assistant. Nu se trimit imagini. Pasi: integrarea MQTT din Home Assistant pe acelasi broker, apoi aici
brokerul, contul si bifa. Contul trebuie sa poata scrie pe `nvr/#` si `homeassistant/#` si citi
`nvr/mod/set` si `homeassistant/status` (la Mosquitto cu ACL, un drept lipsa nu da nicio eroare: entitatile
pur si simplu nu apar). Cine poate scrie pe `nvr/mod/set` poate trece sistemul pe „Acasa”: foloseste un
broker cu parola sau debifeaza „Modul… se poate schimba prin MQTT”. O comanda retinuta pe broker e ignorata.

## Recunoasterea sunetelor (in proba)

Setari → Detectie → „Recunoașterea sunetelor” (`app/sunete.py`, `app/sunete_model.py`; oprita implicit).
Asculta camerele cu microfon si recunoaste doua lucruri:
- **alarma unui detector de fum**, dupa ritmul bipurilor pe o singura frecventa intre 2,7 si 3,7 kHz: trei
  bipuri si pauza (ritmul standard), sau bipuri egale care tin cel putin 20 s. Se calculeaza in `web`,
  deci merge si cu serviciul AI oprit. Detectoarele cu ton jos (520 Hz) nu sunt recunoscute;
- **geamul spart**, cu un model care ruleaza in `ai` (~170 MB VRAM). Primeste doar bucati de 5 s in care ceva
  iese clar din fondul locului. Vesela dintr-o bucatarie poate insela rar. De departe sau prin zgomot, multe
  geamuri sparte scapa: e un ajutor, nu un senzor de efractie.

**Proba**: cat e bifata, recunoasterile sunt doar notate (jurnal + lista de sub setari, cu sunetul de 12 s),
fara incidente si fara reguli. Asculta-le si apasa „Adevărat” / „Fals”; cand esti multumit, debifeaza proba:
alarma de fum devine incident grav, geamul spart incident (grav noaptea), iar declansatorul „Sunet
recunoscut” poate porni reguli. Lista tine ultimele 200.

„Nu aud nimic” = nivelul unei camere nu s-a miscat deloc in cel putin 12 ore: camera anunta microfon, dar
la intrare nu e conectat nimic. Recunoasterea nu inlocuieste un detector de fum sau o alarma certificata.

## Panoul camerei: „Ce s-a întâmplat”

Deschide o camera din Live: in dreapta imaginii (pe telefon, din butonul ☰ de sus) sta panoul ei.
- **Ce vede acum**: obiectele detectate in clipa asta si, la cele ignorate, motivul.
- **Noi de la ultima ta vizita**: aparitiile apropiate (pauza sub 10 minute) sunt un singur rand, cu poza si
  detaliile lor; un clic deschide inregistrarea la acel moment. Mai jos, ce ai vazut deja in ultimele 24 de ore.

- **Adevarat / Fals** (administrator): verdictul se da pe poza din rand si invata detectia, ca butoanele din Telegram.
  Cand ceva **apare mereu in acelasi loc** (un brad impodobit, un stalp luat drept om), panoul o spune, iar „Fals”
  opreste de tot anunturile din chenarul acela, pe orice eticheta. Cine trece pe langa se vede in continuare; cine sta
  fix in fata lucrului, acoperindu-l la aceeasi marime, nu se mai anunta cat sta acolo. Locul se scoate din
  **Locuri ignorate → Anunta din nou**, mai jos in panou. Daca muti lucrul, scoate locul.
- **Cum e setata camera** (administrator): ce ruleaza pe ea si legatura spre setarile ei.

Vizita e pe cont si pe camera, aceeasi pe toate dispozitivele. Se incheie cand inchizi camera, treci la alta,
ascunzi fereastra sau pleci de la ecran (3 minute fara nicio miscare). Cu panoul inchis si noutati nevazute, ele raman noi. Pe
calculator, ascunderea panoului se tine minte. Candidatii „Invata scena” si alarmele brute ale camerei nu apar.

## Foc si fum in imagine (in proba)

Setari → Detectie → „Foc și fum în imagine” (`app/foc.py`; oprita implicit). Se uita la fiecare camera urmarita
la ~5 s, pe cadrul deja decodat. Noteaza ceva doar dupa ce vede flacari sau fum **in acelasi loc de cel putin
3 ori in 40 s**; un loc deja anuntat tace cat se tot vede si inca o zi, in afara de cazul
in care increderea creste clar peste cea obisnuita acolo. Pe infrarosu, „fumul” cat jumatate de cadru e ceata.

- **A doua verificare**: daca descrierile AI sunt pornite, modelul lor e intrebat „se vede foc sau fum?”. Raspunsul
  apare langa anunt. Un „nu” nu il opreste (noaptea greseste des), doar ii coboara gravitatea.
- **Verdictul tau**: „Fals” cere mai multa siguranta in acelasi loc de pe aceeasi camera (un bec, un geam in
  apus); un foc clar trece si acolo. Apasat din nou, se retrage.
- **Proba**: cat e bifata, doar noteaza (jurnal + lista cu poze). Fara ea, focul e incident grav, fumul
  incident (grav noaptea), iar declansatorul „Foc sau fum în imagine” poate porni reguli.

Modelul (`data/modele/foc-fum-v1.pt`) nu vine cu imaginea Docker; se antreneaza local, din imagini publice, cu
`scripts/foc_antreneaza.py`. Limite: fumul subtire si flacarile foarte mici scapa, iar noaptea, pe infrarosu,
vede mult mai slab. Nu inlocuieste un detector de fum sau o alarma certificata.

## Dataset si antrenament (fine-tuning YOLO, local)
Pe langa cadrele de mai jos, **verdictele din „Invata scena"** (si cele de sub detectiile YOLO
de pe Telegram) alimenteaza acelasi dataset — decupaje confirmate ca exemple pozitive, „doar
ploaie / umbra / frunze" ca fundaluri, nume noi din vocabular ca pot deveni clase noi; vezi
sectiunea „Invata scena".

La fiecare detectie se salveaza si cadrul **curat** (fara chenare) in `data/dataset/`
(max 1/min per camera, nu se sterge automat) — materia prima pentru un model pe scenele
noastre. Fluxul e local, fara unelte externe:
1. `python scripts/finetune_dataset.py` : teacher-ul yolo11x eticheteaza
   automat cadrele, SigLIP desparte pasarile pe specii (gaina / porumbel / pasare), split
   stratificat 85/15 pe camera in `data/finetune/{images,labels}/{train,val}` + `dataset.yaml`;
   cadrele fara detectii raman cu etichete goale (fundalul care invata modelul sa nu vada fantome).
2. Antrenare cu ultralytics (in venv, pe RTX 2000 Ada), rezultatul in
   `data/finetune/runs/<nume>/weights/best.pt` — modelul activ `curte-v1` (11 clase) a fost
   facut asa pe 2026-08-15: yolo11m, 30 de epoci, 7.179 de imagini.
3. Setari -> Unelte -> Model: „Aplica ultimul model antrenat" (tranzactie verificata in nvr-ai,
   backup, revenire cu un click).

Pasii 1-2 se pornesc din acelasi card (2026-10-24): „Construieste datasetul etichetat" (cu un
plafon de cadre, esantion aleator cu seed fix; 0 = toate, dureaza ore la 100.000 de cadre) si
„Antreneaza un model nou" (N epoci; numele `curte-v<N+1>` se da singur). Ruleaza ca
subprocese in nvr-ai (`app/antrenare.py`: unul odata, progres citit din stdout, jurnal, oprire
cu `/api/train/stop`), pentru ca au nevoie de GPU; cat ruleaza, detectia e mai lenta — pornesc
noaptea. `scripts/antreneaza.py` e reteta lui curte-v1 (yolo11m din `data/yolo11m_stock.pt`,
imgsz 640, batch 10, patience 8) si tipareste o linie pe epoca.

**Adnotare** (tabul AI -> Adnotare, 2026-10-24, lotul 1): etichetele datasetului cadru cu
cadru — lista (train/val, doar neverificate, filtru pe camera), cadrul cu chenarele
teacher-ului colorate pe clasa, legenda, navigare cu sageti, „Confirma" (Enter) scrie
etichetele si marcheaza cadrul in `data/finetune/verificate.json`; reconstruirea datasetului
pastreaza etichetele cadrelor verificate de om (`finetune_dataset.py`). Rute:
`/api/adnotare`, `/api/adnotare/cadru/<split>/<fn>` (GET/POST), `/api/adnotare/img/...`;
logica in `app/adnotare.py`. Lotul 2 (aceeasi zi): editare direct pe canvas — tragere pe gol
= chenar nou cu clasa curenta, click = selectie, tragere din interior = mutare, din colt =
redimensionare, Delete = stergere, 1-9/0 = clasa (a selectiei sau cea curenta; si din
legenda), Ctrl+Z = anulare (50 de pasi), Esc = deselectare, Enter = salvare; cu modificari
nesalvate, trecerea la alt cadru cere confirmare. Lotul 3: **coada cadrelor nesigure** —
„Cauta cadre nesigure" pune modelul ACTIV (in nvr-ai) sa treaca prin cele mai noi N cadre
brute din `data/dataset` care nu sunt inca in dataset; cele cu chenare de incredere
0,30-0,55 intra in `data/finetune/nesigure.json`, pre-etichetate (chenarele cu procent,
cele sub prag cu linie intrerupta), cele mai nesigure primele. Sursa „coada: cadre nesigure"
din editor: corectezi/confirmi -> cadrul intra in `images/train` ca verificat de om si iese din
coada; „Ignora" il scoate fara sa intre. Asa corectezi 50 de cadre care conteaza, nu 7.000.
(`app/nesigure.py`; rute `/api/adnotare/nesigure/scaneaza|stare`, `.../cadru/nesigure/<fn>/ignora`.)

**Set de proba** (sursa „set de proba: masoara detectia"): cat gaseste si cat rateaza modelul. `data/dataset` aduna
doar cadre in care modelul a vazut ceva, deci nu poate arata ce ii scapa; setul ia momente la intamplare din inregistrari
si din alarmele de miscare ale camerelor. Marchezi tot ce vezi si confirmi, si cadrele goale. Ordinea e trasa la sorti: poti
opri oricand, partea facuta ramane un esantion corect. Setul nu intra in antrenare. Se face o data cu
`python scripts/set_proba.py construieste`, iar `python scripts/set_proba.py masoara [--model ...] [--imgsz ...] [--conf ...]`
da gasite / ratate / gresite pe oameni, vehicule si animale si pe camere, doar din cadrele confirmate de om.
Masoara modelul pe un singur cadru; zona, confirmarea pe doua cadre si locurile ignorate nu intra in socoteala.

## Invata scena: detectie pe schimbare, vocabular deschis, verdicte (2026-10-26 … 11-01)
Pe langa YOLO (care stie clasele cu care a fost antrenat), fiecare camera poate invata ce
inseamna „normal" pe cadrul ei si sa semnaleze doar **ce e nou**. Se porneste din fisa camerei,
e in proba si merge per camera (`app/scena.py` in nvr-ai, setarea `scena`).
- **Fundalul invatat** — camera tine o referinta a cadrului linistit; cand ceva se schimba
  intr-o regiune, decupajul acelei regiuni (din fluxul **HD**, nu din substream) devine un
  **candidat**. Candidatul se clasifica pe decupaj cu un **vocabular deschis** editabil din
  interfata (SigLIP, asemanare cu nume scrise de om) plus YOLO-ul activ. Ce e in afara zonei de
  detectie a camerei (daca e desenata) nu devine candidat si nu consuma clasificari.
- **Fisa camerei** arata candidatii cu butoane **✓ / ✕ / ? / 🔍** si, implicit, ascunde
  „necunoscut" si fundalul (un comutator ii arata). Verdictele se strang in
  `data/scena/<cam>/feedback.jsonl`. Evenimente noi: `scena_candidat`, `scena_analiza`.
- **Pe Telegram** candidatii pot pleca ca poza cu butoane (✓ corect, ✕ ce e de fapt,
  🔍 reanalizeaza). „Necunoscut" pleaca doar ziua si pe vreme buna (noaptea e granulatie de
  infrarosu, pe ploaie sunt picaturi); noaptea pleaca doar etichetele date de un detector cu
  incredere de cel putin 0,5. Fiecare decizie de trimitere sau sarire e in jurnalul de sistem.
  Pragul de noapte e setare (`scena_telegram_noapte`, Setari → Locatie si vreme) si poate fi
  per camera, din recomandari (`scena_noapte`).
- **YOLO-World pe decupaj** (`yolov8m-worldv2`, descarcat la prima pornire in `data/modele/`):
  tot vocabularul trece si printr-un detector cu vocabular deschis, care vede obiectul din
  decupaj, nu fundalul, si castiga cand YOLO-ul antrenat nu e sigur. Numele romanesti primesc
  forma engleza pentru CLIP din dictionarul interfetei, din „nume = english name" scris in
  vocabular, sau printr-o traducere memorata; setarea `scena_lume` il opreste.
- **Analiza adanca** (butonul 🔍, la cerere): YOLO la 640, tot vocabularul si modelul de limbaj
  (Qwen2.5-VL) ruleaza pe cadru si raspund in acelasi chat. Eticheta modelului de limbaj e
  crezuta **doar** daca o confirma YOLO-World, SigLIP sau YOLO-ul antrenat; altfel ramane
  afisata ca neconfirmata si decide restul. Textul arata din vocabular doar numele care ies in
  fata, nu trei nume oricum.
- **Exemple invatate din verdicte**, per camera: orice verdict cu nume face din decupajul
  candidatului un exemplu al camerei (vectorul SigLIP, `data/scena/<cam>/fundal_invatat.*`).
  Numele de fundal („nimic", „frunze", „umbra", „ploaie", „copac") se potrivesc la peste 0,85 si
  bat orice eticheta — candidatul nu pleaca pe Telegram si nu intra in cautare. Numele de obiecte
  (✓ pe eticheta propusa sau ✕ cu numele adevarat) se potrivesc la peste 0,82 si inlocuiesc doar
  „necunoscut" si scorurile marunte ale vocabularului, nu eticheta unui detector (sursa „invatat
  din verdicte"). Castiga cel mai apropiat exemplu care isi trece pragul. Exemplele se refac din
  `feedback.jsonl` la pornirea nvr-ai.
- **Verdicte si sub detectiile YOLO** (🚨 om / caine / pisica / urs pe Telegram), nu doar sub
  candidatii scenei. ✓ devine exemplu de obiect al camerei, ∅ exemplu de fundal, ✕ deschide
  vocabularul; decupajul vine din chenarul detectiei (sidecarul snapshotului), totul intra in
  acelasi `feedback.jsonl` si in datasetul de fine-tune. Mesajele fara snapshot (cooldown-ul
  pozelor) raman fara butoane.
- **Verdictele intra in antrenament** (Setari → Unelte → Model): decupajele confirmate devin
  exemple pozitive, cu chenarul obiectului pus de YOLO-World; „e doar ploaie / umbra / frunze"
  devin fundaluri fara obiecte; numele noi din vocabular cu destule exemple devin clase noi
  (`data/finetune/clase.json` tine id-urile stabile). Antrenamentul merge pe yolo11m sau yolo11l
  si e evaluat automat pe clase, pe setul de validare fix (`scripts/evalueaza.py`,
  `runs/<nume>/evaluare.json`); rezultatele apar in cardul de antrenament.
- **Scena pe vreme rea**: cere de trei ori mai multe cadre pana la clasificare si injumatateste
  bugetul de clasificari.
- **Decupajele scenei intra in cautarea semantica** (vezi sectiunea de mai sus), cu vectorul
  SigLIP deja calculat, marcate 🧩; ploaia, umbrele si frunzele nu intra. Au retentia pozelor
  (`retention_snapshots_days`), mai putin cele cu verdict, care raman pentru antrenament.

## Recomandari per camera (2026-11-01)
In fisa camerei, sistemul deduce din ce a vazut (jurnal, candidati, verdicte, harta de
instabilitate) cateva **recomandari aplicabile cu un clic**, fiecare auditata la aplicare:
detectie pe regiuni HD cand obiectele sunt mici, zona de detectie sub banda instabila (copaci,
cer), prag de incredere mai mare noaptea cand ai respins „om" de mai multe ori (reglaj nou, per
camera: `conf_noapte`), pornirea urmaririi sau a scenei, nume noi in vocabular. Recomandarea
**„zona fierbinte"** vede cand candidatii scenei se ingramadesc intr-un petic mic al cadrului
(o tufa in vant, o creanga in infrarosu, granulatie pe gazon) si propune o zona de detectie
care il lasa afara.

## Vremea pe evenimente (2026-10-27)
Setari → Unelte → **Locatie si vreme**: localitatea se cauta dupa nume (geocodare Open-Meteo,
fara cheie), vremea de afara se citeste la 5 minute si se combina cu ce estimeaza camerele
(ploaie din cadrele sarite ale scenei, vant din zonele instabile, ceata din contrastul
fundalului). Fiecare eveniment din jurnal primeste campul `vreme`; un prag de incredere optional
(`vreme_prag`) se aplica detectiei pe ploaie, ninsoare, ceata sau furtuna; pe vreme rea
candidatii „necunoscut" ai scenei nu mai pleaca pe Telegram (comutabil). `data/vreme.json` e
citit de nvr-ai fara retea; exista si unealta MCP `vreme`.

## Asistent: server MCP si model de limbaj configurabil (2026-10-31)
- **Server MCP** (`POST /mcp`, cu jetonul API ca `X-Token` sau `Authorization: Bearer`): un
  asistent (Claude Desktop / Claude Code, orice client MCP) poate intreba sistemul ce s-a
  intamplat — evenimente cu filtru de text, episoade, candidatii scenei — poate cauta in poze,
  cere cadrul unei camere, vedea recomandarile si comuta modul casei. Puntea stdio
  `scripts/openvigil_mcp.py`; detalii in `docs/mcp.md`.
- **Model de limbaj configurabil** (`app/llm.py`): Qwen-ul local din nvr-ai sau, optional, un
  server compatibil OpenAI (Ollama, LM Studio, vLLM), ales din Setari → Unelte, cu buton de
  test. Rezumatele episoadelor de prezenta pot fi scrise de el (o propozitie, numai din fapte;
  sablonul ramane ca `text_sablon`). Intrebarile in limbaj natural merg si in engleza, cu
  raspunsul in limba interfetei. Jurnalul se poate filtra dupa text, fara diacritice
  (`/api/journal?text=&zile=`), iar verdictul omului pe un candidat ajunge si in indexul
  cautarii (eticheta noua, sau randul iese daca era doar fundal).

## Inregistrari, arhiva si copii pe discuri separate (2026-10-26)
`RECORDINGS_DIR`, `ARHIVA_DIR` si `BACKUP_DIR` (bind-uri separate in Docker): inregistrarile,
nivelul de arhiva si copiile nocturne pot sta fiecare pe alt disc decat restul lui `data/`.
Restul datelor (configuratie, baze, fete, index) raman unde e `data/`.

## Arhitectura
```
Browser  ──:8079── backend Flask (cautare ISAPI + inregistrare streamuri)
         ──:8076── releu autentificat (app/stream_proxy.py, in nvr-web; verifica sesiunea)
                        └── 127.0.0.1:1984 go2rtc (streaming MSE/WebRTC; transcodare
                                HEVC->H.264 cu ffmpeg) ── RTSP/ISAPI ──> camere / NVR
```
- Inregistrarile pe NVR sunt **HEVC/H.265 6MP** -> se transcodeaza la **H.264 720p** pt. browser.
- Live foloseste substream-ul **H.264** direct (copiat, fara transcodare).
- go2rtc e chiar motorul de streaming din **Frigate** — daca vrei vreodata detectie AI,
  piesa centrala e deja aici (zero munca aruncata).

## Servicii (Docker Compose, pornesc la boot)
OpenVigil ruleaza ca cinci containere dintr-o singura imagine, pornite din directorul instalarii
(unde e `docker-compose.yml`; pe GPU adauga `-f docker-compose.gpu.yml`):
```
docker compose ps                # cele cinci servicii si starea lor (healthy / starting)
docker compose logs -f web       # jurnalul live al interfetei; la fel: record, ai, go2rtc, db
docker compose restart ai        # reporneste doar inferenta (modelele se reincarca, ~1 min)
curl -s http://127.0.0.1:8079/healthz   # {"ok": true, ...} cand totul e in ordine
```
| Serviciu | Ce face | Verificarea de sanatate |
|---|---|---|
| `go2rtc` | motorul de streaming (doar pe 127.0.0.1: 1984, 8554) | API-ul go2rtc raspunde |
| `web` | interfata + API (:8079) si releul autentificat spre go2rtc (:8076) | `/healthz` |
| `record` | inregistrarea continua, separata ca restarturile interfetei sa n-o taie | a scris in ultimele 2 min |
| `ai` | detectia si modelele pe GPU (:8077, doar local) | `/health` |
| `db` | PostgreSQL cu pgvector (jurnal, amprente, vectori; doar pe 127.0.0.1) | `pg_isready` |

Toate sunt `restart: unless-stopped`, deci pornesc singure dupa un reboot; `web` si `record`
asteapta ca `go2rtc` si `db` sa fie sanatoase. Jurnalele fiecarui container se rotesc singure
(5 fisiere x 10 MB). Docker nu reporneste un container doar pentru ca a ramas „unhealthy” si nu
anunta caderea lui: daca vrei asta, pune pe gazda un supraveghetor (de exemplu `autoheal` sau un
timer systemd care urmareste `docker compose ps`). Din aplicatie, watchdog-ul din `web` anunta pe
Telegram/email camera cazuta sau revenita, NVR-ul cazut (daca e folosit) si discul aproape plin.
Configurarea instalarii sta in `.env` (pornit din `.env.example`, nu intra in git), iar camerele,
setarile si conturile in `data/`. Operarea de zi cu zi (actualizare, copii, mutare, porturi):
`docs/operare.md`.

## Navigare (tranzitie live <-> inregistrari)
**In overlay-ul HD** (click pe orice camera): sub player e bara de **time-shift** —
`⏪ 30s / 5min / 30min` sar instant in inregistrarea aceleiasi camere, `🔴 Live` te
readuce, iar **mini-timeline-ul zilei** (segmente verzi + puncte de evenimente + marcaj
"acum" rosu) permite click oriunde = redare din acel moment. `↗ Deschide in Inregistrari`
duce camera in tabul mare.
**Calitatea in HD** (selectorul din bara de jos, tinut minte pe dispozitiv) alege si fluxul, ca la
un NVR comercial: **Auto** porneste pe fluxul mic al camerei si trece pe HD cand acesta ruleaza
fluid (fluxul mic se opreste atunci); **Flux mic (camera)** = doar fluxul 2 al camerei, rapid si cu
putine date (bun pe date mobile); **HD 720p** / **HD nativ** = doar fluxul mare. Pe ecran e mereu un
singur flux. In Inregistrari exista doar fluxul mare, deci acolo „Flux mic” inseamna 720p.
**In tabul Inregistrari** (Etapa 2 din audit, 2026-10-23): timeline-ul se incarca singur la
schimbarea camerei sau a zilei; **zoom** 24h / 6h / 1h / 15 min (butoane, `+`/`−`, rotita pe
bara; Shift+rotita deruleaza; fereastra urmareste cursorul); **pauza** (Space/K), **cadru cu
cadru** (`,` `.`, pas de 1/25 s in buffer), sarituri instant in buffer-ul MSE (J/L, sageti,
Shift+sageti ±1 min) fara flux nou, viteze **½x / 1x / 2x / 4x / 8x** (`[` `]`; 4x si 8x
doar cu GPU, 8x masurat 0.995x realtime pe HEVC 2688x1520), **Link** copiaza adresa momentului
(`#pb/<cam>/<zi>/<sec>`), tragerea pe bara ofera direct „⬇ MP4" si „🔖 marcaj" pe interval.
**Un singur ecran „Evenimente"** (in loc de Incidente + Alarme + AI → Evenimente): sub-panourile
*De tratat* (triajul de incidente, cu badge pe tab), *Jurnal* (istoricul permanent, episoade,
CSV, clip/MP4/raport) si *Poze* (snapshot-urile cu filtre, cautarea semantica si intrebarile);
adresele `#ev/inc`, `#ev/jurnal`, `#ev/poze` (`#inc` si `#al` raman ca aliasuri). Setari →
Audit ramane separat: e istoricul modificarilor de configurare, nu evenimente.
Verdictele date pe Telegram (✓ / ✕ sub notificarile de detectie) trateaza si incidentul din *De tratat*
de la acel moment (episodul de prezenta, intrusul, fata necunoscuta de pe aceeasi camera): orice ✓ il
face confirmat, doar ✕ il fac fals, iar o decizie luata in triaj nu se suprascrie. *⋯ → 🎯 Precizie*
arata, pe 7/14/30 de zile, cat de des au avut dreptate incidentele, pe tip si pe camera (incidentele
fara verdict nu intra in procent).
Un „fals” sau „confirmat” dat in triaj invata si filtrul invatat (locurile unde detectorul greseste).
Verdictele unui cont **operator** schimba starea incidentului, dar intra in filtru abia dupa ce le
aproba adminul: filtrul *De aprobat* (vizibil doar adminului, cand are ce aproba) le arata, cu
„✓ aprobă” / „✕ respinge” pe fiecare sau pe toate. Altfel un operator ar putea face sistemul orb
intr-un loc al camerelor lui.
Adresa paginii spune mereu unde esti (`#live`, `#ev/...`, `#pb/...`, `#hd/<cam>`): un link
primit pe Telegram deschide direct momentul (cu `web_url` din Setari → Notificari,
notificarile primesc legatura), iar Inapoi pe telefon inchide overlay-ul HD.
`⏮ Eveniment` / `Eveniment ⏭` sar din eveniment in eveniment,
`⏪10s/1min` si `10s/1min⏩` fac sarituri fine, cursorul **avanseaza in timpul redarii**
(pozitia curenta e afisata), iar **lista laterala de evenimente** (cu miniaturi) se
evidentiaza sincron cu redarea; click pe o linie = salt acolo.
**Din tabul Alarme**: butonul `↗ Vezi in context` din viewerul de poze deschide playback-ul
exact la secunda evenimentului.
**📸 Screenshot**: buton in bara HD si in playback — salveaza cadrul curent ca JPG
(rezolutia nativa a stream-ului, indiferent de zoom-ul digital).
**🔎 Zoom digital**: rotita mouse-ului (sau pinch pe telefon) pe orice player — HD sau
playback; tragi cu mouse-ul/degetul ca sa te plimbi, dublu-click sau Escape = revenire.
Max 6×, imaginea nu poate fi trasa in afara cadrului. Distinct de **🔍+/−** (zoom
OPTIC, doar pe cele 6 camere cu lentila motorizata — acela schimba ce inregistreaza
camera, zoomul digital e doar afisare).

## Tabul 📷 Camere (administrare)
Registrul unic al camerelor (`data/cameras.json`) — **NVR-ul nu mai e necesar** pentru
functionare, ramane doar arhiva istorica (campul `nvr_channel`). Pentru fiecare camera:
- **redenumire**, link direct la interfata ei, model si canal NVR (daca a fost importata);
- **capabilitati hardware detectate automat** (microfon, difuzor, sirena, stroboscop,
  zoom optic, releu) — butoanele apar in UI doar unde exista hardware-ul;
- **mod de inregistrare**: continuu / la miscare / oprit. "La miscare" inregistreaza
  continuu si sterge apoi segmentele fara evenimente (±30s) — asa nu se pierde niciodata
  inceputul unui eveniment, spre deosebire de pornirea/oprirea ffmpeg;
- **calitate/spatiu**: codec (H.264/H.265), bitrate si fps, cu estimare GB/zi. Se scrie
  direct in camera (ISAPI) — noi inregistram exact ce trimite ea, fara recodare;
- **detectii in camera** (firmware): miscare, trecere linie, intruziune, intrare/iesire
  zona, schimbare scena — comutabile individual.

**Scanner de retea**: buton "🔍 Scaneaza reteaua" — dai un interval (ex. `192.168.1.0/24`)
si credentiale, iar sistemul gaseste camerele (porturi 80/8000/554 + identificare ISAPI:
model, serial, firmware), marcheaza pe cele deja adaugate si le importa in masa pe cele
bifate, cu sondarea completa a capabilitatilor.

## Spatiu (Setari -> 💾)
Sumar ocupare/spatiu liber + optiunea **re-encodare inregistrari vechi** (AV1/HEVC,
doar cu encoder hardware; RTX 2000 Ada are av1_nvenc, deci optiunea e disponibila,
cu decodare tot pe placa). Castigul cel mai mare vine insa din tabul Camere: codec
H.265, bitrate/fps
rezonabile si modul "la miscare" pe camerele linistite.

## Acces din afara casei (HTTPS, push)
HTTPS nu e in nvr-web (waitress nu face TLS): il termina **Traefik**-ul din
`docker-setup` (pv-stack), care are deja certificate Let's Encrypt prin DNS-01 Cloudflare.
Nume: `nvr.exemplu.ro`, A record spre IP-ul LAN (ca `mbus`), fara proxy Cloudflare. Un
fisier dinamic `nvr.yml` in `/docker-storage/pv-stack/traefik/config/dynamic/` cu doua
rute pe `Host(nvr.exemplu.ro)`: `/api/ws` si `/api/frame.jpeg` -> `http://172.20.0.1:8076`
(releul autentificat; pe HTTPS browserul cere fluxurile pe aceeasi origine, `GO2RTC =
location.origin` in app.js), restul -> `http://172.20.0.1:8079`; `certResolver: cloudflare`.
In nvr-web: antetele `X-Forwarded-*` sunt crezute DOAR de la localhost si retelele Docker
(`TRUSTED_PROXIES` in config.py daca proxy-ul sta in alta parte); pe cereri HTTPS se
trimite HSTS si cookie `Secure`; CSP permite `wss://<host>`. Releul inchide conexiunea
dupa fiecare cerere HTTP simpla (`Connection: close`), ca proxy-ul sa nu refoloseasca o
conexiune verificata pentru alt client. Accesul din internet propriu-zis ramane decizia
retelei (VPN/WireGuard pe router sau Cloudflare Tunnel) — aplicatia e pregatita.

**Notificari push** (Web Push, `app/push.py`, `/api/push/*`): fiecare utilizator isi
aboneaza telefonul din „Contul meu" (cere HTTPS sau localhost si permisiunea de
notificari; pe iPhone, PWA instalata pe ecranul de start). Nivel: doar critic / atentie+critic.
Orice eveniment jurnalizat cu severitate >= atentie (`rules._journal`) ajunge la abonatii
cu nivelul potrivit si cu acces la camera (restrictia pe camere a contului), cu legatura
`/#pb/<cam>/<zi>/<sec>` direct in redare (click pe notificare = sare la moment in fereastra
deschisa). Cheile VAPID se genereaza singure (`data/push_vapid.json`, 0600); abonamentele
stau in PostgreSQL (tabelul `push_abonamente`); un endpoint care raspunde 404/410 se
sterge singur. Setari -> Notificari arata (adminului) toate dispozitivele abonate.
Telegram ramane canalul de rezerva, nu depinde de niciun telefon.

## Operare: mod acasa/plecat/noapte, harta, pop-up la critic, panou I/O
- **Modul sistemului** (`app/mod.py`, `data/mod.json`): comutatorul 🏠 Acasa / 🔒 Plecat /
  🌙 Noapte din antet (admin si operator; viewerul doar il vede). Regulile pot fi valabile
  doar in anumite moduri (pasul 3, „Doar in modul"), schimbarea modului e declansator
  (`mod`, valoare = modul nou) si actiune („trece sistemul in modul…"). Se comuta din:
  antet, Telegram (`/acasa`, `/plecat`, `/noapte`, `/stare` — pornit din Setari →
  Notificari, „Accepta comenzi", doar din chat-ul configurat), MQTT (`nvr/mod/set`, iar
  starea e publicata retained pe `nvr/mod`), API cu jeton (`GET/POST /api/v1/mod`) sau
  o regula. „Noaptea automat" (Setari) trece acasa → noapte la `night_start` si inapoi la
  `night_end`; „plecat" se atinge automat doar din program sau după telefoane (mai jos). Orice schimbare intra in jurnal (eveniment
  `mod`) si in audit, cu cine si de unde.
  **„Plecat” după telefoane** (`app/prezenta.py`, oprit implicit): fiecare își înscrie telefonul din
  „Contul meu” → „Acesta e telefonul meu”, de pe telefon, pe Wi-Fi-ul casei. Administratorul pornește
  funcția din Setări. Când toate telefoanele lipsesc 15 minute (reglabil), modul trece pe „Plecat”; la
  primul întors revine la „Acasă” (sau la modul din program / noapte). Un mod ales de om între timp
  rămâne, iar cât casa e goală programul nu dezarmează. Limite: cine e acasă fără telefon înscris nu e
  văzut; dacă pică doar Wi-Fi-ul, telefoanele par plecate; adresele prin VPN nu se pot înscrie. Dacă
  telefoanele sunt în altă rețea decât serverul, scrie rețeaua lor în Setări.
  Modul schimbă și **gravitatea**: pe „Acasă”, un om necunoscut (episod, intrus la perimetru,
  față nerecunoscută) coboară o treaptă — ziua rămâne doar în jurnal, noaptea e „atenție”, nu
  „critic” —, pentru că pe camerele de sus nici cei din casă nu sunt recunoscuți. Pe „Plecat” și
  „Noapte” gravitatea e întreagă. Căderea, fața falsă, mașinile și camerele nu depind de mod.
  Modul se scrie în fiecare eveniment, deci triajul îl judecă după modul de atunci.
  Filtrul **„Acasă”** din triaj arată oamenii pe care doar modul i-a coborât sub „atenție”: pe
  „Plecat” ar fi fost incidente. Marchează-i acolo (și pe grupuri, „toate false”): un fals care se
  repetă pe același loc, cât stai acasă, intră în filtrul învățat înainte să sune când pleci.
- **Program & automatizare** (tab „Program", doar admin; `app/mod.py`, `data/mod_program.json`):
  un orar saptamanal de moduri (timeline). Pe fiecare zi pui schimbari „la ora X → modul Y";
  la ora fiecareia, sistemul comuta singur (inclusiv „plecat", daca il pui explicit), iar intre
  schimbari o comutare manuala ramane pana la urmatoarea. Firul de la fiecare minut aplica
  tranzitia doar o data si recupereaza dupa o repornire (nu reasserta peste o schimbare manuala).
  Cat timp programul e activ, inlocuieste fereastra unica „Noaptea automat"; cand e oprit, aceasta
  ramane ca rezerva. Tot aici: lista regulilor cu pornit/oprit pe loc si „ultima declansare"
  (API: `GET/POST /api/mod/program`, iar `/api/rules` arata acum si `ultima` per regula).
- **Harta** (tab „Harta", `app/harta.py`, `data/harta.json` + `data/harta/<plan>.png`):
  planul proprietatii (schita, captura din satelit; PNG/JPEG/WebP ≤ 8 MB) cu camerele
  asezate si conurile lor de vedere. Marcajele arata starea (verde = inregistreaza, gri =
  nu scrie, albastru = detectie, rosu pulsand = alarma; un incident critic face marcajul
  sa pulseze). Click pe o camera deschide un card langa ea, cu imaginea ei (improspatata la
  5 s), montajul si butoanele „Deschide HD” / „Inregistrari” — ca sa vezi daca ce filmeaza
  se potriveste cu locul si conul de pe plan; Esc sau click in afara il inchide. Admin →
  „Editeaza": plan nou, incarca imaginea, click pe o camera neasezata o pune in mijloc,
  trage-o la loc; in panoul lateral: imaginea camerei selectate, directia si deschiderea
  conului si, optional, inaltimea montajului (m) si inclinarea (grade sub orizontala; 0 =
  priveste drept inainte, 90 = drept in jos). Din ele panoul estimeaza ce portiune de sol
  vede camera (unghiul vertical e dedus din cel orizontal pentru un cadru 16:9 — o
  aproximare pentru verificarea montajului). Camp gol = necunoscut. **Scara planului**
  („Scara" in bara de editare): clic pe doua puncte ale unei distante cunoscute (gard,
  latura casei), apoi spui cati metri sunt; apare o bara de scara in colt. Cu scara pusa,
  camerele cu inaltime si inclinare nu mai au conul simbolic, ci zona de sol pe care o vad
  efectiv (conturul cadrului proiectat pe sol, cu pata oarba de sub camera, taiat la 60 m
  sau la orizont). O imagine noua de plan sterge scara; „Sterge scara" revine la conuri.
  **Limita proprietatii** („Limita"): colturile proprietatii, in ordine, si lungimile reale ale
  laturilor cunoscute (`limita` pe plan in `data/harta.json`). `app/plan_metrica.py` calculeaza
  din ele masura planului (`metrica` in `GET /api/harta`, derivata, nu stocata): intre doua
  puncte la (dx, dy) pixeli, d² = a·dx² + 2b·dx·dy + c·dy². Din 1–2 laturi rezulta o scara unica
  (izotrop); cu 3+ laturi pe directii diferite si abateri care nu sunt zgomot de masurare (RMS
  peste 3%, sau 5% cu exact 3 laturi, iar modelul pe directii le explica), scara se corecteaza pe
  directii (anizotrop; peste 3:1 se considera o lungime gresita). Unghiurile, perimetrul si
  suprafata se calculeaza in metri, deci sunt corecte si pe o schita deformata. Limita are
  prioritate fata de scara din doua clicuri; zona de sol, bara de scara si eroarea calibrarii
  folosesc aceeasi masura. `POST /api/harta {id, limita: {puncte, laturi} | null}`.
  **Calibrarea pe plan** („Calibreaza pe plan" in panoul camerei selectate): cadrul camerei
  si planul, alaturi; clic pe un punct de pe SOL in cadru (coltul aleii, baza stalpului de
  la poarta), apoi pe acelasi loc pe plan — 4..12 perechi, rasfirate, nu pe o linie.
  Punctele se pot trage; de la 4 perechi serverul calculeaza omografia (`app/omografie.py`,
  DLT normalizat, cele mai mici patrate peste 4 perechi), iar planul arata grila solului
  din cadru proiectata si eroarea fiecarei perechi (in metri cu scara; perechile proaste
  ies in rosu). Dupa salvare, harta arata **detectiile live ca puncte** (om = portocaliu,
  vehicul = albastru, estompat cand chenarul e mai vechi de 4 s), proiectate prin mijlocul
  laturii de jos a chenarului — locul unde obiectul atinge solul. Mutarea marcajului
  pastreaza calibrarea; o imagine noua de plan o sterge. API: `POST /api/harta {id, cam,
  calibrare: {perechi} | null}`, proba fara salvare `POST /api/harta/omografie`, punctele
  `GET /api/harta/<plan>/live` (filtrate pe camerele permise contului).
  Mai multe planuri (curte, parter, etaj) — selectorul apare
  cand sunt cel putin doua. Un cont restrans vede pe harta doar camerele lui.
- **Pop-up la critic** (bara Live): la un incident critic nou, dala camerei se mareste
  8 secunde si se aduce in ecran (ca „layout switch on event").
- **Panoul I/O** (butonul „I/O" din bara Live, admin si operator): sirena, stroboscop,
  releu si anunt vocal pentru toate camerele care le au, intr-un singur panou, cu textul
  anuntului scris o data sus.

## Analitica retroactiva: regiune, harta de caldura, time-lapse, masca
Toate din tabul Inregistrari (`app/analiza.py`, `app/routes_analiza.py`), pe camera si ziua alese:
- **Cauta pe regiune**: tragi un dreptunghi pe cadru si vezi toate detectiile zilei ale caror
  chenare l-au atins (lista in dreapta, puncte galbene pe timeline, click = reda). Chenarul
  normalizat (`chenar` = [x, y, w, h]) se ataseaza la emitere evenimentelor `detectie`
  (substream si regiune HD), `intrus` si `obiect` (ultimul chenar al track-ului) — deci
  cautarea acopera evenimentele de dupa 2026-10-23, nu si istoricul vechi.
- **Harta de caldura**: traseele oamenilor (`traseu` din episoade) adunate pe o grila 64x36
  peste cadru, pe ziua aleasa, 7 sau 30 de zile. **Pe planul hartii** (selectorul „Fara
  caldura / Azi / 7 zile / 30 zile" din bara hartii, cand planul are camere calibrate):
  picioarele oamenilor din episoadele camerelor calibrate, proiectate pe plan si adunate
  intr-o singura harta pentru toata proprietatea (`GET /api/harta/<plan>/heatmap?zile=`).
  Fiecare punct de traseu are, pe langa centrul chenarului, jumatatea inaltimii lui
  (`[x, y, jumatate]`); traseele mai vechi n-o au, deci nu au punct de sol si sunt doar
  numarate („puncte vechi fara punct de sol"), nu ghicite.
- **Time-lapse**: ziua intreaga intr-un minut (un cadru pe minut, 720p, MP4 descarcat), ca
  job in coada (o zi intreaga dureaza cateva minute: ~0,5 s per cadru, 4 in paralel).
  Cadrele se extrag prin seek din fiecare segment, in paralel — NU prin
  citirea intregii zile (zeci de GB de HEVC, chiar cu `-skip_frame nokey` ffmpeg tot le
  citeste; prima varianta mergea 10+ minute).
- **Masca de confidentialitate** (HD → butonul lacat, admin; `app/masca.py`, `mask` in
  cameras.json): dreptunghiuri innegrite pe live, HD, redare (orice viteza), clipuri,
  exporturi, fisa probatorie si time-lapse. Inregistrarea pe disc ramane intreaga. In go2rtc
  masca merge prin template-uri per camera (`m<id>`, `m<id>s2`...) generate de
  gen_go2rtc.py, pentru ca go2rtc refuza sursele cu spatii; substreamul unei camere mascate
  se transcodeaza pe NVENC (nu se mai copiaza), iar camera mascata se reda la rezolutie
  nativa (treapta 720/1080 nu i se aplica). Pozele de detectie pe HD raman nemascate
  (interne).

## Date care supravietuiesc: arhiva, copie nocturna criptata, lant de custodie
- **Nivel de arhiva** (Setari → Inregistrare, `arhiva_dir`; `record.py`): cand expira
  retentia obisnuita (`retention_days`), segmentele CU evenimente se MUTA pe al doilea
  disc in loc sa se stearga (copie + verificare SHA-256 fata de amprenta de la inchidere +
  stergere de pe primar); traiesc acolo `arhiva_zile` (implicit 180), cu garda de spatiu
  `arhiva_min_free_gb`. Garda de spatiu a discului principal muta si ea segmentele cu
  evenimente in arhiva in loc sa le stearga. `record._files()` vede ambele niveluri, deci
  redarea, exportul, acoperirea si time-lapse-ul nu stiu diferenta. Oprit cand directorul
  e gol. „Cu evenimente” inseamna ca exista poze salvate in dreptul segmentului; o zi necitibila
  sau cu pozele deja expirate e tratata ca „necunoscut” si se pastreaza ca eveniment. Daca arhiva nu
  raspunde sau verificarea copiei pica, segmentul ramane pe discul principal si pleaca o alerta.
  Sub presiune de spatiu se sterg intai segmentele fara evenimente, apoi cele cu evenimente care nu
  incap in arhiva, iar scurtarea retentiei se anunta. Intervalele protejate (probe, dosare) nu se
  sterg si nu se recodeaza niciodata. Exemplu: montezi al doilea disc la `/srv/arhiva`, pui calea in
  `ARHIVA_DIR` din `.env`, apoi verifici in Setari ca directorul exista si se poate scrie.
- **Copia nocturna criptata** (Setari → Unelte; `app/backup_nocturn.py`): zilnic la
  `backup_ora`, un tar.gz criptat pe bucăți de 8 MB (Fernet, cheia din `data/backup_key`, 0600; construit în flux, fără să țină copia în memorie) cu tot ce nu
  se poate reface: configuratia, conturile, regulile, incidentele, dosarele, modul, harta,
  jurnalul de evenimente si amprentele segmentelor (un snapshot PostgreSQL consistent), biblioteca
  de fete (persoane + embeddings, fara modelele descarcabile), audit, cheia de sesiune si
  cheile push, indexul cautarii vizuale (vectorii din PostgreSQL), modelul de detectie antrenat
  local (`data/yolo11n.pt`) cu etichetele lui si exemplele invatate ale „Invata scena”. NU intra:
  inregistrarile, pozele de alarma, rularile vechi de antrenare; pozele setului de antrenare doar
  cu „Include pozele setului de antrenare”. Pe o instalare cu 18 camere: ~3,5 GB, ~4 min, sub 250 MB
  de memorie. Local in `backup_dir` (implicit `data/backup`, ultimele `backup_pastreaza`),
  apoi in afara casei prin `backup_remote` (rsync la `user@host:/cale` cu cheia SSH a lui
  openvigil, sau un director montat); daca trimiterea pica, Telegram anunta. „Fa o copie
  acum" ruleaza ca job. **Cheia** se arata din Setari → Unelte si trebuie notata in alta parte —
  fara ea copia e inutila. **Refacerea** (fisierele si baza) e descrisa pas cu pas in
  `docs/operare.md` („Refacerea dintr-o copie”): copia se verifica integral, se despacheteaza separat,
  baza se incarca intr-o singura tranzactie verificata fata de manifest, abia apoi fisierele se pun la
  loc. Testul de restaurare ruleaza in pytest (`tests/test_backup_nocturn.py`).
- **Lant de custodie** (`app/lant.py`, tabelul `segmente` din PostgreSQL): nvr-record calculeaza SHA-256
  pentru fiecare segment la un minut dupa inchidere (cele mai noi primele, 30 pe minut,
  doar ultimele 6 ore ca restanta) si tine amprenta cu momentul calcularii. Fisa
  probatorie (`/api/export/report`) listeaza segmentele-sursa ale clipului cu hash-ul de la
  inchidere si daca sunt neatinse ACUM; `/api/segmente?channel&day` da lista,
  `/api/segmente/verifica?channel&nume` recalculeaza. Mutarea in arhiva se verifica prin
  aceeasi amprenta.

## Robustete si operare (lotul de dupa audit)
- **Spool pentru evenimentele AI**: cand nvr-web e oprit (restart dupa setari, deploy),
  nvr-ai pune evenimentele in `data/ai_spool.jsonl` si le livreaza in ordine la revenire
  (cu `moment_spool` in date). Nicio detectie nu se mai pierde in minutul de restart.
- **Fara modele locale in web cand nvr-ai e configurat**: cu `ai_service` pornit, nvr-web
  NU mai incarca YOLO/SigLIP/VLM/Face ID/LPR local daca nvr-ai nu raspunde (ar fi umplut
  VRAM-ul si le-ar fi doborat pe ambele); rutele raspund cu eroare pana revine nvr-ai.
- **Scrieri atomice peste tot** (`store.atomic_write_json/text`): detect.json, embeddings,
  plates/known.json, go2rtc.yaml, refacerea din backup, tăierea jurnalelor. **Lock** pe orice
  read-modify-write al registrului de camere (`EXT_LOCK`). **ID-uri monotone** de camera
  (`data/camera_ids.json`): o camera noua nu mosteneste id-ul (deci istoricul) uneia sterse.
- **Recorderul reporneste** cand se schimba conexiunea camerei (IP, port, user, parola,
  vendor), nu doar cand se schimba lista de camere.
- **Scoping pe camere intr-un singur loc** (`app/scoping.py`): id-ul in cale
  (`/api/cam/<id>`, `/api/thumb/<id>`, `/api/cameras/<id>`), `channel`/`cam`/`camera` in
  query sau in corpul JSON; un test parcurge toate rutele cu camera in cale.
- **Jetonul API doar in antet** (`X-Token`); `?token=` nu mai e acceptat (ajungea in loguri).
  Login-ul esuat nu mai tine firul un secunda (ramane limita de 8/15 min per IP).
- **`/healthz`** (fara autentificare): 200 cand go2rtc raspunde, jurnalul se citeste si
  inregistrarea scrie; altfel 503 cu detalii. **Watchdog systemd**: nvr-web si nvr-record
  sunt `Type=notify` cu `WatchdogSec` (180 s / 120 s) si trimit READY/WATCHDOG prin
  `app/sdnotify.py` (fara biblioteci) — un proces viu dar intepenit e repornit, nu lasat ore.

## Ce a mai ramas deschis dupa audit: loguri, mesaje, accesibilitate, criptare
- **Loguri cu niveluri** (`app/logare.py`): nvr-web, nvr-ai si nvr-record nu mai scriu cu
  `print`, ci prin `logging` (logger „nvr", pe stderr, preluat de jurnalul Docker). Textul
  mesajelor e neschimbat (eticheta `[record] ...` ramane), deci `docker compose logs web`
  se citeste la fel; in plus fiecare mesaj are nivel. `NVR_LOG_LEVEL=WARNING` in `.env`
  (aplicat cu `docker compose up -d`) arata doar problemele; `DEBUG` arata tot.
- **Mesajele serverului au diacritice**: erorile JSON (`error`, `mesaj`, `hint`, `motiv`),
  textele joburilor, notificarile si intrarile de audit sunt in romana corecta, ca
  interfata. Cheile JSON si valorile „de cod" (stari, tipuri) raman ASCII.
- **Accesibilitate**: toate campurile si listele din interfata au `aria-label`; bara de
  timp din Inregistrari si cea din HD sunt `role="slider"` cu `aria-valuenow`/`aria-valuetext`
  (ora curenta) si se pot focaliza din tastatura; punctele de pe bara (evenimente/detectii/
  reguli) au contrast suficient pe fundalul inchis.
- **Criptare la rest** (doar instalarea clasica; in varianta Docker criptarea se face la nivelul gazdei,
  cu LUKS sau fscrypt pe directorul `data/`, iar cardul din Setari si scripturile de mai jos — `scripts/criptare.sh`, `scripts/fscrypt_*.sh` — nu fac parte din acest repo)
  **: fscrypt pe tot `data/`, cu cheie-master si pornire automata**
  (2026-10-23, cu pasul intermediar „parola dupa reboot" inlocuit in aceeasi seara, dupa
  decizia: dupa o pana de curent totul trebuie sa revina singur). Nu in aplicatie: ffmpeg are
  nevoie de MP4-uri citibile, iar producatorii (Hikvision, Dahua, UniFi) nu cripteaza deloc
  sau tin cheia pe aparat. Cu fscrypt (ext4 `encrypt`, politica v2, AES-256-XTS) tot ce e in
  `data/` — inregistrari, poze, `cameras.json` cu parolele camerelor, `users.json`,
  datadir-ul PostgreSQL (`pg/`), fete, placute, `go2rtc.yaml` (mutat aici din `go2rtc/`) — e criptat
  transparent; procesele vad totul in clar cat timp cheia e in kernel.
  - **Cheia-master** `/etc/nvr/master.key` (root, 0600, 32 de octeti aleatori) e protectorul
    `nvr-auto`; `nvr-unlock.service` (oneshot, inainte de nvr-go2rtc/web/record/ai, care au
    drop-in `After=/Wants=`) deblocheaza `data/` la boot. **Cine ia discul cu tot cu masina
    citeste datele** (cheia e pe el): protectia e pentru copii/clone ale partitiei si pentru
    fisiere citite fara root, acelasi compromis ca la producatori. O copie a cheii pe un
    stick USB tinut in alta parte te scapa daca discul de sistem moare.
  - **Parola de rezerva** (protector cu parola, nu sta pe masina): deblocheaza manual cand
    cheia lipseste (`sudo fscrypt unlock data`), sau din banner-ul galben al interfetei. Se
    seteaza/inlocuieste din **Setari -> Sistem -> Criptare pe disc**, cu parola contului de
    admin (re-autentificare); cardul arata si starea: criptat, deblocat, cheie, unitate.
  - **Asistentul** `sudo scripts/criptare.sh` (interactiv: explica fiecare pas, intreaba,
    face) activeaza criptarea pe o instalare noua: fscrypt, feature-ul ext4, cheia,
    protectorul, mutarea lui `data/`, unitatile. Interfata ruleaza acelasi script prin sudo
    (`/usr/local/sbin/nvr-criptare`, copie root, singura comanda din
    `/etc/sudoers.d/nvr-criptare`) pentru `stare`, `parola`, `deblocheaza`. Activarea NU se
    face din interfata: muta chiar directorul din care ruleaza serverul.
  - **Daca deblocarea automata esueaza** (cheia lipsa, unitate stricata): nvr-record nu crapa
    (`record.blocat()` = creare de fisier da ENOKEY; anunta pe Telegram, READY + watchdog,
    porneste singur dupa deblocare), `/healthz` da 503 cu `blocat`, iar nvr-web porneste doar
    dupa deblocare (are nevoie de `users.json`): deblochezi prin SSH cu parola de rezerva.
  - **Migrarea**: `scripts/fscrypt_migrare.sh` (inregistrarile, camera cu camera, cu
    inregistrarea pornita) si `scripts/fscrypt_date.sh` (restul lui `data/`, 4-5 minute fara
    servicii; inregistrarile se muta prin redenumire, aceeasi politica). Hash-urile din
    lantul de custodie raman valabile.
- **Deconectarea e sigura** (`SESSION_REFRESH_EACH_REQUEST=False`): cookie-ul de sesiune se
  trimite doar cand sesiunea se schimba. Inainte, Flask il retrimitea la orice raspuns, iar un
  raspuns intarziat la o cerere pornita inainte de `/logout` reinstala sesiunea veche (gasit
  de testul de 2FA dupa ce banner-ul de deblocare a adaugat o cerere la incarcarea paginii).
  Expirarea de 30 de zile curge de la login, nu glisant.

## Interfata: polling pe tab, grila oprita sub HD, Esc, taste PTZ, telefon
- Starile de alarma/detectie (`/api/events`) se cer doar cand se vad (Live, Harta, HD) —
  nu si din Setari sau Evenimente. Sub overlay-ul HD, fluxurile din grila se opresc
  (`gridPause`) si repornesc la inchidere; HD-ul isi tine propriul substream dedesubt.
- **Esc** inchide HD-ul si orice overlay vizibil (masca, regiune, harta de caldura, zona,
  linii, adaugare camera, dosare, rezumat, clip, poza) dintr-un singur loc.
- **PTZ de la tastatura** in HD (admin/operator): sagetile rotesc, `+`/`-` (sau PageUp/
  PageDown) fac zoom, cu oprire la ridicarea tastei si opritorul de siguranta de 4 s —
  doar pe camerele care chiar se rotesc / au lentila motorizata.
- Toast-ul are `role=status`/`aria-live`; incidentele critice si erorile sunt `role=alert`.
- Pe ecrane tactile (`pointer: coarse`) butoanele de navigare, bara Live, controalele de
  redare si ale camerei au minimum 44 px.
- **Diacritice** in tot textul vizibil (pagina, mesaje, paginile de login); cheile de cod
  trimise serverului raman ASCII.
- **Interfata e in module ES adevarate**, pe ecrane, in `app/static/js/`: `00-core`
  (html``, toast, sesiunea, joburi, tabelele de etichete), `05-navigare`, `10-live`, `20-hd`,
  `25-harta`, `30-redare`, `40-evenimente`, `50-camere`, `60-setari`, `70-ai` si `state.js`.
  `app/static/app.js` e doar intrarea: importa modulele in ordine si porneste aplicatia
  (`loadCameras().then(routeHash)`). Reguli: nucleul nu importa din niciun ecran (se
  evalueaza primul, deci `$`, `html`, `ME` exista cand ecranele isi ruleaza codul de la
  incarcare); ecranele se pot importa incrucisat (legaturi vii: un `let` exportat se vede
  cu valoarea curenta); variabilele SCRISE din mai multe module stau in `state.js` ca
  `S.<nume>` (`S.cameras`, `S.currentView`, `S.pbExtra`, `S.pendingProba`, `S.popIgnora`),
  pentru ca ES nu lasa un modul sa atribuie un import. `scripts/module_check.py` (si
  `tests/test_module_check.py`) verifica importuri/exporturi, regula nucleului si sintaxa.
  Cand adaugi o functie folosita din alt ecran: o pui in `export { ... }` la finalul
  modulului si o imporți explicit.
- Nefacute, cu motiv: criptarea inregistrarilor pe disc (ar rupe concat/seek-ul ffmpeg si
  redarea directa; copia de siguranta e criptata, iar discul e in casa). (Rezolvata
  ulterior prin fscrypt.)

## Multi-vendor: drivere hik / onvif
Fiecare camera are `vendor` in registru (`hik` implicit, `onvif` pentru restul), iar tot ce
depinde de producator trece prin `app/drivers.py`: URL-urile RTSP (inregistrare, grila, HD,
verificarea de sanatate), poza la rezolutie mare (Face ID, confirmarea de intrus),
identificarea si ping-ul (watchdog), capabilitatile, PTZ + presetari, releul, ora si
evenimentele. `hik` deleaga la `camctl.py` (ISAPI, neschimbat); `onvif` foloseste
`app/onvif.py`, un client SOAP minimal (WS-Security UsernameToken, apoi HTTP Digest) fara
biblioteci noi: GetDeviceInformation, GetServices/GetCapabilities, GetProfiles +
GetStreamUri (profilul cel mai mare = main, urmatorul = sub), GetSnapshotUri, PTZ
ContinuousMove/Stop, presetari, relee (DeviceIO), ora. URL-urile aflate la adaugare se
tin in `onvif: {main, sub, poza, port}` pe camera.
Ce NU exista pe ONVIF (si interfata nu arata butoanele): sirena, stroboscop, difuzor
(two-way audio ISAPI), setarea calitatii fluxului, sincronizarea orei, proba de rotire,
evenimentele proprii (alertStream) — detectia AI pe flux acopera oricum. Adaugare: butonul
„Adauga camera" → „Alt producator (ONVIF)" + portul HTTP; scannerul identifica ONVIF cu
aceleasi credentiale si le importa cu `vendor: onvif`. Cu masca de confidentialitate si
restul functiilor de redare, o camera ONVIF se comporta identic (fluxul e tot RTSP).
Testat pe un server SOAP fals (`tests/test_onvif.py`); pe o camera reala, primul lucru de
verificat e ca GetStreamUri intoarce un RTSP accesibil de pe server.

## Login, zone de detectie, PWA, statistici
- **Login obligatoriu, cu conturi si roluri** (`data/users.json`, chmod 600, parole
  hash-uite): la prima pornire /setup creeaza contul de administrator. Rolul
  **viewer** vede doar Live/Inregistrari/Alarme pentru camerele sau grupurile alese
  (Setari -> Sistem -> Utilizatori); serverul ii refuza orice POST/DELETE (403), nu
  doar ascunde butoanele. Rolul **operator** (paznicul) vede la fel SI poate actiona
  live pe camerele lui — sirena, vorbit, stroboscop, releu, PTZ, pozitii (fara
  stergere) — dar nicio configurare: lista alba `OPERATOR_ACTIONS` din server.py. Protectii: CSRF pe toate modificarile (antet X-CSRF),
  cookie HttpOnly+SameSite, rate limiting la login (8 esecuri/15 min per IP),
  jurnalizarea login-urilor in audit.
  XSS: tot ce intra in innerHTML trece prin `html\`\`` (app.js), care scapa automat orice
  valoare interpolata; serverul trimite Content-Security-Policy (scripturi doar ale noastre,
  fluxuri doar prin releul :8076), X-Frame-Options, nosniff. API-ul /api/v1 ramane pe jetonul lui X-Token.
  go2rtc asculta doar pe localhost: fluxurile ajung in browser prin releul :8076 din
  nvr-web, care cere aceeasi sesiune (viewerii restransi vad doar camerele lor).
- **Contul meu** (click pe numele utilizatorului, sus; orice rol): autentificare in doi
  pasi, notificari push pe dispozitivul curent, deconectarea celorlalte dispozitive.
  - **2FA (TOTP)**: QR scanat in Google Authenticator/Aegis/1Password, confirmat cu un cod;
    8 coduri de recuperare de unica folosinta (aratate o singura data). La login, dupa
    parola, /login/2fa cere codul (5 minute, acelasi rate-limit). Codurile deja folosite
    se refuza (anti-replay). Adminul poate scoate 2FA de pe orice cont (Setari ->
    Utilizatori -> „scoate 2FA"). Implementare in `app/totp.py`, fara dependente.
  - **Sesiuni revocabile**: cookie-ul poarta versiunea contului (`sess_ver` in users.json);
    schimbarea parolei, „deconecteaza toate dispozitivele" sau „deconecteaza" din lista de
    conturi o incrementeaza si TOATE sesiunile vechi mor. Sesiunea tine 30 de zile de la
    ultima folosire. Pe HTTPS cookie-ul primeste `Secure` (per cerere, LAN-ul pe HTTP merge
    in continuare).
  - **Push**: vezi „Notificari push" mai jos.
- **Jurnalul de modificari** (Setari -> Audit) retine utilizatorul (nu IP-ul; IP-ul apare
  la hover) si, ca plasa de siguranta, orice POST/PUT/PATCH/DELETE reusit pe care ruta nu
  l-a auditat explicit („cerere POST /api/..." cu corpul, fara secrete). 20.000 de intrari.
- **Zone de detectie**: butonul ▣ (in bara HD a camerei) deschide editorul — desenezi
  poligonul pe un cadru live; doar detectiile cu centrul in zona conteaza. Zona hotărăște și
  **alarmele de intrus**: un om sau un vehicul confirmat după o alarmă de perimetru a camerei
  contează doar dacă *calcă* în zonă (mijlocul laturii de jos a chenarului: picioare, roți).
  Desenează curtea, nu și drumul de dincolo de gard, și mașinile care trec nu mai sunt intruși.
- **PWA**: pe telefon "Add to Home Screen" -> aplicatie standalone cu iconita.
- **Statistici**: mini-histograma pe ore in tabul Alarme (respecta filtrele active).
- **⛏ Extrage cadre din inregistrari** (Setari): 1 cadru/min din toate inregistrarile
  locale -> data/dataset, pentru antrenament.
Configurarea instalarii (NVR: IP/utilizator/parola, port web, inaltimea redarii etc.) sta in
`.env` (chmod 600, vezi `.env.example`). Dupa ce il schimbi: `docker compose up -d` — un simplu
`restart` nu citeste din nou `.env`.

## GPU (accelerare transcodare)
**Activ**: tot lantul video ruleaza pe GPU (RTX 2000 Ada: decode NVDEC + encode
h264_nvenc) — vezi `docker compose logs web | grep hwaccel` ("DA"). Fara placa,
sistemul cade automat pe CPU (libx264, redare accelerata limitata la 2x).
