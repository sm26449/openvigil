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
import json
import os
import re
import threading
import time

import logare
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


def _propune(rol):
    """Decizia contului asta doar PROPUNE invatarea filtrului? Operatorul trateaza incidente, dar
    nu are voie sa faca sistemul orb intr-un loc (paznicul care isi acopera singur un colt): un
    adminul aproba (audit Codex 03). rol None = apel intern (scripturi, automatizari) = de incredere."""
    return rol is not None and rol != "admin"


def _rev():
    """Revizia unei propuneri: adminul aproba exact verdictul pe care l-a vazut (audit Codex N02)."""
    return f"{time.time_ns():x}"


def _redeschide(data, event_id, who):
    """Inapoi la „nou”. Ce fusese inchis automat ramane insemnat ca redeschis de om: altfel
    inchiderea dupa vechime l-ar inchide la loc in ora urmatoare."""
    vechi = data.pop(event_id, None) or {}
    if vechi.get("cine") == "auto" or vechi.get("stare") == "nou":
        data[event_id] = {"stare": "nou", "cine": who, "cand": time.strftime("%Y-%m-%d %H:%M:%S")}


def set_state(event_id, stare, who=None, rol=None):
    """Marcheaza un incident: confirmat / fals / nou (dez-confirmare)."""
    if stare not in STARI:
        raise ValueError(t("stare necunoscută: {stare}", stare=stare))
    with _lock:      # RMW sub lock: doi operatori (sau resolve_recent + UI) nu pierd ACK-uri
        data = _load()
        if stare == "nou":
            _redeschide(data, event_id, who)
        else:
            data[event_id] = {"stare": stare, "cine": who,
                              "cand": time.strftime("%Y-%m-%d %H:%M:%S")}
            if _propune(rol):
                data[event_id].update(propunere=True, rev=_rev())
        # curatare: starile mai vechi de ACK_KEEP_DAYS se uita (jurnalul le taie oricum)
        taiere = time.strftime("%Y-%m-%d",
                               time.localtime(time.time() - ACK_KEEP_DAYS * 86400))
        data = {k: v for k, v in data.items()
                if v.get("cand", "9999")[:10] >= taiere or k == event_id}
        _write(data)
        if not _propune(rol):
            _invata_in_fundal([event_id], stare, who)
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
        # doar tipurile care pot primi verdictul: cele 200 de evenimente brute ale unei camere
        # agitate (VMD) din 8 ore scoteau incidentul din fereastra (audit Codex 15)
        import jurnal
        evenimente = [e for tip in TIPURI_VERDICT
                      for e in jurnal.query(limit=200, tip=tip, cam=int(cam), since=t - 6 * 3600,
                                            until=t + 2 * 3600)]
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
            if st and st.get("stare") != "nou" and not cine_vechi.startswith(_DIN_VERDICT) and cine_vechi != "auto":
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
        if e.get("id") and (ack.get(e["id"]) or {}).get("stare", "nou") == "nou":
            set_state(e["id"], "confirmat", who=who)
            n += 1
    return n


# camera_offline se inchide singura cand camera revine; cat timp e in lista, e o problema de acum
NU_SE_INCHID = ("camera_offline",)


def inchide_vechi(zile=None, now=None):
    """Incidentele MINORE netratate, mai vechi de `zile` (setarea incident_inchide_zile; 0 = oprit),
    se inchid ca „auto”: nu sunt verdicte, deci nu ating filtrul invatat si nici precizia. Cele
    critice raman mereu omului, si cele coborate doar de modul „acasa”. Intoarce cate a inchis."""
    import rules
    import settings
    try:
        zile = int(settings.get("incident_inchide_zile") or 0) if zile is None else int(zile)
    except (TypeError, ValueError):
        return 0
    if zile <= 0:
        return 0
    prag = (now or time.time()) - zile * 86400
    ids = [e["id"] for e in feed(limit=None, doar_noi=True, fereastra=5000)
           if e.get("id") and 0 < float(e.get("ts") or 0) < prag and e.get("tip") not in NU_SE_INCHID
           and e.get("sev") != "critic" and rules.event_severity(e, fara_mod=True) != "critic"]
    if not ids:
        return 0
    acum, n = time.strftime("%Y-%m-%d %H:%M:%S"), 0
    with _lock:
        data = _load()
        for eid in ids:
            if eid not in data:              # intre timp a decis un om, sau l-a redeschis
                data[eid] = {"stare": "confirmat", "cine": "auto", "cand": acum}
                n += 1
        if n:
            _write(data)
    if n:
        logare.info(f"[incidente] {n} incidente minore mai vechi de {zile} zile, inchise automat")
    return n


