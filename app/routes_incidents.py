#!/usr/bin/env python3
"""Blueprint: incidente + dosare de caz + rezumat zilnic.

Primul grup extras din server.py (audit #8 — spargere in blueprints). Helper-urile
partajate (auth, camere vizibile, randare clip) vin din `server`, care e importat ca
MODUL (prin server_main.py), nu rulat ca __main__ — altfel `from server import` ar
reimporta dublu. Guard-ul de autentificare e `@app.before_request` global, deci se
aplica automat si rutelor de aici.
"""
import hashlib
import json
import os
import re
import shutil
import time
import zipfile

import psycopg
from flask import Blueprint, jsonify, request

import audit
import cases as cases_mod
import jobs
import digest as digest_mod
import incidents as incidents_mod
import verificare_export
from i18n import t
from server import (ROOT, _ts, _visible_ids, current_user, get_cameras,
                    nvr_history_cam, render_clip)

bp = Blueprint("incidents", __name__)


LIMITA_MAX = 5000


@bp.route("/api/incidents")
def api_incidents():
    """Coada de incidente (sev>=atentie), prioritizate, cu starea de tratare.
    ?noi=1 doar cele netratate; ?acasa=1 oamenii coborati sub prag doar de modul „acasa”
    (incidents.coborate_acasa). Filtrata pe camerele vizibile (operator/viewer)."""
    vis = _visible_ids()
    # un singur calcul al cozii (jurnal + severitate + stare) pentru lista SI numaratoare
    # ?limit peste fereastra obisnuita o largeste: „încarcă mai multe” ajunge la orice incident
    limita = min(LIMITA_MAX, max(0, request.args.get("limit", 60, type=int)))
    fereastra = {}
    toate = incidents_mod.feed(limit=None, visible=vis, info=fereastra, fereastra=limita)
    if request.args.get("acasa"):
        lista = incidents_mod.coborate_acasa(visible=vis)
    elif request.args.get("propuse"):
        if (current_user() or {}).get("role") != "admin":
            return jsonify({"error": t("doar administratorul aprobă")}), 403
        lista = incidents_mod.propuneri(visible=vis)
    else:
        lista = [e for e in toate if e["stare"] == "nou"] if request.args.get("noi") else toate
    if request.args.get("critic"):
        lista = [e for e in lista if e.get("sev") == "critic"]      # inainte de paginare
    pagina = lista[:limita]
    counts = incidents_mod.counts(visible=vis, toate=toate)
    counts["complet"] = not fereastra.get("plin")      # altfel: „N” = din cele mai noi, nu toata coada
    counts["de_la"] = fereastra.get("de_la", "")
    if (current_user() or {}).get("role") == "admin":
        counts["propuse"] = len(incidents_mod.propuneri(visible=vis))   # aceeasi lista ca filtrul
    return jsonify({
        "incidente": incidents_mod.adauga_poze(pagina),
        "total": len(lista),
        "counts": counts})


@bp.route("/api/incidents/precizie")
def api_incidents_precizie():
    """?zile=30 — cat de des are dreptate un incident, pe tip si pe camera, din verdictele omului
    (triaj + ✓/✕ de pe Telegram). Pe camerele vizibile ale contului."""
    zile = request.args.get("zile", 30, type=int)
    return jsonify(incidents_mod.precizie(zile=zile, visible=_visible_ids()))


@bp.route("/api/rezumat/absenta")
def api_rezumat_absenta():
    """?de_la=<epoch> — „Cât ai lipsit”: incidentele grupate, cine a venit, camerele cazute
    de la ultima vizita pe dispozitivul respectiv (cel mult 7 zile). Filtrat pe camerele contului."""
    import absenta
    de_la = request.args.get("de_la", type=float)
    if not de_la:
        return jsonify({"error": t("lipsește momentul ultimei vizite")}), 400
    return jsonify(absenta.rezumat(de_la, visible=_visible_ids(),
                                   admin=(current_user() or {}).get("role") == "admin"))


