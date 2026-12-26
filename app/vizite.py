#!/usr/bin/env python3
"""Ce s-a intamplat pe o camera de cand te-ai uitat ultima data: vizitele fiecarui cont si sumarul lor.

Jurnalul unei camere de la strada are peste doua mii de randuri pe zi (fiecare trecere, fiecare candidat
al scenei). Aici ele devin intamplari: „Vehicul × 12, 20:10–20:55”, cu poza si detaliile ultimei aparitii.
Vizita se tine pe server, pe cont si pe camera, ca panoul sa spuna acelasi lucru pe telefon si pe calculator.
"""
import os
import re
import time

import audio_level
import db
import detect
import detectie_feedback
import foc
import foc_verdicte
import jurnal
import locuri_fixe
import rules
import scena_web
import settings
import snaps
import sunete
import track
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
APARITII = ("detectie", "intrus")     # evenimentele cu chenar si cu poza lor
OM = ("persoana", "persoana_necunoscuta", "fata_falsa", "episod")
LEGATURA_S = 600             # aceeasi intamplare: pauza de cel mult 10 minute intre aparitii
ISTORIC_S = 24 * 3600        # fara nimic nou, ultimele 24 h
MAX_S = 7 * 86400
MAX_RANDURI = 40
FORMA = 88 / 54              # raportul miniaturii din panou
_FISIER = re.compile(r"^\d{6}_cam(\d+)_([\w-]+)\.jpg$")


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


def _chenar(e):
    ch = e.get("chenar")
    return ch if e["tip"] in APARITII and isinstance(ch, list) and len(ch) == 4 else None


def _pe_loc(e, box):
    ch = _chenar(e)
    if ch:
        return locuri_fixe._iou(ch, box) >= locuri_fixe.ACELASI
    return e["tip"] == "episod" and locuri_fixe.traseu_in(e.get("traseu"), box)


def intamplari(evs, vazut=None):
    """Pur: evenimente (cele mai noi primele, cu `sev` recalculat) -> intamplari, cele mai noi primele.
    O intamplare nu trece peste ultima vizita: ce e nou si ce ai mai vazut raman randuri separate."""
    # ce revine mereu in acelasi loc sta pe randul lui: altfel un brad ascunde omul care trece pe langa el
    fixe = locuri_fixe.repetate([(e["ts"], _chenar(e)) for e in evs if _chenar(e) and fel(e) in ("om", "animal")])
    deschise, out = {}, []
    for e in evs:
        f = fel(e)
        if f is None:
            continue
        nou = vazut is not None and e["ts"] > vazut
        loc = next((i for i, b in enumerate(fixe) if f in ("om", "animal") and _pe_loc(e, b)), None)
        cheie = (f, loc)
        g = deschise.get(cheie)
        if g is None or g["nou"] != nou or (loc is None and g["de_la"] - e["ts"] > LEGATURA_S):
            if e["tip"] == "descriere":      # doar descrie o aparitie; singura nu e o intamplare
                continue
            g = {"fel": f, "nou": nou, "de_la": e["ts"], "pana_la": e["ts"], "sev": "info", "detalii": [], "fix": loc is not None,
                 "_n": {}, "_ev": e, "_poze": []}
            deschise[cheie] = g
            out.append(g)
        g["de_la"] = e["ts"]
        if e["tip"] in APARITII and len(g["_poze"]) < 10:
            g["_poze"].append(e)
        g["_n"][e["tip"]] = g["_n"].get(e["tip"], 0) + 1
        if rules.SEV_RANK.get(e.get("sev"), 0) > rules.SEV_RANK[g["sev"]]:
            g["sev"] = e["sev"]
        d = _detaliu(e)
        if d and d not in g["detalii"] and len(g["detalii"]) < 3:
            g["detalii"].append(d)
    for g in out:        # aceeasi masina da si detectie, si trecere: se numara tipul cel mai des, nu suma
        g["n"] = max(v for k, v in g.pop("_n").items() if k != "descriere")
    return out


def poza_exacta(e):
    """(zi, fisier) al cadrului pe care l-a salvat chiar aceasta aparitie, cu eticheta ei; None daca nu exista.
    Cel mai apropiat cadru al camerei arata deseori alt obiect."""
    zi, _, fn = (e.get("cadru") or "").partition("/")
    if not fn:
        zi, h = e["t"][:10], e["t"][11:19].split(":")
        fn = snaps.exact(e.get("cam"), zi, int(h[0]) * 3600 + int(h[1]) * 60 + int(h[2]), e.get("eticheta"))
    return (zi, fn) if fn and os.path.isfile(os.path.join(snaps.SNAP_DIR, zi, fn)) else None


def decupaj(cam, zi, fn):
    """JPEG-ul obiectului din cadrul salvat (chenarul etichetei din numele fisierului, cu context), sau None."""
    m = _FISIER.match(fn or "")
    if not m or int(m[1]) != int(cam) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", zi or ""):
        return None
    cale = os.path.join(snaps.SNAP_DIR, zi, fn)
    if not os.path.isfile(cale):
        return None
    import io
    from PIL import Image
    img = Image.open(cale).convert("RGB")
    ch, _ = detectie_feedback._chenar(cale, m[2])
    if ch:
        W, H = img.size
        cx, cy = (ch[0] + ch[2] / 2) * W, (ch[1] + ch[3] / 2) * H
        h = max(ch[3] * H * 1.5, ch[2] * W * 1.5 / FORMA, 40)
        w = h * FORMA
        img = img.crop((int(max(0, cx - w / 2)), int(max(0, cy - h / 2)), int(min(W, cx + w / 2)), int(min(H, cy + h / 2))))
    img.thumbnail((320, 320))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    return out.getvalue()