def porneste_inchiderea():
    """Firul din nvr-web: o trecere pe ora."""
    def bucla():
        while True:
            time.sleep(60)
            try:
                inchide_vechi()
            except Exception as e:
                logare.info(f"[incidente] inchiderea automata: {str(e)[:80]}")
            time.sleep(3540)
    threading.Thread(target=bucla, daemon=True, name="incidente-vechi").start()


def stare_bruta(event_id):
    """Starea salvata a unui incident (cu propunere / aprobat_de / respins_de), sau None."""
    return _load().get(event_id)


def in_coada(event_id):
    """Verdictul acestui incident asteapta inca sa intre in filtru?"""
    return any(event_id in (x.get("ids") or []) for x in _coada_load())


def annotate(events):
    """Adauga fiecarui eveniment starea lui de tratare (implicit 'nou')."""
    ack = _load()
    for e in events:
        st = ack.get(e.get("id"))
        e["stare"] = st["stare"] if st else "nou"
        if st:
            e["tratat_de"] = st.get("cine")
            if st.get("propunere") and e.get("tip") in INVATA_TIPURI:
                e["propunere"] = True       # doar ce poate invata filtrul cere aprobare (N12)
                e["rev"] = st.get("rev", "")
    return events


FEED_FEREASTRA = 800   # cele mai noi evenimente (sev >= prag) din care se face coada


# tipurile a caror gravitate depinde de orele de noapte sau de lumina: salvate „info”, pot deveni
# incidente cand se schimba setarea (severitatea se recalculeaza la citire, dar filtrul SQL pe cea
# salvata le ascundea — sonda T1, 2026-12-25)
TIPURI_REEVALUATE = ("numar", "episod", "alarma_camera")
_urcate_cache = {}             # (min_sev, camere) -> (moment, evenimente fara stare)


def _urcate(min_sev, cams, de_la):
    """Evenimentele salvate sub prag care azi il ating, de la `de_la` (epoch) incoace."""
    import copy
    import rules
    cheie = (min_sev, tuple(cams) if cams is not None else None)
    v = _urcate_cache.get(cheie)
    if not v or time.time() - v[0] >= COBORATE_TTL:
        prag = rules.SEV_RANK.get(min_sev, 0)
        since = time.time() - ACK_KEEP_DAYS * 86400
        evs = [e for tip in TIPURI_REEVALUATE
               for e in rules.journal(limit=COBORATE_MAX, tip=tip, cams=cams, since=since)
               if rules.SEV_RANK.get(e.get("sev"), 0) < prag
               and rules.SEV_RANK.get(rules.event_severity(e), 0) >= prag]
        if len(_urcate_cache) > 16:
            _urcate_cache.clear()
        v = _urcate_cache[cheie] = (time.time(), evs)
    return [copy.deepcopy(e) for e in v[1] if e.get("ts", 0) >= de_la]


def feed(limit=60, min_sev="atentie", doar_noi=False, visible=None, info=None, fereastra=None):
    """Incidentele recente, prioritizate: critic inaintea atentiei, apoi cele mai noi.
    visible = None (tot) sau multime de camere permise (operator restrans). `info` (dict, optional)
    primeste {"plin": fereastra de FEED_FEREASTRA a fost plina, "de_la": cel mai vechi moment}:
    cu fereastra plina, coada nu e completa si interfata spune asta (audit UX V05)."""
    import rules
    prag = rules.SEV_RANK.get(min_sev, 0)
    evs = []
    # filtram fluxul de info (VMD ~15k/zi) DIN START prin min_sev, altfel cele 600
    # evenimente brute sunt inecate de VMD si incidentele reale ies din fereastra.
    # Apoi recalculam severitatea (retroactiv) si re-verificam pragul.
    # restrictia pe camere IN interogare, inainte de limita: altfel camerele altora umpleau
    # fereastra si incidentele camerelor operatorului nu mai apareau (audit F2)
    cams = sorted(visible) if visible is not None else None
    fereastra = max(FEED_FEREASTRA, int(fereastra or 0))
    brute = rules.journal(limit=fereastra, min_sev=min_sev, cams=cams)
    plin = len(brute) >= fereastra
    brute += _urcate(min_sev, cams, min((e.get("ts", 0) for e in brute), default=0) if plin else 0)
    if info is not None:
        info["plin"] = plin
        info["de_la"] = min((e.get("t", "") for e in brute), default="")
    for e in brute:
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


