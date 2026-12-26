#!/usr/bin/env python3
"""Ce s-a intamplat pe o camera de cand te-ai uitat ultima data: vizitele fiecarui cont si sumarul lor.

Jurnalul unei camere de la strada are peste doua mii de randuri pe zi (fiecare trecere, fiecare candidat
al scenei). Aici ele devin intamplari: „Vehicul × 12, 20:10–20:55”, cu poza si detaliile ultimei aparitii.
Vizita se tine pe server, pe cont si pe camera, ca panoul sa spuna acelasi lucru pe telefon si pe calculator.
"""
import time

import db
import incidents
import jurnal
import rules
from episoade import COMPORTAMENT_VECHI
from i18n import t
from mqtt_ha import ANIMALE
from stationar import VEHICULE

SCHEMA = """
CREATE TABLE IF NOT EXISTS vizite (
    utilizator TEXT    NOT NULL,
    cam        INTEGER NOT NULL,
    la         BIGINT  NOT NULL,
    PRIMARY KEY (utilizator, cam)
);
"""
MIGRARI = {}
_gata = False

TIPURI = ("detectie", "intrus", "trecere", "persoana", "persoana_necunoscuta", "fata_falsa", "episod", "descriere",
          "numar", "parcare_inceput", "parcare_sfarsit", "foc", "sunet", "zgomot", "obiect_nou", "obiect_disparut",
          "camera_offline", "gol_inregistrare", "alarma_camera")
OM = ("persoana", "persoana_necunoscuta", "fata_falsa", "episod")
LEGATURA_S = 600             # aceeasi intamplare: pauza de cel mult 10 minute intre aparitii
ISTORIC_S = 24 * 3600        # fara nimic nou, ultimele 24 h
MAX_S = 7 * 86400
MAX_RANDURI = 40


def _init():
    global _gata
    if not _gata:
        db.aplica("vizite", SCHEMA, MIGRARI)
        _gata = True


def ultima(utilizator, cam):
    _init()
    with db.conn() as c:
        r = c.execute("SELECT la FROM vizite WHERE utilizator = %s AND cam = %s", (utilizator, int(cam))).fetchone()
    return r[0] if r else None


def pune(utilizator, cam, la=None):
    """Sfarsitul unei vizite. Nu se da niciodata inapoi: doua ferestre deschise nu readuc ce ai vazut deja."""
    _init()
    acum = int(time.time())
    la = acum if la is None else max(0, min(acum, int(la)))
    with db.conn() as c:
        c.execute("INSERT INTO vizite (utilizator, cam, la) VALUES (%s, %s, %s) ON CONFLICT (utilizator, cam) "
                  "DO UPDATE SET la = GREATEST(vizite.la, EXCLUDED.la)", (utilizator, int(cam), la))


def fel(e):
    """Pur: categoria unui eveniment, sau None daca nu spune nimic omului."""
    tip, et = e["tip"], e.get("eticheta")
    if tip in OM or et == "person":
        return "om"
    if tip == "numar" or et in VEHICULE:
        return "vehicul"
    if et in ANIMALE:
        return "animal"
    if tip == "descriere":
        return "vehicul" if e.get("obiect") == "vehicul" else "om"
    if tip in ("obiect_nou", "obiect_disparut", "sunet", "zgomot", "camera_offline", "gol_inregistrare"):
        return tip
    if tip == "foc":
        return et if et in ("foc", "fum") else "foc"
    if tip == "alarma_camera":        # alarmele brute sunt zgomot; doar sabotajul (sev >= atentie) conteaza
        return "sabotaj" if e.get("sev") != "info" else None
    return None


def _detaliu(e):
    if e["tip"] == "episod":         # doar cine si ce iese din comun; „a trecut prin cadru” se intelege
        fapta = COMPORTAMENT_VECHI.get(e.get("comportament"), e.get("comportament"))
        parti = [", ".join(e.get("nume") or []), t(fapta) if fapta and "a trecut" not in fapta else ""]
        return " · ".join(p for p in parti if p) or None
    if e["tip"] in ("persoana", "numar"):
        return e.get("nume") or e.get("numar")
    if e["tip"] in ("descriere", "parcare_inceput", "parcare_sfarsit", "sunet"):
        return e.get("text")
    return None


def intamplari(evs, vazut=None):
    """Pur: evenimente (cele mai noi primele, cu `sev` recalculat) -> intamplari, cele mai noi primele.
    O intamplare nu trece peste ultima vizita: ce e nou si ce ai mai vazut raman randuri separate."""
    deschise, out = {}, []
    for e in evs:
        f = fel(e)
        if f is None:
            continue
        nou = vazut is not None and e["ts"] > vazut
        g = deschise.get(f)
        if g is None or g["nou"] != nou or g["de_la"] - e["ts"] > LEGATURA_S:
            if e["tip"] == "descriere":      # doar descrie o aparitie; singura nu e o intamplare
                continue
            g = {"fel": f, "nou": nou, "de_la": e["ts"], "pana_la": e["ts"], "sev": "info", "detalii": [], "_n": {}, "_ev": e}
            deschise[f] = g
            out.append(g)
        g["de_la"] = e["ts"]
        g["_n"][e["tip"]] = g["_n"].get(e["tip"], 0) + 1
        if rules.SEV_RANK.get(e.get("sev"), 0) > rules.SEV_RANK[g["sev"]]:
            g["sev"] = e["sev"]
        d = _detaliu(e)
        if d and d not in g["detalii"] and len(g["detalii"]) < 3:
            g["detalii"].append(d)
    for g in out:        # aceeasi masina da si detectie, si trecere: se numara tipul cel mai des, nu suma
        g["n"] = max(v for k, v in g.pop("_n").items() if k != "descriere")
    return out


def sumar(utilizator, cam):
    acum = time.time()
    la = ultima(utilizator, cam)
    de_la = max(min(la or acum, acum - ISTORIC_S), acum - MAX_S)
    evs = jurnal.query(limit=20000, cam=cam, since=de_la, tip=TIPURI)
    for e in evs:
        e["sev"] = rules.event_severity(e)
    toate = intamplari(evs, la)
    noi = sum(1 for g in toate if g["nou"])
    toate = toate[:MAX_RANDURI]
    incidents.adauga_poze([g["_ev"] for g in toate])
    for g in toate:
        e = g.pop("_ev")
        g.update(poza=e.get("poza"), id=e.get("id"), tip=e["tip"], proba=bool(e.get("proba")))
    return {"vazut": la, "noi": noi, "intamplari": toate, "acum": int(acum)}