def _completeaza(g, admin, verdicte, foc_v, sunete_v):
    """Poza care arata chiar intamplarea si verdictul dat deja (`verdict` = se poate da unul)."""
    e, poza, corect, se_poate = g.pop("_ev"), None, None, False
    for x in g.pop("_poze"):
        p = poza_exacta(x)
        if p:
            e = x
            poza = f"/api/me/camera/decupaj?cam={x['cam']}&p={p[0]}/{p[1]}"
            d = detectie_feedback.din_poza(x["cam"], p)
            if d:
                se_poate = True
                r = verdicte.get(detectie_feedback.id_verdict(x["cam"], *d))
                corect = {"ok": True, "gresit": False}.get(r["verdict"]) if r else None
            break
    if e["tip"] == "foc" and admin and e.get("foc_id"):
        se_poate, corect = True, (foc_v.get(e["foc_id"]) or {}).get("corect")
        poza = f"/api/foc/{e['foc_id']}.jpg" if os.path.isfile(foc.cale_poza(e["foc_id"])) else None
    if e["tip"] == "sunet" and e.get("sunet_id") in sunete_v:
        se_poate, corect = True, sunete_v[e["sunet_id"]].get("corect")
    g.update(poza=poza, id=e.get("id"), tip=e["tip"], proba=bool(e.get("proba")), verdict=bool(admin and se_poate), corect=corect)


def verdict(cam, eid, corect, cine):
    """Verdictul omului pe o intamplare din panou. {ok, loc?} sau None daca evenimentul nu se poate judeca."""
    e = next(iter(jurnal.dupa_id([eid])), None)
    if e is None or e.get("cam") != int(cam):
        return None
    if e["tip"] == "foc" and e.get("foc_id"):
        foc_verdicte.pune(e["foc_id"], cam, e.get("box"), corect)
        return {"ok": True}
    if e["tip"] == "sunet":
        return {"ok": True} if sunete.verdict(e.get("sunet_id"), corect) else None
    p = poza_exacta(e) if e["tip"] in APARITII else None
    d = detectie_feedback.din_poza(cam, p) if p else None
    if d is None:
        return None
    ch, loc = _chenar(e), None
    if not corect and ch:
        ap = [(x["ts"], _chenar(x)) for x in jurnal.query(limit=20000, cam=cam, since=time.time() - MAX_S, tip=APARITII) if _chenar(x)]
        if any(locuri_fixe._iou(b, ch) >= locuri_fixe.ACELASI for b in locuri_fixe.repetate(ap)):
            loc = locuri_fixe.adauga(cam, ch, e.get("eticheta"), cine)
    # lucrul fix e fundal; altfel stim doar ca eticheta e gresita, nu si ce era
    detectie_feedback.verdict(cam, *d, "ok" if corect else "gresit", nume=scena_web.NIMIC if loc else None, cine=cine)
    return {"ok": True, "loc": loc}


def setari(cam):
    """„Cum e setata camera”: ce ruleaza pe ea acum, pentru panou."""
    c = detect.cam_cfg(cam)
    urmarita = cam in track.enabled_cams()
    return {"detectie": bool(c.get("on")), "zona": bool(c.get("zone")), "urmarire": urmarita,
            "cadre_s": detect.cadre_cerute(c) if urmarita else None, "prag_noapte": c.get("conf_noapte"),
            "filtru": bool(c.get("scorer_fp")), "cadere": bool(c.get("cadere")), "sirena": bool(c.get("auto_siren")),
            "foc": foc.activ() and cam in foc.camere(), "foc_proba": bool(settings.get("foc_proba")),
            "sunete": sunete.activ() and cam in audio_level.monitors, "sunete_proba": bool(settings.get("sunete_proba")),
            "scena": urmarita and cam in {int(x) for x in settings.get("scena_cams") or []}, "locuri": locuri_fixe.toate(cam)}


def sumar(utilizator, cam, admin=False):
    acum = time.time()
    la = ultima(utilizator, cam)
    de_la = max(min(la or acum, acum - ISTORIC_S), acum - MAX_S)
    locuri = [x["box"] for x in locuri_fixe.toate(cam)]
    evs = [e for e in jurnal.query(limit=20000, cam=cam, since=de_la, tip=TIPURI) if not any(_pe_loc(e, b) for b in locuri)]
    for e in evs:
        e["sev"] = rules.event_severity(e)
    toate = intamplari(evs, la)
    noi = sum(1 for g in toate if g["nou"])
    toate = toate[:MAX_RANDURI]
    v = (scena_web.feedback_citeste(cam), foc_verdicte.toate(), {x["id"]: x for x in sunete.lista({cam})}) if admin else ({}, {}, {})
    for g in toate:
        _completeaza(g, admin, *v)
    return {"vazut": la, "noi": noi, "intamplari": toate, "acum": int(acum), **({"setari": setari(cam)} if admin else {})}