# Modul „acasa” coboara un om necunoscut cu o treapta (rules.severity), deci un fals care se
# repeta (o tulpina luata drept om, 2026-11-27: 54 de episoade pe acelasi loc) iese din triaj
# cat stai acasa — si nu mai poate fi marcat, deci filtrul nu invata. Pe „plecat” revine ca
# incident, iar noaptea critic. Triajul „Acasa” le arata ca sa poata fi tratate din timp.
TIPURI_OM = ("episod", "persoana_necunoscuta", "intrus")
COBORATE_MAX = 5000            # pe tip, in fereastra ACK_KEEP_DAYS (episoade: ~2800 in 30 de zile)
COBORATE_TTL = 30.0            # lista se cere la 6 s cat e deschisa; recalculul ia cateva secunde
_coborate_cache = {}           # (min_sev, camere) -> (moment, evenimente fara stare)


def coborate_acasa(min_sev="atentie", visible=None):
    """Incidentele de om pe care DOAR modul „acasa” le-a coborat sub prag, din ultimele
    ACK_KEEP_DAYS zile, cele mai noi primele, cu starea de tratare. visible ca la feed."""
    import copy
    cams = sorted(visible) if visible is not None else None
    cheie = (min_sev, tuple(cams) if cams is not None else None)
    v = _coborate_cache.get(cheie)
    if v and time.time() - v[0] < COBORATE_TTL:
        evs = copy.deepcopy(v[1])
    else:
        evs = _coborate(min_sev, cams, visible)
        if len(_coborate_cache) > 16:
            _coborate_cache.clear()
        _coborate_cache[cheie] = (time.time(), copy.deepcopy(evs))
    annotate(evs)                              # starea se citeste mereu proaspata
    return evs


def _coborate(min_sev, cams, visible):
    import rules
    prag = rules.SEV_RANK.get(min_sev, 0)
    since = time.time() - ACK_KEEP_DAYS * 86400
    evs = []
    for tip in TIPURI_OM:
        for e in rules.journal(limit=COBORATE_MAX, tip=tip, cams=cams, since=since):
            if visible is not None and e.get("cam") not in visible:
                continue
            if rules.SEV_RANK.get(rules.event_severity(e, fara_mod=True), 0) < prag:
                continue
            e["sev"] = rules.event_severity(e)
            if rules.SEV_RANK.get(e["sev"], 0) >= prag:
                continue                       # e oricum in triaj
            e["coborat_acasa"] = True
            evs.append(e)
    evs.sort(key=lambda e: e.get("t", ""), reverse=True)
    return evs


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


# --- triajul invata filtrul (scorer_fp) ----------------------------------------------------
# Un „fals” / „confirmat” dat IN TRIAJ pe un incident de prezenta ajunge in memoria filtrului
# invatat, ca ✕ / ✓ de pe Telegram. Pana acum triajul nu invata nimic: pe o camera unde o tulpina
# uscata facea „om care a zabovit” (42 de incidente intr-o saptamana) memoria ramanea goala.
# Locul vine din traseul episodului (centru + jumatatea inaltimii -> chenar de om) sau, la intrus,
# din chenarul pozei de detectie cea mai apropiata. Randurile stau in triaj_fp.jsonl, separat de
# feedback.jsonl (pe care il mai citesc recomandarile, datasetul si cautarea, si care au nevoie
# de poze); doar scorer_fp le citeste pe amandoua. Id-uri deterministe pe incident, deci o
# razgandire (alt verdict / „nou”) inlocuieste randurile vechi, nu le aduna.
INVATA_TIPURI = ("episod", "intrus")
INVATA_MAX_LOCURI = 5          # locuri (patratele distincte) luate dintr-un traseu
LATIME_OM = 0.4                # latimea unui om ~0,4 din inaltimea lui (chenarul din traseu)