@bp.route("/api/incidents/stare-bloc", methods=["POST"])
def api_incident_state_bloc():
    """Body: {ids: [...], stare: confirmat|fals|nou}. Triajul pe grupuri: zeci de episoade
    aproape identice de pe aceeasi camera se trateaza dintr-un clic. Doar incidentele pe care
    contul le vede (aceeasi regula ca la unul singur, SEC-06)."""
    body = request.get_json(silent=True) or {}
    ids, stare = body.get("ids") or [], body.get("stare")
    if not isinstance(ids, list) or not ids or len(ids) > 500:
        return jsonify({"error": t("lista de incidente lipsește sau e prea lungă")}), 400
    vis = _visible_ids()
    # si cele din triajul „Acasa” (coborate doar de mod): altfel un grup de acolo dadea 404
    cunoscute = {e["id"]: e.get("cam") for e in incidents_mod.feed(limit=None, visible=vis)}
    cunoscute.update({e["id"]: e.get("cam") for e in incidents_mod.coborate_acasa(visible=vis)})
    permise = [i for i in ids if isinstance(i, str) and i in cunoscute]
    if not permise:
        return jsonify({"error": t("nu există")}), 404
    try:
        u = current_user() or {}
        n = incidents_mod.set_state_bloc(permise, stare, who=u.get("user"), rol=u.get("role"))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    audit.log("incidente " + str(stare), t("{n} incidente", n=n))
    return jsonify({"ok": True, "n": n, "ignorate": len(ids) - len(permise)})


@bp.route("/api/incidents/aproba", methods=["POST"])
def api_incidents_aproba():
    """Body: {ids: [...], revs: {id: revizie}, aproba: true|false}. Doar adminul (garda): verdictele
    operatorului intra in filtrul invatat abia acum (aprobare) sau raman doar stare de triaj
    (respingere). Revizia e cea afisata: o propunere schimbata intre timp -> `depasite`, 409 daca
    nu s-a putut rezolva nimic (audit Codex N02)."""
    body = request.get_json(silent=True) or {}
    ids, revs = body.get("ids") or [], body.get("revs")
    if not isinstance(ids, list) or not ids or len(ids) > 500 or not all(isinstance(i, str) for i in ids):
        return jsonify({"error": t("lista de incidente lipsește sau e prea lungă")}), 400
    if not isinstance(revs, dict):
        return jsonify({"error": t("lipsește revizia propunerilor afișate")}), 400
    da = bool(body.get("aproba", True))
    n, depasite = incidents_mod.aproba(ids, (current_user() or {}).get("user"), da=da, revs=revs)
    audit.log("propuneri filtru " + ("aprobate" if da else "respinse"), t("{n} incidente", n=n))
    if depasite and not n:
        return jsonify({"error": t("propunerile s-au schimbat între timp"), "n": 0, "depasite": depasite}), 409
    return jsonify({"ok": True, "n": n, "depasite": depasite})


@bp.route("/api/incidents/<eid>/explicatie")
def api_incident_explicatie(eid):
    """De ce a pornit sau a fost oprita alerta, pe ce canale a plecat si ce efect a avut verdictul.
    Doar evenimentele de pe camerele contului; un eveniment necunoscut sau strain -> acelasi 404."""
    import explicatie
    import jurnal
    try:
        evs = jurnal.dupa_id([eid])
        vis = _visible_ids()
        if not evs or (vis is not None and evs[0].get("cam") not in vis):
            return jsonify({"error": t("nu există")}), 404
        return jsonify(explicatie.explica(evs[0]))
    except psycopg.Error:
        return jsonify({"error": t("istoricul evenimentelor nu răspunde acum")}), 503


@bp.route("/api/incidents/<eid>/stare", methods=["POST"])
def api_incident_state(eid):
    """Body: {stare: confirmat|fals|nou}. Operatorul preia/inchide un incident."""
    # Un cont restrans nu trateaza un incident de pe o camera pe care n-o vede (SEC-06).
    # Deny-by-default: incident necunoscut sau fara camera -> 404 (ca in feed-ul lui).
    vis = _visible_ids()
    if vis is not None:
        cam = incidents_mod.cam_incident(eid)
        if cam is None or cam not in vis:
            return jsonify({"error": t("nu există")}), 404
    stare = (request.get_json(silent=True) or {}).get("stare")
    try:
        u = current_user() or {}
        st = incidents_mod.set_state(eid, stare, who=u.get("user"), rol=u.get("role"))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    audit.log("incident " + str(stare), eid)
    return jsonify({"ok": True, **st})


