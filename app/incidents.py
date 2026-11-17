#!/usr/bin/env python3
"""Panoul de incidente — triajul in timp real pentru un operator.

Un "incident" e un eveniment cu severitate >= atentie. Jurnalul le are pe toate;
aici le scoatem pe cele care cer decizie, prioritizate (critic inaintea atentiei,
apoi cronologic), cu starea de tratare atasata.

Fluxul operatorului: un incident nou apare -> il vede in panou (cu clip) -> apasa
"confirmat" (l-am tratat) sau "fals" (nu conta). Starea se tine in data/incidents.json
(id eveniment -> {stare, cine, cand}), separat de jurnalul append-only. Asa doi
operatori nu trateaza acelasi lucru de doua ori si nimic nu se pierde.
"""
import os
import re
import threading
import time

import store
from i18n import t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACK_FILE = os.path.join(ROOT, "data", "incidents.json")
STARI = ("nou", "confirmat", "fals")
ACK_KEEP_DAYS = 30
_lock = threading.Lock()


def _load():
    return store.load_json(ACK_FILE, {}) or {}


def _write(data):
    store.atomic_write_json(ACK_FILE, data, mode=0o600)


def _save(data):
    with _lock:
        _write(data)


def set_state(event_id, stare, who=None):
    """Marcheaza un incident: confirmat / fals / nou (dez-confirmare)."""
    if stare not in STARI:
        raise ValueError(t("stare necunoscută: {stare}", stare=stare))
    with _lock:      # RMW sub lock: doi operatori (sau resolve_recent + UI) nu pierd ACK-uri
        data = _load()
        if stare == "nou":
            data.pop(event_id, None)
        else:
            data[event_id] = {"stare": stare, "cine": who,
                              "cand": time.strftime("%Y-%m-%d %H:%M:%S")}
        # curatare: starile mai vechi de ACK_KEEP_DAYS se uita (jurnalul le taie oricum)
        taiere = time.strftime("%Y-%m-%d",
                               time.localtime(time.time() - ACK_KEEP_DAYS * 86400))
        data = {k: v for k, v in data.items()
                if v.get("cand", "9999")[:10] >= taiere or k == event_id}
        _write(data)
    return data.get(event_id, {"stare": "nou"})


# --- verdictele de pe Telegram ajung in triaj (F3) ---------------------------------------
# Omul raspunde la notificarile de detectie (✓ / ✕ / ∅ sub poza, detectie_feedback.py), nu in
# triaj: 619 verdicte pe Telegram fata de unul singur dat in triaj (2026-11-17). Verdictul se
# leaga de incidentul de prezenta umana al camerei care cuprinde momentul pozei: episodul (de la
# inceput la sfarsit), alarma de perimetru confirmata (intrus) sau fata necunoscuta, +-FEREASTRA.
# Un ✓ face incidentul „confirmat”; doar ✕ il fac „fals”. O decizie luata de om IN TRIAJ nu se
# suprascrie. Fiecare verdict se tine sub id-ul lui, deci reaplicarea e idempotenta.
TIPURI_VERDICT = ("episod", "intrus", "persoana_necunoscuta")
FEREASTRA = 60
_DIN_VERDICT = "verdict:"          # prefixul lui `cine` pentru starile venite din verdicte
# id-ul verdictului de detectie (detectie_feedback.verdict): d-<zi fara liniute>-<HHMMSS>-<cam>-<eticheta>
_ID_VERDICT = re.compile(r"^d-(\d{8})-(\d{6})-(\d+)-([\w-]+)$")


def _interval(e):
    """[inceput, sfarsit] in epoch pentru un eveniment de prezenta."""
    ts = float(e.get("ts") or 0)
    if e.get("tip") == "episod" and e.get("inceput") and e.get("durata_sec") is not None:
        return ts - float(e["durata_sec"]), ts
    return ts, ts


