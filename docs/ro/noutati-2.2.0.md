# Ce e nou în OpenVigil 2.2.0

*English: [docs/en/whats-new-2.2.0.md](../en/whats-new-2.2.0.md)*

Ghidul ăsta e pentru cine folosește interfața: ce aduce 2.2.0, **unde** găsești fiecare lucru
și **cum** îl folosești. Detaliile tehnice (formate, API, decizii) sunt în
[CHANGELOG.md](../../CHANGELOG.md) și în [manual](manual.md).

Pe scurt: triaj mai rapid, o hartă a proprietății care știe unde se întâmplă lucrurile, alegerea
fluxului în HD, o interfață accesibilă pe orice ecran, Telegram configurat în trei pași, alerte
de sistem care nu se uită și, opțional, căutare semantică persistentă în PostgreSQL.

Capturile sunt făcute în modul demo (camere sintetice), deci nu arată nicio casă reală.

- [Triaj: incidente grupate, poze, glisare](#triaj-incidente-grupate-poze-glisare)
- [„Cât ai lipsit”](#cât-ai-lipsit)
- [Alegerea fluxului în HD](#alegerea-fluxului-în-hd)
- [Harta proprietății](#harta-proprietății)
- [Telegram pas cu pas](#telegram-pas-cu-pas)
- [Alerte de sistem prin serviciul extern și camerele căzute](#alerte-de-sistem-prin-serviciul-extern-și-camerele-căzute)
- [Căutare semantică persistentă și „Învață căutarea”](#căutare-semantică-persistentă-și-învață-căutarea)
- [Interfața: navigare, controale, accesibilitate](#interfața-navigare-controale-accesibilitate)
- [Cât de des au dreptate incidentele: Precizie](#cât-de-des-au-dreptate-incidentele-precizie)
- [Mai ușor pentru mașină și fiecare director pe discul ales](#mai-ușor-pentru-mașină-și-fiecare-director-pe-discul-ales)
- [Actualizarea de la 2.1.x](#actualizarea-de-la-21x)

---

## Triaj: incidente grupate, poze, glisare

**Unde:** Evenimente → **De tratat**.

![Triaj: un grup de incidente și miniaturi](../img/2.2.0/ro/triaj-1366.png)

- **Grupuri.** Când o cameră dă 3 sau mai multe incidente de același tip la cel mult 30 de
  minute unul de altul, ele apar ca un singur card. Din card: **✓ confirmă toate**,
  **✕ fals toate** sau **Arată toate (n)** (le desface ca să le tratezi una câte una). Paznicul
  (rolul operator) poate trata și el grupurile, pe camerele lui.
- **Poză pe incidente.** Incidentul are miniatura cadrului salvat cel mai apropiat de moment,
  când există unul (altfel fișa spune „Fără poză salvată” și oferă clipul); un clic pe ea deschide
  fișa evenimentului.
- **Mai multe incidente.** Lista arată întâi criticele, apoi celelalte, fiecare grup de la cel
  mai nou; **Încarcă mai multe incidente** aduce până la 480.
- **Pe telefon: glisare.** Pe un incident netratat, glisează **spre dreapta** ca să-l confirmi
  sau **spre stânga** pentru alarmă falsă. Apare **Anulează** câteva secunde, dacă ai greșit.
  Butoanele rămân; glisarea e doar o scurtătură.
- **Fișa incidentului, în ordinea în care lucrezi.** Sus verdictul (**✓ Confirmat** / **✕ Fals**),
  apoi **Următorul ›**, care deschide incidentul netratat de după; **▶ Redă momentul** și **Clip**
  pentru dovadă; exportul, dosarul, căutarea pe toate camerele și **🖨 Tipărește** stau în meniul
  **Probe și altele**.
- **Filtrul „Acasă”.** Arată oamenii pe care doar modul „acasă” i-a coborât sub pragul de incident
  (pe „plecat” ar fi fost incidente), ca să-i poți marca din timp și filtrul să învețe.
- **Verdictele învață filtrul, cu aprobare.** Un „fals” sau „confirmat” pe un episod sau un intrus
  intră în filtrul învățat al camerei. Verdictele operatorilor așteaptă aprobarea unui administrator
  în filtrul **De aprobat** (vizibil doar adminului, când are ce aproba); butoanele de lot spun câte
  propuneri aprobă.
- **Când serverul nu răspunde,** lista spune că incidentele nu s-au putut încărca, cu
  **Reîncearcă**, în loc de „Liniște”. Alarma critică numește camera și are **Vezi incidentul**.
- **Aceeași mașină, mai multe camere.** Camerele care văd aceleași locuri de parcare primesc aceeași
  **Zona deservită** (panoul camerei → Detecție AI): o sosire sau o plecare văzută de mai multe e un
  singur incident. Fără zonă, fiecare cameră își păstrează incidentele.

<p align="center"><img src="../img/2.2.0/ro/triaj-telefon.png" width="260" alt="Triaj pe telefon"></p>

## „Cât ai lipsit”

**Unde:** sus pe **Live**, singur, când revii după mai mult de 2 ore.

![Cardul „Cât ai lipsit”](../img/2.2.0/ro/absenta-1366.png)

Cardul rezumă ce s-a întâmplat de la ultima privire pe acel dispozitiv: incidentele grupate,
cu poze, cine a venit (fețe și numere de mașină cunoscute) și camerele căzute.
**Am văzut** îl închide și mută reperul la „acum”. Fiecare dispozitiv își ține propriul reper.

## Alegerea fluxului în HD

**Unde:** deschide o cameră în HD (clic pe dală) → selectorul de lângă **Chenare** / **Marcaj**.

![HD cu selectorul de flux](../img/2.2.0/ro/hd-1366.png)

| Opțiune | Ce vezi | Când o alegi |
|---|---|---|
| **Auto** | pornește pe fluxul mic și trece pe HD când e gata | implicit |
| **Flux mic (camera)** | doar fluxul 2 al camerei | rețea lentă, date mobile |
| **HD 720p** | fluxul mare, redus la 720p | telefon, Wi-Fi slab |
| **HD nativ** | fluxul mare, la rezoluția camerei | detalii (număr, față) |

Pe ecran rulează un singur flux o dată, deci pe telefon nu mai vezi imagini suprapuse.
În Înregistrări, „Flux mic” înseamnă 720p.

## Harta proprietății

**Unde:** tabul **Harta**. Configurarea se face de admin, cu **Editează**.

Harta era până acum o schiță cu camere și conuri. În 2.2.0 poate arăta ce vede fiecare cameră,
unde exact sunt oamenii acum și pe unde se umblă de obicei.

### Clic pe o cameră: imaginea ei pe plan

![Cardul camerei lângă conul ei](../img/2.2.0/ro/harta-card-1366.png)

Un clic pe o cameră deschide un card cu imaginea ei (se reîmprospătează la 5 secunde), lângă
conul de pe plan, ca să vezi dacă ce filmează se potrivește cu locul. Din card: **Deschide HD**
sau **Înregistrări**. Esc sau un clic în afară îl închide. Pe telefon, cardul apare sub hartă.

### Configurarea, în ordine (admin)

1. **Planul.** **Editează** → **Plan nou** → **Încarcă imaginea**: o schiță a curții, o captură
   din satelit sau un plan de arhitectură (PNG, JPEG sau WebP, până la 8 MB).
2. **Camerele.** În panoul din dreapta, clic pe o cameră din „Camere neașezate” o pune în mijloc;
   trage-o la locul ei. Cu ea selectată: **Direcția privirii** și **Deschiderea conului**.
3. **Montajul (opțional).** Tot în panou, sub imaginea camerei: **Înălțimea (m)** și
   **Înclinarea (° sub orizontală)**: 0 = privește drept înainte, 90 = drept în jos. Panoul
   îți spune pe ce porțiune de sol vede camera („de la ~2,4 m până la ~42 m”).

   ![Editarea: imaginea camerei, montajul, scara](../img/2.2.0/ro/harta-editare-1366.png)

4. **Limita proprietății și scara (opțional, recomandat).** **Limita** din bara de editare →
   clic pe colțurile proprietății, în ordine; închizi pe primul colț (sau Enter). Backspace
   șterge ultimul colț, Esc renunță. În panoul din dreapta scrii lungimea reală a laturilor pe
   care le știi (măcar una, ideal două sau mai multe); colțurile se pot trage după aceea.
   Din ele se calculează:
   - **scara planului**: dintr-o singură latură, o scară unică; din mai multe, și o verificare
     (lângă fiecare latură vezi lungimea pe plan și abaterea, iar peste 10% apare un
     avertisment). Dacă planul e o schiță întinsă pe o direcție, iar lungimile o arată limpede
     (cel puțin 3 laturi pe direcții diferite), scara se **corectează pe direcții**, iar panoul
     spune cu cât e întins planul;
   - **unghiurile colțurilor**, **perimetrul** și **suprafața**, corecte și pe o schiță deformată.

   ![Limita proprietății: laturile, unghiurile, suprafața](../img/2.2.0/ro/harta-limita-1366.png)

   Cu scara pusă apare o bară de scară în colț, iar camerele cu înălțime și înclinare își
   desenează **zona de sol pe care o văd efectiv**, cu pata oarbă de sub ele, în locul conului
   simbolic. Varianta rapidă, fără limită: **Scara** → clic pe două puncte ale unei distanțe pe
   care o știi → câți metri sunt.
5. **Calibrarea pe plan (opțional, pentru punctele live și harta de căldură).** Cu camera
   selectată → **Calibrează pe plan**. Se deschid alăturat cadrul camerei și planul:
   - dai clic pe un punct **de pe sol** în cadru (colțul aleii, baza stâlpului de la poartă,
     colțul casei la pământ), apoi pe **același loc** pe plan;
   - repeți pentru **4 până la 12 perechi**, răsfirate pe toată zona văzută, nu pe o linie;
   - punctele se pot trage după aceea; **Anulează ultimul punct** scoate ultima pereche;
     **Cadru nou** ia o imagine proaspătă;
   - de la 4 perechi, pe plan apare **grila solului din cadru**: dacă se suprapune cu realitatea,
     calibrarea e bună. Eroarea fiecărei perechi se vede pe loc (în metri, dacă ai pus scara);
     o pereche greșită iese în roșu;
   - **Salvează**.

   ![Calibrarea: perechi de puncte și grila proiectată](../img/2.2.0/ro/harta-calibrare-1366.png)

După calibrare, **zona de pe hartă a camerei vine din calibrare** (marginile imaginii proiectate
pe plan), nu din înălțimea și înclinarea introduse; panoul camerei îți spune ce înclinare reiese din
calibrare, ca să poți corecta o înălțime estimată greșit. În ecranul de calibrare, conturul
portocaliu punctat de pe plan e zona estimată din montaj, doar ca reper.

Calibrarea rămâne dacă muți marcajul camerei. O imagine nouă de plan șterge scara, limita și calibrările,
pentru că alt plan înseamnă alte măsuri.

### Ce primești după calibrare

- **Detecțiile live ca puncte pe plan:** omul (portocaliu) sau mașina (albastru) apar în locul
  unde ating solul; un punct estompat e o detecție mai veche de 4 secunde.
- **Harta de căldură a proprietății:** în bara hărții, **Fără căldură / Azi / 7 zile / 30 zile**.
  Adună pe unde au mers oamenii pe toate camerele calibrate: albastru pe unde se trece rar,
  galben pe cărări, roșu unde se stă mult. Alegerea rămâne ținută minte.

![Harta de căldură pe plan](../img/2.2.0/ro/harta-caldura-1366.png)

> Harta de căldură folosește doar trecerile de după actualizarea la 2.2.0 (cele vechi nu au
> punctul de sol), deci la început e goală și se umple în câteva zile. Calibrarea e corectă
> pentru lucruri de pe sol: un om pe o scară sau o pasăre apar în alt loc.

## Telegram pas cu pas

**Unde:** Setări → **Notificări** → **Conectează Telegram (pas cu pas)**.

![Asistentul Telegram](../img/2.2.0/ro/telegram-1366.png)

1. **Creează botul:** în Telegram, la @BotFather, trimiți `/newbot`, alegi un nume și lipești
   jetonul primit. Jetonul se verifică pe loc.
2. **Trimite-i botului un mesaj** (orice). Chat-ul se găsește singur.
3. **Salvează.** Primești un mesaj de probă, ca să știi că merge.

## Alerte de sistem prin serviciul extern și camerele căzute

**Unde:** Setări → **Notificări** → **Serviciul de alerte** (opțional, admin).

Dacă ai un serviciu de alerte care primește `POST /v1/fire` (SMS, Telegram, email, cu pauze și
confirmare), OpenVigil îi poate trimite alertele de sistem: cameră sau NVR căzut și revenit, disc
plin, înregistrare oprită sau reluată, copie de siguranță eșuată, rezumatul zilei. Completezi
**Adresa serviciului** și **Cheia API**, apoi **Testează serviciul de alerte**. Dacă serviciul nu
răspunde, alertele pleacă pe botul Telegram propriu, ca înainte. Contractul complet:
[docs/alerts.md](../alerts.md).

**Fără nicio configurare**, două lucruri s-au schimbat pentru toată lumea:

- **O cameră căzută nu mai e uitată.** Prima alertă vine la cădere, apoi mementouri la 4, 8, 16,
  32 de minute, 1, 2, 4, 8, 16 ore, apoi zilnic, până revine. La revenire afli după cât timp.
  Programul ține și peste o repornire a serverului.
- **Problemele de înregistrare se anunță o singură dată**, când apar, și se închid când dispar
  (înainte, o cameră moartă scria un „gol de înregistrare” la fiecare 2 minute).

## Căutare semantică persistentă și „Învață căutarea”

**Unde:** Evenimente → **Poze** → câmpul de căutare și butonul **Învață căutarea**; căutarea
merge și din bara de sus.

- **Întrebări mai bune.** „Când a venit mașina de gunoi?”, „de câte ori a trecut cineva pe la
  poartă?”: perioada și camera se aplică înainte de limitarea rezultatelor, iar răspunsul arată
  perioada acoperită, pozele-dovadă și prima apariție.
- **Învață căutarea.** Alegi o descriere („mașină albă”), camera și perioada, apoi marchezi
  rezultatele **Corect**, **Greșit** sau **Neclar**. Exemplele corecte apar primele data viitoare,
  chiar dacă modelul le dădea un scor mic; cele greșite nu mai apar pentru acea descriere.
  Detalii: [docs/semantic-feedback.md](../semantic-feedback.md).

![„Învață căutarea”: două exemple confirmate pentru „cerc colorat”](../img/2.2.0/ro/invata-cautarea-1366.png)

- **Index în PostgreSQL (opțional, admin).** Indexul căutării se poate muta din fișierele pe zile
  în PostgreSQL (pgvector), cu o coadă de indexare care nu pierde zile la repornire și cu copia
  vectorilor în backup. Mutarea se face explicit, din linia de comandă, și se poate întoarce:
  `scripts/semantic_migrate.py` (prepare → import → verify → activate). Pașii:
  [docs/semantic-search.md](../semantic-search.md).

## Interfața: navigare, controale, accesibilitate

<p align="center"><img src="../img/ro/live-telefon.png" width="220" alt="Live pe telefon"> <img src="../img/ro/meniu-telefon.png" width="220" alt="Meniul Mai mult pe telefon"></p>

- **Bara de jos și pe tabletă și pe telefonul culcat**, cu **Mai mult** pentru restul ecranelor.
  Pe telefonul culcat, uneltele se pliază ca să aibă loc videoul. Nimic nu mai lărgește pagina.
- **Bife în loc de Ctrl+clic** la orice listă cu mai multe alegeri (merg pe ecran tactil).
- **Mai puțin roșu:** mișcarea simplă e portocalie, roșul rămâne pentru alarme reale.
  Numele camerei înlocuiește „cam N”; IP-ul nu mai stă pe dalele Live.
- **Nume noi:** butonul din antet e **Sănătate**, jurnalul modificărilor din Setări e **Audit**.
- **Numere care se potrivesc:** insigna și „de tratat” arată același număr; Redarea arată
  durata înregistrată și întreruperile.
- **Accesibilitate:** contrast WCAG AA, „Sari la conținut”, taburi reale (săgeți, Home/End),
  focus care nu se pierde, ținte de minimum 24 px (32 px pe ecran tactil), Esc închide orice
  fereastră. Titlul ferestrei spune ecranul în care ești.

## Cât de des au dreptate incidentele: Precizie

**Unde:** Evenimente → **⋯** → **🎯 Precizie**.

- Pe 7, 14 sau 30 de zile: câte incidente au fost confirmate, câte false și câte n-au primit
  verdict, pe tip și pe cameră. O cameră cu multe incidente false e prima la care te uiți (o zonă,
  filtrul învățat, alt prag).
- **Contează și verdictele de pe Telegram.** ✓ / ✕ sub o notificare de detecție marchează acum și
  incidentul de la acel moment (orice ✓ îl confirmă, doar ✕ îl fac fals); o decizie luată în triaj
  nu se suprascrie. Verdictele din ultimele 30 de zile se aplică la pornire, deci raportul are date
  din prima zi.

## Mai ușor pentru mașină și fiecare director pe discul ales

- **Serviciul AI folosește mult mai puține resurse:** câteva sute de fire în loc de ~1900 pe o
  stație mare, memorie care nu mai crește în timp, așteptarea după GPU nu mai ține un nucleu ocupat,
  iar detecția refolosește rezultatul urmăririi în loc să ruleze modelul a doua oară. `go2rtc` nu
  mai pornește un `ffmpeg` pentru fiecare cadru al detecției (de la ~2,4 la ~0,5 nuclee).
- **Lista de incidente se încarcă de câteva ori mai repede,** iar căutarea semantică nu mai
  încetinește urmărirea la fiecare 5 minute.
- **Fiecare director mare pe discul lui (admin, opțional).** Pozele de alarmă (`SNAPSHOTS_DIR`),
  exemplele și rulările de antrenare (`DATASET_DIR`, `FINETUNE_DIR`), „Învață scena” (`SCENA_DIR`),
  indexul căutării vizuale (`SEMANTIC_DIR`), fețele (`FACES_DIR`) și baza PostgreSQL (`PG_DIR`) pot
  sta fiecare pe alt disc, setate în `.env`. Nesetate, totul rămâne în `DATA_DIR`. Ce se potrivește
  pe discul mare și ce pe cel rapid: `.env.example` și [docs/operations.md](../operations.md).

## Actualizarea de la 2.1.x

```bash
sudo ./install.sh --update     # git pull, imaginea nouă, repornire
```

- **Nu sunt necesare schimbări în Compose sau în `.env`.** Baza de date folosește deja imaginea
  `pgvector/pgvector:pg16` (acum fixată pe digest: o reconstruire a etichetei `pg16` nu o mai schimbă
  pe sub instalare), iar extensia `vector` se creează singură. Setări noi, opționale:
  `OPENVIGIL_AI_FIRE`, `OPENVIGIL_AI_ARENE`, `GO2RTC_PROCS` („Resurse” în `.env.example`) și
  directoarele `*_DIR` de mai sus.
- **Verdictele operatorilor** schimbă în continuare incidentul, dar hrănesc filtrul învățat doar
  după ce le aprobă un administrator (**De aprobat**). Completează **Zona deservită** la camerele care
  văd aceleași locuri de parcare, altfel fiecare cameră își păstrează incidentele de parcare.
- **Căutarea semantică rămâne pe fișierele pe zile** până o muți explicit
  (vezi [docs/semantic-search.md](../semantic-search.md)); nimic nu se recalculează singur.
- **Harta:** planurile, camerele și conurile existente rămân. Montajul, scara și calibrarea sunt
  opționale; harta de căldură se umple doar cu trecerile de după actualizare.
- **Aplicația de pe telefon (PWA):** închide-o complet o dată după actualizare, ca să ia
  interfața nouă.