def _locuri_episod(e):
    """Chenare [x, y, w, h] normalizate, cate unul pe patratel distinct al traseului."""
    import scorer_fp
    vazute, out = set(), []
    for p in e.get("traseu") or []:
        if not isinstance(p, (list, tuple)) or len(p) < 3:
            continue
        cx, cy, jum = float(p[0]), float(p[1]), float(p[2])
        h = 2 * jum
        w = h * LATIME_OM
        box = [round(cx - w / 2, 4), round(cy - jum, 4), round(w, 4), round(h, 4)]
        cel = scorer_fp.celula(box)
        if cel in vazute:
            continue
        vazute.add(cel)
        out.append(box)
    if len(out) > INVATA_MAX_LOCURI:           # esantion uniform pe traseu
        pas = len(out) / INVATA_MAX_LOCURI
        out = [out[int(i * pas)] for i in range(INVATA_MAX_LOCURI)]
    return out


def _loc_intrus(e):
    """Chenarul intrusului: cel pus in eveniment la confirmare (din 2.2.0) sau, pentru
    evenimentele mai vechi, din cel mai apropiat cadru salvat care are chenare (.json) cu
    eticheta lui. Poza „intrus” e cadrul adnotat si n-are fisier de chenare. None daca nu e."""
    ch = e.get("chenar")
    if isinstance(ch, (list, tuple)) and len(ch) == 4:
        try:
            return [float(v) for v in ch]
        except (TypeError, ValueError):
            pass
    import detectie_feedback
    import snaps
    zi, ora = str(e.get("t") or "")[:10], str(e.get("t") or "")[11:19]
    if not zi or len(ora) < 8 or e.get("cam") is None:
        return None
    try:
        s = int(ora[:2]) * 3600 + int(ora[3:5]) * 60 + int(ora[6:8])
        cadre = snaps._index_zi(zi).get(int(e["cam"])) or []
    except (TypeError, ValueError):
        return None
    eticheta = e.get("eticheta") or "person"
    for _, poza in sorted((abs(sec - s), fn) for sec, fn in cadre if abs(sec - s) <= FEREASTRA):
        cale = os.path.join(snaps.SNAP_DIR, zi, poza)
        if not os.path.isfile(cale + ".json"):
            continue
        chenar, _ = detectie_feedback._chenar(cale, eticheta)
        if chenar and _are_eticheta(cale, eticheta):
            return chenar
    return None


def _are_eticheta(cale, eticheta):
    """Fisierul de chenare al cadrului contine eticheta (altfel _chenar cade pe orice chenar)."""
    try:
        with open(cale + ".json", encoding="utf-8") as f:
            return any(b.get("cls") == eticheta for b in (json.load(f) or {}).get("boxes") or [])
    except (OSError, ValueError):
        return False


def randuri_invatare(e, stare, cine=None):
    """Randurile pentru memoria filtrului dintr-un incident tratat (pur, fara scriere)."""
    if e.get("tip") not in INVATA_TIPURI or e.get("cam") is None:
        return []
    verdict = {"fals": "gresit", "confirmat": "ok"}.get(stare, "necunoscut")
    if e["tip"] == "episod":
        locuri, eticheta = _locuri_episod(e), "person"
    else:
        loc = _loc_intrus(e)
        locuri, eticheta = ([loc] if loc else []), e.get("eticheta") or "person"
    baza = {"cam": int(e["cam"]), "verdict": verdict, "eticheta_initiala": eticheta,
            "t": e.get("t"), "t_eveniment": e.get("t"), "sursa": "triaj", "cine": cine}
    rand = [{**baza, "id": f"tr-{e['id']}-{i}", "regiune": box} for i, box in enumerate(locuri)]
    if verdict == "necunoscut":                # „nou”: anuleaza toate locurile posibile
        rand = [{**baza, "id": f"tr-{e['id']}-{i}"} for i in range(INVATA_MAX_LOCURI)]
    return rand


def _scrie_invatare(ids, stare, cine):
    """Randurile deciziei in triaj_fp.jsonl. Intoarce (cate randuri, camerele atinse)."""
    import jurnal
    import scena_web
    import scorer_fp
    randuri = [r for e in jurnal.dupa_id(ids) for r in randuri_invatare(e, stare, cine)]
    if not randuri:
        return 0, set()
    cale = os.path.join(scena_web.SCENA_DIR, scorer_fp.TRIAJ_FISIER)
    os.makedirs(scena_web.SCENA_DIR, exist_ok=True)
    with scena_web._fb_lock, open(cale, "a", encoding="utf-8") as f:
        for r in randuri:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(randuri), {r["cam"] for r in randuri}