def potriveste(e, t, eticheta):
    """Evenimentul `e` e incidentul la care se refera un verdict dat pozei de la `t`?"""
    if e.get("tip") not in TIPURI_VERDICT:
        return False
    if e.get("tip") == "intrus" and e.get("eticheta") and eticheta and e["eticheta"] != eticheta:
        return False
    if e.get("tip") in ("episod", "persoana_necunoscuta") and eticheta not in (None, "person"):
        return False
    a, b = _interval(e)
    return a - FEREASTRA <= t <= b + FEREASTRA


def stare_din_verdicte(verdicte):
    """Orice ✓ = confirmat (a fost cineva); doar ✕ = fals; altfel nimic de spus."""
    v = set(verdicte.values())
    if "ok" in v:
        return "confirmat"
    if "gresit" in v:
        return "fals"
    return None


def din_verdict(cam, t, eticheta, verdict, vid, cine=None, evenimente=None):
    """Aplica verdictul `vid` (ok / gresit / necunoscut) incidentelor potrivite. Intoarce id-urile
    atinse. `evenimente` = lista deja citita din jurnal (reaplicarea in bloc), altfel se citeste."""
    if verdict not in ("ok", "gresit"):
        return []
    if evenimente is None:
        import jurnal
        evenimente = jurnal.query(limit=200, cam=int(cam), since=t - 6 * 3600, until=t + 2 * 3600)
    ids = [e["id"] for e in evenimente
           if e.get("id") and int(e.get("cam") or -1) == int(cam) and potriveste(e, t, eticheta)]
    if not ids:
        return []
    acum = time.strftime("%Y-%m-%d %H:%M:%S")
    with _lock:
        data = _load()
        for eid in ids:
            st = data.get(eid) or {}
            cine_vechi = st.get("cine") or ""
            if st and not cine_vechi.startswith(_DIN_VERDICT) and cine_vechi != "auto":
                continue                       # omul a decis in triaj: ramane decizia lui
            verdicte = dict(st.get("verdicte") or {})
            verdicte[vid] = verdict
            stare = stare_din_verdicte(verdicte)
            data[eid] = {"stare": stare, "cine": _DIN_VERDICT + (cine or "telegram"),
                         "cand": st.get("cand") if st.get("verdicte") else acum, "verdicte": verdicte}
        _write(data)
    return ids


def e_verdict_uman(st):
    """Starea vine de la un om (triaj sau verdict pe Telegram), nu din auto-rezolvare."""
    return bool(st) and st.get("stare") in ("confirmat", "fals") and st.get("cine") != "auto"


def precizie(zile=30, visible=None):
    """Cat de des are dreptate un incident, pe tip si pe camera, din verdictele omului.
    {zile, total: {...}, pe_tip: [{cheie, incidente, confirmate, false, fara_verdict, precizie}],
    pe_camera: [...]}. precizie = confirmate / (confirmate + false), None fara verdicte."""
    import rules
    zile = max(1, min(int(zile), ACK_KEEP_DAYS))
    de_la = time.time() - zile * 86400
    ack = _load()
    grup = {"tip": {}, "cam": {}}
    total = {"incidente": 0, "confirmate": 0, "false": 0, "fara_verdict": 0}
    # interogare proprie pe toata fereastra: feed() vede doar cele mai noi 800 de evenimente
    # (cat ii trebuie triajului), iar aici conteaza si cele de acum trei saptamani
    import jurnal
    cams = sorted(visible) if visible is not None else None
    for e in jurnal.query(limit=100000, min_sev="atentie", since=de_la, cams=cams):
        e["sev"] = rules.event_severity(e)
        if rules.SEV_RANK.get(e["sev"], 0) < rules.SEV_RANK["atentie"]:
            continue
        st = ack.get(e.get("id"))
        fel = (("confirmate" if st["stare"] == "confirmat" else "false")
               if e_verdict_uman(st) else "fara_verdict")
        tip = e.get("tip") or "?"
        if tip == "intrus" and e.get("eticheta"):
            tip = f"intrus:{e['eticheta']}"
        for cheie, val in (("tip", tip), ("cam", e.get("cam"))):
            r = grup[cheie].setdefault(val, {"incidente": 0, "confirmate": 0, "false": 0, "fara_verdict": 0})
            r["incidente"] += 1
            r[fel] += 1
        total["incidente"] += 1
        total[fel] += 1

    def rand(cheie, r):
        judecate = r["confirmate"] + r["false"]
        return {"cheie": cheie, **r, "precizie": round(r["confirmate"] / judecate, 3) if judecate else None}

    def lista(g):
        return sorted((rand(k, r) for k, r in g.items()), key=lambda x: -x["incidente"])
    return {"zile": zile, "total": rand("total", total),
            "pe_tip": lista(grup["tip"]), "pe_camera": lista(grup["cam"])}


