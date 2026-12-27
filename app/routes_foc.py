#!/usr/bin/env python3
"""Rutele recunoasterii de foc si fum: starea si setarile probei, pozele, verdictul omului."""
import os
import re

from flask import Blueprint, jsonify, request, send_file

import ai_client
import audit
import foc
import foc_verdicte
import jurnal
import settings
from i18n import t

bp = Blueprint("foc", __name__)
PRAG_MIN, PRAG_MAX = 0.1, 0.9


def _eveniment(sid):
    return next((e for e in jurnal.query(limit=5, tip="foc", text=sid) if e.get("foc_id") == sid), None)


def _raspuns():
    verdicte = foc_verdicte.toate()
    lista = []
    for e in jurnal.query(limit=50, tip="foc"):
        sid = e.get("foc_id")
        if not sid:
            continue
        x = {"id": sid, "ts": e["ts"], "cam": e.get("cam"), "fel": e.get("eticheta"), "scor": e.get("scor"),
             "confirmare": e.get("confirmare"), "proba": bool(e.get("proba")), "poza": os.path.isfile(foc.cale_poza(sid))}
        if sid in verdicte:
            x["corect"] = verdicte[sid]["corect"]
        lista.append(x)
    return {"activ": foc.activ(), "proba": bool(settings.get("foc_proba")), "vlm": bool(settings.get("foc_vlm")),
            "prag": foc.prag(), "instalat": foc.instalat(), "camere": foc.camere(), "lista": lista,
            "stare": (ai_client.health() or {}).get("foc")}


@bp.route("/api/foc", methods=["GET", "POST"])
def api_foc():
    """Doar admin (garda). POST {activ?, proba?, vlm?, prag?}."""
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        nou = {}
        for k in ("activ", "proba", "vlm"):
            if k in b:
                if not isinstance(b[k], bool):
                    return jsonify({"error": t("valoare invalidă")}), 400
                nou["foc_" + k] = b[k]
        if "prag" in b:
            p = b["prag"]
            if isinstance(p, bool) or not isinstance(p, (int, float)) or not PRAG_MIN <= p <= PRAG_MAX:
                return jsonify({"error": t("valoare invalidă")}), 400
            nou["foc_prag"] = float(p)
        if nou.get("foc_activ") and not foc.instalat():
            return jsonify({"error": t("Modelul pentru foc și fum nu este instalat.")}), 409
        if nou:
            settings.update(nou)
            audit.log("recunoasterea focului", "", nou)
    return jsonify(_raspuns())


@bp.route("/api/foc/<sid>.jpg")
def api_foc_poza(sid):
    if not re.fullmatch(r"[0-9a-f]{12}", sid) or not os.path.isfile(foc.cale_poza(sid)):
        return jsonify({"error": t("nu există")}), 404
    r = send_file(foc.cale_poza(sid), mimetype="image/jpeg", conditional=True)
    r.headers["Cache-Control"] = "private, no-store"
    return r


@bp.route("/api/foc/<sid>/verdict", methods=["POST"])
def api_foc_verdict(sid):
    c = (request.get_json(silent=True) or {}).get("corect")
    if c is not None and not isinstance(c, bool):
        return jsonify({"error": t("valoare invalidă")}), 400
    e = _eveniment(sid) if re.fullmatch(r"[0-9a-f]{12}", sid) else None
    if e is None:
        return jsonify({"error": t("nu există")}), 404
    foc_verdicte.pune(sid, e.get("cam") or 0, e.get("box"), c)
    audit.log("verdict pe foc/fum", sid, {"corect": c})
    return jsonify({"ok": True})