def _reincarca_filtrul(cams):
    import scena_web
    import scorer_fp
    for cam in sorted(cams):
        scorer_fp.incarca_din_feedback(scena_web.FEEDBACK, doar_cam=cam)


def invata_filtrul(ids, stare, cine=None):
    """Verdictul din triaj -> triaj_fp.jsonl + re-sincronizarea filtrului pe camerele atinse,
    pe loc (scripturi, teste). Triajul trece prin _invata_in_fundal. Niciodata nu arunca."""
    if not ids or stare not in ("fals", "confirmat", "nou"):
        return 0
    try:
        n, cams = _scrie_invatare(ids, stare, cine)
        _reincarca_filtrul(cams)
        if n:
            logare.info(f"[incidente] triajul a invatat filtrul: {n} locuri ({stare})")
        return n
    except Exception as ex:
        logare.info(f"[incidente] invatarea din triaj a esuat: {str(ex)[:80]}")
        return 0


# Un SINGUR fir invata, in ordinea in care s-au salvat deciziile: cu un fir per clic, „fals” urmat
# repede de „Anuleaza” putea ajunge in fisier invers, iar filtrul tinea „fals” desi triajul arata
# „nou” (audit Codex 02). Deciziile adunate intre timp refac filtrul o singura data pe camera (16).
# Coada e pe DISC, scrisa sub _lock odata cu starea din triaj: o oprire a serverului sau o eroare
# (PG indisponibil) nu mai pierde o decizie acceptata, mai ales o anulare care ridica o suprimare
# (audit Codex N11). Reluarea e sigura: randurile au id-uri deterministe, ultimul cuvant castiga.
COADA_FILE = os.path.join(ROOT, "data", "triaj_invata.json")
LOT_MAX = 50                  # cate decizii intr-un lot (un lot = o refacere a filtrului pe camera)
PAUZA_MAX = 300               # reincercarea dupa erori: 15 s, dublata, cel mult 5 min
_invatator = None
_invatator_lock = threading.Lock()
_trezire = threading.Event()
INVATARE = {"ultima": 0.0, "eroare": None, "restante": 0}     # starea firului (diagnostic)


def _coada_load():
    return store.load_json(COADA_FILE, []) or []


def _coada_write(items):
    store.atomic_write_json(COADA_FILE, items, mode=0o600)


def _invata_in_fundal(ids, stare, cine):
    """Pune decizia omului la coada invatarii. Chemata SUB _lock, imediat dupa scriere: ordinea
    din coada e ordinea deciziilor."""
    if cine == "auto" or (cine or "").startswith(_DIN_VERDICT):
        return                                  # doar deciziile omului din triaj
    if stare not in ("fals", "confirmat", "nou") or not ids:
        return
    coada = _coada_load()
    coada.append({"ids": list(ids), "stare": stare, "cine": cine})
    _coada_write(coada)
    porneste_invatarea()


def porneste_invatarea():
    """Porneste (sau trezeste) firul invatarii; la pornirea serverului reia restantele de pe disc."""
    global _invatator
    with _invatator_lock:
        if _invatator is None or not _invatator.is_alive():
            _invatator = threading.Thread(target=_invata_bucla, daemon=True, name="triaj-invata")
            _invatator.start()
    _trezire.set()


def _invata_lot(lot):
    """Un lot de decizii, in ordine: randurile lor, apoi filtrul refacut o data pe camera."""
    cams, n = set(), 0
    for ids, stare, cine in lot:
        k, c = _scrie_invatare(ids, stare, cine)
        n, cams = n + k, cams | c
    _reincarca_filtrul(cams)
    return n


def invata_restantele():
    """Un pas al firului: primul lot din coada de pe disc; il scoate DOAR dupa ce filtrul s-a
    refacut. Intoarce cate decizii a aplicat; arunca la eroare (lotul ramane pentru reincercare)."""
    with _lock:
        lot = _coada_load()[:LOT_MAX]
    if not lot:
        INVATARE["restante"] = 0
        return 0
    n = _invata_lot([(x["ids"], x["stare"], x.get("cine")) for x in lot])
    with _lock:                       # intre timp s-au putut adauga decizii doar LA COADA
        rest = _coada_load()[len(lot):]
        _coada_write(rest)
    INVATARE.update(ultima=time.time(), eroare=None, restante=len(rest))
    if n:
        logare.info(f"[incidente] triajul a invatat filtrul: {n} locuri din {len(lot)} decizii")
    return len(lot)