def reaplica_verdicte(zile=ACK_KEEP_DAYS):
    """Verdictele de pe Telegram din ultimele `zile` (feedback.jsonl) aplicate incidentelor.
    Idempotent (fiecare verdict sub id-ul lui). Intoarce cate verdicte au atins un incident."""
    import datetime as dt
    import jurnal
    import scena_web
    de_la = time.time() - zile * 86400
    randuri = []
    for r in scena_web.feedback_citeste().values():
        m = _ID_VERDICT.match(str(r.get("id") or ""))
        if not m or r.get("verdict") not in ("ok", "gresit"):
            continue
        zi, hms, cam, et = m.groups()
        try:
            t = time.mktime(dt.datetime.strptime(zi + hms, "%Y%m%d%H%M%S").timetuple())
        except ValueError:
            continue
        if t >= de_la:
            randuri.append((int(cam), t, et, r["verdict"], r["id"], r.get("cine")))
    if not randuri:
        return 0
    cams = sorted({c for c, *_ in randuri})
    evs = [e for tip in TIPURI_VERDICT
           for e in jurnal.query(limit=20000, tip=tip, since=de_la - 86400, cams=cams)]
    return sum(1 for cam, t, et, v, vid, cine in randuri
               if din_verdict(cam, t, et, v, vid, cine=cine, evenimente=evs))


def cam_incident(event_id):
    """Camera unui incident (din jurnal, dupa id), sau None daca nu se gaseste.
    Pentru autorizarea per-cont: un operator restrans nu trateaza incidente de pe camere interzise.
    Cautare directa dupa id: inainte se cauta in ultimele 400 de evenimente brute, iar un
    incident inca afisat iesea din fereastra dupa o rafala de evenimente informative (audit F2)."""
    import jurnal
    gasit, cam = jurnal.camera_evenimentului(event_id)
    return cam if gasit else None


def resolve_recent(cam_id, tip, who="auto"):
    """Marcheaza rezolvate incidentele NETRATATE de un tip pentru o camera — pentru
    auto-rezolvare (ex. camera_offline cand camera revine online, ca un blip de retea
    sa nu lase incidente stale in panou). Intoarce cate a rezolvat."""
    import rules
    ack = _load()
    n = 0
    for e in rules.journal(limit=400, tip=tip, cam=cam_id):
        if e.get("id") and not ack.get(e["id"]):
            set_state(e["id"], "confirmat", who=who)
            n += 1
    return n


def annotate(events):
    """Adauga fiecarui eveniment starea lui de tratare (implicit 'nou')."""
    ack = _load()
    for e in events:
        st = ack.get(e.get("id"))
        e["stare"] = st["stare"] if st else "nou"
        if st:
            e["tratat_de"] = st.get("cine")
    return events


