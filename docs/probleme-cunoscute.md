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
[LPR nu citește numere](#9-lpr-rulează-dar-nu-citește-numere-deschis)

---

## 1. Urmărirea lentă: oamenii nu mai devin episoade

**Simptom.** Pozele de detecție arată oameni, dar în jurnal nu apar episoade („a trecut prin
cadru”, „a zăbovit”), nici trasee pe hartă. Mașinile parcate se urmăresc în continuare.

**Cum se vede.** Stare → AI → „Ture urmărire”: normal ~90–150 pe minut (o tură la 0,4–0,7 s,
toate camerele într-un lot). Sub ~50/min, urmărirea e frânată. Alerta de sistem
`nvr_urmarire_lenta` pleacă după 5 minute peste 1,2 s pe tură. `GET :8077/health` arată `tura_s`.

**Cauza (reparată în 2.2.0).** Un pas lent făcut în bucla comună a urmăririi: „Învață scena” cerea
cadrul HD de la go2rtc (uneori secunde) pentru fiecare candidat. O tură a ajuns la ~1,5 s, iar
un om care traversa cadrul nu mai strângea destule cadre ca să fie confirmat. Clasificarea scenei
rulează acum pe un fir separat; un obiect e confirmat și după timp (3 cadre pe 2,4 s).

**Dacă reapare.** Vezi unde stă bucla, fără să oprești serviciul (o captură de stivă din afară):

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
scrie același nume la „Aceeași parcare cu” (de exemplu „curte”). Fără grup, camerele nu se
comasează între ele: două plecări reale din locuri diferite rămân două incidente.

## 5. Mașina parcată „plecată” la amurg sau cu soarele în obiectiv

**Simptom.** „Plecări” și „sosiri” false în jurul apusului și răsăritului; dimineața, o cameră cu
soarele în obiectiv „pierde” mașina.

**Cauza.** Camera trece pe infraroșu și detectorul nu mai vede mașina; soarele orbește modelul.

**Ce face sistemul.** Pierdut din vedere ≠ plecat: plecarea se verifică pe imagine (cadru HD, model
general, mai multe scări) și cere ca locul să arate altfel decât când mașina era sigur acolo.
Mașina doar pierdută din vedere e consemnată, fără incident.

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
**De verificat:** ora exactă a căderilor față de jurnalul gazdei (`journalctl`), al switch-ului și
al go2rtc; dacă intervalul e constant, caută un proces periodic.

## 9. LPR rulează, dar nu citește numere (deschis)

**Simptom.** Stare → AI arată apeluri LPR, dar nu apar numere citite.

**Ce știm.** LPR se declanșează din detecția pe substream; vehiculele sunt găsite tot mai des prin
regiunile HD (tiling), iar acolo citirea nu pornește. **De verificat** pe o cameră de intrare, ziua.