def _invata_bucla():
    pauza = 0
    while True:
        _trezire.wait(timeout=pauza or None)
        _trezire.clear()
        try:
            if invata_restantele():
                _trezire.set()            # mai pot fi restante (lot plin sau adaugate intre timp)
            pauza = 0
        except Exception as ex:
            pauza = min(PAUZA_MAX, max(15, pauza * 2))
            INVATARE["eroare"] = str(ex)[:120]
            logare.error(f"[incidente] invatarea din triaj a esuat, reincerc in {pauza} s: {str(ex)[:80]}")


def set_state_bloc(ids, stare, who=None, rol=None):
    """Aceeasi stare pe mai multe incidente, intr-o singura scriere (grupurile din triaj)."""
    if stare not in STARI:
        raise ValueError(t("stare necunoscută: {stare}", stare=stare))
    acum = time.strftime("%Y-%m-%d %H:%M:%S")
    with _lock:
        data = _load()
        for eid in ids:
            if stare == "nou":
                _redeschide(data, eid, who)
            else:
                data[eid] = {"stare": stare, "cine": who, "cand": acum}
                if _propune(rol):
                    data[eid].update(propunere=True, rev=_rev())
        _write(data)
        if not _propune(rol):
            _invata_in_fundal(ids, stare, who)
    return len(ids)


def propuneri(visible=None):
    """Incidentele tratate de un operator care asteapta aprobarea adminului pentru filtru,
    cele mai noi primele."""
    import jurnal
    ack = _load()
    ids = [k for k, v in ack.items() if v.get("propunere")]
    evs = [e for e in jurnal.dupa_id(ids) if visible is None or e.get("cam") in visible]
    annotate(evs)
    evs = [e for e in evs if e.get("propunere")]
    evs.sort(key=lambda e: e.get("t", ""), reverse=True)
    return evs


def aproba(ids, admin, da=True, revs=None):
    """Adminul aproba (verdictul intra in filtru) sau respinge (starea ramane, filtrul nu se
    atinge) propunerile date. `revs` = {id: revizia vazuta}: o propunere schimbata intre timp de
    operator (alta revizie) nu se aproba pe nevazute (audit Codex N02). Intoarce
    (cate a rezolvat, id-urile depasite)."""
    grupe, depasite = {}, []
    with _lock:
        data = _load()
        for eid in ids:
            st = data.get(eid)
            if not st or not st.get("propunere"):
                continue
            if revs is not None and revs.get(eid) != st.get("rev", ""):
                depasite.append(eid)
                continue
            st.pop("propunere")
            st.pop("rev", None)
            st["aprobat_de" if da else "respins_de"] = admin
            grupe.setdefault((st["stare"], st.get("cine")), []).append(eid)
        _write(data)
        if da:
            for (stare, cine), lot in grupe.items():
                _invata_in_fundal(lot, stare, f"{cine} ✓ {admin}")
    return sum(len(v) for v in grupe.values()), depasite


CRITIC_IDS_MAX = 300


def counts(visible=None, toate=None):
    """{noi, critic_noi} — pentru badge-ul de pe tab si alarma. `toate` = feed-ul deja calculat
    (fara limita), ca /api/incidents sa nu-l refaca a doua oara; inainte numaratoarea se oprea
    la 200, iar lista arata cate carduri incarcase (60) — doua numere pentru acelasi lucru."""
    if toate is None:
        toate = feed(limit=None, visible=visible)
    fresh = [e for e in toate if e.get("stare") == "nou"]
    critice = [e["id"] for e in fresh if e.get("sev") == "critic" and e.get("id")]
    # id-urile criticelor netratate: interfata detecteaza un critic NOU din orice raspuns al
    # listei (orice filtru), fara o a doua sondare doar pentru insigna (audit UX U03)
    return {"noi": len(fresh), "critic_noi": len(critice), "critic_ids": critice[:CRITIC_IDS_MAX]}