def feed(limit=60, min_sev="atentie", doar_noi=False, visible=None):
    """Incidentele recente, prioritizate: critic inaintea atentiei, apoi cele mai noi.
    visible = None (tot) sau multime de camere permise (operator restrans)."""
    import rules
    prag = rules.SEV_RANK.get(min_sev, 0)
    evs = []
    # filtram fluxul de info (VMD ~15k/zi) DIN START prin min_sev, altfel cele 600
    # evenimente brute sunt inecate de VMD si incidentele reale ies din fereastra.
    # Apoi recalculam severitatea (retroactiv) si re-verificam pragul.
    # restrictia pe camere IN interogare, inainte de limita: altfel camerele altora umpleau
    # fereastra si incidentele camerelor operatorului nu mai apareau (audit F2)
    cams = sorted(visible) if visible is not None else None
    for e in rules.journal(limit=800, min_sev=min_sev, cams=cams):
        e["sev"] = rules.event_severity(e)   # recalcul retroactiv (rafinarea logicii)
        if rules.SEV_RANK.get(e["sev"], 0) < prag:
            continue
        if visible is not None and e.get("cam") not in visible:
            continue
        evs.append(e)
    annotate(evs)
    if doar_noi:
        evs = [e for e in evs if e["stare"] == "nou"]
    # sort stabil in doua trepte: intai timp descrescator, apoi severitate
    # descrescator -> critic sus, iar in cadrul aceleiasi severitati cele mai noi primele
    evs.sort(key=lambda e: e.get("t", ""), reverse=True)
    evs.sort(key=lambda e: rules.SEV_RANK.get(e.get("sev", "info"), 0), reverse=True)
    return evs if limit is None else evs[:limit]


def adauga_poze(evs):
    """Miniatura fiecarui incident: cadrul salvat al camerei cel mai apropiat de momentul lui
    (pentru episod, de mijlocul intervalului in care a stat omul). Fara poza, triajul se facea
    orbeste — cardul avea doar text (audit UX-F)."""
    import snaps
    for e in evs:
        if not e.get("cam") or not e.get("t"):
            continue
        day, ora = e["t"][:10], e["t"][11:19]
        try:
            h, m, sec = (int(x) for x in ora.split(":"))
        except ValueError:
            continue
        t = h * 3600 + m * 60 + sec
        cautari = []              # (zi, de_la, pana_la) in ordinea preferintei
        if e.get("tip") == "episod" and e.get("inceput"):
            try:
                h0, m0, s0 = (int(x) for x in str(e["inceput"]).split(":"))
                t0 = h0 * 3600 + m0 * 60 + s0
                if t0 > t:
                    # inceput ieri, inchis azi (peste miezul noptii): intervalul real e impartit
                    # intre cele doua zile; `inceput` e doar ora, ziua lui e cea dinainte (audit F6)
                    ieri = time.strftime("%Y-%m-%d", time.localtime(
                        time.mktime(time.strptime(day, "%Y-%m-%d")) - 43200))
                    cautari = [(ieri, t0 - 5, 86400), (day, 0, t + 5)]
                else:
                    cautari = [(day, t0 - 5, t0 + int(e.get("durata_sec") or 0) + 5)]
            except ValueError:
                cautari = [(day, t - 300, t)]
        else:
            cautari = [(day, t - 30, t + 30)]
        fn = None
        for zi, de_la, pana_la in cautari:
            fn = snaps.cel_mai_apropiat(e["cam"], zi, max(0, de_la), pana_la)
            if fn:
                day = zi
                break
        if fn:
            e["poza"] = f"/api/flux/thumb/{day}/{fn}"
    return evs


def set_state_bloc(ids, stare, who=None):
    """Aceeasi stare pe mai multe incidente, intr-o singura scriere (grupurile din triaj)."""
    if stare not in STARI:
        raise ValueError(t("stare necunoscută: {stare}", stare=stare))
    acum = time.strftime("%Y-%m-%d %H:%M:%S")
    with _lock:
        data = _load()
        for eid in ids:
            if stare == "nou":
                data.pop(eid, None)
            else:
                data[eid] = {"stare": stare, "cine": who, "cand": acum}
        _write(data)
    return len(ids)


def counts(visible=None, toate=None):
    """{noi, critic_noi} — pentru badge-ul de pe tab si alarma. `toate` = feed-ul deja calculat
    (fara limita), ca /api/incidents sa nu-l refaca a doua oara; inainte numaratoarea se oprea
    la 200, iar lista arata cate carduri incarcase (60) — doua numere pentru acelasi lucru."""
    if toate is None:
        toate = feed(limit=None, visible=visible)
    fresh = [e for e in toate if e.get("stare") == "nou"]
    return {"noi": len(fresh),
            "critic_noi": sum(1 for e in fresh if e.get("sev") == "critic")}
