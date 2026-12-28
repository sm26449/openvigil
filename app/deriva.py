#!/usr/bin/env python3
"""Alarma pentru detectie: compara zilnic fiecare camera cu saptamana ei obisnuita si spune cand
anunta mult mai mult decat de obicei sau cand n-a mai vazut nimic.

De ce: detectia se strica pe tacute. O masina parcata a dat 679 de anunturi intr-o zi, un brad
impodobit a fost „om” timp de o saptamana, iar o schimbare de model a dublat anunturile — toate
gasite din intamplare, dupa zile. Aceeasi comparatie prinde si camera mutata, murdara sau orbita.

Se numara evenimentele „detectie” din jurnal pe ferestre de 24 h (aceleasi ore), pe trei feluri: om,
vehicul, animal. Fata de cele 7 ferestre dinainte:
  - „mult”:  cel putin MULT_MIN, de MULT_ORI peste mediana si peste orice zi din saptamana;
  - „tacut”: nimic in TACUT_ZILE zile, desi de obicei vede ceva aproape zilnic.
Un singur mesaj pe zi, cu toate camerele; o problema care continua nu se repeta. „Neobisnuit” nu
inseamna „gresit”: o zi cu musafiri arata la fel, de aceea mesajul cere o privire, nu da verdicte.
"""
import os
import time
from collections import Counter

import logare
from i18n import t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STARE_FILE = os.path.join(ROOT, "data", "deriva_stare.json")

ZI = 86400
ISTORIC_ZILE = 7
MULT_MIN = 80          # sub atatea anunturi pe zi nu deranjeaza pe nimeni
MULT_ORI = 3
MULT_PESTE_MAX = 1.5   # si fata de cea mai plina zi din saptamana: zilele aglomerate exista
MEDIANA_MIN = 10       # o camera care anunta 1-2 pe zi nu e „de 40 de ori mai mult” la 80
TACUT_ZILE = 2
TACUT_OBISNUIT = 5     # a doua cea mai linistita zi a saptamanii are macar atatea
ORA = 9                # mesajul pleaca dimineata: nu e o urgenta
UITA_DUPA = 3 * ZI     # o problema disparuta de atat timp se anunta din nou daca revine

FEL = {"person": "om", "car": "vehicul", "truck": "vehicul", "bus": "vehicul", "motorcycle": "vehicul",
       **dict.fromkeys(("bird", "chicken", "pigeon", "cat", "dog", "horse", "sheep", "cow", "bear"), "animal")}


