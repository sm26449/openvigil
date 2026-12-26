#!/usr/bin/env python3
"""Blueprint: operare ca Synology — modul acasa/plecat/noapte si harta proprietatii.

Modul: GET pentru oricine logat, POST pentru admin si operator (guard-ul din server lasa
operatorul pe /api/mod). Harta: GET pentru oricine (filtrata pe camerele permise),
modificarile doar admin. Imaginea planului vine in corpul cererii (fetch cu Blob),
nu multipart — simplu si fara biblioteci.
"""
from flask import Blueprint, Response, jsonify, request, send_file

import audit
import harta
import mod
from i18n import t
from server import _visible_ids, current_user

bp = Blueprint("operare", __name__)


@bp.route("/api/mod", methods=["GET", "POST"])
def api_mod():
    if request.method == "GET":
        return jsonify({**mod.get(), "moduri": list(mod.MODURI), "nume": {k: t(v) for k, v in mod.MOD_RO.items()}})
    b = request.get_json(silent=True) or {}
    u = current_user() or {}
    try:
        st = mod.set(str(b.get("mod") or ""), cine=u.get("user"), sursa="ui")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, **st})


@bp.route("/api/mod/program", methods=["GET", "POST"])
def api_mod_program():
    """Programul saptamanal de moduri (timeline). GET: programul + numele/iconitele modurilor
    si zilele saptamanii. POST (admin): {activ, zile:{"0".."6":[{h,mod}]}} — valideaza si salveaza."""
    if request.method == "GET":
        return jsonify({**mod.program(), "moduri": list(mod.MODURI),
                        "nume": {k: t(v) for k, v in mod.MOD_RO.items()},
                        "ico": dict(mod.MOD_ICO),
                        "zile_nume": [t(z) for z in ("Luni", "Marți", "Miercuri", "Joi",
                                                     "Vineri", "Sâmbătă", "Duminică")]})
    b = request.get_json(silent=True) or {}
    u = current_user() or {}
    try:
        prg = mod.set_program(b)
    except (ValueError, TypeError) as e:
        return jsonify({"error": str(e)}), 400
    audit.log("program moduri salvat", "activ" if prg["activ"] else "oprit", who=u.get("user"))
    return jsonify({"ok": True, **prg})


# ---- panoul camerei: ce s-a intamplat de la ultima vizita (vizite.py). Sub /api/me: orice rol, pe camerele lui
# (`cam` din cerere trece prin scoping.permisa)
@bp.route("/api/me/camera", methods=["GET", "POST"])
def api_me_camera():
    """GET ?cam=: intamplarile, cu ce e nou de la ultima vizita. POST {cam, la?}: vizita s-a incheiat (acum sau la `la`)."""
    import vizite
    from server import get_cameras
    u = current_user()["user"]
    sursa = request.args if request.method == "GET" else (request.get_json(silent=True) or {})
    try:
        cam, la = int(sursa.get("cam")), sursa.get("la")
        la = None if la is None else int(la)
    except (TypeError, ValueError):
        return jsonify({"error": t("valoare invalidă")}), 400
    if not any(c["id"] == cam for c in get_cameras()):
        return jsonify({"error": t("camera nu există")}), 404
    if request.method == "POST":
        vizite.pune(u, cam, la)
        return jsonify({"ok": True})
    return jsonify(vizite.sumar(u, cam, admin=current_user().get("role") == "admin"))