@bp.route("/api/digest/text")
def api_digest_text():
    """Textul rezumatului zilei (?day=), asa cum ar pleca pe Telegram — fara sa-l trimita."""
    return jsonify({"text": digest_mod.text(request.args.get("day") or None, visible=_visible_ids())})


@bp.route("/api/digest/trimite", methods=["POST"])
def api_digest_trimite():
    """Trimite rezumatul zilei acum pe Telegram/email (test sau la cerere). Body: {day?}."""
    b = request.get_json(silent=True) or {}
    try:
        msg = digest_mod.trimite(b.get("day") or None, sync=True)
    except Exception as e:
        return jsonify({"error": t("nu s-a putut trimite: {e}", e=str(e)[:120])}), 400
    audit.log("rezumatul zilei trimis", b.get("day") or "azi")
    return jsonify({"ok": True, "text": msg})


@bp.route("/api/digest")
def api_digest():
    """Rezumatul zilei (?day=YYYY-MM-DD, implicit azi): incidente, camere, ore de varf.
    Filtrat pe camerele vizibile pentru operator/viewer."""
    return jsonify(digest_mod.build(day=request.args.get("day") or None,
                                    visible=_visible_ids()))


def _case_visible(case, vis):
    """Un operator restrans vede un caz doar daca TOATE probele lui sunt de pe camere
    permise — altfel dosarul (cu clipuri de pe camere neautorizate) s-ar scurge."""
    if vis is None:
        return True
    return all(int(p.get("cam", -1)) in vis for p in case.get("probe", []))


@bp.route("/api/cases", methods=["GET", "POST"])
def api_cases():
    """GET: lista cazurilor. POST {titlu, descriere}: deschide un caz nou."""
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        try:
            c = cases_mod.create(b.get("titlu"), who=(current_user() or {}).get("user"),
                                 descriere=b.get("descriere", ""))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        audit.log("caz nou", c["titlu"])
        return jsonify(c)
    vis = _visible_ids()
    return jsonify({"cazuri": [c for c in cases_mod.lista() if _case_visible(c, vis)]})


@bp.route("/api/cases/<cid>", methods=["GET", "DELETE"])
def api_case(cid):
    """GET: cazul cu toate probele. DELETE: sterge cazul."""
    if request.method == "DELETE":
        c = cases_mod.get(cid)
        if c and not _case_visible(c, _visible_ids()):
            return jsonify({"error": t("nu ai acces la acest caz")}), 403
        if not cases_mod.delete(cid):
            return jsonify({"error": t("caz inexistent")}), 404
        audit.log("caz sters", cid)
        return jsonify({"ok": True})
    c = cases_mod.get(cid)
    if not c:
        return jsonify({"error": t("caz inexistent")}), 404
    if not _case_visible(c, _visible_ids()):
        return jsonify({"error": t("nu ai acces la acest caz")}), 403
    return jsonify(c)


@bp.route("/api/cases/<cid>/proba", methods=["POST"])
def api_case_add(cid):
    """Body {cam, start, end, nota, event_id}: adauga o proba (interval) la caz."""
    b = request.get_json(silent=True) or {}
    vis = _visible_ids()
    if vis is not None:      # nu poti adauga proba de pe o camera pe care n-o vezi
        try:
            if int(b.get("cam", -1)) not in vis:
                return jsonify({"error": t("nu ai acces la această camera")}), 403
        except (ValueError, TypeError):
            return jsonify({"error": t("cam invalid")}), 400
        c0 = cases_mod.get(cid)   # nici la un caz cu probe de pe camere straine
        if c0 and not _case_visible(c0, vis):
            return jsonify({"error": t("nu ai acces la acest caz")}), 403
    try:
        c = cases_mod.add_proba(cid, b["cam"], b["start"], b["end"],
                                nota=b.get("nota", ""), event_id=b.get("event_id"),
                                who=(current_user() or {}).get("user"))
    except KeyError:
        return jsonify({"error": t("caz inexistent")}), 404
    except (ValueError, TypeError, KeyError) as e:
        return jsonify({"error": t("date proba invalide (cam/start/end)")
                        + (f": {e}" if isinstance(e, ValueError) and str(e) else "")}), 400
    return jsonify(c)


