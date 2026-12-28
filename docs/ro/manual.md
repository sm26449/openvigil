# Manualul OpenVigil

*[In English](../en/manual.md)*

Cum folosești OpenVigil zi de zi: unde e fiecare lucru, ce face și când merită pornit. Pentru instalare și
prima cameră începe cu [ghidul de început](../getting-started.md) (în engleză). Pentru server, copii de
siguranță și actualizări vezi [Operations](../operations.md) (în engleză). Cum merg lucrurile pe dinăuntru și
de ce au fost făcute așa scrie în [jurnalul deciziilor](jurnal-decizii.md).

Capturile sunt din modul demo: o casă desenată, nicio cameră reală.

**Cuprins:**
[Ecranele](#ecranele) ·
[Live](#live) ·
[O cameră, de aproape](#o-cameră-de-aproape) ·
[Înregistrări](#înregistrări) ·
[Dovezi: salvare și predare](#dovezi-salvare-și-predare) ·
[Evenimente](#evenimente) ·
[Detecția](#detecția) ·
[Mai puține alarme false](#mai-puține-alarme-false) ·
[Anunțuri](#anunțuri) ·
[Acasă, plecat, noapte](#acasă-plecat-noapte) ·
[Reguli](#reguli) ·
[Fețe](#fețe) ·
[Mașini și numere](#mașini-și-numere) ·
[Căutarea](#căutarea) ·
[Harta](#harta) ·
[Setările unei camere](#setările-unei-camere) ·
[Spațiul pe disc](#spațiul-pe-disc) ·
[Conturi și securitate](#conturi-și-securitate) ·
[Legătura cu alte sisteme](#legătura-cu-alte-sisteme) ·
[Funcții în probă](#funcții-în-probă) ·
[Sănătate și întreținere](#sănătate-și-întreținere)

---

## Ecranele

| Ecran | La ce folosește |
|---|---|
| **Live** | toate camerele, acum |
| **Harta** | planul proprietății, cu camerele și ce văd ele |
| **Evenimente** | ce s-a întâmplat: de tratat, jurnalul complet, pozele |
| **Înregistrări** | redare, export, marcaje |
| **AI** | persoane, mașini, reguli, învățarea modelului |
| **Camere** | adăugarea și reglarea camerelor |
| **Setări** | tot restul |
| **Sănătate** | merge totul? serverul, canalele, AI-ul, fiecare cameră |
| **Program** | orarul săptămânal al modurilor și starea regulilor |

Pe telefon, primele sunt în bara de jos, iar restul sub **Mai mult**. Un cont vede doar ecranele și camerele la
care are drept. Adresa paginii spune mereu unde ești, deci poți salva sau trimite linkul unui moment anume.

**Pe telefon**, deschide interfața în browser și adaug-o pe ecranul principal: se poartă apoi ca o aplicație.
Interfața e în română și engleză; fiecare cont își alege limba din **Contul meu**.

## Live

![Live](../../site/img/ro/live.webp)

- **Clic pe o cameră** o deschide mare.
- **Aranjarea:** numărul de coloane, grupurile și căutarea sunt deasupra grilei. **Salvează vizualizarea** păstrează
  filtrul și aranjarea sub un nume.
- **Previzualizare** pune în locul filmului poze reîmprospătate la câteva secunde: bun pe o conexiune slabă sau
  la multe camere.
- **Mod perete** umple ecranul, pentru un monitor dedicat. Ieși cu Esc.
- **Flux** deschide lângă grilă lista cadrelor de azi, cu filtre pentru oameni, mașini, animale, fețe, numere și
  alarme. Un clic redă momentul.
- **Pop-up la critic** mărește câteva secunde camera pe care a început un incident critic.
- **I/O** strânge la un loc sirena, stroboscopul, releul și anunțul vocal ale tuturor camerelor care le au.

Butoanele pentru microfon, vorbit, sirenă sau stroboscop apar doar la camerele care le au cu adevărat.

**„Cât ai lipsit”.** Când revii după mai mult de două ore, sus în Live vezi pe scurt ce s-a întâmplat: incidente
grupate, fețe și numere cunoscute, camere căzute, goluri de înregistrare, evenimente ajunse târziu. Ține minte
când te-ai uitat ultima oară pe dispozitivul acela.

## O cameră, de aproape

![O cameră cu panoul ei](../../site/img/ro/panou.webp)

- **Înapoi în timp fără să pleci:** butoanele de 30 s, 5 min și 30 min și bara zilei de sub imagine redau
  înregistrarea; **Live** te aduce înapoi.
- **Alegerea fluxului:** *Auto* pornește pe fluxul mic și trece pe HD când e gata. Pe date mobile alege fluxul mic, iar
  când ai nevoie de detalii alege *HD nativ*.
- **Zoom digital:** rotița sau două degete; tragi ca să te muți, dublu clic revine. Schimbă doar ce vezi tu.
  Butoanele de zoom optic, la camerele cu lentilă motorizată, schimbă ce se înregistrează.
- **Camere care se rotesc:** săgețile, `+` și `-`, sau butoanele de peste imagine.
- **Chenare** desenează ce vede detecția: verde = raportat, gri punctat = văzut, dar ignorat, cu motivul.

**Panoul de lângă imagine** (**Ce s-a întâmplat**; pe telefon, butonul ☰) arată ce vede camera acum, ce s-a întâmplat
de la ultima ta vizită și ce ai văzut deja. Un clic redă momentul. Administratorul poate răspunde *Adevărat* sau
*Fals* pe fiecare rând, iar detecția învață din asta.

## Înregistrări

![Redare](../../site/img/ro/redare.webp)

Alegi camera și ziua; bara arată unde există material și unde s-a întâmplat ceva. Clic oriunde pentru redare.

- **Zoom pe bară:** 24 h, 6 h, 1 h, 15 min sau rotița.
- **Taste:** Space sau K pune pauză, J și L sar, `,` și `.` merg cadru cu cadru, `[` și `]` schimbă viteza. 4× și 8× cer
  placă video.
- **Eveniment anterior / Eveniment următor** sar între evenimente; lista din dreapta urmează redarea.
- **+ camere** redă mai multe camere pe același ceas. Dacă una nu are material în acel moment, scrie pe ea până
  când lipsește, apoi revine singură.
- **Marcaj** pune pe bară un steag cu nota ta. **Link** copiază adresa momentului exact.

Sub **Unelte ▾**:

- **Caută pe regiune**: desenezi un dreptunghi și vezi tot ce s-a detectat acolo în ziua aceea.
- **Harta de căldură**: pe unde au umblat oamenii, într-o zi, în 7 sau în 30 de zile.
- **Time-lapse**: toată ziua în aproximativ un minut.

## Dovezi: salvare și predare

- **Export.** Alegi intervalul sau tragi pe bară, apoi **Descarcă MP4**. Dacă lipsește ceva din interval, o fereastră
  îți arată întâi golurile și oferă doar părțile continue. Fișierele gata sunt în **📁 Exporturile mele**.
- **Să nu se șteargă.** Tragi peste interval și îl marchezi ca probă (lacătul): curățarea automată îl sare până scoți
  protecția. Dacă se umple discul, primești o alarmă.
- **Dosare.** **🗂 Dosare** din Evenimente strânge clipuri, poze și note despre aceeași întâmplare și le descarcă într-un
  ZIP cu lista amprentelor. Ce adaugi e protejat automat.
- **Clip pentru cineva fără cont.** **🔗 Link** face o copie de cel mult 10 minute și o adresă care merge o oră, o zi sau 7
  zile. Adresa se arată o singură dată. Cineva din afara rețelei o deschide doar dacă serverul e accesibil de acolo.
- **Dovada că nu s-a umblat la el.** Fiecare fișier înregistrat primește o amprentă SHA-256 la scurt timp după ce se
  închide, iar fiecare export e trecut într-un registru. Oricine poate verifica un fișier pe pagina `/verifica` a serverului
  tău, fără cont.

Înainte să predai un clip, uită-te la ora din imagine. Dacă ceasul camerei e greșit, îl potrivești la toate din
**Setări** → **Sistem** → **Ora camerelor** (bifează **avansate** ca să apară).

## Evenimente

![De tratat](../../site/img/ro/triaj.webp)

**De tratat** e lista pe care o parcurgi. Trei sau mai multe incidente asemănătoare, apropiate în timp, devin un
singur card la care răspunzi o dată. Pe telefon tragi spre dreapta pentru confirmat, spre stânga pentru fals.

Un clic pe incident îi deschide fișa: întâi răspunsul tău, apoi redarea, clipul, exportul, dosarul și căutarea aceleiași
persoane pe alte camere. **De ce și unde a plecat alerta** spune ce regulă a pornit, ce a oprit-o și pe ce canale a plecat.

**Jurnal** e istoricul permanent, cu filtre și descărcare CSV. **Poze** sunt imaginile salvate, cu căutare după
descriere. **📋 Rezumat** rezumă o zi, iar **🎯 Precizie** arată cât de des a avut dreptate fiecare cameră: cea cu
cele mai multe alarme false e prima la care te uiți.

**Răspunsurile tale contează.** *Confirmat* și *fals* învață filtrul în ce locuri greșește detectorul. Răspunsurile
unui operator intră în filtru abia după ce le aprobă un administrator (**De aprobat**).

## Detecția

La adăugarea unei camere alegi dacă pornești detecția. Mai târziu: **Camere** → camera → **Detecție AI (pe server)**.
Recunoaște oameni, câini, pisici, păsări, alte animale și vehicule.

| Reglaj, pe cameră | Când îl folosești |
|---|---|
| Zona de detecție (butonul ▣) | lași afară drumul, vecinul, copacii care se mișcă |
| **Cadre pe secundă la urmărire** | 5 sau 7,5 doar unde trec mașini; celelalte camere încetinesc puțin |
| **Zona deservită** | același nume la camerele care văd aceleași locuri de parcare, ca o mașină să fie un singur incident |
| Alertă la cădere | te anunță când cineva cade și rămâne jos; cere placă video |
| **Recomandări** | sugestii din ce a văzut camera, aplicate cu un clic |

**Urmărirea.** La camerele bifate în **AI** → **Mașini** → **Camerele urmărite**, OpenVigil urmărește fiecare om sau vehicul
prin imagine, nu se uită la cadre separate. Primești o singură poveste („o persoană, 40 de secunde, spre poartă”) în loc
de cincizeci de poze. Liniile de numărare și zonele de intrare, desenate pe imaginea camerei, au nevoie de ea.

**Obiecte la distanță.** Dacă oamenii sunt foarte mici în imagine, pornește **Detecție pe regiuni (obiecte la distanța)**
din **Setări** → **Detecție** pentru camera aceea. Consumă mai mult.

**Învață scena** (în setările camerei) învață cum arată imaginea de obicei și semnalează doar ce e nou, chiar și lucruri
pentru care detectorul nu are nume. Pornește în probă, fără alarme: răspunde câteva zile la ce propune, apoi hotărăști.

## Mai puține alarme false

În ordinea asta:

1. **Desenează zona de detecție** doar peste curtea ta. Rezolvă cele mai multe probleme.
2. **Un lucru fix e luat drept om** (un stâlp, un brad împodobit): în panoul camerei apasă *Fals* pe el. Nimic din locul
   acela exact nu se mai anunță; oamenii care trec pe lângă, da. Se anulează din *Locuri ignorate*.
3. **Răspunde la incidente**, inclusiv la cele din filtrul **Acasă**, pe care doar modul „acasă” le-a ținut la tăcere.
4. **Pornește filtrul învățat** la camerele care repetă aceleași greșeli.
5. **Mai ales noaptea?** Aplică pragul de noapte mai mare când îl propune **Recomandări**.

O dată pe zi, OpenVigil compară fiecare cameră cu săptămâna ei și te anunță dacă raportează brusc mult mai mult sau
dacă n-a mai văzut nimic de două zile. Același rând apare și în **Sănătate**.

Tiparele cunoscute, cu cauza fiecăruia, sunt în [Known issues](../known-issues.md) (în engleză).

## Anunțuri

**Setări** → **Notificări**:

- **Telegram:** **Conectează Telegram (pas cu pas)** te conduce. Pozele vin cu butoane ✓ și ✕, iar răspunsul de acolo
  contează la fel ca în interfață.
- **Email:** completezi serverul de poștă și apeși **Trimite test Email**.
- **Pe telefon:** fiecare îl pornește din **Contul meu** și primește doar camerele lui. Interfața trebuie deschisă prin
  HTTPS; pe iPhone, și instalată pe ecranul principal.
- **Serviciu extern de alerte** (SMS, confirmare): opțional, vezi [Alerts](../alerts.md) (în engleză).
- **Rezumatul zilei:** un mesaj pe zi cu ce s-a întâmplat și ce nu merge.

Ce detecții trimit mesaj și cât de des: **Setări** → **Detecție** → **Ce detecții trimit notificare**.

O cameră căzută e anunțată, apoi amintită din ce în ce mai rar, până revine.

## Acasă, plecat, noapte

Modul se schimbă din antetul fiecărui ecran. El hotărăște cât de grav e un lucru: pe *Acasă*, un necunoscut văzut ziua
rămâne doar în jurnal; pe *Plecat* și *Noapte* e alarmă. Căderile și camerele picate nu depind de mod.

Se poate schimba și singur:

- **după orar:** **Program**, pe ore, pentru fiecare zi a săptămânii;
- **după telefoane:** fiecare deschide **Contul meu** pe Wi-Fi-ul casei și apasă **Acesta e telefonul meu**. Apoi
  administratorul pornește **„Plecat” automat, după telefoane**. Când toate lipsesc de 15 minute, modul trece pe *Plecat*;
  primul întors îl trece pe *Acasă*. Cine e acasă fără telefon înscris nu e observat;
- **din Telegram:** `/acasa`, `/plecat`, `/noapte`, `/stare`, după ce accepți comenzile în setările Telegram.

## Reguli

![O regulă](../img/manual/ro/regula.webp)

**AI** → **Reguli**. O regulă are patru părți:

1. **Ce s-a întâmplat:** o detecție, o persoană cunoscută sau nu, un număr, o linie trecută, o zonă în care s-a intrat,
   zgomot, o cameră picată.
2. **Unde:** grupuri sau camere anume; gol înseamnă oriunde.
3. **Când:** ore, zile, mod și pauza până poate porni din nou.
4. **Ce se întâmplă:** sirenă, stroboscop, anunț vocal, releu, mesaj, webhook, MQTT, schimbarea modului.

Două care merită făcute: *persoană necunoscută, plecat și noapte, mesaj* și *cameră picată, oricând, mesaj*.
**⚙ Regulă din asta** din fișa unui eveniment completează formularul în locul tău. Încearcă regula cu butonul de test
înainte să te bazezi pe ea: acțiunile chiar rulează, inclusiv sirena.

## Fețe

**AI** → **Persoane**. Oprit până îl pornești din **Configurare**; cere placă video.

Fețele necunoscute sunt grupate pe persoane. Dai un nume grupului și omul e cunoscut de atunci încolo; ajung trei până la
cinci poze din unghiuri diferite. La fiecare vezi când și unde a apărut. O poză sau un ecran de telefon arătat camerei e
recunoscut ca atare și semnalat.

**🔎 Găsește-l pe toate camerele** din fișa unui eveniment caută același om după haine și statură, fără să-i vadă fața.
Merge în aceeași zi, nu după ce s-a schimbat de haine, și doar pe camerele urmărite.

**Fețele sunt date biometrice.** Vezi ce îți cere legea înainte să pornești funcția.

## Mașini și numere

**AI** → **Mașini**. Pornești citirea numerelor din **Configurare** și alegi doar camerele care văd numerele destul de mari,
de obicei una la poartă. Dai nume mașinilor tale; restul pot fi anunțate ca necunoscute. O citire îndoielnică e acceptată
doar dacă se repetă.

Tot acolo se numără ce trece prin fața camerelor urmărite.

## Căutarea

- **De oriunde:** câmpul de sus sau tasta `/`. Caută în poze, numere, persoane și jurnal.
- **După descriere:** „mașină albă”, „om cu rucsac”, „câine lângă poartă”. Pornești
  **Căutare semantică în alarme** din **AI** → **Configurare**; cere placă video.
- **Cu o întrebare:** „când a venit mașina de gunoi?”
- **Învață căutarea:** marchezi rezultatele bune și pe cele greșite la o descriere, iar căutarea următoare ține cont.

## Harta

![Harta cu căldura unei săptămâni](../../site/img/ro/harta.webp)

**Harta** → **Editează**:

1. **Plan nou**, apoi **Încarcă imaginea**: o schiță sau o vedere din satelit.
2. Așezi fiecare cameră și îi spui încotro privește și cât de larg vede.
3. Opțional: înălțimea și înclinarea, ca harta să estimeze ce teren acoperă.
4. Opțional: **Limita**, colțurile proprietății și laturile a căror lungime o știi. Harta măsoară apoi în metri.
5. Opțional: **Calibrează pe plan**. Clic pe un punct de pe sol în imaginea camerei, apoi pe același punct din plan, de
   cel puțin patru ori.

După calibrare, oamenii și mașinile apar pe plan ca puncte în mișcare, iar harta de căldură arată pe unde se umblă de
obicei. Pașii, cu imagini, sunt în [Ce e nou în 2.2.0](noutati-2.2.0.md).

## Setările unei camere

<img src="../img/manual/ro/camera.webp" alt="Setările unei camere" width="380">

**Camere**, apoi camera:

- **Nume și grup.** Grupurile sunt și zonele folosite de reguli și de conturi.
- **Înregistrarea:** continuă, la mișcare (se păstrează doar părțile cu evenimente) sau oprită, și câte zile.
- **Calitate și spațiu:** codec, bitrate și cadre pe secundă, cu o estimare în GB pe zi. Se scriu în cameră. Doar la
  Hikvision.
- **Detecții în cameră:** ce recunoaște camera singură, de exemplu trecerea unei linii sau pătrunderea.
- **Masca de intimitate** (lacătul, cu camera deschisă mare): dreptunghiuri negre peste live, redare și exporturi.
  Fișierul de pe disc rămâne întreg.
- **Întreținere:** repornire, verificarea din nou a dotărilor.

Ca să schimbi mai multe camere odată, bifează-le în listă. Ce merge pe fiecare cameră scrie în [Cameras](../cameras.md)
(în engleză).

## Spațiul pe disc

- **Cât păstrezi:** **Setări** → **Înregistrare**. Părțile cu evenimente pot sta mai mult decât cele liniștite.
  **Simulează curățarea** arată ce s-ar șterge cu valorile noi, înainte să se șteargă ceva.
- **Când se umple discul**, pleacă întâi cele mai vechi înregistrări fără evenimente, indiferent de vârstă.
- **Un al doilea disc:** **Nivel de arhiva (al doilea disc)** mută acolo părțile cu evenimente, în loc să le șteargă.
- **Cel mai mult se câștigă** din camere: H.265, un bitrate rezonabil, înregistrare la mișcare unde nu se întâmplă nimic.

**Încape retenția pe disc?** din **Setări** → **Stare** îți spune dacă zilele cerute chiar încap.

## Conturi și securitate

**Setări** → **Utilizatori**. Trei roluri:

| Rol | Ce poate |
|---|---|
| Administrator | tot |
| Operator | se uită, răspunde la incidente, folosește sirena, vorbește, rotește, pe camerele lui |
| Vizualizare | doar se uită, pe camerele lui |

Din **Contul meu** fiecare își pornește autentificarea în doi pași, deconectează alte dispozitive și își înscrie telefonul.
Fă-o măcar pentru administratori.

Nu deschide porturile serverului spre internet. Folosește un VPN sau un reverse proxy cu HTTPS, ca în
[README](../../README.ro.md). Ce e protejat și ce rămâne în seama ta: [Security](../../SECURITY.md) (în engleză).

## Legătura cu alte sisteme

| Ce legi | De unde | Mai mult |
|---|---|---|
| Home Assistant | **Setări** → **Sistem** → **Puntea MQTT** | camerele apar singure ca dispozitive, plus comutatorul de mod; nu se trimit imagini |
| Node-RED, webhook-uri | **Setări** → **Detecție** → **Automatizări (Node-RED, Home Assistant)** | [Node-RED](../node-red.md) |
| Prometheus, Grafana | același card, **Metrici pentru Prometheus** | [Operations](../operations.md) |
| Un asistent AI | **Setări** → **Unelte** → **Model de limbaj și asistent** | [MCP](../mcp.md) |

Unele carduri apar doar după ce bifezi **avansate** în meniul setărilor.

## Funcții în probă

Oprite până le pornești din **Setări** → **Detecție**. Cât ține proba doar notează; tu spui ce a fost adevărat, apoi
hotărăști dacă pot da alarme.

- **Recunoașterea sunetelor:** alarma detectorului de fum și geamul spart, la camerele cu microfon care chiar aude.
- **Foc și fum în imagine:** flăcări sau fum văzute de mai multe ori în același loc. Modelul nu vine cu instalarea;
  se antrenează local.

**Niciuna nu înlocuiește un detector de fum sau o alarmă certificată.**

## Sănătate și întreținere

- **Sănătate** arată serverul, canalele de anunț, AI-ul și fiecare cameră. Aici te uiți întâi când ceva pare în neregulă.
- **Setări → Stare** verifică fișierele înregistrate și arată acoperirea ultimelor zile.
- **Copia de siguranță:** **Setări** → **Unelte** → **Copie nocturnă criptată**. Notează cheia în altă parte și trimite
  copiile pe altă mașină. Înregistrările nu intră în copie.
- **Învățarea detectorului:** în **AI** → **Adnotare** corectezi ce a văzut; **Model / antrenament** din **Setări** →
  **Unelte** antrenează un model nou din pozele tale și poate reveni la cel dinainte. Fă-o noaptea: între timp detecția e
  mai lentă.
- **Cine ce a schimbat:** **Setări** → **Audit**.

Actualizări, refacerea dintr-o copie, mutarea pe altă mașină: [Operations](../operations.md) (în engleză).