@bp.route("/api/me/camera/decupaj")
def api_me_camera_decupaj():
    """?cam=&p=<zi>/<fisier>: obiectul decupat din cadrul salvat (scoping.permisa a verificat `cam`)."""
    import vizite
    zi, _, fn = (request.args.get("p") or "").partition("/")
    try:
        jpg = vizite.decupaj(int(request.args.get("cam")), zi, fn)
    except (TypeError, ValueError):
        return jsonify({"error": t("valoare invalidă")}), 400
    if jpg is None:
        return jsonify({"error": t("nu există")}), 404
    return Response(jpg, mimetype="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


# Doar admin (garda): „Fals” pe ceva fix schimba ce anunta camera
@bp.route("/api/cam/<int:cam_id>/verdict", methods=["POST"])
def api_cam_verdict(cam_id):
    """{id, corect}: verdictul pe o intamplare din panou. Raspuns {ok, loc?}: `loc` = locul fix ignorat de acum."""
    import vizite
    b = request.get_json(silent=True) or {}
    if not isinstance(b.get("corect"), bool) or not isinstance(b.get("id"), str):
        return jsonify({"error": t("valoare invalidă")}), 400
    r = vizite.verdict(cam_id, b["id"], b["corect"], current_user()["user"])
    if r is None:
        return jsonify({"error": t("nu există")}), 404
    audit.log("verdict din panoul camerei", cam_id, {"id": b["id"], "corect": b["corect"], "loc": (r.get("loc") or {}).get("id")})
    return jsonify(r)


@bp.route("/api/cam/<int:cam_id>/loc-fix/<lid>", methods=["DELETE"])
def api_cam_loc_fix(cam_id, lid):
    import locuri_fixe
    if not locuri_fixe.scoate(cam_id, lid):
        return jsonify({"error": t("nu există")}), 404
    audit.log("loc fix scos", cam_id, {"id": lid})
    return jsonify({"ok": True})


# ---- prezenta dupa telefoane (prezenta.py): fiecare isi inscrie telefonul, adminul porneste functia ----
@bp.route("/api/me/telefon", methods=["GET", "POST"])
def api_me_telefon():
    """GET: telefoanele contului + daca cererea vine din reteaua casei. POST {nume}: telefonul de pe
    care vine cererea devine al contului; {id}: acelasi telefon, eventual cu alta adresa (chemat la
    deschiderea aplicatiei; in afara casei nu schimba nimic si nu e o eroare)."""
    import prezenta
    u = current_user()["user"]
    ip = request.remote_addr
    if request.method == "GET":
        return jsonify({"acasa": prezenta.acasa(ip), "telefoane": prezenta.lista(u), "activ": prezenta.activa()})
    b = request.get_json(silent=True) or {}
    tid = str(b.get("id") or "")
    if tid:
        al_meu = next((x for x in prezenta.lista(u) if x["id"] == tid), None)
        if not al_meu:
            return jsonify({"ok": True, "scos": True})
        if al_meu["ip"] == ip or not prezenta.acasa(ip):
            return jsonify({"ok": True})
    try:
        x = prezenta.inscrie(u, ip, nume=str(b.get("nume") or ""), tid=tid or None)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    audit.log("telefon: adresă nouă" if tid else "telefon înscris", x["nume"], {"user": u})
    return jsonify({"ok": True, "id": x["id"], "nume": x["nume"]})


@bp.route("/api/me/telefon/<tid>", methods=["DELETE"])
def api_me_telefon_scoate(tid):
    import prezenta
    u = current_user()
    x = prezenta.scoate(tid, None if u["role"] == "admin" else u["user"])
    if not x:
        return jsonify({"error": t("nu există")}), 404
    audit.log("telefon scos", x["nume"], {"user": x["user"]})
    return jsonify({"ok": True})


@bp.route("/api/prezenta", methods=["GET", "POST"])
def api_prezenta():
    """Doar admin (garda). GET: toate telefoanele, starea lor si setarile. POST {activ, minute, retele}."""
    import ipaddress
    import prezenta
    import settings
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        try:
            retele = [str(ipaddress.ip_network(str(r).strip(), strict=False)) for r in b.get("retele") or [] if str(r).strip()]
            minute = int(b.get("minute") or 15)
        except (ValueError, TypeError):
            return jsonify({"error": t("rețea sau număr de minute invalid (ex. 192.168.1.0/24)")}), 400
        minute = max(prezenta.MINUTE_MIN, min(prezenta.MINUTE_MAX, minute))
        activ = bool(b.get("activ"))
        if activ and not prezenta.lista():
            return jsonify({"error": t("întâi înscrie cel puțin un telefon, din „Contul meu”")}), 400
        settings.update({"prezenta_activ": activ, "prezenta_minute": minute, "prezenta_retele": retele})
        audit.log("plecat automat " + ("pornit" if activ else "oprit"), f"{minute} min")
    return jsonify({"ok": True, "activ": prezenta.activa(), "minute": prezenta.minute(),
                    "retele": [str(r) for r in prezenta.retele()], "telefoane": prezenta.lista(),
                    "nimeni": prezenta.nimeni_acasa()})


@bp.route("/api/harta")
def api_harta():
    return jsonify({"planuri": harta.lista(_visible_ids())})


@bp.route("/api/harta", methods=["POST"])
def api_harta_save():
    """{plan_nou: nume} | {id, nume} | {id, camere: {cam: {x,y,dir,fov,...} | null}}
    | {id, scara: {x1,y1,x2,y2,m} | null} | {id, cam, calibrare: {perechi: [[cx,cy,px,py]..]} | null}
    | {id, limita: {puncte: [[x,y]..], laturi: {i: m}} | null}"""
    b = request.get_json(silent=True) or {}
    try:
        if b.get("plan_nou") is not None:
            p = harta.plan_nou(str(b["plan_nou"]))
            audit.log("plan de harta creat", p["nume"])
        elif b.get("id") and b.get("camere") is not None:
            p = harta.aseaza(str(b["id"]), b["camere"])
            audit.log("camere asezate pe harta", p["nume"], {"camere": list(b["camere"].keys())})
        elif b.get("id") and b.get("cam") is not None and "calibrare" in b:
            perechi = (b["calibrare"] or {}).get("perechi") if b["calibrare"] is not None else None
            p = harta.seteaza_calibrare(str(b["id"]), b["cam"], perechi)
            audit.log("calibrare pe plan " + ("stearsa" if perechi is None else "setata"), p["nume"],
                      {"cam": b["cam"], "perechi": len(perechi or [])})
        elif b.get("id") and "limita" in b:
            p = harta.seteaza_limita(str(b["id"]), b["limita"])
            audit.log("limita proprietății " + ("ștearsă" if b["limita"] is None else "setată"), p["nume"],
                      {"colturi": len((b["limita"] or {}).get("puncte") or []),
                       "laturi": len((b["limita"] or {}).get("laturi") or {})})
        elif b.get("id") and "scara" in b:
            p = harta.seteaza_scara(str(b["id"]), b["scara"])
            audit.log("scara planului " + ("stearsa" if b["scara"] is None else "setata"), p["nume"],
                      {"m": (b["scara"] or {}).get("m")})
        elif b.get("id") and b.get("nume") is not None:
            p = harta.redenumeste(str(b["id"]), str(b["nume"]))
            audit.log("plan de harta redenumit", p["nume"])
        else:
            return jsonify({"error": t("nimic de făcut")}), 400
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    # planul intreg, ca la GET (cu masura recalculata): interfata il inlocuieste direct
    plan = next((x for x in harta.lista() if x["id"] == p["id"]), None)
    return jsonify({"ok": True, "plan": plan or {"id": p["id"], "nume": p.get("nume"), "camere": p.get("camere") or {}}})


@bp.route("/api/harta/omografie", methods=["POST"])
def api_harta_omografie():
    """Proba de calibrare, fara salvare: {perechi} -> {h, eroare} (previzualizarea din UI)."""
    import omografie
    try:
        return jsonify({"ok": True, **omografie.calculeaza((request.get_json(silent=True) or {}).get("perechi"))})
    except (ValueError, TypeError) as e:
        return jsonify({"error": str(e)}), 400


@bp.route("/api/harta/<pid>/live")
def api_harta_live(pid):
    """Detectiile de acum ale camerelor calibrate, ca puncte pe plan (harta le cere la cateva
    secunde doar cat e deschisa si doar daca planul are camere calibrate)."""
    from routes_system import _detect_state
    try:
        pts = harta.detectii_pe_plan(pid, _detect_state().get("detect") or {}, _visible_ids())
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    return jsonify({"puncte": pts})


@bp.route("/api/harta/<pid>", methods=["DELETE"])
def api_harta_delete(pid):
    try:
        harta.sterge(pid)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    audit.log("plan de harta sters", pid)
    return jsonify({"ok": True})


@bp.route("/api/harta/<pid>/imagine", methods=["GET", "POST"])
def api_harta_imagine(pid):
    if request.method == "GET":
        cale = harta.imagine(pid)
        if not cale:
            return jsonify({"error": t("planul nu are imagine")}), 404
        return send_file(cale, max_age=0, conditional=True)
    try:
        # limita de 8 MB INAINTE de citirea corpului (altfel se citea tot, pana la limita globala)
        if (request.content_length or 0) > harta.MAX_IMG:
            raise ValueError(t("imaginea lipsește sau depaseste 8 MB"))
        harta.salveaza_imagine(pid, request.get_data(), request.content_type)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    audit.log("imagine de plan incarcata", pid, {"octeti": request.content_length})
    return jsonify({"ok": True})