@bp.route("/api/cases/<cid>/proba/<pid>", methods=["DELETE"])
def api_case_del(cid, pid):
    # Nu modifici un dosar ale carui probe sunt de pe camere pe care nu le vezi (SEC-05) —
    # aceeasi politica ca GET/DELETE caz si export.
    c = cases_mod.get(cid)
    if not c:
        return jsonify({"error": t("caz inexistent")}), 404
    if not _case_visible(c, _visible_ids()):
        return jsonify({"error": t("nu există")}), 404
    try:
        ok = cases_mod.del_proba(cid, pid)
    except KeyError:
        return jsonify({"error": t("caz inexistent")}), 404
    return jsonify({"ok": ok})


def _verifica_proba(p):
    """verificare_export.analiza pe intervalul unei probe; {"eroare"} daca intervalul nu se poate citi."""
    try:
        r = verificare_export.analiza(p["cam"], _ts(p["start"]), _ts(p["end"]))
    except (ValueError, TypeError, OverflowError):
        return {"camera": p.get("cam"), "start": p.get("start"), "end": p.get("end"),
                "eroare": t("interval invalid")}
    r["pe_nvr"] = not r["segmente"] and bool(nvr_history_cam(p["cam"]))
    return r


@bp.route("/api/cases/<cid>/verificare")
def api_case_verificare(cid):
    """Ce ar iesi din ZIP-ul dosarului, proba cu proba, inainte de randare."""
    c = cases_mod.get(cid)
    if not c:
        return jsonify({"error": t("caz inexistent")}), 404
    if not _case_visible(c, _visible_ids()):
        return jsonify({"error": t("nu ai acces la acest caz")}), 403
    return jsonify({"id": cid, "titlu": c["titlu"],
                    "probe": [{"id": p["id"], "nota": p["nota"], **_verifica_proba(p)} for p in c["probe"]]})


@bp.route("/api/cases/<cid>/export")
def api_case_export(cid):
    """Dosarul complet ca ZIP: fiecare proba = clip cu watermark + manifest.json cu
    descrierea si suma SHA-256 a fiecarui fisier (dosar verificabil, gata de predat).
    &bucati=1: o proba cu goluri iese ca mai multe clipuri, cate unul pe bucata continua (peste un gol
    filigranul ar arata o ora gresita, deci fara asta proba e refuzata).
    Dureaza (un ffmpeg per clip), deci 202 + job; ZIP-ul vine din /api/jobs/<id>/fisier."""
    c = cases_mod.get(cid)
    if not c:
        return jsonify({"error": t("caz inexistent")}), 404
    if not c.get("probe"):
        return jsonify({"error": t("cazul nu are nicio proba")}), 400
    vis = _visible_ids()
    if not _case_visible(c, vis):
        return jsonify({"error": t("nu ai acces la acest caz")}), 403
    return jsonify(jobs.submit("dosar", {"cid": cid, "vis": sorted(vis) if vis is not None else None,
                                         "bucati": request.args.get("bucati") == "1"},
                               who=(current_user() or {}).get("user"))), 202


