# Probleme cunoscute și cum le recunoști

Tipare de alarme false, ratări și defecțiuni de infrastructură găsite pe instalații reale, cu
semnul după care le recunoști, cauza și ce face OpenVigil acum. Când găsești un tipar nou,
adaugă-l aici: simptom, cum se vede, cauză, ce face sistemul, ce faci tu.

Cuprins:
[urmărirea lentă](#1-urmărirea-lentă-oamenii-nu-mai-devin-episoade) ·
[un obiect fix luat drept om](#2-un-obiect-fix-luat-drept-om-care-a-zăbovit) ·
[intrus = mașină pe drum](#3-intrus-mașină-pe-drumul-de-dincolo-de-gard) ·
[aceeași mașină pe mai multe camere](#4-aceeași-mașină-pe-mai-multe-camere) ·
[parcarea „plecată” la amurg](#5-mașina-parcată-plecată-la-amurg-sau-cu-soarele-în-obiectiv) ·
[filtrul învățat nu ajută noaptea](#6-filtrul-învățat-nu-ajută-noaptea) ·
[paznicul gazdei oprit](#7-paznicul-gazdei-a-murit-după-o-oprire-a-docker) ·
[fluxurile cad toate deodată](#8-toate-fluxurile-cad-deodată-periodic-deschis) ·
[LPR nu citește numere](#9-lpr-rulează-dar-nu-citește-numere-deschis) ·
[lipsa de resurse pe o mașină mică](#10-o-mașină-mai-mică-ce-cedează-primul) ·
[înregistrări cu evenimente dispărute](#11-înregistrarea-unui-eveniment-a-dispărut-înainte-de-termen) ·
[a doua persoană nu e numărată](#12-a-doua-persoană-din-cadru-nu-e-numărată) ·
[ora din redare nu se potrivește](#13-ora-din-redare-nu-se-potrivește-cu-imaginea)

---

## 1. Urmărirea lentă: oamenii nu mai devin episoade

**Simptom.** Pozele de detecție arată oameni, dar în jurnal nu apar episoade („a trecut prin
cadru”, „a zăbovit”), nici trasee pe hartă. Mașinile parcate se urmăresc în continuare.

**Cum se vede.** Stare → AI → „Ture urmărire”: normal ~90–150 pe minut (o tură la 0,4–0,7 s,
toate camerele într-un lot). Sub ~50/min, urmărirea e frânată. Alerta de sistem
`nvr_urmarire_lenta` pleacă după 5 minute peste 0,8 s pe tură (din 2.2.1; înainte 1,2 s), iar același
tip, cu episodul `cititoare`, când cititoarele de flux decodează sub 90% din timpul real.
`GET :8077/health` arată `tura_s`, `cititoare_lente`, `fara_cadre` și `emit_coada`.

**Cauza (reparată în 2.2.0).** Un pas lent făcut în bucla comună a urmăririi: „Învață scena” cerea
cadrul HD de la go2rtc (uneori secunde) pentru fiecare candidat. O tură a ajuns la ~1,5 s, iar
un om care traversa cadrul nu mai strângea destule cadre ca să fie confirmat. Clasificarea scenei
rulează acum pe un fir separat; un obiect e confirmat și după timp (3 cadre pe 2,4 s).

**Dacă reapare.** Întâi jurnalul lui `ai`: orice tură de peste 1 s apare acolo pe etape,
`[ai-track] tura 2.4 s: cadre …, asteptare placa … (a tinut-o: …), predict …, dupa …; N camere,
M cutii, incarcarea gazdei L/nuclee`. O încărcare a gazdei apropiată de numărul de nuclee, cu
`predict` și `dupa` lungite toate deodată, înseamnă alte lucrări care sufocă mașina (așa s-au
explicat episoadele de pe o stație care rula și alte servicii: OpenVigil folosea ~2,5 nuclee din 56,
dar gazda ajungea saturată); remediul e izolarea, nu codul. O `asteptare placa` mare arată cine a
ținut placa. Altfel, vezi unde stă bucla, fără să oprești serviciul (o captură de stivă din afară):

```bash
docker run --rm --user root --pid=container:openvigil-ai-1 --cap-add SYS_PTRACE \
  --entrypoint /opt/openvigil/venv/bin/py-spy <imaginea-ai> dump --pid 1 --nonblocking
```

Firul `ai-batch` ar trebui să fie aproape mereu în `predict` (inferența). Dacă e prins în altceva
(o cerere HTTP, o scriere pe disc), acel pas trebuie mutat din buclă.

## 2. Un obiect fix luat drept om „care a zăbovit”

**Simptom.** Zeci de episoade pe aceeași cameră, „a zăbovit pe loc” de la zeci de secunde la
ore, ziua sau noaptea, cu chenarul mereu în același loc: o tulpină uscată, vârful unui arbust în
infraroșu, un stâlp, o umbră.

**Cauza.** Detectorul vede un „om” acolo. Filtrul învățat (locurile marcate fals de om) se aplica
doar detecției; urmăritorul îl ocolea (reparat în 2.2.0: un om urmărit care stă nemișcat într-un
loc învățat ca fals nu intră în episod; dacă se mișcă, e om de atunci încolo).

**Ce faci.**
1. Marchează episoadele **fals** în triaj (pe grupuri: „toate false”). Din 2.2.0 verdictul din
   triaj intră în memoria filtrului, ca ✕ de pe Telegram. **Pe modul „acasă” nu le găsești în
   lista obișnuită:** modul coboară omul necunoscut la „info”, iar ziua iese din triaj. Sunt în
   filtrul **„Acasă”** al triajului; pe „plecat” ar redeveni incidente (noaptea, critice), deci
   marchează-le de acolo cât stai acasă.
2. Pornește **Filtru învățat** în panoul camerei (sau aplică recomandarea „Pornește filtrul
   învățat”, care apare când camera are multe incidente marcate false). Un loc marcat fals de cel
   puțin trei ori nu mai dă alarme de om; un ✓ în același loc îl anulează.
3. Dacă obiectul e într-o margine a cadrului, scoate-l din zona de detecție.

Filtrul ține minte și regimul: falsurile marcate ziua taie doar ziua. Dacă obiectul dă alarme și
noaptea (în infraroșu arată altfel), marchează și câteva falsuri de noapte.

**Calea scurtă (din 2.3.0).** În panoul camerei (☰ „Ce s-a întâmplat”), ce apare mereu în același loc are rândul
lui și mesajul „Apare mereu în același loc”. Un singur **Fals** oprește detecția, episoadele și intrusul din chenarul
acela, zi și noapte, pe orice etichetă, fără să pornești filtrul învățat; se anulează din „Locuri ignorate”. Tipic: un
brad împodobit, luat drept om ziua și drept mașină noaptea. De ce nu se face singur: pe siluete mici, nici un al doilea
model, nici comparația imaginii cu o descriere nu despart sigur bradul de oameni; locul da, dar îl confirmă omul.

Un om real care stă nemișcat nu e tăiat automat: noaptea, un om care stă pe loc în curte e exact
ce trebuie prins. Doar memoria locului (verdictele tale) poate spune că acolo nu e om.

## 3. „Intrus mașină” pe drumul de dincolo de gard

**Simptom.** Incidente „intrus” cu o mașină care trece pe drum, de obicei sus în cadru, adesea la
amurg, pe camerele cu alarmă de perimetru (linie / intrare în zonă) în modul strict.

**Cauza.** Zona de alarmă setată *în cameră* acoperea tot cadrul, iar confirmarea AI accepta un
vehicul oriunde în imagine.

**Ce face sistemul (2.2.0).** Confirmarea ține cont de **zona de detecție** desenată în OpenVigil
(butonul ▣): contează doar obiectul care *calcă* în zonă (mijlocul laturii de jos a chenarului:
picioare, roți). **Ce faci:** desenează zona doar peste curte, fără drum. Fără zonă desenată,
comportamentul rămâne cel vechi.

## 4. Aceeași mașină pe mai multe camere

**Simptom.** O singură plecare sau sosire reală dă câte un incident pe fiecare cameră care vede
locul de parcare.

**Ce face sistemul (2.2.0).** O tranziție de același fel pe altă cameră **din același grup de
parcare**, la cel mult 5 minute de prima, e consemnată ca dublură („… — aceeași cu cea de pe
Camera X”, fără incident). **Ce faci:** în panoul fiecărei camere care vede locurile de parcare,
scrie același nume la „Zona deservită” (de exemplu „curte”). Fără grup, camerele nu se
comasează între ele: două plecări reale din locuri diferite rămân două incidente.

## 5. Mașina parcată „plecată” la amurg sau cu soarele în obiectiv

**Simptom.** „Plecări” și „sosiri” false în jurul apusului și răsăritului; dimineața, o cameră cu
soarele în obiectiv „pierde” mașina.

**Cauza.** Camera trece pe infraroșu și detectorul nu mai vede mașina; soarele orbește modelul.

**Ce face sistemul.** Pierdut din vedere ≠ plecat: plecarea se verifică pe imagine (cadru HD, model
general, mai multe scări) și cere ca locul să arate altfel decât când mașina era sigur acolo.
Mașina doar pierdută din vedere e consemnată, fără incident.

**Aceeași mașină, anunțată la fiecare mișcare.** Sute de detecții „mașină” pe zi, mai ales la răsărit
și amurg, cu `sursa=regiune` și chenarul pe locul de parcare (des doar o jumătate de mașină). Căutarea
pe decupajul mărit nu consulta registrul de parcări; din 2.3.0 îl consultă.

**„A parcat / a plecat” de zeci de ori pe zi, pe același loc.** Mașina e tăiată de marginea cadrului sau
pe jumătate acoperită, iar chenarul ei își schimbă înălțimea. Până la 2.3.0, saltul centrului era luat
drept plecare (pe o instalație, 155 din 215 plecări în 14 zile). Acum contează cât mai acoperă din loc.

## 6. Filtrul învățat nu ajută noaptea

**Simptom.** Ai marcat falsurile de noapte, dar continuă.

**Cauza (reparată în 2.2.0).** Memoria filtrului împarte verdictele în zi/noapte după ora la care
le-ai dat, nu după ora detecției: un ✕ dat dimineața pe un fals de noapte intra în memoria de zi.
Acum contează ora detecției. Verdictele mai vechi rămân pe ora verdictului; dacă un loc tot nu se
taie, marchează din nou câteva falsuri recente.

## 7. Paznicul gazdei a murit după o oprire a Docker

**Simptom.** Un container cade și nu vine niciun anunț. `systemctl list-timers 'openvigil*'` arată
`openvigil-paznic.timer` fără „NEXT”; `systemctl status` arată `failed (Result: resources)`.

**Cauza.** Unitatea paznicului avea `Requires=docker.service`. Cât timp Docker a fost oprit sau
mascat (de exemplu la mutarea `/var/lib/docker` pe alt disc), timer-ul n-a putut porni serviciul și
a rămas `failed`. Un timer căzut nu se reia singur.

**Ce faci.** `systemctl reset-failed openvigil-paznic.timer && systemctl start openvigil-paznic.timer`.
Unitatea folosește acum `Wants=`, iar paznicul anunță el că Docker nu răspunde și când un container
rămâne oprit peste 10 minute. **După orice oprire planificată a Docker-ului**, verifică
`systemctl list-timers 'openvigil*'`.

## 8. Toate fluxurile cad deodată, periodic (deschis)

**Simptom.** În jurnalul înregistrării, toate camerele pierd fluxul în aceeași secundă, la
intervale aproape egale (de ordinul orelor), și revin singure în câteva secunde.

**Ce știm.** Nu e o cameră anume (cad toate), deci cauza e comună: rețeaua (switch, DHCP, un
router care se reîmprospătează), go2rtc sau gazda. Se manifestă ca goluri scurte de înregistrare.
**De verificat:** ora exactă a căderilor față de jurnalul gazdei (`journalctl`) și al switch-ului;
căderile pe camere se văd în jurnalul lui `ai` (`docker logs openvigil-ai-1 | grep 'fluxul s-a intrerupt'`
— go2rtc nu le mai scrie, ca să nu-și pună parolele camerelor în jurnal). Dacă intervalul e constant,
caută un proces periodic. Un `go2rtc` repornit cu codul 2 și fără nicio eroare în jurnal înseamnă că
a murit filtrul care îi maschează jurnalul (go2rtc moare cu el, ca să nu scrie niciodată nefiltrat).

## 9. LPR rulează, dar nu citește numere

**Simptom.** Stare → AI arată apeluri LPR, dar apar foarte puține numere.

**Cauza (reparată în 2.3.0).** Detectorul de plăcuțe micșorează orice imagine la 384 px. Pe un cadru
întreg de 2688–3840 px, plăcuța rămânea de câțiva pixeli și nu se vedea. Acum se caută întâi mașina,
apoi plăcuța pe decupajul ei, pe până la patru cadre. Măsurat pe 42 de treceri: plăcuța găsită la 42,
față de 4.

**Ce rămâne.** Găsită nu înseamnă citită: numărul se acceptă doar la încredere mare sau citit identic pe
două cadre. Dacă o cameră tot nu dă numere, plăcuța e neclară, iar un model de citire mai mare nu ajută
(probat). Ajută timpul de expunere scurt (1/500 s sau mai puțin, ziua), un unghi sub 30° și o plăcuță de
cel puțin ~80 px lățime în fluxul principal.

## 10. O mașină mai mică: ce cedează primul

Găsite de un audit de performanță înaintea mutării de pe o stație mare (56 de fire, 251 GB) pe un
PC cu 6 nuclee și 32 GB. Pe mașina mare nu se vedeau: le ascundeau nucleele și memoria libere.

**Copia de noapte cerea de ~8 ori mărimea ei în memorie.** Arhiva se construia, se copia și se
cripta întreagă în RAM: pentru 2,6 GB de date, ~20 GB în `web` la ora copiei. *Reparat în 2.2.1:*
copia se scrie în flux, pe bucăți criptate (sub 200 MB de memorie). Semn, la o versiune veche:
`web` dispare din `docker ps` la `backup_ora`, iar Setări → Unelte arată copia eșuată.

**Fără NVENC, totul trece pe procesor fără să anunțe.** Proba codării pe placă se făcea o dată, la
pornirea `web`; dacă driverul nu era încă gata, HD-ul și redarea rămâneau pe libx264 (~2 nuclee pe
flux nativ) până la repornire. *Reparat:* proba se reia, alertă `nvr_video_gpu`, `/healthz` arată
`video_gpu`.

**Lucrările grele furau procesorul de la urmărire.** Un export cu filigran decoda pe toate nucleele.
*Reparat:* exportul, time-lapse-ul și antrenarea rulează cu prioritate scăzută și plafon de fire
(`OPENVIGIL_JOB_FIRE`), iar exportul decodează pe placă.

**La lipsă de memorie, kernelul alegea după mărime.** *Reparat:* ordinea e fixată în Compose (`web`
primul, înregistrarea ultima), cu plafoane opționale (`WEB_MEM`, `AI_MEM`…) și memoria PostgreSQL
din `.env`. Valorile pentru 32 GB sunt în `.env.example`. Un plafon pe bază sau pe înregistrare
strică mai mult decât apără: numără și cache-ul de fișiere, deci baza își pierde vectorii din memorie
(semn: `max` care tot crește în `memory.events` al containerului, cu memoria proprie mică).

**Forme de imagine amestecate și mereu noi.** Placa plătea ~1 s la fiecare mărime de decupaj văzută prima
oară, iar camerele 4:3 și 16:9 dintr-un lot se completau toate la pătrat. *Reparat în 2.3.0:* formă fixă
pe decupaje și câte un lot pe formă (18 camere: 244 → 169 ms). Semn, la o versiune veche: Stare → AI
arată „regiuni” la 2 s în loc de ~0,1 s.

**Rămas deschis.** Mai multe camere sau mai multe cadre pe secundă cer fie un model mai rapid (TensorRT FP16),
fie substream-uri cu mai puține cadre pe secundă. Semn: tura medie peste 0,4 s și alerta de mai sus.

## 11. Înregistrarea unui eveniment a dispărut înainte de termen

**Simptom.** Incidentul și poza există, dar redarea momentului spune că nu e nicio înregistrare, deși
retenția pentru evenimente e de săptămâni.

**Cum se vede.** Doar pe camerele „la mișcare”, pentru evenimente mai vechi de 2–4 zile; camerele
continue au materialul.

**Cauză (până la 2.2.2).** Curățarea la mișcare citea pozele din ultimele 3 zile, dar judeca toate
segmentele: ce era mai vechi părea fără evenimente și se ștergea. Materialul șters nu se recuperează.

**Ce face acum.** Curățarea la mișcare atinge doar ultimele 2 zile, iar retenția zilnică citește
evenimentele până la cel mai vechi segment. O zi necitibilă sau cu pozele expirate înseamnă
„necunoscut” și se păstrează ca eveniment. Dacă arhiva nu răspunde, segmentul rămâne pe discul
principal și pleacă o alertă.

## 12. A doua persoană din cadru nu e numărată

**Simptom.** Doi oameni intră la câteva secunde distanță, dar apare o singură trecere sau un singur
episod, mai ales cu multe camere urmărite.

**Cauză (până la 2.2.2).** La fiecare cadru se construia un tracker nou de rezervă, iar constructorul
reseta contorul comun de identități: al doilea obiect primea identitatea primului. Bancul de probă nu
arăta nimic, pentru că acolo trackerul se construia o singură dată.

**Ce face acum.** Un tracker pe cameră, construit o dată, cu identități care doar cresc; bancul
folosește aceeași fabrică. Numărătorile dinainte și de după corecție nu sunt comparabile.

## 13. Ora din redare nu se potrivește cu imaginea

**Simptom.** După un gol de înregistrare sau la 4×/8×, ora de sub player diferă de ceasul din imagine.

**Cauză (până la 2.2.2).** Fișierele se redau lipite, deci golul era sărit fără ca ora să țină cont,
iar fără accelerare video serverul reda la 2× în timp ce interfața socotea viteza cerută.

**Ce face acum.** `/api/play` întoarce viteza reală și corespondența dintre material și oră, iar
interfața le folosește la cursor, marcaje și legături. Dacă momentul cerut e într-un gol, spune de
unde începe redarea.

## 14. Exportul cu filigran arată o oră greșită sau e refuzat

**Simptom.** În clipul exportat ora gravată nu se potrivește cu ceasul camerei, ori exportul cu filigran
spune că intervalul conține goluri.

**Cauză (până la 2.2.2).** Un segment era socotit mereu de 300 de secunde. Când înregistrarea se oprea la
mijlocul lui, golul de după nu se vedea și filigranul mergea mai departe ca și cum timpul ar fi continuu.

**Ce face acum.** Durata segmentelor dinaintea unui gol se măsoară. Dacă din interval lipsește ceva,
verificarea dinaintea exportului arată ce și oferă bucățile continue, fiecare cu ora corectă.

**A doua cauză (până la 2.3.0).** Decuparea aduce și cadrele de la cadrul complet dinaintea începutului
cerut. Clipul începea cu ele, dar filigranul le punea ora cerută, deci pe toată durata ora gravată era în
avans, cu atât mai mult cu cât camera trimite mai rar cadre complete (H.265+ le rărește; măsurat: 17 secunde). La exporturile vechi cu filigran, ora corectă e cea scrisă de cameră
în imagine; pentru probe, exportă din nou cât timp înregistrarea mai există. Acum clipul cu filigran începe exact la secunda cerută. Exportul simplu, fără
filigran, rămâne copia neatinsă a înregistrării, deci poate începe cu câteva secunde mai devreme.

## 15. O cameră „cu microfon” nu recunoaște niciun sunet

**Simptom.** Recunoașterea sunetelor sau alarma de zgomot nu dau niciodată nimic pe o cameră, iar graficul
de zgomot e o linie dreaptă, pe la −70 dBFS.

**Cauză.** Camera anunță microfon pentru că are intrare audio, chiar dacă la ea nu e conectat nimic. Fluxul
are pistă audio, dar conține doar zgomotul electric al intrării.

**Ce face acum.** Dacă nivelul nu s-a mișcat deloc în cel puțin 12 ore, Setări → Detecție → „Recunoașterea
sunetelor” spune că acea cameră nu aude nimic. Conectează un microfon sau pornește-l din interfața camerei.