def analiza(evenimente, acum, camere=None):
    """Pur: [(cam, eticheta, ts)] -> [{cam, fel, ce: „mult”|„tacut”, azi, obisnuit}].
    camere = cele cu detectia pornita (None = toate). O camera fara o saptamana intreaga de
    istoric nu se judeca."""
    nr, prima = {}, {}
    for cam, eticheta, ts in evenimente:
        fel = FEL.get(eticheta)
        if cam is None or ts > acum:
            continue
        prima[cam] = min(ts, prima.get(cam, ts))
        if fel:
            nr.setdefault((cam, fel), Counter())[int((acum - ts) // ZI)] += 1
    out = []
    for (cam, fel), pe_zi in sorted(nr.items()):
        if camere is not None and cam not in camere:
            continue
        if acum - prima[cam] < ISTORIC_ZILE * ZI:
            continue
        azi = pe_zi[0]
        vechi = sorted(pe_zi[i] for i in range(1, ISTORIC_ZILE + 1))
        mediana = vechi[ISTORIC_ZILE // 2]
        if azi >= MULT_MIN and azi >= MULT_ORI * max(mediana, MEDIANA_MIN) and azi >= MULT_PESTE_MAX * vechi[-1]:
            out.append({"cam": cam, "fel": fel, "ce": "mult", "azi": azi, "obisnuit": mediana})
        inainte = sorted(pe_zi[i] for i in range(TACUT_ZILE, TACUT_ZILE + ISTORIC_ZILE))
        if not any(pe_zi[i] for i in range(TACUT_ZILE)) and inainte[1] >= TACUT_OBISNUIT:
            out.append({"cam": cam, "fel": fel, "ce": "tacut", "azi": 0,
                        "obisnuit": inainte[ISTORIC_ZILE // 2]})
    return out


def noi(probleme, ant, acum):
    """Problemele care nu erau deja anuntate; `ant` ({cheie: ultima data vazuta}) se actualizeaza."""
    out = []
    for p in probleme:
        cheie = f"{p['cam']}:{p['fel']}:{p['ce']}"
        if acum - ant.get(cheie, 0) > UITA_DUPA:
            out.append(p)
        ant[cheie] = acum
    for cheie in [c for c, v in ant.items() if acum - v > UITA_DUPA]:
        del ant[cheie]
    return out


def rand(p, nume):
    """O problema, in cuvinte."""
    ce = {"om": t("oameni"), "vehicul": t("vehicule"), "animal": t("animale")}[p["fel"]]
    if p["ce"] == "tacut":
        return t("{cam}: {ce}, nimic de {z} zile (de obicei {n} pe zi)", cam=nume, ce=ce,
                 z=TACUT_ZILE, n=p["obisnuit"])
    return t("{cam}: {ce}, {azi} de anunțuri în 24 h (de obicei {n})", cam=nume, ce=ce,
             azi=p["azi"], n=p["obisnuit"])


def text(probleme, nume, model_nou=False):
    randuri = [t("🔎 Detecția arată neobișnuit față de ultima săptămână:")]
    randuri += ["• " + rand(p, nume(p["cam"])) for p in probleme]
    if model_nou:
        randuri.append(t("Modelul de detecție s-a schimbat în ultimele zile, poate fi de la el."))
    randuri.append(t("Uită-te la camerele acestea: un obiect fix luat drept altceva se oprește cu „Fals” din panoul camerei."))
    return "\n".join(randuri)


def model_schimbat(modele, acum):
    """Pur: [(model, ts)] — modelul de azi nu e cel care a lucrat in cea mai mare parte a istoricului?"""
    azi = Counter(m for m, ts in modele if m and acum - ts < ZI)
    vechi = Counter(m for m, ts in modele if m and acum - ts >= ZI)
    return bool(azi and vechi) and azi.most_common(1)[0][0] != vechi.most_common(1)[0][0]


def _citeste(acum):
    import db
    with db.conn() as c:
        r = c.execute("SELECT cam, date::jsonb->>'eticheta', ts, date::jsonb->>'model' FROM events "
                      "WHERE tip = 'detectie' AND ts > %s",
                      (int(acum - (TACUT_ZILE + ISTORIC_ZILE) * ZI),)).fetchall()
    return [tuple(x.values()) if isinstance(x, dict) else tuple(x) for x in r]


def stare():
    """Ce a gasit ultima verificare, pentru Centrul de sanatate: randurile gata scrise, in limba
    cererii (lista goala = in regula), sau None cat n-a rulat inca."""
    import notify
    import store
    s = store.load_json(STARE_FILE, {}) or {}
    return [rand(p, notify._cam_name(p["cam"])) for p in s.get("probleme") or []] if s.get("la") else None


def verifica_si_anunta(acum=None):
    """Din veghea `notify`: o data pe zi, dupa ORA. Intoarce problemele noi (sau None = nu era timpul)."""
    import store
    acum = acum or time.time()
    zi, ora = time.strftime("%Y-%m-%d", time.localtime(acum)), time.localtime(acum).tm_hour
    s = store.load_json(STARE_FILE, {}) or {}
    if ora < ORA or s.get("zi") == zi:
        return None
    import detect
    ev = _citeste(acum)
    probleme = analiza([e[:3] for e in ev], acum, detect.enabled())
    de_spus = noi(probleme, s.setdefault("anuntate", {}), acum)
    s.update(zi=zi, la=int(acum), probleme=probleme)
    store.atomic_write_json(STARE_FILE, s)
    if de_spus:
        import escaladare
        import notify
        mesaj = text(de_spus, notify._cam_name, model_schimbat([(e[3], e[2]) for e in ev], acum))
        logare.info(f"[deriva] {len(de_spus)} camere neobisnuite")
        escaladare.alerta("nvr_detectie", mesaj, key="deriva")
    return de_spus