def _job_dosar(job):
    cid, vis = job.parametri["cid"], job.parametri.get("vis")
    vis = set(vis) if vis is not None else None
    c = cases_mod.get(cid)
    if not c or not c.get("probe"):
        raise jobs.JobError(t("cazul nu (mai) există sau nu are probe"))
    tmpdir = os.path.join(ROOT, "data", "tmp", f"caz_{cid}_{job.id}")
    os.makedirs(tmpdir, exist_ok=True)
    manifest = {"caz": {k: c[k] for k in ("id", "titlu", "descriere", "creat", "creat_de")},
                "exportat": time.strftime("%Y-%m-%d %H:%M:%S"),
                "exportat_de": job.creat_de, "probe": []}
    fisiere = []
    reusite = 0          # probe iesite intregi (toate bucatile lor)
    n = len(c["probe"])
    try:
        for i, p in enumerate(c["probe"], 1):
            if job.anulat:
                raise jobs.JobError(t("anulat"))
            job.progres(int((i - 1) / n * 90), t("proba {i} din {total}", i=i, total=n))
            ch = int(p["cam"])
            if vis is not None and ch not in vis:
                continue   # operator restrans: sare probele din camere fara acces
            cam = next((x for x in get_cameras() if x["id"] == ch), {})
            nume = re.sub(r"[^\w-]", "_", cam.get("name") or f"cam{ch}")[:30]
            v = _verifica_proba(p)
            bucati = [(p["start"], p["end"])]
            if job.parametri.get("bucati") and v.get("goluri") and v.get("bucati"):
                bucati = [(b["start"], b["end"]) for b in v["bucati"]]
            iesite = 0
            for k, (start, end) in enumerate(bucati, 1):
                if job.anulat:
                    raise jobs.JobError(t("anulat"))
                fn = f"{i:02d}_cam{ch}_{nume}" + (f"_{k}" if len(bucati) > 1 else "") + ".mp4"
                out = os.path.join(tmpdir, fn)
                ok, err = render_clip(ch, start, end, out, wm=True)
                if not ok:
                    manifest["probe"].append({**p, "start": start, "end": end, "fisier": None, "eroare": err})
                    continue
                with open(out, "rb") as fh:
                    sha = hashlib.sha256(fh.read()).hexdigest()
                intrare = {
                    "fisier": fn, "cam": ch, "camera": cam.get("name"),
                    "start": start, "end": end, "nota": p.get("nota"),
                    "sha256": sha, "octeti": os.path.getsize(out),
                    # din ce fisiere brute vine clipul si in ce stare erau la export
                    "segmente_sursa": _verifica_proba({**p, "start": start, "end": end}).get("segmente", [])}
                if len(bucati) > 1:
                    intrare.update(interval_cerut={"start": p["start"], "end": p["end"]}, bucata=k,
                                   din_bucati=len(bucati), goluri=v["goluri"])
                manifest["probe"].append(intrare)
                fisiere.append((out, fn, ch))
                iesite += 1
            reusite += iesite == len(bucati)
        # Integritatea dosarului: nu livram un ZIP „gata" fara niciun clip. Daca omul avea
        # probe de redat (nu doar sarite din lipsa de acces) dar niciuna n-a iesit, esuam explicit
        # in loc sa dam un ZIP numai cu manifestul (audit #7). Daca unele au iesit si altele nu,
        # starea spune „parțial — X din Y", vizibila inainte de descarcare.
        incercate = sum(1 for p in c["probe"] if vis is None or int(p["cam"]) in vis)
        if incercate and not fisiere:
            raise jobs.JobError(t("niciun clip nu a putut fi redat ({n} probe) — export oprit", n=incercate))
        job.progres(92, t("export parțial — {r} din {n} probe", r=reusite, n=incercate)
                    if reusite < incercate else t("impachetez"))
        man_path = os.path.join(tmpdir, "manifest.json")
        with open(man_path, "w") as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=1)
        zpath = job.cale("zip")
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
            z.write(man_path, "manifest.json")
            for out, fn, _ch in fisiere:
                z.write(out, fn)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    audit.log("caz exportat", c["titlu"], who=job.creat_de)
    slug = re.sub(r"[^\w-]", "_", c["titlu"])[:40]
    job.fisier(zpath, f"caz_{slug}.zip", "application/zip")
    # camerele care chiar sunt in ZIP: descarcarea le reverifica pe toate (audit S5) — lista
    # descrie artefactul produs, nu dosarul, care se poate schimba intre timp
    return {"probe": reusite, "din": incercate, "partial": reusite < incercate,
            "octeti": os.path.getsize(zpath), "camere": sorted({ch for _o, _f, ch in fisiere})}


jobs.register("dosar", _job_dosar)
