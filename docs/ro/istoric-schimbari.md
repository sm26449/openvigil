# Schimbări (arhivă, până la 2.3.0)

Versiunile de după 2.3.0 sunt descrise doar în engleză, în [CHANGELOG.md](../../CHANGELOG.md).

Formatul urmează [Keep a Changelog](https://keepachangelog.com/) și
[Conventional Commits](https://www.conventionalcommits.org/).

## [2.3.0] — 2026-12-27

### Adăugat
- **Sănătatea hardware-ului gazdei.** OpenVigil citește acum din container erorile de memorie ECC,
  memoria pe care nucleul a scos-o din uz și temperaturile (procesor, NVMe, placă video), iar un
  timer pe gazdă scrie starea SMART a discurilor, inclusiv a celor din spatele unui controler RAID
  (`scripts/gazda_smart.py`). Le arată în Centrul de sănătate (cardul „Hardware”) și le anunță
  prin alerta nouă `nvr_gazda`: erori necorectabile imediat, erori corectate și memorie scoasă din
  uz la creștere (cel mult o dată pe zi), temperaturi peste prag 15 minute, fiecare înrăutățire
  SMART. O copie de siguranță reușită mai veche de 36 de ore deschide și ea o alertă. Un modul de
  memorie defect strânsese miliarde de erori corectate înainte să-l observe cineva.
- **Metrici pentru Prometheus.** `GET /metrics` dă istoricul pe care Centrul de sănătate nu-l are:
  camere, tura de urmărire, cititoare, modele AI, memoria plăcii video, hardware-ul gazdei și copia
  de siguranță. Oprit până se generează un jeton dedicat în Setări → Integrări (nu permite nimic
  altceva). Panou Grafana gata făcut în `docs/grafana/openvigil.json`.
- **Bancul de probă al urmăririi** (`scripts/banc.py`, `docs/banc.md`): clipuri reale tăiate din
  înregistrări, cu ce ar trebui să iasă (obiecte, treceri, episoade), rulate izolat prin exact codul de
  urmărire din producție; scor pe clipuri și comparație cu o rulare anterioară. Ecranul AI → „Banc de
  probă”: clipul cu liniile și sensul „intră” desenate peste el, câmpurile pentru ce s-a întâmplat de
  fapt, diferențele față de ultima rulare și butonul „Rulează bancul” (job).

- **Verificare înainte de export:** dacă din interval lipsește ceva, un dialog arată golurile, protecția,
  segmentele recomprimate și pe cele fără amprentă, și oferă doar bucățile continue; la fel la ZIP-ul
  unui dosar. Manifestul și fișa probatorie spun din ce segment vine fiecare parte a clipului.
- **Cadre pe secundă la urmărire, pe cameră** (fișa camerei): 2,5 (obișnuit), 5 sau 7,5, cu ritmul obținut
  de fapt scris dedesubt. Peste 2,5, potrivirea se face și pe chenare lărgite, ca mașinile rapide să fie
  numărate; celelalte camere încetinesc puțin. Pe bancul de probă: 72 din 87 de verificări exacte la
  4 cadre reale pe secundă, față de 52 la ritmul obișnuit.
- **Investigație pe interval comun:** la redarea mai multor camere, fiecare are banda ei de acoperire și
  toate merg pe același ceas. O cameră fără material spune până când lipsește și revine singură; adresa
  păstrează tot grupul. Din fișă, căutare sau hartă, „Înapoi” redeschide exact locul de unde ai plecat.
- **Raportul de tură:** „Cât ai lipsit” arată și golurile de înregistrare, camerele rămase fără analiză
  AI, evenimentele recuperate târziu și ultima copie de siguranță; fiecare duce la redare, la jurnalul
  filtrat sau la Setări. Îl vede și contul de vizualizare, doar pentru camerele lui.
- **Incidentele minore vechi se pot închide singure** (Setări → „Cum se grupează alarmele”; oprit implicit).
  Cele critice rămân mereu omului; ce s-a închis singur se poate redeschide și nu învață filtrul.
- **„Plecat” automat, după telefoane** (oprit implicit): fiecare își înscrie telefonul din „Contul meu”, iar
  când toate lipsesc din Wi-Fi 15 minute (reglabil) modul trece pe „Plecat” și revine la primul întors.
  Un mod ales de om rămâne, iar programul săptămânal nu dezarmează o casă goală.
- **Recunoașterea sunetelor, în probă** (oprită implicit): alarma unui detector de fum, după ritmul bipurilor, și
  geamul spart, cu un model local. Cât ține proba doar notează, cu sunetul alături, iar tu spui ce a fost
  adevărat. Spune și care camere anunță microfon, dar nu aud nimic.
- **Modul demo arată o casă, nu bare de test.** Cele patru camere demo filmează o casă desenată în 3D, în care un
  om vine acasă și trece o mașină; detecția chiar îi găsește. Camerele demo adăugate mai demult rămân cum erau.
- **Panoul camerei.** Lângă imaginea unei camere vezi ce s-a întâmplat de la ultima ta vizită, cu poze și cu
  trecerile apropiate strânse într-un singur rând, plus ce vede detecția acum și de ce ignoră ceva. Un clic
  duce la moment în înregistrare. Pe telefon e o foaie de jos, cu numărul noutăților pe buton. Tot de acolo dai
  verdictul „Adevărat” / „Fals” și vezi cum e setată camera.
- **Set de probă pentru detecție.** În AI → Adnotare marchezi cadre luate la întâmplare din înregistrări, iar
  `scripts/set_proba.py masoara` spune câte obiecte găsește modelul, câte îi scapă și câte inventează.
- **Lucruri fixe luate drept om.** Ce apare mereu în același loc (un brad împodobit, un stâlp) e arătat ca atare în
  panou; un „Fals” oprește anunțurile din chenarul acela, iar locul se poate scoate oricând.
- **Foc și fum în imagine, în probă** (oprit implicit): un detector propriu se uită la camerele urmărite la câteva
  secunde și notează, cu poză, ce vede de mai multe ori în același loc; dacă descrierile AI sunt pornite, modelul
  lor dă a doua părere. „Fals” ridică pragul în acel loc. Modelul se antrenează local, din imagini publice
  (`scripts/foc_antreneaza.py`).
- **Home Assistant prin MQTT** (oprit implicit): camerele apar singure acolo (om, vehicul, animal, conexiune),
  împreună cu modul acasă / plecat / noapte și numărul incidentelor netratate. Schimbarea modului prin MQTT
  se poate opri, iar o comandă veche reținută pe broker nu mai schimbă modul la reconectare.
- **Link de clip care expiră**: din redare sau din fișa unui eveniment, administratorul dă cuiva fără cont o
  copie de cel mult 10 minute, pentru o oră, o zi sau 7 zile. Pagina nu arată nimic altceva, linkul se poate
  retrage oricând, iar la expirare copia se șterge.
- **Explicația alertei:** fișa evenimentului arată modul de atunci, gravitatea, regulile pornite sau
  oprite (și de ce), verificarea AI, canalele încercate și dacă verdictul a ajuns în filtru sau
  așteaptă aprobarea. Istoricul se ține 30 de zile.
- **Notificări:** un Telegram căzut nu mai oprește emailul, iar jetonul botului nu mai apare în
  jurnalul serverului la o eroare de trimitere.
- **Simularea retenției:** Setări → Înregistrare arată, pe camere, ce ar rămâne, s-ar muta și s-ar
  șterge cu valorile din formular. Salvarea întreabă doar când schimbarea ar șterge ceva în plus, la
  fel și termenul propriu al unei camere sau trecerea ei pe „la mișcare”.
- **Starea copiei de siguranță** spune acum și „nicio copie după termen” sau „directorul nu e
  disponibil”, nu doar „veche” (alertă și metrica `backup_state`).
- **Căderi:** alerta spune dacă verificarea AI a confirmat, nu a fost disponibilă sau e dezactivată.

- **Placa video lucrează mai puțin degeaba.** Decupajele merg la model cu formă fixă: fiecare mărime nouă
  costa ~1 s de pregătire (acum ~25 ms), adică aproape orice căutare pe imaginea mărită. Camerele 4:3 și
  16:9 nu se mai completează unele după altele: tura de urmărire a 18 camere, 244 → 169 ms.

### Corectat
- **Calibrarea pe hartă** respingea („punctele nu dau o transformare validă”) orice cameră în al cărei cadru se vedea
  orizontul la o înclinare mică. Acum punctele de pe sol se acceptă, iar cerul rămâne în afara planului.
- **Ora din filigran era în avans** (exporturi MP4, fișa evenimentului, ZIP-ul dosarului), cu până la 17 secunde pe
  camerele cu cadre complete rare. Acum clipul cu filigran începe exact la secunda cerută. Pentru probe,
  exportă din nou clipurile vechi cu filigran.
- **Înregistrări cu evenimente șterse înainte de termen** pe camerele „la mișcare”: curățarea compara
  segmente vechi cu pozele din ultimele zile. Când evenimentele sau arhiva nu se pot citi, segmentele
  se păstrează. Orele țin cont de trecerea la ora de vară.
- **Dosare și probe:** intrarea din dosar și protecția materialului se scriu împreună sau deloc;
  materialul protejat nu mai poate fi recodat, iar raportul arată amprenta originalului și a copiei
  recodate. Dosarele cu material neprotejat sunt semnalate.
- **Urmărirea** pierdea al doilea obiect din cadru (contorul de identități se reseta la fiecare cadru).
- **Evenimente:** cele primite cât baza e oprită așteaptă pe disc și intră în jurnal o singură dată;
  un duplicat nu mai pleacă a doua oară prin MQTT sau webhook; regulile judecă după ora și modul din
  momentul producerii, iar sirena, releul și anunțul nu mai pornesc pentru evenimente vechi.
- **Un job anulat** înainte de pornire nu mai rulează.
- **Triaj:** severitatea recalculată intră în filtre, „Critice” arată toată coada, nu doar prima
  pagină; butoanele de grup spun câte incidente ating, arată până la trei cadre și se pot anula.
- **Redare:** la schimbarea camerei sau a zilei se golește tot ce ținea de cea veche; erorile apar ca
  erori, cu „Reîncearcă”; ora ține cont de goluri și de viteza reală; segmentul care trece de miezul
  nopții apare în ambele zile.
- **Live:** punctul e neutru până la primul cadru, starea apare și ca text, iar filtrarea nu mai
  repornește fluxurile. **Harta** fără plan se vede pe telefon și are „Creează primul plan”. Pe
  telefon, Setări și AI au un selector cu toate secțiunile.
- **Goluri ascunse la export:** un segment întrerupt era socotit întreg, deci filigranul putea arăta o
  oră greșită după el. Acum se măsoară durata lui reală.
- Codecul înregistrărilor se recitește după schimbarea lui din camera însăși.
- **Mașina parcată** nu mai e anunțată la fiecare mișcare din jurul ei: căutarea pe decupajul mărit
  întreabă acum registrul de parcări, inclusiv când mașina se vede doar pe jumătate sau fusese pierdută
  din vedere la amurg. O mașină mică ce trece prin spatele ei se anunță în continuare.
- **Plecări false din parcare:** o mașină tăiată de marginea cadrului, al cărei chenar își schimbă
  înălțimea, era „plecată” și „parcată” din nou de zeci de ori pe zi. Acum pleacă doar când nu mai
  acoperă locul.
- **Numerele de înmatriculare** se caută pe decupajul mașinii, nu pe tot cadrul micșorat, și pe până la
  patru cadre HD ale trecerii. Pe înregistrări reale, plăcuța e găsită la toate cele 42 de treceri
  probate, față de 4 înainte; citirea ei depinde în continuare de claritatea imaginii.
- **„Învață scena”** nu mai umple jurnalul cu ploaie, umbre, frunze și „nimic”: rămâne un exemplu pe loc
  la trei ore, restul se numără și apare în fișa camerei.

### Schimbat
- Webhook-urile și acțiunile regulilor trec prin cozi mărginite, nu printr-un fir per livrare.
- Memoria plăcii video din Centrul de sănătate se citește cu `nvidia-smi`, nu prin `torch`:
  serviciul `web` nu mai ține deschis un context CUDA (~90 MiB de VRAM) doar ca s-o afișeze.

## [2.2.1] — 2026-11-30

Pregătirea pentru mașini mai mici (6 nuclee, 32 GB): copia de noapte fără vârfuri de memorie,
refacerea completă dintr-o copie, servicii care se opresc în câteva secunde, lucrări grele care nu mai
fură procesorul urmăririi și semnale care arată din timp când ceva nu mai ține pasul.

### Notă de actualizare (instalări existente)
- **Compose nou:** serviciile primesc `cpu_shares` și `oom_score_adj` (ordinea la lipsă de memorie,
  cu valori negative pentru înregistrare și bază). Docker fără privilegii (rootless, LXC
  neprivilegiat) poate refuza valorile negative și nu pornește serviciile: pune
  `OOM_ADJ_INREGISTRARE=0` și `OOM_ADJ_DB=0` în `.env`. Plafoanele de memorie (`*_MEM`) sunt
  opționale, implicit fără plafon. La actualizare, toate serviciile se recreează (înregistrarea se
  oprește câteva secunde).
- **Formatul copiei de noapte e nou (v2).** Copiile vechi se refac în continuare cu versiunea nouă;
  o copie nouă **nu** se poate reface cu 2.2.0 sau mai vechi. Păstrează copiile vechi până ai o copie
  nouă refăcută cu succes. Copia folosește temporar spațiu în `DATA_DIR` (cât cel mai mare tabel al
  bazei; pe o instalare cu 18 camere, ~3 GB).
- **Alerta „urmărire lentă” pleacă de la o tură de 0,8 s** (înainte 1,2 s): o instalare care merge
  constant pe la 0,9 s o va primi după actualizare, fără să se fi stricat nimic.
- **Tipuri noi de alertă pentru serviciul extern:** `nvr_video_gpu` → `nvr_video_gpu_revenit`, plus
  episoadele `fara-cadre` și `cititoare` ale lui `nvr_urmarire_lenta` (`docs/alerte.md`). Fără
  șabloanele lor la serviciu, pleacă pe botul de rezervă.
- **Jurnalul lui `go2rtc` nu mai arată întreruperile de flux** (și maschează credențialele din
  adrese); ele se citesc acum din jurnalul lui `ai`: `[ai-read] camN: fluxul s-a intrerupt`.
- `web`, `ai` și `record` se opresc în câteva secunde la `docker compose stop` (înainte, ca
  procese PID 1, ignorau semnalul și erau omorâte după 25 s).

### Adăugat
- **Semnale în Centrul de sănătate** (cardul „Inteligență”): codarea video pe placă, tura de
  urmărire, camerele din care urmărirea nu primește imagine, fluxurile decodate prea încet, vectorii
  indexului vizual ale căror poze lipsesc. Cardul copiilor (Setări → Unelte) spune când o copie e în
  curs și avertizează când ultima copie bună e mai veche de 36 de ore.
- **Alerte noi:** codarea video pe placă (NVENC) căzută, după 3 probe picate la rând (`nvr_video_gpu`,
  închisă la revenire; `/healthz` arată `video_gpu`); o cameră din care urmărirea nu mai primește
  imagine deși răspunde (episodul `fara-cadre`); cititoarele de flux care decodează sub 90% din timpul
  real (episodul `cititoare`). `/health` din `ai` arată `cititoare_lente`, `fara_cadre`,
  `ritm_necunoscut`, `scena_aruncate`, `emit_coada` și ora ultimei reconcilieri semantice.
- **Jurnalul turelor lungi:** o tură de urmărire de peste 1 s se scrie în jurnalul lui `ai` cu timpul
  pe etape (cadre, așteptarea plăcii și cine o ținea, inferență, restul), numărul de cutii și
  încărcarea gazdei. Stare → AI are durata ciclului de detecție (`detect_ciclu`).
- **Copia conține și detectorul antrenat local** (`data/yolo11n.pt`, etichetele din
  `data/finetune`) și exemplele învățate ale „Învață scena”; pozele setului de antrenare, la cerere
  („Include pozele setului de antrenare”, Setări → Unelte).
- `scripts/restaureaza-backup.py --inlocuieste-cheia`; `scripts/semantic_migrate.py reconcile
  [--forteaza]`.
- Setări noi, opționale, în `.env` (secțiunea „Resurse” din `.env.example`, cu valorile pentru 32 GB):
  `WEB_MEM`, `AI_MEM`, `DB_MEM`, `RECORD_MEM`, `GO2RTC_MEM`; `AI_CPU`, `RECORD_CPU`, `GO2RTC_CPU`,
  `DB_CPU`, `WEB_CPU`; `OOM_ADJ_INREGISTRARE`, `OOM_ADJ_DB`; `OPENVIGIL_JOB_FIRE`;
  `PG_SHARED_BUFFERS`, `PG_EFFECTIVE_CACHE`, `PG_WORK_MEM`, `PG_MAINTENANCE_MEM`.

### Schimbat
- **Copia de noapte se construiește în flux, nu în memorie.** Arhiva întreagă stătea în RAM de
  trei ori (construită, copiată, criptată): pentru o copie de ~2,6 GB, ~20 GB în `web` la ora
  copiei — pe o mașină de 32 GB, destul ca sistemul să oprească un serviciu. Acum tar-ul trece
  direct prin criptare pe bucăți de 8 MB în fișier (sub 500 MB de memorie oricât de mare e copia,
  măsurat), iar tabelele bazei trec prin fișiere temporare din `DATA_DIR` (criptat dacă gazda îl
  criptează), nu din `/tmp`. Formatul v2: fiecare bucată poartă id-ul copiei, indexul și marcajul de
  final, deci o bucată lipsă, mutată, luată din altă copie sau o copie tăiată e refuzată înainte să
  se scrie ceva; manifestul se scrie atomic; copia scrisă iese din cache-ul de fișiere pe măsură ce
  se scrie. O eroare de scriere, o copie întreruptă (reluată automat o singură dată, cu alertă), două
  copii din procese diferite (lacăt pe fișier), un fișier șters sau o legătură ruptă cât rulează copia
  sunt tratate fără o copie „reușită” falsă și fără să oprească ce nu trebuie.
- **Codarea video pe placă (NVENC) se reverifică.** Proba se făcea o singură dată, la pornirea
  `web`: dacă driverul nu era gata sau cădea după un update, HD-ul, redarea și exporturile rămâneau
  pe procesor până la repornire. Acum se reia la 2 minute cât lipsește și la 30 cât merge; trecerea
  pe procesor cere 2 probe picate la rând. Exportul cu filigran sau mască decodează pe placă (măsurat:
  de ~7 ori mai puțin procesor, de 2 ori mai repede; filtrele rămân pe procesor, ieșirea `yuv420p` cu
  interval limitat), iar la o eroare a plăcii se reia o dată pe procesor.
- **Ordinea la lipsă de memorie.** Compose fixează ordinea (`oom_score_adj`): întâi `web`, apoi `ai`
  și baza, iar înregistrarea (`record`, `go2rtc`) ultima; lucrările grele (exporturi, antrenare) mor
  înaintea serviciului care le-a pornit (`choom` +500). Plafoane opționale pe serviciu; pentru 32 GB,
  doar pe `web` și `ai` (pe bază și pe înregistrare, plafonul ar strânge cache-ul de fișiere).
- **Lucrările grele cedează procesorul.** Între servicii decid ponderile din Compose (`cpu_shares`:
  urmărirea, înregistrarea și go2rtc de 3 ori înaintea lui `web`, unde rulează exporturile); în
  interiorul unui serviciu, exportul, clipurile, time-lapse-ul și antrenarea rulează cu `nice` și cu
  plafon de fire, iar extragerile de cadre ale time-lapse-urilor au un buget comun, cu un fir fiecare
  (`ionice` doar pe planificatoarele de disc care îl respectă, ex. bfq). Clasificarea „Învață scena”
  ține placa doar pe modelul comun cu urmărirea.
- **Antrenarea își face loc pe placă:** descarcă modelul de descriere (VLM, ~7 GB), care nu se mai
  încarcă până se termină, și refuză clar dacă tot nu sunt ~6 GB liberi.
- **Urmărirea nu mai depinde de un `web` lent.** Evenimentele din bucla de urmărire se trimiteau la
  `web` printr-un apel HTTP sincron (până la 5 s): un `web` ocupat oprea urmărirea pe toate camerele.
  Acum pleacă printr-o coadă cu fir propriu, în ordine; `web` oprit sau lent = spool pe disc, livrat
  în ordine, inclusiv după o repornire. `detect.json` se recitește doar când se schimbă (era de 45 de
  ori pe secundă).
- **Pornirile nu mai țin serviciile ocupate.** Curățarea pozelor de la pornirea `web` nu mai cere
  reconcilierea completă a indexului semantic; `record` pornește înregistrarea imediat, iar retenția
  rulează în paralel. Mărimea înregistrărilor din Setări → Sistem se refolosește un minut, iar lanțul
  de custodie citește doar amprentele din fereastra lui (nu ~97 000 la fiecare minut).
- **Redarea în grilă pe Auto vine la 720p**, nu la rezoluția camerei; un flux cerut fără treaptă și
  aceeași treaptă cerută explicit nu mai pornesc două transcodări.
- Face ID încarcă doar detecția și recunoașterea din `buffalo_l`; modelele care cad pe procesor
  respectă plafonul de fire `OPENVIGIL_AI_FIRE` în loc de 8 fire fixe.
- **Memoria PostgreSQL se reglează din `.env`**; `jit` oprit, WAL comprimat, `/dev/shm` de 512 MB
  pentru interogările paralele.

### Reparat
- **Refacerea dintr-o copie reface și baza de date.** `scripts/restaureaza-backup.py` doar despacheta
  arhiva (tabelele ar fi ajuns în `data/pg/`, peste directorul bazei) și pica oricum la pornire (nu
  găsea `config.py`). Acum verifică întâi că baza răspunde, verifică toată copia, o despachetează
  separat, creează schema, încarcă tabelele într-o singură tranzacție verificată față de manifest și
  abia apoi pune fișierele la loc, și peste montările separate din Compose; o eroare înainte de asta
  lasă instalarea neatinsă și fără directoare temporare. Cheia dată devine cheia instalării; procedura
  oprește și `go2rtc`, ca să-și regenereze configurația. Probat cap-coadă pe o instalare Compose goală
  cu o copie reală: toate tabelele, valori identice. Pașii: `docs/operare.md`.
- **Vectorii căutării vizuale nu se mai șterg în masă cât pozele lipsesc.** Reconcilierea de la
  pornirea lui `ai` ștergea din index orice vector a cărui poză lipsea; pe o mașină refăcută sau
  mutată, pornită înainte de copierea pozelor, asta însemna ~900 000 de vectori pierduți. Acum, dintr-o
  zi sau o cameră din care lipsesc aproape toate pozele (mai multe decât sunt, de la 200 în sus) nu se
  șterge nimic: vectorii rămân, `/health` din `ai` îi arată (`semantic_reconciliere.amanate`), iar după
  copierea pozelor se reconciliază singuri; o ștergere voită: `semantic_migrate.py reconcile --forteaza`.
- **`web`, `ai` și `record` se opresc în câteva secunde** (ca PID 1 ignorau SIGTERM și erau omorâte
  după 25 s). `record` oprește întâi ffmpeg-urile, ca segmentele în curs să se închidă curat; `ai` își
  trece coada de evenimente în spool.
- **Parolele camerelor nu mai ajung în jurnalul lui `go2rtc`.** go2rtc scria adresa sursei, cu
  utilizatorul și parola camerei, la întreruperile fluxurilor și la erorile surselor `ffmpeg:`.
  Jurnalul containerului trece acum printr-un filtru (`sed`) care le înlocuiește cu `***`, iar
  modulul `streams` scrie doar erorile; go2rtc rămâne PID 1.
- **Masca de confidențialitate fără placă video:** fără NVENC, HD-ul și redarea arătau imaginea
  nemascată, iar grila Live și urmărirea camerei mascate rămâneau fără imagine; acum toate au o
  variantă pe procesor (redarea până la 2×).
- „Fă o copie acum” apăsat cât rulează copia de noapte răspunde imediat „rulează deja”, în loc să
  aștepte și să mai facă o copie întreagă.

## [2.2.0] — 2026-11-28

**Highlights (English)** — Faster triage, a calmer and more accessible interface, a persistent
semantic search index, system alerts that are not forgotten, and a property map that shows
where things happen. **Where to find each feature and how to use it, with screenshots:**
[What's new in 2.2.0](https://github.com/sm26449/openvigil/blob/main/docs/en/whats-new-2.2.0.md)
· [Ce e nou în 2.2.0](https://github.com/sm26449/openvigil/blob/main/docs/ro/noutati-2.2.0.md).
- **Triage that scales.** Repeated incidents from the same camera are grouped into one card with
  "confirm all / all false"; every incident shows the nearest saved frame; on a phone you swipe
  right to confirm or left for a false alarm, with Undo. A "While you were away" card on Live
  summarises what happened since you last looked.
- **A learning filter you control.** A "false" or "confirmed" in triage teaches the camera's
  filter; operators' verdicts wait for an administrator's approval (*To approve*). A known face no
  longer clears a stranger next to it, a frozen or repeated frame no longer confirms a person, and
  a car seen by several cameras of the same *served area* is one incident, not one per camera.
- **Triage that tells the truth under load.** A server error says "could not be loaded" with Retry
  instead of "All quiet"; the incident list loads several times faster; the critical alarm names the camera,
  opens the incident and rings only for new criticals.
- **Choose the stream in HD**, like a commercial NVR: Auto, the camera's small stream (fast, little
  data), or HD 720p / native — only one stream on screen at a time.
- **Accessible and usable on every screen.** WCAG AA contrast, real tabs and landmarks, keyboard
  focus that never gets lost, 24 px minimum targets; the bottom navigation now also covers tablets
  and phones in landscape; multi-selects became checkboxes that work on touch screens.
- **Connect Telegram in three steps** — paste the bot token, send the bot a message, done; the chat
  ID is found automatically.
- **Semantic search in PostgreSQL (optional).** The index can move from per-day files to pgvector,
  with a persistent indexing queue, a "teach the search" workflow and binary backup of vectors.
- **System alerts through an external alert service (optional).** Camera/NVR down, disk full,
  recording stopped, failed backups and the daily summary can go to a service speaking
  `POST /v1/fire`, which owns SMS, rate limits and acknowledgement; the built-in bot stays as the
  fallback. A camera that is down now gets reminders (4, 8, 16, 32 min, 1–16 h, then daily) until
  it comes back, and recording problems are announced once instead of every two minutes.
- **A property map that knows where things are.** Click a camera on the plan to see its live
  image next to its view cone; set the mounting height and tilt, measure the plan's scale with
  two clicks or trace the property boundary with the side lengths you know (the scale is checked,
  and corrected per direction for a stretched sketch; angles and area come with it), and each
  camera draws the ground area it really sees. Calibrate a camera with 4+
  matching ground points and its detections appear live as dots on the plan, plus a heat map of
  where people walk across the whole property.
- **Know how often incidents are right.** Events → ⋯ → 🎯 Precision shows, over 7/14/30 days,
  confirmed, false and unjudged incidents per type and camera; Telegram ✓ / ✕ now count as triage.
- **Lighter on the machine.** The AI service runs with a fraction of the threads and stable memory,
  detection reuses the tracking result, and `go2rtc` no longer spawns an `ffmpeg` per frame.
- **Each large folder on the disk you choose** (`SNAPSHOTS_DIR`, `PG_DIR`, `SEMANTIC_DIR`, …),
  all optional; unset, everything stays in `DATA_DIR`.

### Notă de actualizare (instalări existente)
- Nu e nevoie de schimbări în Compose: baza folosește deja imaginea `pgvector/pgvector:pg16`, iar
  extensia `vector` se creează singură la pornire.
- Imaginea bazei e acum fixată pe digest (`pgvector/pgvector:pg16@sha256:484e…579f`), aceeași în
  Compose și în CI: o reconstruire a etichetei `pg16` nu mai schimbă baza pe sub instalare. Dacă
  aveai altă construcție de `pg16`, la actualizare se descarcă aceasta (tot PostgreSQL 16, datele
  rămân compatibile).
- Căutarea semantică rămâne pe fișierele pe zile (`data/semantic/*.npz`) până o muți explicit:
  `scripts/semantic_migrate.py` (prepare → import → verify → activate). Importul se reia la
  întrerupere, verifică fiecare vector, iar `export`/`rollback` te întorc la fișiere fără
  recalculare pe GPU. Detalii: `docs/semantic-search.md`.
- Dacă interfața e instalată ca aplicație pe telefon, închide-o complet o dată după actualizare.
- Harta de căldură pe plan folosește doar episoadele de după actualizare (traseele vechi nu au
  punctul de sol) și doar camerele calibrate pe plan: la început e goală, se umple în câteva zile.
- **Verdictele operatorilor** schimbă în continuare starea incidentului, dar intră în filtrul
  învățat doar după ce le aprobă un administrator (Evenimente → De tratat → *De aprobat*).
  Verdictele administratorilor intră direct, ca înainte.
- **Dublurile de parcare** (aceeași mașină văzută de mai multe camere) se comasează acum doar între
  camerele cu aceeași *Zona deservită* (panoul camerei → Detecție AI). Fără ea, fiecare cameră își
  păstrează incidentele: completează câmpul la camerele care văd aceleași locuri de parcare.
- Setări noi, opționale, în `.env` (secțiunea „Resurse” din `.env.example`): `OPENVIGIL_AI_FIRE`,
  `OPENVIGIL_AI_ARENE`, `GO2RTC_PROCS`. Valorile implicite se potrivesc și unui PC cu 4–6 nuclee.
- Dacă discul înregistrărilor și cel al datelor sunt diferite, fiecare primește acum alerta lui de
  spațiu: la prima pornire pot sosi două alerte în loc de una.

### Adăugat
- **Cât de des au dreptate incidentele.** Evenimente → ⋯ → 🎯 Precizie arată, pe 7, 14 sau 30 de zile,
  câte incidente au fost confirmate, câte false și câte n-au primit verdict, pe tip și pe cameră.
- **Verdictele de pe Telegram tratează și triajul.** ✓ / ✕ sub o notificare de detecție marchează
  acum și incidentul de la acel moment (episodul de prezență, intrusul, fața necunoscută de pe aceeași
  cameră): orice ✓ îl face confirmat, doar ✕ îl fac fals. O decizie luată în triaj nu se suprascrie.
  Verdictele din ultimele 30 de zile se aplică la pornire, deci raportul are date din prima zi.
- **Fiecare director mare pe discul ales.** Pe lângă înregistrări, arhivă și copii, acum și pozele de
  alarmă (`SNAPSHOTS_DIR`), exemplele și rulările de antrenare (`DATASET_DIR`, `FINETUNE_DIR`),
  „Învață scena” (`SCENA_DIR`), indexul căutării vizuale (`SEMANTIC_DIR`), fețele (`FACES_DIR`) și
  baza PostgreSQL (`PG_DIR`) pot sta fiecare pe alt disc, cu variabila lor din `.env`. Nesetate,
  totul rămâne în `DATA_DIR`, ca înainte. Lista, cu ce se potrivește pe discul mare și ce pe cel
  rapid: `.env.example` și `docs/operare.md`.

- **Triajul învață filtrul.** Un „fals” sau „confirmat” dat în triaj pe un episod sau un intrus intră
  acum în memoria filtrului învățat, ca ✕ / ✓ de sub notificările Telegram: locul vine din traseul
  episodului (sau, la intrus, din chenarul confirmării, păstrat acum în eveniment; pentru
  incidentele mai vechi, din cel mai apropiat cadru cu chenare), iar o răzgândire înlocuiește verdictul
  vechi. Filtrul se pornește din panoul camerei („Filtru învățat”) sau din recomandarea care apare
  când o cameră are multe incidente marcate false. Până acum se pornea doar din fișierul de
  configurare, iar verdictele din triaj nu-l hrăneau deloc.

- **Triajul „Acasă”.** Un filtru nou în triaj arată oamenii pe care doar modul „acasă” i-a coborât
  sub „atenție” (pe „plecat” ar fi incidente). Până acum ieșeau din triaj cât stăteai acasă, deci
  un fals repetat (un obiect fix luat drept om) nu putea fi marcat și nu ajungea în filtrul învățat
  — apoi suna la prima plecare.
- **Harta: imaginea camerei pe plan.** Clic pe o cameră deschide un card lângă ea (sub hartă
  pe telefon), cu imaginea ei reîmprospătată la 5 s, montajul și butoanele „Deschide HD” /
  „Înregistrări”; cardul se așază în partea opusă conului, ca să compari imaginea cu locul de
  pe plan. Esc sau clic în afară îl închide.
- **Harta, editare: miniatura și geometria montajului.** Panoul lateral arată imaginea camerei
  selectate, valorile glisoarelor și două câmpuri opționale: înălțimea (m) și înclinarea
  (° sub orizontală), salvate în `data/harta.json` (`inaltime`, `inclinare`; validate 0–50 m,
  0–90°). Din ele panoul estimează porțiunea de sol văzută.
- **Harta: scara planului și zona de sol văzută.** „Scara” din editare: două clicuri pe o
  distanță cunoscută + metrii reali (`scara` pe plan în `data/harta.json`, validată; o imagine
  nouă o șterge). Cu scara pusă, apare o bară de scară, iar camerele cu înălțime și înclinare
  își desenează zona de sol reală (conturul cadrului proiectat pe sol, cu pata oarbă de sub
  cameră, tăiat la 60 m / orizont) în locul conului simbolic. Cardul camerei ocolește desenul.
- **Harta: calibrarea camerelor pe plan (omografie) și detecțiile live ca puncte.** „Calibrează
  pe plan”: perechi de puncte de pe sol în cadru și pe plan (4–12), cu grila solului proiectată
  și eroarea fiecărei perechi în previzualizare; omografia o calculează serverul
  (`app/omografie.py`, DLT normalizat, validare: puncte răsfirate, niciun trio coliniar). Harta
  arată apoi omul / vehiculul în locul unde atinge solul (`GET /api/harta/<plan>/live`, la 2 s,
  doar cât e deschisă). Calibrarea rămâne la mutarea marcajului și se șterge la o imagine nouă.
- **Harta: limita proprietății și scara din laturile cunoscute.** „Limita” din editare: colțurile
  proprietății, în ordine, și lungimea reală a laturilor pe care le știi. `app/plan_metrica.py`
  calculează din ele măsura planului: o scară unică din 1–2 laturi, iar cu 3+ laturi pe direcții
  diferite, corectată pe direcții când planul e o schiță întinsă (doar când abaterile nu sunt
  zgomot de măsurare). Panoul arată fiecare latură pe plan, cu abaterea, unghiurile colțurilor,
  perimetrul, suprafața și avertismente. Zona de sol, bara de scară și eroarea calibrării folosesc
  aceeași măsură. Colțurile se trag; limita stă deasupra camerelor, ca să rămână apucabilă.
- **Harta: zona de sol a unei camere calibrate vine din calibrare** (conturul imaginii proiectat
  pe plan, tăiat la orizont / 60 m), nu din înălțimea și înclinarea estimate din ochi; panoul spune
  ce înclinare reiese din calibrare la înălțimea introdusă. În ecranul de calibrare, poziția
  camerei și zona estimată din montaj apar pe plan ca reper când alegi punctele.
- **Harta: harta de căldură pe plan.** Selectorul „Fără căldură / Azi / 7 zile / 30 zile” din bara
  hărții adună picioarele oamenilor din episoadele tuturor camerelor calibrate într-o singură
  hartă a proprietății (`GET /api/harta/<plan>/heatmap`). Punctele de traseu ale episoadelor
  noi rețin și jumătatea înălțimii chenarului (`[x, y, jumătate]`, compatibil cu cititorii
  vechi), de unde se calculează punctul de sol; traseele vechi doar se numără.
- **Alertele de sistem prin serviciul extern de alerte** (opțional, contractul `POST /v1/fire`): cameră sau
  NVR căzut/revenit, disc plin, înregistrare oprită/reluată, goluri și bucle de înregistrare,
  curățare și copie de siguranță eșuate, fluxuri lipsă, zgomot, acțiunea „notificare” a regulilor
  și rezumatul zilei pleacă ca tipuri `nvr_*`, cu episoade (`idempotency_key` + `resolved`) pentru
  stările care se închid singure. Serviciul decide canalele (SMS, Telegram, email), pauzele și
  confirmarea; botul propriu rămâne rezervă când serviciul nu răspunde sau nu cunoaște tipul.
  Intrușii confirmați (om) și persoanele necunoscute primesc o copie (`nvr_intrus` cu modul
  plecat/noapte, `nvr_intrus_acasa` altfel). Card nou în Setări → Notificări, cu test. Vezi
  `docs/alerte.md`.
- **Camera căzută nu mai e uitată:** prima alertă la cădere, apoi mementouri la 4, 8, 16, 32 de
  minute, 1, 2, 4, 8, 16 ore, 1 zi și apoi zilnic, până revine; la revenire „după cât timp”.
  Programul ține peste reporniri (`data/camere_cazute.json`), iar o cameră deja căzută la
  pornirea serverului e anunțată (înainte era trecută tăcut în starea offline).
- **Triaj pe grupuri:** 3+ incidente de pe aceeași cameră, de același tip, la cel mult 30 de
  minute unul de altul, devin un card cu „✓ confirmă toate”, „✕ fals toate” și „Arată toate”
  (`POST /api/incidents/stare-bloc`, aceeași regulă de vizibilitate pe camere ca la un incident;
  permis și paznicului). „Încarcă mai multe incidente” aduce până la 480.
- **Miniatură pe fiecare incident:** cadrul salvat cel mai apropiat de moment (la episod, din
  intervalul în care a stat omul); un clic deschide fișa.
- **Glisare în triaj pe telefon:** dreapta confirmă, stânga marchează alarmă falsă, cu „Anulează”.
- **„Cât ai lipsit”:** la întoarcere după peste 2 ore, un card pe Live cu incidentele grupate și
  poze, cine a venit (fețe și numere cunoscute) și camerele căzute (`GET /api/rezumat/absenta`).
- **Alegerea fluxului în HD:** Auto / Flux mic (camera) / HD 720p / HD nativ, cu un singur flux pe
  ecran; în Înregistrări, „Flux mic” înseamnă 720p.
- **„Conectează Telegram (pas cu pas)”:** jetonul se verifică, chat-ul se găsește singur după un
  mesaj trimis botului, salvarea trimite o probă (merge și când botul ascultă deja).
- **Căutare semantică în PostgreSQL (opțional):** vectori pgvector, coadă persistentă cu lease și
  reîncercări, import reluabil cu verificare integrală, export și revenire la fișiere fără GPU,
  backup binar al vectorilor cu restaurare tranzacțională.
- **„Învață căutarea”** din interfață: verdicte pe concept și imagine, exemple păstrate în
  PostgreSQL și în backup, navigare prin arhivă, recuperarea exemplelor confirmate sub prag.

### Securitate
Din auditul de cod și securitate al candidatului 2.2.0, pentru expunerea publică:
- **Releul de flux** dă browserului doar fluxurile publicate (live, HD, redare), după numele
  întreg: fluxul intern `cam<id>_main` (mainstream-ul brut, fără mască) nu mai e accesibil.
  Cine nu are voie să vorbească prin cameră (vizualizare) primește live-ul fără canal de vorbire.
- **Prin releu, nici administratorul nu mai ajunge la API-ul de administrare go2rtc**
  (configurația cu parolele camerelor, rescrierea ei, repornirea, lista surselor): doar fluxuri și
  cadre. Legătura „go2rtc” a dispărut din interfață; starea fluxurilor e în Sănătate.
- **Fluxurile deschise se închid** la revocarea sesiunii, ștergerea contului sau retragerea camerei
  (reverificare la 20 s), nu mai curg până le închide browserul.
- **2FA:** activarea cere parola contului, nu înlocuiește un factor deja activ și deconectează
  celelalte sesiuni; biletul dintre parolă și cod nu supraviețuiește unei revocări.
- **Jurnalul de audit** nu mai păstrează jetoane și chei (Telegram, serviciul de alerte, modelul de
  limbaj — orice câmp care arată a secret, la orice nivel) și e citibil doar de proprietar (0600).
- **Dosarele exportate** se descarcă doar dacă toate camerele din ZIP sunt încă permise contului.
- **Notificările push** pleacă doar spre serviciile de push ale browserelor (Google, Mozilla, Apple,
  Microsoft), nu spre o adresă oarecare (SSRF).
- **Instalarea nouă** generează o parolă aleatorie pentru PostgreSQL; `changeme` e semnalat la
  instalare și la pornire.
- **Imaginea planului** se deschide doar ca PNG/JPEG/WebP și se decodează integral înainte de
  salvare; un test se asigură că modulul FlashPix al Pillow rămâne inaccesibil (aviz
  GHSA-5x8w-8jj5-q52h, care cere `olefile`, absent din imagine).
- Acțiunile GitHub din CI și release sunt fixate pe SHA.

### Schimbat
- **Navigare:** pe tabletă (≤ 1100 px) și pe telefonul culcat (≤ 500 px înălțime) navigarea e în
  bara de jos cu „Mai mult”; un ecran nou se deschide de sus; nimic nu mai lărgește pagina pe
  telefon; telefonul culcat pliază uneltele ca videoul să aibă loc.
- **Controale unificate:** select-urile, câmpurile, butoanele și „Alege fișierul” au stilul temei;
  selecțiile multiple (Ctrl+clic) sunt bife; câmpurile numerice nu se mai întind pe toată lățimea;
  bara Live are un singur stil de comutator; modul activ își arată numele („🏠 Acasă”); taburile
  din Setări și AI stau pe un rând derulabil pe telefon.
- **Mai puțin zgomot vizual:** mișcarea simplă e portocalie (roșul rămâne pentru alarme reale);
  IP-ul a ieșit de pe dalele Live (adminul îl vede la trecerea cu mouse-ul și în Camere); numele
  camerei înlocuiește „cam N”; Poze se încarcă pe pagini de câte 60.
- **Termeni unici:** butonul din antet e „Sănătate” (Centrul de sănătate), jurnalul modificărilor
  din Setări e „Audit”.
- **Numere care se potrivesc:** insigna și „de tratat” arată același număr (cu „99+”); Redarea
  arată durata înregistrată și întreruperile; Mașini explică citirile mai vechi de 7 zile.
- `/api/incidents` calculează coada o singură dată pentru listă și numărătoare.

### Accesibilitate
- Contrast WCAG AA peste tot (`--link`, `--alarm-text`, insigna de incidente, nicio legătură pe
  albastrul implicit).
- Reper `<main>`, „Sari la conținut”, titlul ferestrei spune ecranul curent.
- Titlurile de pe carduri, bare și ferestre (HD, Setări, overlay-uri, contul meu, adăugarea unei
  camere) folosesc culoarea textului din temă, nu alb fix (UX-01).
- Roluri ARIA corecte: tab-uri reale cu săgeți și Home/End; linia de timp nu mai e un „slider” cu
  butoane în el; etichete pe zonele derulabile, căutare și bifele de cameră.
- Panoul camerei primește focusul, se închide cu Esc și întoarce focusul pe rând.
- Ținte de minimum 24 px (32 px pe ecrane tactile), text de minimum 12 px, `color-scheme` închis
  pentru controalele native și contur de focus în modul „contrast ridicat” din Windows.

### Reparat
- **Triajul nu mai declară „Liniște” când serverul nu răspunde.** O eroare a listei de incidente
  arăta „0 de tratat · Niciun incident de tratat. Liniște.”, exact ca o coadă goală. Acum spune că
  incidentele nu s-au putut încărca, cu *Reîncearcă*; la reîmprospătarea automată păstrează lista
  văzută, cu ora ei. Insigna nu mai dispare la eroare, iar la revenire același incident critic nu
  mai sună a doua oară. La fel harta: o eroare nu mai apare ca „niciun plan”.
- **Detecția nu mai rulează modelul a doua oară pe aceleași cadre.** Urmărirea și detecția rulau
  același model pe același flux al fiecărei camere, separat; acum detecția ia rezultatul ultimei
  ture de urmărire (același model, aceleași clase și praguri — decizia de alarmă e aceeași) și
  inferează singură doar camerele fără rezultat proaspăt (măsurat: 95% din cadre refolosite).
- **`go2rtc` nu mai pornește un `ffmpeg` pentru fiecare cadru al detecției.** Detecția cerea o
  captură JPEG la 1,5 s pe cameră, iar `go2rtc` pornea pentru fiecare un proces nou (~9 pe
  secundă): ~2 nuclee consumate de `go2rtc`, aproape tot în nucleul sistemului. Cadrul vine acum
  direct de la cititorul de urmărire, deja decodat (măsurat: `go2rtc` de la ~2,4 la ~0,5 nuclee).
- **Memoria serviciului AI nu mai crește în timp.** Bufferele cadrelor eliberate rămâneau în
  memoria procesului (de la ~4 la 17 GB în câteva ore); acum se întorc sistemului.
- **Serviciul AI folosește mult mai puține resurse.** Fiecare flux de cameră deschis pentru
  urmărire pornea ~71 de fire de decodare, fiecare sesiune ONNX (Face ID, numere) câte un fond cât
  numărul de nuclee, iar bibliotecile de calcul la fel: pe o stație cu 56 de nuclee, ~1900 de fire.
  Acum decodoarele au 2 fire, iar restul fondurilor 4 (`OPENVIGIL_AI_FIRE`). Cadrele se convertesc
  în imagine doar cât e nevoie (cel mult 10/s, în loc de toate cele 25/s ale camerei). Memoria nu
  mai crește în timp din cauza fragmentării alocatorului (`OPENVIGIL_AI_ARENE`). `go2rtc` rulează
  pe 4 nuclee (`GO2RTC_PROCS`).
- **Căutarea semantică nu mai încetinește urmărirea la fiecare 5 minute.** Reconcilierea indexului
  persistent recitea tot indexul (~900 000 de rânduri), făcea `stat` pe fiecare poză și parcurgea
  toate evenimentele scenei la fiecare 5 minute: ~2 minute de lucru în care tura de urmărire se
  dubla (până la 2,6 s). Acum la 5 minute se verifică doar azi și ieri, iar reconcilierea completă
  rulează la pornire și o dată la 6 ore, cu pauze care lasă urmărirea să meargă.
- **Lista de incidente e de câteva ori mai rapidă.** Indexul pozelor pe zi se golea complet când
  incidentele netratate acopereau peste 8 zile, deci se refăcea la fiecare cerere, iar setările se
  reciteau de pe disc de trei ori pe eveniment. Interfața face o singură cerere odată (lista „de
  tratat” ține și insigna), iar un răspuns întârziat nu mai suprascrie unul nou.
- **Alarma critică spune camera** și are butonul *Vezi incidentul*, care deschide fișa. Sună doar
  pentru criticele apărute după deschiderea aplicației (cele deja netratate le arată insigna), cu
  data când nu e de azi; după ce dispare nu mai prinde atingeri, iar o atingere pe ea o închide.
- **Mesajele apar și peste ferestre:** cu fișa deschisă, o eroare se vede în fișă, nu sub voal.
  Erorile stau 6 s; la validare, focusul merge pe câmpul greșit. O cerere de incidente agățată
  expiră după 20 s și apare ca „indisponibil”, în loc să oprească sondarea fără semn.
- **„N de tratat” spune de când:** când coada depășește fereastra de 800 de incidente, numărul
  arată de la ce dată e calculat.
- **Erorile nu mai deschid ferestre `alert()` ale browserului:** apar ca mesaje în aplicație.
- **Redare pe telefonul culcat:** imaginea ocupa o bandă de ~55 px sub bare. Acum comenzile stau pe
  un singur rând, imaginea în stânga cât permite ecranul, transportul și linia de timp în dreapta.
- **Lista de camere pe telefon:** lângă miniatură, numele (cel mult două rânduri) și modul de
  înregistrare sus, starea înregistrării pe tot rândul de dedesubt; rândurile sunt mult mai scunde
  (mai multe camere pe ecran); adresa și modelul rămân în panoul camerei.
- **Legăturile directe respectă rolul:** o legătură de administrare (Setări, AI, Camere) deschisă de
  un operator sau vizualizator duce la Live, cu explicație, în loc de formulare goale; o legătură de
  redare către o cameră nevăzută de cont spune de ce nu s-a deschis.
- **Înapoi revine la ecranul anterior** (și în aplicația instalată): schimbările de ecran intră în
  istoric, poziția în redare și filtrele nu.
- **Fișa incidentului:** verdictul primul, apoi *Următorul* (incidentul netratat de după), o singură
  acțiune principală de vizionare, probele și restul în meniul *Probe și altele*; fișa deschisă din
  triaj arată poza; *Tipărește* scoate doar camera, ora, imaginea și verdictul.
- **Calibrarea și limita proprietății merg și de la tastatură:** țintă mutată cu săgețile, Enter /
  Spațiu pune punctul, lista perechilor (alegi una și o muți, sau o ștergi).
- **Pagina publică de verificare** spune exact ce lipsește când nu alegi nici fișier, nici amprentă.
- **Finisaje după a doua trecere a auditului:** *Următorul* din fișă trece și prin grupuri și spune
  când lista s-a terminat; meniul fișei se închide la clic în afară și la Escape; Înapoi închide
  fișa. `#hd/…` către o cameră nevăzută și `#program` pentru non-admini spun de ce nu s-au deschis.
  Calibrarea: lista perechilor se poate parcurge cu Tab, Escape întâi deselectează, iar închiderea
  cu puncte nesalvate cere confirmare; la limita proprietății focusul trece singur pe pasul următor.
  Redare culcat: *Unelte* se deschide peste imagine, iar cu *+ camere* imaginea încape în ecran
  (grila de mai multe camere se derulează în player). Pe
  telefon, numele foarte lungi din lista de camere se opresc la două rânduri.
- **Un singur set de culori, umbre și înălțimi în interfață.** Textul pe butoane și peste video,
  fundalul video, voalurile de sub ferestre (5 nuanțe → 2), umbrele (3 roluri) și înălțimile
  controalelor (24 / 32 / 36 / 44 px) vin din variabile; dispar patru variabile folosite fără să fi
  fost definite (roșul critic avea două nuanțe). Pe telefonul culcat, alarma critică apare sus în
  dreapta, nu peste linia de timp, și se închide la o atingere.
- **Aprobarea propunerilor:** butoanele de lot spun câte aprobă („toate cele 5”, „primele 120 din
  300”) și lipsesc când e o singură propunere; butoanele se blochează cât cererea e în zbor, iar o
  aprobare neconfirmată rămâne pe loc, cu mesajul lângă ea. Butoanele de verdict au 44 px pe ecranele
  tactile. Câmpul *Zona deservită* arată lângă el dacă e nesalvat, se salvează sau s-a salvat.
- **Verdictele operatorului intră în filtrul învățat doar cu aprobarea adminului.** Triajul învăța
  filtrul din orice cont cu drept de triaj, deci un operator putea face sistemul orb într-un loc al
  camerelor lui. Acum verdictul lui schimbă starea incidentului, iar adminul îl aprobă sau îl
  respinge din filtrul nou *De aprobat* al triajului.
- **O față cunoscută nu mai disculpă un străin.** La o alarmă de perimetru, o față din familie
  recunoscută oriunde în cadru anula alarma, chiar dacă necunoscutul din zonă era altcineva. Acum
  fiecare om din zonă trebuie să aibă fața lui recunoscută; altfel e intrus.
  O față acoperă un singur om: cu doi oameni suprapuși, fața unuia nu-l mai acoperă și pe celălalt.
- **Aceeași captură nu mai confirmă un om.** Cât fluxul unei camere era lent, același cadru ajungea
  în urmărire la fiecare tură și o singură observație devenea om „confirmat”. Acum fiecare captură
  se folosește o singură dată.
- **Învățarea din triaj nu mai pierde decizii.** O eroare (baza de date indisponibilă) sau o oprire
  a serverului pierdea deciziile încă neînvățate, inclusiv o anulare care ridica o suprimare. Acum
  deciziile stau pe disc până intră în filtru și se reiau singure. Adminul aprobă exact verdictul
  pe care îl vede: dacă operatorul îl schimbă între timp, aprobarea veche e refuzată. În *De
  aprobat* apar doar incidentele din care filtrul învață (episoade și intruși).
- **Discurile separate au fiecare alerta lor.** Cu înregistrările și datele pe discuri diferite,
  revenirea unuia închidea alerta celuilalt, încă plin.
- **Alertele de blocaj ale urmăririi și ale „Învață scena” sunt mai exacte:** fără alarmă falsă la
  pornire, cât se încarcă modelul, sau după o repornire a serviciului AI; un job de scenă agățat și
  erorile repetate se văd și ele.
- **O zonă de detecție veche, fără suprafață, nu mai taie toate alarmele camerei**: e ignorată
  (contează tot cadrul) și apare în jurnalul serviciului, ca să fie redesenată.
- **Zona de detecție se validează la salvare.** O zonă fără suprafață (colțuri pe aceeași linie,
  același punct, colțuri în afara imaginii) se salva și apoi tăia toți intrușii camerei.
- **Triajul „Acasă” tratează și grupurile** („toate false” dădea „nu există”).
- **Dublurile de parcare rămân dubluri** și când triajul, rezumatul sau „Cât ai lipsit” recalculează
  severitatea (redeveneau incidente).
- **Verdictele de pe Telegram își găsesc incidentul și pe o cameră agitată** (se căutau printre
  ultimele 200 de evenimente brute, nu printre incidentele de om).
- **Învățarea din triaj păstrează ordinea deciziilor.** „Fals” urmat repede de „Anulează” putea
  ajunge în filtru invers: triajul arăta „nou”, filtrul tăia în continuare locul. Un singur fir învață
  acum în ordine și reface filtrul o dată pe cameră pentru un lot de decizii.
- **Urmărirea blocată nu mai pare sănătoasă.** Starea AI arăta ultima durată bună a unei ture chiar
  când bucla stătea; acum se vede și de cât timp n-a mai terminat o tură, iar alerta pleacă și pentru
  blocaj. „Învață scena” blocată are alerta ei (`nvr_scena_blocata`).
- **Un cadru înghețat nu mai „confirmă” un om.** Când fluxul unei camere se oprea fără să se închidă,
  același cadru era analizat la fiecare tură și o singură observație devenea episod.
- **„Învață scena” nu mai decupează alt moment.** Cu coada plină, cadrul HD cerut la clasificare era
  de la alt moment decât cel în care s-a văzut obiectul; un obiect dispărut între timp nu se mai
  clasifică.
- **Bucla de urmărire căzută își oprește firele**, în loc să lase cititoarele de flux în viață lângă
  bucla nouă.
- **Supravegherea camerelor nu mai moare dintr-o configurare ilizibilă**, iar un fir de supraveghere
  oprit face serviciul „unhealthy” (îl vede paznicul gazdei).
- **Fiecare disc folosit e verificat**, nu doar cel al datelor: un disc separat pentru poze, scenă sau
  index are alerta lui.
- **Securitate: o sesiune fără jeton CSRF nu mai trece de verificare.** Garda compara antetul cu
  jetonul sesiunii, iar două valori goale erau egale. Azi orice autentificare pune jetonul, deci nu
  era exploatabil, dar protecția nu mai depinde de asta.
- **Filtrul învățat ține cont de ora detecției, nu de ora verdictului.** Un ✕ dat dimineața pe o
  alarmă falsă de noapte intra în memoria de zi și nu ajuta noaptea.
- **Telefonul culcat (iPhone):** antetul, bara de jos, vizualizarea HD, foaia „Mai mult” și ferestrele
  pe tot ecranul nu mai intră sub notch / Dynamic Island când telefonul e ținut orizontal, nici în
  aplicația instalată pe ecranul de start, nici în Safari. Pe desktop și în picioare nu se schimbă nimic.
- **O cameră căzută nu mai umple jurnalul.** Înregistrarea reîncerca la 10 s, la nesfârșit, pe
  fiecare sursă (iar go2rtc forma și el camera la fiecare încercare): o singură cameră scoasă din
  rețea făcea 85% din jurnalul înregistrării. Acum, după fiecare tură de încercări picate, pauza se
  dublează (până la 5 minute), cu o singură linie în jurnal. O verificare tăcută a portului camerei,
  la 10 s, încheie pauza imediat ce camera răspunde din nou, deci reluarea nu așteaptă pauza întreagă.
  Alerta „înregistrarea pică în buclă” rămâne neschimbată.
- **Episoade false de la urmăritorul de obiecte.** Filtrul învățat din verdictele tale (locurile
  unde un „om” s-a dovedit fals, pe cameră și zi/noapte) se aplica doar detecției; urmăritorul îl
  ocolea și făcea episoade „a zăbovit pe loc” noaptea, pe ploaie (pe o cameră: 253 de incidente
  false în patru nopți). Acum un om urmărit care stă nemișcat într-un astfel de loc nu intră în
  episod; dacă se mișcă, e om de atunci încolo. Doar pe camerele cu filtrul pornit.
- **Urmărirea obiectelor nu mai e frânată de „Învață scena”.** Clasificarea candidaților scenei
  cerea cadrul HD de la go2rtc (uneori secunde) chiar în bucla care urmărește toate camerele:
  bucla ajunsese la o tură la ~1,5 s în loc de ~0,4 s, iar oamenii care traversau cadrul nu mai
  deveneau obiecte urmărite (fără episoade, traseu sau re-ID). Clasificarea rulează acum pe un fir
  separat, cu coadă limitată. În plus, un obiect e confirmat și după timp (3 cadre pe 2,4 s), nu
  doar după 6 cadre, ca urmărirea să țină și când sistemul e încărcat.
- **Urmărirea lentă se anunță.** Dacă o tură a urmăririi durează peste 1,2 s cinci minute la rând,
  pleacă o alertă de sistem (`nvr_urmarire_lenta`, apoi `nvr_urmarire_revenita`); cadența se vede
  și în Stare → AI („Ture urmărire”).
- **O mașină pe drumul de dincolo de gard nu mai e „intrus”.** Confirmarea unei alarme de perimetru
  ține cont acum de zona de detecție a camerei: contează doar omul sau vehiculul care *calcă* în
  zonă (mijlocul laturii de jos a chenarului). Până acum, dacă zona setată în cameră acoperea tot
  cadrul, orice mașină care trecea pe drum devenea intrus. Fără zonă desenată, nu se schimbă nimic.
- **O mașină văzută de mai multe camere nu mai dă câte un incident pe fiecare.** Camerele care văd
  aceleași locuri se pun în același grup din panoul camerei („Zona deservită”). Aceeași sosire
  sau plecare anunțată de altă cameră din grup în cel mult 5 minute de prima e consemnată ca
  dublură („… — aceeași cu cea de pe Camera X”, fără incident); incidentul rămâne pe prima cameră.
  Pe o curte văzută din cinci unghiuri, o plecare reală dădea cinci incidente. Fără grup, fiecare
  cameră își are incidentele ei: două plecări reale din locuri diferite nu se comasează.
- **Instalare nouă: directoarele montate separat erau ale lui root.** Docker crea singur
  directoarele lipsă (de exemplu `data/recordings`) ca root, iar aplicația nu putea scrie în ele.
  `install.sh` le creează acum ale utilizatorului din `.env`, iar la pornire un director pe care
  aplicația nu-l poate scrie apare ca avertisment, cu numele variabilei.
- Pregătirea setului de antrenare copiază imaginile când exemplele și rulările stau pe discuri
  diferite (legătura fixă nu trece granița).
- **Incidente false la amurg:** o mașină parcată pe care camera nu o mai vede (trecerea pe infraroșu,
  întuneric) nu mai apare ca „plecată”. Înainte de orice plecare, locul ei se verifică pe cadrul HD
  de acum (decupat, mărit, prin detector): dacă e tot acolo, parcarea continuă fără niciun eveniment;
  dacă lipsește de două ori la rând pe o imagine clară de zi, plecarea e confirmată („plecată între
  23:40 și 07:31, verificat pe imagine”); noaptea, pe infraroșu, unde imaginea nu lămurește, pierderea
  e doar consemnată („plecare neconfirmată”) și locul se reverifică la 10 minute, până se luminează.
  Dacă reapare pe același loc, parcarea continuă, fără un nou „a parcat”. Când detectorul nu o mai
  găsește, locul se compară și cu cadrul înregistrat când mașina era sigur acolo: dacă arată la fel
  (soarele în obiectiv, ceață), răspunsul e „nesigur”, nu „plecată”; nota „nu se mai vede” se scrie
  o singură dată pe parcare.
  Alarmele de sabotaj și de schimbare a scenei date de trecerea pe infraroșu se judecă după apusul și
  răsăritul din ziua lor (calculate din locația din Setări, fără internet), nu după orele de noapte;
  gravitatea unui om la perimetru rămâne pe orele de noapte din Setări. Textul parcărilor apare în
  limba interfeței, cu diacritice și cu durata în ore și minute.
- **Prea multe incidente pe „Acasă”:** omul necunoscut (episod, intrus la perimetru, față
  nerecunoscută) coboară o treaptă cât sistemul e pe „Acasă”: ziua rămâne în jurnal, noaptea e
  „atenție”, nu „critic”. Pe camerele de sus nici cei din casă nu sunt recunoscuți, așa că venirile
  acasă la 22–23 deveneau alarme critice. Pe „Plecat” și „Noapte” nu se schimbă nimic. Modul se
  scrie în fiecare eveniment; cele vechi îl iau pe cel activ atunci, dacă se știe.
- **Triaj:** incidentele camerelor unui operator nu mai sunt ascunse de traficul altor camere
  (restricția se aplică înainte de limită), iar un incident afișat rămâne tratabil oricâte
  evenimente informative vin după el; „Cât ai lipsit” merge și pentru operator și arată și camerele
  căzute înainte de ultima vizită; miniatura unui episod de peste miezul nopții se găsește.
- **Serviciul de alerte:** un răspuns care nu e al contractului (listă, `null`, stare necunoscută)
  trimite alerta pe botul propriu, în loc să o piardă.
- **Harta:** o imagine de plan stricată sau o încărcare eșuată nu mai șterge planul existent;
  harta de căldură spune când rezultatul e parțial.
- **Harta:** rezumatul și uneltele de editare se rup pe rânduri în loc să iasă din ecran (pe
  telefon), iar rezumatul stă pe rândul lui la orice lățime, ca planul să nu sară când textul se
  schimbă (de exemplu în timp ce trasezi limita).
- Problemele de continuitate a înregistrării se anunță o singură dată, când apar (jurnal +
  alertă), și se închid când dispar; înainte, o cameră moartă scria un „gol de înregistrare” la
  fiecare 2 minute (peste 18 000 de evenimente în trei săptămâni). Golurile unei camere care nu
  mai scrie deloc nu se mai anunță separat.
- **Căutarea semantică:** intervalele și camerele se aplică înainte de limitarea rezultatelor;
  întrebările merg și din bara globală (prima apariție, ore exacte, numele camerei); indexarea
  nu mai pierde zile și nu mai face dubluri (fișiere atomice, reconciliere periodică); eticheta
  unui cadru întreg nu mai ascunde alte obiecte; răspunsurile arată acoperirea și perioada.
- **HD pe telefon:** data și numele camerei nu se mai văd de două ori (posterul și substream-ul
  rămâneau sub fluxul HD cu alte proporții); sunetul pornește pe fluxul care rulează.
- **Setări:** spațiul și retenția nu mai dau eroare când curățarea șterge un segment în timpul
  măsurării; Sistem nu mai apare gol când opțiunile avansate sunt ascunse; memoria GPU apare ca
  text, nu „[object Object]”.
- **Poze:** „Șterge poza” cere confirmare și stă separat de recatalogare.
- **Safari/iOS:** redarea HLS de rezervă nu mai e blocată de politica de securitate a conținutului.
- **Limbaj:** ~230 de texte primesc diacritice; rezumatul episoadelor apare în limba interfeței
  (și cu diacritice pentru cele vechi); „O cameră nu scrie pe disc”; indiciul comenzilor
  Telegram arată `/acasa`.
- **Tava de joburi:** fără legătură cu serverul spune „reîncerc…” și rărește încercările; focusul
  nu se mai pierde la reîmprospătare.
- **Prima pornire pe o bază nouă:** conexiunile deschise înainte de crearea extensiei `vector`
  își înregistrează tipul la următoarea folosire (vectorii nu mai vin ca octeți bruți).

### Teste
- Regresia de interfață rulează și ca **aplicație instalată pe telefon**: ecran complet, cu marginile
  unui iPhone emulate, în picioare și culcat (scenariul PI). Problemele de felul ăsta le găsea până acum
  doar omul, pe telefon.

### Intern
- **Release candidați publici:** un tag `vX.Y.Z-rcN` construiește și publică imaginea
  `:X.Y.Z-rcN` (fără să mute `:latest`) și un pre-release pe GitHub, cu notele secțiunii `[X.Y.Z]`.
- Teste noi: accesibilitate automată cu axe-core pe desktop, telefon și telefon culcat (inclusiv
  controale strivite), triaj și glisare, rezumatul de absență, asistentul Telegram, alegerea
  fluxului HD, bifele, contractul stării partajate (`state.js`), diacriticele
  (`scripts/diacritice_check.py`).
- Capturile auditurilor locale (`tests/_audit`) nu mai intră în imaginea Docker.

## [2.1.2] — 2026-11-12

**Highlights (English)** — Security and stability fixes on top of 2.1.1.
- **Fixed a freeze when editing from a camera.** Opening the detection-zone, counting-line or
  privacy-mask editor from a camera's HD view left it visible but dead to taps — neither drawing
  nor the Close button worked, so the whole app looked frozen and needed a page refresh. Fixed.
- **Per-camera access enforced on every read path.** The CSV journal, daily-digest text, licence-
  plate images, the status cache, incident/case actions and job downloads now all respect the
  cameras a restricted operator is allowed to see.
- **Patched dependencies and a stricter release.** Vulnerable transitive dependencies were raised
  to fixed versions, and the release pipeline now runs the full test suite — including the database
  tests — before publishing.

### Reparat
- **Blocare la deschiderea unui editor din HD** — editoarele de **zonă**, **linie de numărare** și
  **mască**, deschise din vizualizarea HD a camerei, rămâneau inactive: vizibile, dar nu răspundeau
  la nicio atingere (nici măcar „Închide"), de parcă s-ar fi blocat totul și ar fi trebuit reîncărcată
  pagina. Acum se deschid, se desenează și se închid normal.
- **Timeline accesibil de la tastatură** — rândurile și pastilele de evenimente din redare sunt
  butoane reale (Tab + Enter/Space), cu text mai lizibil și zonă de atingere mai mare.
- **Fără tăieri pe telefon în landscape** — barele de controale se derulează în loc să taie opțiuni,
  iar pagina nu se mai lărgește orizontal.
- **Formulare publice pe telefon** — autentificarea, pasul 2FA și verificarea publică au ținte de
  cel puțin 44px, câmpuri de 16px (fără zoom pe iOS) și etichete persistente, în română și engleză.

### Securitate
- **Autorizare per-cameră** aplicată pe: exportul CSV al jurnalului, textul rezumatului zilnic,
  imaginile numerelor de înmatriculare, cache-ul de stare (`/api/pulse`), ștergerea unei probe dintr-un
  dosar, tratarea unui incident și descărcarea fișierului unui job.
- **Exportul „fără parole"** scoate acum **toate** secretele (inclusiv chei API și secretul 2FA/TOTP),
  prin listă explicită plus euristică, nu doar câteva câmpuri fixe.
- **Dependențe** ridicate la versiunile reparate: `certifi`, `urllib3`, `pillow`, `Werkzeug`,
  `filelock`, `setuptools`.
- **Release mai strict** — construiește imaginea și rulează suita completă cu Postgres înainte de
  publicare; copiile de siguranță `.env.pre-*`/`.bak` nu mai pot ajunge din greșeală în git.

## [2.1.1] — 2026-11-12

**Highlights (English)** — Mobile polish on top of 2.1.0.
- **Cleaner Live on phones.** With one or two cameras (Auto mode) the grid now uses a single column
  with large tiles instead of two tiny ones over empty space. Each tile shows just the live image
  (name + status) — all actions and PTZ moved to the camera's HD view (tap a tile).
- **Camera actions within thumb reach.** In a camera's HD view the action panel (siren, strobe,
  talk, zoom, snapshot, AI…) moved from the top bar down next to the timeline, easier to reach
  one-handed. Desktop unchanged.

### Schimbat
- **Live cu puține camere arată mai bine pe telefon** — când ai una sau două camere (în modul
  „Auto"), grila le afișează acum pe **o singură coloană, cu dale mari**, în loc de două dale mici
  cu un gol negru dedesubt. La mai multe camere, grila umple oricum ecranul (nimic schimbat). Poți
  oricând alege explicit 2 coloane din selectorul de densitate.
- **Dale de Live curate pe telefon** — pe ecrane mici, fiecare cameră din grilă arată acum **doar
  imaginea live** (plus numele și punctul de stare), fără butoanele de acțiune (sirenă, strobo,
  vorbit, zoom, captură, AI) și fără controalele native de video. Toate acțiunile și mișcarea
  camerei (PTZ) sunt pe camera deschisă în HD — atingi dala și le ai acolo. Pe desktop nimic nu se
  schimbă.
- **Acțiunile camerei, la îndemână pe telefon** — în vizualizarea HD a unei camere, panoul de
  acțiuni (sirenă, strobo, vorbit, zoom, captură, AI…) a coborât din bara de sus lângă linia
  timpului, **în zona degetului**, mai ușor de atins cu o mână. Bara de sus rămâne doar cu numele
  camerei și „Închide". Pe desktop acțiunile rămân sus, lângă titlu.

## [2.1.0] — 2026-11-12

**Highlights (English)** — OpenVigil is now an installable mobile app with push notifications, and
the whole interface has been reworked for phones.
- **Install it like an app, with push.** Add OpenVigil to your home screen (Android or iPhone) and
  it opens full-screen like a native app. Event notifications now show a camera thumbnail, a
  “View” button that jumps straight to the moment, and an app-icon badge. (On iPhone, push works
  once the app is added to the Home Screen — iOS 16.4+.)
- **Rebuilt for phones.** Every screen puts the content first and tucks power tools behind a “⋯”:
  Recordings (player and timeline above the fold), Live (cameras first), Settings and the AI tab
  (sub-tabs wrap instead of being cut off), Cameras and Events. Text fields no longer make iOS
  zoom when you tap them.
- **Single-camera view.** Swipe left/right to move between cameras, swipe down to go back; edge
  arrows “‹ ›” show you can. The close button no longer hides under the iPhone notch.
- **Large dialogs scroll correctly** on phones (Schedule & automation, Health center, etc.).

### Adăugat
- **Aplicație instalabilă pe mobil, cu notificări push** — interfața se poate adăuga acum pe
  ecranul de start (telefon sau desktop) și pornește ca o aplicație de sine stătătoare, pe tot
  ecranul. Pe Android/Chrome apare un buton **„Instalează aplicația"**; pe iPhone/iPad
  (iOS 16.4+) notificările push merg **după** ce o adaugi pe ecranul de start din Safari
  (Partajează → „Adaugă la ecranul de start") — cardul de notificări explică pașii. Notificările
  push arată acum **miniatura camerei**, un buton **„Vezi"** care sare direct la moment, și un
  **contor pe iconița aplicației**. (Manifest cu scurtături Live / Evenimente / Înregistrări și
  iconiță „maskable" pentru Android.)

### Schimbat
- **Înregistrări, mult mai ușor de folosit pe telefon** — pe ecrane mici, uneltele de
  export/analiză (Descarcă MP4, Exporturile mele, Caută pe regiune, Harta de căldură, Time-lapse)
  se pliază sub un buton **„Unelte"**, iar controalele secundare de redare (cadru cu cadru,
  eveniment anterior/următor, Captură, Marcaj, Link, calitate) sub **„⋯"**. Rămân la vedere
  esențialele — Pauză, ±10s, viteza — așa că **player-ul și linia timpului se văd fără derulare**.
  Pe desktop nimic nu se schimbă. (Suită de audit mobil Playwright + regresie în CI.)
- **Live, camerele primele pe telefon** — pe ecrane mici, acțiunile secundare (Previzualizare,
  Mod perete, I/O, Pop-up la critic, Flux) se pliază sub **„⋯"**, iar bara de vizualizări salvate
  (feature de desktop) se ascunde. Rămâne vizibil doar selectorul de câte camere pe rând +
  căutarea, așa că **grila de camere urcă sus**. Pe desktop nimic nu se schimbă.
- **Setări, toate secțiunile vizibile pe telefon** — pe ecrane mici, sub-taburile (Stare,
  Înregistrare, Detecție, Notificari, Utilizatori, Audio, Sistem, Unelte, Jurnal) se **așază pe
  mai multe rânduri** în loc să se taie la dreapta fără niciun indiciu; căutarea stă pe propriul
  rând, lățime completă. (Același lucru și pentru filele din tabul AI.)
- **Fără zoom enervant pe iPhone** — când atingeai un câmp (dată, căutare, setări), Safari mărea
  automat pagina (fiindcă fontul era sub 16px). Pe telefon câmpurile de text au acum 16px, așa că
  pagina **nu mai sare la zoom** când scrii.
- **Camere și Evenimente, mai curate pe telefon** — la Camere, acțiunile de administrare (Scanează
  rețeaua, Selectează tot ce se vede) trec sub **„⋯"**, așa că rămân în față căutarea și filtrul pe
  grupuri, iar lista de camere urcă. La Evenimente, Rezumat și Dosare trec sub **„⋯"**, ca filtrul
  (Netratate / Toate / Critice) și lista de incidente să fie primele. Pe desktop nimic nu se schimbă.
- **Vizualizarea unei camere pe telefon: ieși ușor și treci între camere** — butonul „✕ Închide" nu
  mai ajungea sub bara de stare / notch pe iPhone (când aplicația e instalată pe ecranul de start),
  așa că părea că nu mai poți reveni la grilă; acum respectă marginea sigură și e la îndemână. În
  plus, pe cameră poți da **swipe stânga/dreapta ca să treci la camera următoare/anterioară** și
  **swipe în jos ca să închizi** și să revii la grilă. Pe margini apar **săgeți „‹ ›"** care arată
  că poți schimba camera (și sunt și ele tap-abile). (Antetul aplicației respectă marginea de sus
  pe iPhone.)
- **Ferestrele mari se derulează corect pe telefon** — la „Program & automatizare" și „Centru de
  sănătate" (și celelalte ferestre pe tot ecranul), conținutul mai înalt decât ecranul nu se mai
  taie: acum se derulează de sus în jos, butonul „Închide" rămâne la îndemână sus, iar bara lor
  respectă marginea de sus pe iPhone.

## [2.0.26] — 2026-11-08

### Adăugat
- **Starea canalului pe camere, în Centrul de sănătate** — fiecare cameră arată acum și dacă
  watchdog-ul o vede **deconectată** (insignă roșie „deconectat" + rând evidențiat), nu doar
  înregistrarea/golurile/sabotajul. Starea vine din watchdog-ul care deja monitoriza camerele
  (ISAPI/ONVIF) și alerta pe Telegram; acum se vede și pe ecran, per cameră (`/api/pulse` →
  câmp `online`).
- **Panoul „Configurare" în tabul AI** — toată configurarea AI (Face ID, LPR, semnalmente,
  căutare semantică: pornit/oprit, praguri, camere de alertă) stă acum într-un singur loc, cu
  **bara de salvare** de jos (modificările se adună; salvezi o dată, ca în Setări — se trimit
  doar grupurile schimbate). Panourile *Persoane* și *Mașini* rămân curate, doar cu conținutul
  (biblioteca, fețele/numerele necunoscute, jurnalul). Căutarea semantică s-a mutat aici din
  Setări → Detecție. (Înainte fiecare comutator se salva imediat, separat.)

## [2.0.25] — 2026-11-08

### Adăugat
- **Pagina „Program & automatizare"** (tab nou, doar admin) — două lucruri într-un loc:
  - **Program moduri** — un orar săptămânal de moduri (timeline): pe fiecare zi pui schimbări
    „la ora X → modul Y" (acasă / plecat / noapte). La ora fiecărei schimbări, sistemul comută
    automat; între schimbări, o comutare manuală rămâne până la următoarea (edge-triggered, cu
    recuperare după o repornire). Înlocuiește, când e activ, vechea „fereastră de noapte" unică
    (`mod_auto_noapte`), care rămâne ca rezervă. „Plecat" nu se mai setează singur din fereastra
    de noapte, dar îl poți pune explicit în orar.
  - **Reguli** — lista regulilor cu pornit/oprit pe loc și **„ultima declanșare"** (până acum
    nicăieri în interfață); „editează" duce la formularul din AI → Reguli.

## [2.0.24] — 2026-11-08

### Schimbat
- **Dosarele de caz trec în PostgreSQL** (`dosare` + `dosar_probe`), din fișierul
  `data/cases.json`. La fel ca jurnalul, marcajele și probele, dosarele intră acum în **copia
  nocturnă criptată** (dump-ul logic al bazei) și beneficiază de scrieri atomice reale — gata cu
  citește-modifică-scrie peste un fișier JSON. Cazurile vechi din `cases.json` se **importă o
  singură dată** la pornire (fișierul e redenumit `.migrat`), fără pași manuali. Comportamentul
  vizibil e neschimbat: aceleași dosare, aceleași probe, același export ZIP verificabil.

## [2.0.23] — 2026-11-08

### Adăugat
- **„Păstrează ca probă"** — selectezi un interval pe timeline (în Înregistrări) și apeși
  *🔒 probă*: intervalul e **scutit de curățare**. Retenția nu-l mai șterge — nici după vârstă,
  nici garda de spațiu când discul se umple (atunci se **alarmează** în loc să-l taie). Probele
  se văd ca o bandă verde cu lacăt pe timeline, au listă proprie (click = redare, ✕ = ridică
  protecția) și pot avea un termen (altfel pe termen nedefinit). Footage-ul adăugat la un
  **dosar de caz se auto-protejează**, așa că un dosar nu-și mai pierde propriul material la
  curățare. Probele stau în PostgreSQL (`app/probe.py`, API `/api/probe`); operatorul le pune
  doar pe camerele lui. Dacă baza nu răspunde, retenția **amână** curățarea o oră în loc să
  riște o probă.

## [2.0.22] — 2026-11-08

### Adăugat
- **Centru de sănătate** (tab-ul „Stare" din antet) — un singur loc pentru „merge totul?": serverul
  (procesor, memorie, disc liber, mărimea înregistrărilor, trafic rețea, uptime), canalele de alertă
  (Telegram / e-mail / push, cu avertisment când nu există niciunul), subsistemele AI (serviciu, GPU,
  fețe / LPR / descriere / semantic — pornit vs. model încărcat, MQTT, reguli active), starea NVR-ului
  și o grilă cu fiecare cameră (ultima imagine, insigne REC / alarmă / mișcare, scrie? / goluri azi? /
  sabotaj?). Rândurile problematice ies în evidență. Patru apeluri în paralel, redesenare la cerere;
  nimic nu se salvează. Închidere cu Esc.

## [2.0.21] — 2026-11-08

### Adăugat
- **Pagina „Exporturile mele"** (din Înregistrări) — istoricul persistent al exporturilor (MP4, clip,
  dosar ZIP, fișă, time-lapse): tip, oră, interval, cameră, stare (în lucru / gata / eroare /
  „parțial X/Y"), cu **descărcare din nou** cât timp fișierul e pe server (~1 oră). Nu mai depinzi de
  tava tranzitorie din colț sau de un refresh pentru a regăsi un export (audit R4).

## [2.0.20] — 2026-11-08

### Reparat / Îmbunătățit
- **Navigare și accesibilitate (auditul 5, Lot A).**
  - **T5** — subpaginile AI (Persoane / Mașini / Reguli) se încarcă lazy, doar cea activă, nu toate
    deodată la intrarea în AI.
  - **T2** — subnavurile AI și Setări au acum model de taburi ARIA (role=tablist/tab/tabpanel,
    aria-selected, aria-controls) — citibile de cititoarele de ecran.
  - **T3** — subpaginile AI și Setări au adresă proprie (`#ai/<secțiune>`, `#set/<secțiune>`): un
    link direct deschide exact secțiunea, iar navigarea e previzibilă.

## [2.0.19] — 2026-11-07

### Adăugat
- **Versiunea care rulează, vizibilă în antet** (lângă „OpenVigil") — utilă mai ales în dezvoltare,
  ca să știi pe ce build ești.

### Reparat
- **Căutare (auditul 5, E1–E5).**
  - Căutarea semantică din galerie respectă filtrul de cameră și spune explicit domeniul temporal
    („toate camerele, ultimele 30 de zile"), ca să nu pară că investighezi doar ziua/camera selectată.
  - Căutarea globală: rezultatele parțiale sunt semnalate („rezultate parțiale — indisponibile: …")
    în loc să pară complete când o sursă pică; aceeași perioadă se aplică tuturor surselor (numere și
    persoane erau nefiltrate temporal); la filtrul „Poze" ordinea e după relevanță, nu cronologică.
  - Refresh-ul incidentelor urmărește și severitatea + detaliul afișat, nu doar id/stare/operator.
- **Camere.** Panoul de administrare al camerei se închide când părăsești secțiunea Camere;
  „selectează tot ce se vede" selectează doar pagina curentă, nu și camerele de pe alte pagini.
- **Adnotare.** Scurtăturile de tastatură se suspendă când e deschis un dialog (nu mai confirmă cadrul
  din fundal).
- **Setări.** Avertisment la închiderea/reîmprospătarea paginii dacă există modificări nesalvate.
- **Live.** Previzualizările (imagini reîmprospătate) nu mai consumă trafic cât ești pe alt ecran.

## [2.0.18] — 2026-11-07

### Reparat
- **Utilizabilitate: hartă, listă de camere, tastatură (auditul 5, Top-5 #4).**
  - **Harta:** tragerea unei camere salvează acum poziția (nu se mai reconstruia SVG-ul în timpul
    tragerii, ceea ce rupea gestul și pierdea salvarea); o eroare de încărcare se distinge de „harta
    neconfigurată" și oferă „Reîncearcă"; marcajele și camerele neplasate se pot deschide/poziționa
    de la tastatură (focus + Enter/Space + nume accesibil).
  - **Lista de camere pe mobil:** layout dedicat pe două rânduri (miniatură + nume, apoi sănătate +
    mod de înregistrare) — nu se mai înghesuie zece coloane pe un ecran de telefon; `Enter` pe rândul
    evidențiat deschide camera (lipsea, deși era promis).
  - **Live:** `Enter`/`Space` pe un control din dala camerei nu mai deschide și HD pe lângă acțiunea
    lui; „Contul meu" din antet e acum buton (focusabil, cu tastatura).
  - **Robustețe:** opritoarele comenzilor PTZ ținute apăsat nu mai acumulează listeneri `window.blur`
    la fiecare reconstruire a controalelor — un singur manager comun le oprește la pierderea focusului.

## [2.0.17] — 2026-11-07

### Reparat
- **Corectitudinea stării afișate și a salvărilor (al cincilea tur de audit).** Interfața nu mai
  poate confirma o salvare eșuată, afișa datele altei camere sau sugera că sistemul funcționează
  când telemetria lipsește:
  - **Reguli:** modificarea unei reguli **oprite** nu o mai reactivează (ar fi putut reporni sirene,
    relee sau notificări) — starea „activă" se păstrează, nu se forțează la editare.
  - **Salvări verificate:** configurarea AI (fețe/plăci) și comutatoarele din panoul camerei
    (detecție, anunț automat, alertă la cădere) confirmă „Salvat" **doar** după un răspuns valid și
    revin la starea dinainte la eșec; controlul e blocat cât e cererea în curs.
  - **Setări:** dacă o secțiune nu s-a încărcat, salvarea globală e **blocată** (altfel ar fi scris
    valori implicite peste configurația reală); pragul `0 dBFS` nu mai e înlocuit cu `-25`.
  - **Context cameră/zi/moment:** la Înregistrări, un răspuns întârziat de la camera selectată
    anterior nu mai scrie peste timeline-ul (segmente, evenimente, marcaje) camerei curente;
    trecerea HD → Înregistrări păstrează și secunda vizionată; adnotarea nu mai înlocuiește cadrul
    curent cu un răspuns întârziat.
  - **Sănătate reală:** punctul de stare din Live e verde doar când fluxul chiar dă cadre (altfel
    „se conectează"); în lista de camere, lipsa telemetriei apare ca „se verifică", nu verde; panoul
    de stare din Setări marchează datele drept învechite când actualizarea eșuează.

## [2.0.16] — 2026-11-07

### Reparat
- **Cădere — negațiile contractate în confirmarea VLM.** Un răspuns ca „the person hasn't fallen"
  (sau „isn't on the ground") mai ieșea pozitiv, fiindcă se potrivea cuvântul „fallen" iar negația
  contractată „n't" nu era recunoscută. Acum negațiile prind și contracțiile engleze și formele
  scrise, deci asemenea răspunsuri nu mai declanșează o escaladare falsă.

## [2.0.15] — 2026-11-07

### Reparat
- **Integritate și concurență (al treilea tur de audit).** Bug-uri de consistență și de integritate
  a probelor, cu teste de regresie:
  - **Spool AI:** la livrarea întârziată a evenimentelor către nvr-web, rescrierea cozii pornea
    dintr-un instantaneu vechi și putea pierde evenimentele apărute cât se trimitea. Acum coada se
    reciteşte sub lock și se înlocuiește atomic — niciun eveniment pierdut.
  - **Dosare de caz:** două adăugări de probă în același timp puteau lăsa o singură probă (fără
    eroare). Operația citire-modificare-scriere e acum indivizibilă.
  - **Export dosar:** un dosar al cărui clip(uri) nu s-au putut reda nu mai produce un ZIP „gata" gol
    — eșuează explicit, iar când doar o parte reușesc starea spune „parțial — X din Y probe".
  - **Cădere:** confirmarea VLM nu mai interpretează o negație („nu, persoana nu este căzută") drept
    confirmare — parser strict da/nu, ca să nu escaladeze fals.
  - **Jurnal filtrat pe camere:** restricția de vizibilitate se aplică în interogare (înainte de
    limită), ca un utilizator cu acces parțial să nu primească o listă goală când evenimentele
    recente sunt de la camere fără acces.
  - **Joburi:** același export cerut de doi utilizatori nu mai întoarce jobul altuia (pe care accesul
    i l-ar refuza apoi) — deduplicare per solicitant.
  - **Interfață — curse „ultima acțiune câștigă":** redarea (schimbare rapidă de cameră/moment) și
    căutarea globală nu mai amestecă rezultate din cereri vechi; salvarea din Setări nu mai declară
    salvată o editare făcută în timpul salvării; iar `Tab` funcționează corect când „Contul meu" e
    deschis peste meniul „Mai mult".

## [2.0.14] — 2026-11-07

### Reparat
- **Cazuri-limită din auditul de frontend (al doilea tur).** Auditul de urmărire a confirmat că
  remediile din 2.0.13 țin; acest lot închide cinci cazuri-limită rămase:
  - **HD, redare istorică:** dacă închizi HD-ul în prima jumătate de secundă după ce ai cerut o
    înregistrare, playerul nu mai reapare într-un overlay ascuns (timer-ul verifică „generația" și
    se anulează la închidere/schimbare).
  - **„Contul meu" din meniul „Mai mult" (mobil):** dialogul nu mai rămâne inert — inertizarea
    fundalului sare peste `<dialog>`-urile native, care își fac singure modalitatea.
  - **Taste-săgeți în HD live:** rotesc camera doar când focusul e „neutru" (pe overlay), nu când
    ești pe un buton/slider/timeline — nu mai fură tastatura controlului focusat.
  - **Setări:** draftul nu se mai pierde la ieșirea și reintrarea în tab; formularul se reîncarcă
    doar la „Renunță" sau după salvare.
  - **Oprirea fluxului:** un player scos din DOM care avea deja pornit timer-ul lung (90 s, de la un
    tab ascuns) se oprește imediat, nu după expirarea lui.

## [2.0.13] — 2026-11-07

### Adăugat
- **Reguli de analiză + prima regulă: alertă la căderea unei persoane.** Strat subțire peste
  percepție (percepție → candidat → confirmare → politică → escaladare, vezi `docs/reguli-analiza.md`).
  Pe camerele cu „Alertă la cădere" pornit (comutator în fișa camerei), pentru fiecare persoană
  urmărită rulează pose (`yolo11n-pose`) → scor geometric de cădere (orizontalitatea trunchiului +
  raport bbox + poziția capului) → dacă rămâne jos ≥ `cadere_dwell_s` (persistență) → confirmare VLM
  (Qwen, în fundal, ca să nu blocheze detecția) → eveniment `cadere` (severitate `critic`). nvr-web
  ridică un incident critic + pop-up + Telegram propriu și **escaladează** printr-un `POST /v1/fire`
  către serviciul extern de alerte (fan-out Telegram + SMS + email), decuplat și oprit fără cheie —
  alerta primară pleacă oricum. Praguri reglabile (`cadere_*`), pose doar când o persoană e prezentă
  (cost per eveniment). Logica pură e testată fără model (keypoints/VLM injectate).

### Reparat
- **Audit de frontend — 20 de corecții de corectitudine și UX** (raport independent), pe șase loturi:
  - **Player/HD:** fără cursă la deschiderea HD (două click-uri rapide nu mai amestecă fluxurile sub
    titlul altei camere); zoomul digital și captura lucrează pe videoul vizibil, nu pe substream-ul de
    sub HD; tastele-săgeți rotesc camera doar în HD **live**, nu cât te uiți la o înregistrare; cursorul
    de redare nu mai alunecă după ceas peste o imagine înghețată/căzută; playerele scoase din DOM se
    opresc imediat (nu mai țin fluxul și transcodarea HD ~90 s degeaba).
  - **Roluri și export:** operatorul își păstrează acțiunile (I/O, mod, triaj de incidente) și pierde
    doar configurarea; exportul de probă din fișă gravează filigranul (parametrul `wm` era ignorat de
    server) și durează 30 s, cât spune eticheta.
  - **Stare care nu se mai pierde:** polling-ul din Setări nu mai suprascrie câmpurile editate
    nesalvate; joburile în lucru revin în tavă după un refresh și se descarcă la final; triajul de
    incidente nu se mai reconstruiește (și nu mai pierde scroll-ul/paginarea) când nimic nu s-a schimbat.
  - **Navigare și căutare:** deep-link-urile (`#set`, `#pb`, `#ai`, `#cams`) inițializează ecranul, nu
    doar îl afișează gol; o căutare picată spune „nu a mers", nu „nimic găsit".
  - **Accesibilitate și vizual:** overlay-urile proprii + HD + foaia „Mai mult" au capcană de focus,
    fundal inert și revenirea focusului; câmpul de căutare nu mai dispare la 761–800 px; imaginea scenei
    nu mai e redimensionată de două ori pe telefon; textul verde de stare are contrast suficient (AA).
  - **Semantica acțiunilor:** butonul care doar șterge un snapshot spune „Șterge poza" (nu „Fals", care
    amesteca triaj/feedback/ștergere); comenzile optimiste (sirenă, strobo, releu, detecție, I/O) revin
    la starea corectă dacă cererea pică; listenerii video nu se mai adună la reconstruirea grilei.

## [2.0.12] — 2026-11-06

### Adăugat
- **Butoane de verdict ✓/✕ pe notificările Telegram de FAȚĂ și NUMĂR** (ca cele de la detecții),
  cu acțiuni reale. Pentru o față recunoscută (`👤 <nume>`): „✓ e <nume>" (semnal de încredere) și
  „✕ nu e <nume>" — crop-ul feței, salvat acum la notificare (`faces.save_recognized`, în
  `data/faces/recent/`), **se mută în `data/faces/unknown/`** pentru re-etichetare (fața rămâne pentru
  re-ID, dar fără eticheta greșită; o reașază următoarea regrupare). Pentru un număr citit
  (`🚗 <placă>`): „✓ corect" și „✕ greșit" — citirea **iese din `data/plates/log.jsonl`** (nu mai
  contează ca trecere reală) și crop-ul ei se șterge. Fiecare verdict se jurnalizează
  (`data/faces/feedback.jsonl`, `data/plates/feedback.jsonl`). Module noi `fata_feedback.py` (`fv|`) și
  `numar_feedback.py` (`nv|`), rutate în `telegram_bot` lângă `dt|` (detecții) și `sc|` (scenă).
- **Verdictele pe detecții în fișa camerei**: verdictele date pe detecțiile YOLO de pe Telegram
  (sursă „detectie") apar acum ca niște carduri cu verdict în secțiunea „Învață scena" a fișei camerei,
  lângă cele de scenă (decupajul era deja salvat).

## [2.0.11] — 2026-11-06

### Reparat
- **Antetul — corectie**: compactarea nav-ului din 2.0.10 nu strangea efectiv butoanele (padding-ul
  pus era identic cu cel implicit), asa ca pe desktop nav-ul tot derula orizontal. Acum butoanele nav se
  string realmente sub 1920px (padding mai mic + gap mai mic) — toate tab-urile incap fara scroll
  (verificat 1440-1920px pe instanta live).

## [2.0.10] — 2026-11-06

### Reparat
- **Modalele sunt dialoguri accesibile**: toate ferestrele suprapuse (mască, heatmap, regiune, zonă,
  numărare, dosare, rezumat, clip, poză, adaugă cameră, HD) au acum `role="dialog"`, `aria-modal="true"`
  și un nume accesibil (`aria-labelledby` la titlul lor), iar la deschidere focusul intră în dialog —
  cititoarele de ecran le anunță corect, iar navigarea cu tastatura începe în modal (Esc le închidea deja).
- **Accesibilitate + UX (audit UI)**: thumbnail-urile de eveniment din Redare și poster-ul fișei HD au
  acum `alt` (erau fără atribut → cititoarele de ecran citeau URL-ul); câmpurile fără etichetă vizibilă
  au `aria-label` (nume la înrolarea feței `#fc-name` + „cine e?", căutarea din Jurnal `#log-q`); iar
  `/api/thumb/<cam>` pentru o cameră offline întoarce un placeholder SVG „fără semnal" (200) în loc de
  502 — gata cu imaginea stricată și eroarea din consolă. (Audit Playwright: 8 ecrane principale + 9
  panouri Setări + AI + fișă × desktop/mobil; zero overflow, zero erori de consolă.)
- **Antetul încape fără scroll orizontal pe desktop**: pe lățimi sub ~1920px, antetul se compactează ușor
  (butonul „Adaugă cameră" rămâne doar „+", căutarea se plafonează, bara de puls dispare) ca toate
  tab-urile principale (Live…Stare) să fie vizibile fără a derula nav-ul; compactarea mai strânsă începe
  acum de la 1550px (de la 1500px).
- **Cursa de import `transformers` — rezolvare completă**: numele lazy se rezolvă acum în firul
  PRINCIPAL, înainte de pornirea serverului HTTP al nvr-ai (deci înainte ca primul enqueue de la web
  să poată porni worker-ul de indexare). Fix-ul din 2.0.9 o făcea în firul de modele, concurent cu
  worker-ul, și încă lăsa o apariție `cannot import name 'AutoModel'` la pornire. Benign (auto-reluat),
  dar acum eliminat la sursă.

## [2.0.9] — 2026-11-06

### Schimbat
- **Mai puține cereri de verdict „necunoscut" pe Telegram**: candidatul „necunoscut" (o cerere de
  verdict, nu o alarmă) pleacă acum pe un cooldown separat, mai lung (`scena_telegram_cooldown_necunoscut`,
  implicit 900 s), nu pe cel al detecțiilor numite (300 s) — mai puțin spam, fără a întârzia alarmele
  numite (person/car/…). (Neutrele — ploaie/umbră/frunze — tot nu pleacă; „necunoscut" noaptea/pe ploaie tot e sărit.)
- **Mai puțin zgomot de scenă pe vreme rea + noapte**: candidații de scenă clasificați „necunoscut"
  (mai ales artefacte de ploaie/reflexe) nu se mai jurnalizează și nu se mai notifică în acel regim —
  doar se numără (`necunoscut_tacut` în `stare.json`). Clasificarea rămâne, deci orice iese real
  (person/car/…) trece normal, iar YOLO prinde oamenii independent de scene-change. (cam14 făcea
  ~1400 „necunoscut"/noapte-ploaie direct în jurnal.)

### Reparat
- **Cursa de import `transformers` la pornirea nvr-ai**: numele lazy (`AutoModel`, `AutoProcessor`,
  `AutoModelForImageTextToText`, CLIP) se rezolvă acum eager, într-un singur fir, înainte de firele
  care le importă concurent (worker-ul de indexare semantică, describe, scena_lume) — elimină
  `cannot import name 'AutoModel' from 'transformers'`. Era benign (reluat de 4× și auto-recuperat),
  dar amâna ~10s indexarea semantică a unui lot la restart. Doar clase, fără greutăți → nu atinge
  ordinea bf16 de încărcare a modelelor.

## [2.0.8] — 2026-11-06

### Reparat
- **Golurile de înregistrare nu mai ascund marginea live** (Lot C C3): `goluri()` taie acum capătul
  segmentului în curs de scriere la `now` (simetric cu `coverage()`), nu la `t + SEGMENT` (în viitor) —
  un interval cerut dincolo de prezent nu mai pare acoperit, iar filigranul/timeline-ul nu se mai
  desincronizează peste marginea live.
- **Cadrele invalide de la go2rtc nu mai intră în detecție** (Lot C C4): `_fetch_frame` întoarce un
  cadru doar dacă e decodabil și de dimensiune rezonabilă (≥ 32×32). go2rtc poate răspunde 200 cu un
  corp non-JPEG/trunchiat când fluxul e picat (o cameră își pierde mainstream-ul); înainte un astfel de
  „cadru" ajungea mai departe la detecție/LPR/fețe.

## [2.0.7] — 2026-11-06

### Reparat
- **LPR (numere) se declanșează și din tiling, nu doar din substream**: camerele de stradă văd
  vehiculele mai ales prin calea de tiling (mici/departe în cadru), iar LPR pornea doar din `process`
  (substream), pe un vehicul proaspăt confirmat. De când detecțiile s-au mutat pe tiling (~1-2 nov),
  majoritatea mașinilor nu mai declanșau nicio citire — de aici „nu mai detectăm numere". Acum un
  vehicul proaspăt prins prin tiling trimite același job LPR (același throttle `ACTIVE_TTL`, partajat
  cu substream-ul → fără dublare; `plates.process` are cooldown propriu per placuță). Modelul ALPR și
  cadrul HD erau intacte (confirmat: 11/12 crop-uri istorice recitite) — regresia era pierderea
  oportunităților de citire.

## [2.0.6] — 2026-11-06

### Reparat
- **Memoria semantică a scorerului (B2) supraviețuiește verdictelor**: re-sincronizarea pozițională
  de după fiecare verdict (`scena_web._scorer_sync` → `incarca_din_feedback` fără `embed_fn`) păstrează
  acum embeddings-urile deja scrise (match pe `(cam, poza)`), în loc să le șteargă odată cu restul
  memoriei camerei. Fără asta, veto-ul semantic activat pe o cameră (`scorer_semantic`) redevenea inert
  — pur pozițional — la primul verdict următor. Un backfill de embeddings rămâne persistent; verdictele
  ulterioare actualizează doar partea pozițională, iar detecțiile noi fără embedding rămân poziționale.

## [2.0.5] — 2026-11-05

### Reparat
- **Scorerul de falsuri își urmărește feedback-ul** (B4/B5): după fiecare verdict, memoria
  (`vectori_fp`) se re-sincronizează din `feedback.jsonl` pentru acea cameră (în fundal); înainte
  nimic nu o actualiza automat. Dedup după `id` (ultimul verdict al unei detecții contează), ca
  verdictele repetate să nu umfle numărătoarea. Reîncărcarea e atomică (o tranzacție, rollback la
  eroare), nu ștergeri + inserări care puteau lăsa memoria goală.
- **Transportul de evenimente web↔AI e idempotent și corect datat** (Lot C): fiecare eveniment
  primește la sursă un id stabil (`_eid`), deci un retry din spool (sau un răspuns HTTP pierdut) nu
  mai duplică jurnalul și nu mai repetă acțiunile (sirenă/MQTT/webhook/push/Telegram). Ora originii
  (`_origine`) datează evenimentul la producere, nu la recepție — cele recuperate după o pană nu mai
  apar la ora revenirii, iar severitatea zi/noapte e corectă. Eroarea de persistență nu mai e
  înghițită tăcut.

### Documentație
- Sincronizare cu PostgreSQL: README, `docs/operare.md`, `docs/ai-contract.md`, `docs/nvr-ai.md` și
  manualele EN/RO nu mai descriu SQLite (`events.db`/`segmente.db`); `data/` are datadir-ul PG în
  `data/pg/`. `server_main.py`: fișierul e rulat de entrypoint-ul containerului (Docker Compose).

## [2.0.4] — 2026-11-05

### Reparat
- **Tiling-ul nu mai ocolește filtrele de eligibilitate** (scorer/detecție, Lot B): un singur gate
  comun (noapte/meteo/margine/**zonă**/**învățat**) pe box-uri normalizate în cadrul întreg, aplicat
  identic pe substream și pe calea de tiling (`sursa="regiune"`). Înainte, un fals suprimat pe
  substream — sau un obiect în afara zonei — tot producea eveniment + notificare prin tiling.
- **Un om real nou nu mai poate fi suprimat** într-o celulă IR învățată ca fals: suprimarea = candidat
  pozițional **și** fără veto semantic. Dovada că detecția e reală (seamănă cu un exemplar „ok", sau
  nu seamănă cu niciun fals învățat) **blochează** suprimarea (embedding SigLIP la live, în spatele
  flag-ului per-cameră `scorer_semantic`, implicit oprit). Invariantă: suprimarea nouă e un subset
  strict al celei vechi, deci nu se pot rata în plus detecții reale.
- **Scorerul nu mai întârzie detecția tuturor camerelor** când PostgreSQL e degradat: cache pe celule
  + circuit breaker + `statement_timeout` scurt; la eroare, fail-open (nu suprimă). Un „ok" proaspăt
  ridică imediat mutul (invalidarea celulei la scriere).

## [2.0.3] — 2026-11-05

### Reparat
- **Restore atomic** (`backup_nocturn`): refacerea validează toate CSV-urile întâi, apoi
  TRUNCATE + COPY într-o singură tranzacție — o cădere la mijloc sau un CSV invalid lasă baza
  neatinsă (rollback), nu pe jumătate restaurată.
- **Backupul eșuează explicit** la orice eroare PostgreSQL, în loc să rotească peste copiile bune
  o arhivă incompletă. Dump consistent dintr-un singur snapshot (`REPEATABLE READ READ ONLY`) și
  ordonat după cheia IDENTITY; manifestul notează rândurile per tabel (`pg_randuri`) și `complet`.
- **Lanțul de custodie rămâne valabil după re-encodare**: `lant` reține derivarea (coloane noi
  `sha256_orig` + `recodat`, migrarea 2), iar `reencode` actualizează lanțul *înainte* de a șterge
  originalul. La arhivare, registrul se scrie tot înainte de ștergerea sursei.
- **Un `users.json` corupt sau gol nu mai deschide `/setup`** (altfel oricine putea crea un admin
  fără autentificare): `setup_permis()` distinge „fișier absent” de „corupt” → blocaj 503, nu
  prima pornire.
- **Migrările de schemă nu se mai aplică concurent**: advisory lock PostgreSQL per modul, ca cele
  patru procese (go2rtc/web/record/ai) care pornesc deodată să nu ruleze aceeași migrare în paralel.

## [2.0.2] — 2026-11-04

### Reparat
- Testele rulate în imaginea Docker (pasul „Teste in imagine” din release, fără un server
  Postgres) se blocau ~30 s per test: `conftest` verifica PostgreSQL prin pool la fiecare test,
  iar `.connection()` aștepta timeout-ul pool-ului. Acum verificarea PG se face o singură dată
  pe sesiune (cache), iar `db.ping()` se conectează direct cu `connect_timeout` scurt (fail-fast);
  fără Postgres toată suita se sare în câteva secunde. Pool-ul primește și `connect_timeout=10`.

## [2.0.1] — 2026-11-04

### Reparat
- Imaginea Docker nu includea driverul PostgreSQL: `psycopg` / `psycopg-binary` / `psycopg-pool`
  și `pgvector` erau în `requirements.txt` și `requirements-ci.txt` (deci CI-ul trecea), dar
  lipseau din `requirements.lock`, din care se construiește imaginea (`--no-deps --require-hashes`).
  Adăugate cu hash-uri; fără ele, serviciile pe 2.0.0 nu porneau (`No module named 'psycopg_pool'`).

## [2.0.0] — 2026-11-04

### Adăugat
- Migrarea pe **PostgreSQL + pgvector** (2.0.0) — fundația (Faza 0): serviciul `db`
  (`pgvector/pgvector:pg16`, doar pe `127.0.0.1`, datadir sub `DATA_DIR`), modulul `app/db.py`
  (pool de conexiuni, `conn()`/`tx()`, `aplica()` în tiparul lui `schema.py`) și un Postgres în
  CI cu test de fum. Nu mută încă niciun tabel — plan complet în `docs/ro/postgres-migrare.md`.
- PostgreSQL, Faza 1: `push` (abonamente), `jobs` (coada) și `marcaje` (bookmarks) mutate din
  SQLite pe PostgreSQL prin `app/db.py` (nu mai împart baza `events.db` cu jurnalul). Script de
  migrare a datelor one-shot (`scripts/migrare_pg.py`, idempotent) și teste pe Postgres.
- PostgreSQL, Faza 2: **jurnalul de evenimente** (`app/jurnal.py`, tabelul `events`) mutat pe
  PostgreSQL. Contractul `query()`/`insert()` neschimbat pentru restul sistemului. Căutarea de
  text folosește acum `ILIKE` (în PostgreSQL `LIKE` e sensibil la litere mari), ordinea în
  aceeași secundă vine din coloana `seq` (IDENTITY) în locul `rowid`-ului, iar migrarea veche din
  `events.jsonl` a fost scoasă (datele istorice se mută cu `scripts/migrare_pg.py`, care acum
  include și `events`).
- PostgreSQL, Faza 3: **lanțul de custodie** (`app/lant.py`, tabelul `segmente`) mutat pe
  PostgreSQL — scris de nvr-record, citit de nvr-web, acum peste aceeași bază (fără WAL între
  procese). `scripts/migrare_pg.py` mută și `segmente` și **verifică** după migrare că fiecare
  amprentă SHA-256 a ajuns neschimbată (lanțul rămâne valabil); re-hash-ul fișierelor de pe disc
  rămâne disponibil prin `verifica()`/fișa probatorie.
- PostgreSQL, Faza 4a: **scorerul de falsuri** (`app/scorer_fp.py`) — memorie spațială + semantică
  a verdictelor, în `pgvector` (tabelul `vectori_fp`, SigLIP 768-dim). Scor cu doi termeni
  (rata de fals pe pătrățel+etichetă+regim + similaritate cosinus la exemplarele „greșit” vs „ok”),
  cu plasa de siguranță `ok==0`. Motorul + testele; cablarea în bucla de detecție și migrarea
  fețe/re-ID/scenă în pgvector urmează.
- PostgreSQL, Faza 4b: scorerul **cablat în bucla de detecție** (`detect.CamState._mut_invatat`,
  `filtru="invatat"` lângă filtrul de zonă) — opt-in per cameră (`scorer_fp` în config) și
  fail-safe (orice eroare → nu suprimă, alarma tot sună).
- PostgreSQL, Faza 5: **gata fără SQLite.** Zero `sqlite3` în codul aplicației — `rules` prinde
  erori generice de jurnal (nu `sqlite3.Error`), `backup_nocturn` scrie baza în arhivă ca
  `pg/<tabel>.csv` (dump logic prin `COPY`, fără `pg_dump`) și o reface cu `incarca_pg()`,
  `app/schema.py` (migratorul SQLite, nefolosit) a fost șters. Fețe/re-ID/scenă rămân pe fișiere
  (nu folosesc SQLite). Migrarea fețe/re-ID/scenă în `pgvector` (4c) rămâne opțională, pentru când
  apare nevoia de căutare vectorială la scară. Cutover-ul datelor: `scripts/migrare_pg.py`.

### Reparat
- Aplicarea unui model antrenat local din interfață (`/api/train/apply`) dădea 500: decoratorul
  de rută stătea pe funcția-ajutor `_swap_formal(sursa)`, nu pe handler. Mutat pe
  `api_train_apply`; revenirea (`/api/train/revert`) nu era afectată.

## [1.1.0] — 2026-11-02

**Highlights (English).** "Learn the scene" — per-camera change detection that learns each
camera's background and classifies only what is new, with an editable open vocabulary
(SigLIP + YOLO), on-demand deep analysis (YOLO-World + Qwen2.5-VL), and verdict buttons both
in the camera card and on Telegram — for scene candidates *and* for YOLO detections — that feed
the training set and build per-camera learned examples. Outdoor and camera-estimated **weather**
on every event, with a bad-weather detection threshold. **Per-camera recommendations** applied
with one click. A configurable **language model** (the local Qwen or an OpenAI-compatible
server) and an **MCP server** so an assistant can ask the system what happened. Recordings,
the archive tier and the nightly backups can each live on a separate disk. The Romanian
detail follows.

### Adăugat
- „Învață scena” (în probă, per cameră, din fișa camerei): camera își învață fundalul și
  clasifică doar ce e nou, pe decupaj din fluxul HD, cu vocabular deschis editabil din
  interfață (SigLIP) plus YOLO; candidații apar în fișă cu butoane ✓ / ✕ / ? / 🔍, iar
  verdictele se strâng în `data/scena/feedback.jsonl` pentru antrenamentul următor.
  Opțional, candidații pleacă pe Telegram ca poză cu butoane (✓ corect, ✕ ce e de fapt,
  🔍 reanalizează); 🔍 cere o analiză adâncă (YOLO la 640, tot vocabularul, modelul de limbaj
  Qwen2.5-VL) și răspunde în același chat. Evenimente noi: `scena_candidat`, `scena_analiza`.
  Vocabularul trece și prin YOLO-World (detector cu vocabular deschis, `yolov8m-worldv2`,
  descărcat la prima pornire în `data/modele/`): vede obiectul din decupaj, nu fundalul, și
  câștigă când YOLO-ul antrenat nu e sigur. Numele românești primesc forma engleză pentru
  CLIP din dicționarul interfeței, din „nume = english name” scris în vocabular sau printr-o
  traducere memorată; setarea `scena_lume` îl oprește. În analiza adâncă, eticheta modelului
  de limbaj e crezută doar dacă o confirmă YOLO-World, SigLIP sau YOLO-ul antrenat; altfel
  rămâne afișată ca neconfirmată și decide restul.
  Pe Telegram, „necunoscut” pleacă doar ziua și pe vreme bună (noaptea e granulație de
  infraroșu, pe ploaie sunt picături), iar noaptea pleacă doar etichetele date de un detector
  cu încredere de cel puțin 0,5; fiecare decizie de trimitere sau sărire e în jurnalul de
  sistem. Textul analizei adânci arată din vocabular doar numele care ies în față, nu
  trei nume oricum.
- Verdictele din „Învață scena” intră în datasetul de antrenament (Setări → Unelte → Model):
  decupajele confirmate devin exemple pozitive, cu chenarul obiectului pus de YOLO-World,
  iar „e doar ploaie / umbră / frunze” devin fundaluri fără obiecte; numele noi din vocabular
  cu destule exemple devin clase noi (`data/finetune/clase.json` ține id-urile stabile).
  Antrenamentul se poate porni pe yolo11m sau yolo11l și e evaluat automat pe clase, pe
  setul de validare fix (`scripts/evalueaza.py`, `runs/<nume>/evaluare.json`), iar
  rezultatele apar în cardul de antrenament.
- Recomandări per cameră, în fișa camerei, deduse din ce a văzut sistemul (jurnal, candidați,
  verdicte, harta de instabilitate) și aplicabile cu un clic: detecție pe regiuni HD când
  obiectele sunt mici, zonă de detecție sub banda instabilă (copaci, cer), prag de încredere
  mai mare noaptea când ai respins „om” de mai multe ori (reglaj nou, per cameră:
  `conf_noapte`), pornirea urmăririi sau a scenei, nume noi în vocabular. Aplicările se
  auditează. Recomandarea „zonă fierbinte” vede când candidații scenei se îngrămădesc
  într-un petic mic al cadrului (o tufă în vânt, o creangă în infraroșu, granulație pe
  gazon) și propune o zonă de detecție care îl lasă afară.
- Zona de detecție a camerei (desenată în fișa ei) e respectată și de „Învață scena”: ce e
  în afara ei nu devine candidat și nu consumă clasificări.
- Decupajele scenei intră în indexul căutării semantice, cu vectorul SigLIP deja calculat
  la compararea cu vocabularul (fără GPU în plus): „mașină albă” sau „om cu umbrelă” găsește
  și ce a văzut doar scena, nu și YOLO; în rezultate sunt marcate 🧩. Ploaia, umbrele și
  frunzele nu intră. Decupajele scenei au retenția pozelor (`retention_snapshots_days`),
  cu excepția celor cu verdict, care rămân pentru antrenament.
- Căutarea din antet caută și în text, fără diacritice: descrierile modelului de limbaj
  („mașină albă”), rezumatele episoadelor, nume, numere (`/api/journal?text=&zile=`).
  Verdictul omului pe un candidat ajunge și în indexul căutării (eticheta nouă, sau rândul
  iese dacă era doar fundal). Pragul de noapte al candidaților trimiși pe Telegram e setare
  (`scena_telegram_noapte`, Setări → Locație și vreme) și poate fi per cameră, din
  recomandări (`scena_noapte`), când ai respins de mai multe ori etichete de noapte. Pe
  vreme rea scena cere de trei ori mai multe cadre până la clasificare și înjumătățește
  bugetul de clasificări.
- Exemple învățate din verdicte, per cameră: orice verdict cu nume face din decupajul
  candidatului un exemplu al camerei (vectorul SigLIP, `data/scena/<cam>/fundal_invatat.*`).
  Numele de fundal („nimic”, „frunze”, „umbră”, „ploaie”, „copac”) se potrivesc la peste 0,85
  și bat orice etichetă: candidatul nu pleacă pe Telegram și nu intră în index. Numele de
  obiecte (✓ pe eticheta propusă sau ✕ cu numele adevărat: „găină”, „mașină”…) se potrivesc
  la peste 0,82 și înlocuiesc doar „necunoscut” și scorurile mărunte ale vocabularului, nu
  eticheta unui detector (sursa „învățat din verdicte”). Câștigă cel mai apropiat exemplu care
  își trece pragul. Pragurile, măsurate pe instalație: fundalurile seamănă între ele la ~0,88,
  găinile fără nume cu cele numite la ~0,87, iar prelata și pământul ating cel mult 0,82 față
  de găini. Exemplele se refac din `feedback.jsonl` la pornirea nvr-ai. În fișa camerei,
  necunoscuții și fundalul sunt ascunși implicit, cu un comutator.
- Butoane ✓ ✕ ∅ și sub notificările de detecție YOLO de pe Telegram (🚨 om / câine / pisică /
  urs), nu doar sub candidații scenei. Verdictul intră în același `feedback.jsonl`, cu
  decupajul din chenarul detecției (sidecarul snapshotului) salvat în `data/scena/<cam>/`:
  ✓ devine exemplu de obiect al camerei, ∅ exemplu de fundal, ✕ deschide vocabularul; toate
  intră în datasetul de fine-tune și în recomandarea de prag de noapte. Mesajele fără snapshot
  (cooldown-ul pozelor) rămân fără butoane.
- Server MCP (`POST /mcp`, cu jetonul API ca `X-Token` sau `Authorization: Bearer`): un
  asistent poate întreba sistemul ce s-a întâmplat (evenimente cu filtru de text, episoade,
  candidați), căuta în poze, cere cadrul unei camere, vedea recomandările și comuta modul.
  Puntea stdio `scripts/openvigil_mcp.py` pentru Claude Desktop / Claude Code; `docs/mcp.md`.
- Model de limbaj configurabil (`llm.py`): Qwen-ul local din nvr-ai sau, opțional, un server
  compatibil OpenAI (Ollama, LM Studio, vLLM) din Setări → Unelte, cu buton de test.
  Rezumatele episoadelor de prezență pot fi scrise de el (o propoziție, numai din fapte;
  șablonul rămâne ca `text_sablon`). Jurnalul se poate filtra după text.
- Vremea (Setări → Unelte → Locație și vreme): localitatea se caută după nume (geocodare
  Open-Meteo, fără cheie), vremea de afară se citește la 5 minute și se combină cu ce
  estimează camerele (ploaie din cadrele sărite ale scenei, vânt din zonele instabile, ceață
  din contrastul fundalului). Fiecare eveniment din jurnal primește câmpul `vreme`; un prag de
  încredere opțional (`vreme_prag`) se aplică detecției pe ploaie, ninsoare, ceață sau
  furtună; pe vreme rea candidații „necunoscut” nu mai pleacă pe Telegram (comutabil).
  Unealta MCP `vreme`; `data/vreme.json` e citit de nvr-ai fără rețea.
- Verdict nou în „Învață scena”: „∅ Nimic nou (doar fundal)”, pe Telegram și în fișă; „copac”
  în vocabularul implicit ca nume neutru.
- Întrebările în limbaj natural („when did the garbage truck come?”) merg și în engleză, cu
  răspunsuri în limba interfeței.
- `RECORDINGS_DIR`, `ARHIVA_DIR`, `BACKUP_DIR`: înregistrările, nivelul de arhivă și copiile
  nocturne pot sta pe alt disc decât restul datelor (bind-uri separate).

### Reparat
- Modelul de limbaj (descrieri de persoane/vehicule, analiza „ceva nou”) pica în imaginea
  Docker cu „Failed to find C compiler”: torch 2.13 trecea unele operații prin nuclee Triton,
  care cer un compilator. `TORCH_DISABLE_NATIVE_JIT=1` în imagine ține torch pe nucleele clasice.
- După descărcarea modelului de limbaj, torch rămânea cu ~8 GB de VRAM rezervați dar
  nefolosiți (fragmentare), iar următoarea încărcare pica cu „VRAM insuficient”.
  `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` în imagine (se pierduse la mutarea de pe
  systemd). Raportul `/capabilities` al nvr-ai arată acum VRAM-ul pe modele și fragmentarea.

- Sidecar-ul cu chenare al pozelor de detecție (`<poză>.json`, folosit de „găsește-l pe toate
  camerele” ca să taie omul exact din chenarul momentului) nu se scria niciodată: lipsea un
  import în `snaps.py`, iar eroarea era doar în jurnal („sidecar nescris: name 'store' is not
  defined”). Test de regresie.

## [1.0.0] — 2026-10-26

Prima versiune publicată.

### Adăugat
- Release-uri cu imagine publicată în GitHub Container Registry (`ghcr.io/sm26449/openvigil:1.0.0`,
  `:latest`; `:edge` din `main`); `install.sh` trage imaginea în loc să o construiască
  (`--build` pentru construcție locală). Versiunea apare în Setări → Stare, în meniul de pe
  telefon, în `/api/me` și `/healthz`.
- Versiune de schemă în bazele SQLite (`app/schema.py`, tabela `schema_versiuni`): migrările
  viitoare rulează o singură dată, în ordine. Secretele din `.env` pot veni din fișiere
  (`NVR_PASS_FILE`, `TELEGRAM_TOKEN_FILE`).
- Interfață multilingvă: română și engleză. Limba urmează browserul, poate fi fixată pe cont
  (Contul meu → Limba) sau din `?lang=`; `NVR_LANG` dă limba serverului (notificări, rezumat).
  Cheia unui text e textul românesc (`t()` în Python și JavaScript, `app/i18n.py`), pagina
  e tradusă pe server; dicționare JSON în `app/static/i18n/`, suprascrieri în `data/i18n/`;
  `scripts/i18n_check.py` verifică acoperirea.
- Mod demo: patru camere sintetice (vendor `demo`, go2rtc `ffmpeg:virtual`), din Setări → Unelte;
  fără acțiuni, fără rețea, înregistrate doar prin go2rtc.
- Site-ul proiectului: [openvigil.dev](https://openvigil.dev), servit de pe mașina noastră publică
  (`deploy/site/`), nu de pe GitHub Pages.
- CI pe GitHub Actions: pytest fără GPU (`requirements-ci.txt`), verificarea modulelor ES,
  shellcheck, validarea fișierelor Compose, căutarea de secrete; build-ul imaginii cu testele
  rulate în container (săptămânal și la schimbări de Dockerfile/lock). Template-uri de issue și PR.
- `docs/operare.md`: jurnale, actualizare, copii, porturi, GPU, dezinstalare; secțiuni de
  depanare în README.
- Repo-ul public OpenVigil, pornit de la zero din instalația de origine: configurare prin
  variabile de mediu (`config.py` + `.env`), o singură imagine Docker pentru web, record, ai
  și go2rtc, `docker-compose.yml` (+ suprapunerea `docker-compose.gpu.yml`), `install.sh`
  cu provizionarea Docker și a nvidia-container-toolkit, descărcarea modelelor la prima
  pornire (`scripts/modele.py`), licență AGPL-3.0 și `NOTICE.md` cu licențele modelelor.

### Schimbat
- Lanțul de custodie memorează căi relative la rădăcina proiectului (rândurile vechi se migrează).
- Imaginea Docker se construiește într-o singură etapă, cu lock-ul instalat `--no-deps`; testele
  sunt în imagine (`docker compose run --rm --no-deps web test`).
- Numele sistemului e o setare (`NVR_NAME`), nu un text fix.
- Criptarea pe disc nu mai e gestionată din aplicație: se face la nivelul gazdei (LUKS /
  fscrypt). Aplicația doar sesizează și așteaptă când directorul de înregistrări nu e scriibil.
- `ai_service` pornit implicit: inferența rulează în containerul `ai`.
