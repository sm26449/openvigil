#!/usr/bin/env python3
"""Rutele recunoasterii de sunete: starea si setarile probei, inregistrarile, verdictul omului."""
import os

from flask import Blueprint, jsonify, request, send_file

import audio_level
import audit
import noise_stats
import settings
import sunete
from i18n import t
from server import load_ext

bp = Blueprint("sunete", __name__)


def _raspuns():
    cams = [{"id": c["id"], "name": c["name"], "mut": sunete.e_mut(noise_stats.hourly(c["id"], 3))}
            for c in load_ext() if c["id"] in audio_level.monitors]
    # microfon anuntat, dar gasit fara semnal la verificarea camerei: nici nu se asculta
    cams += [{"id": c["id"], "name": c["name"], "mut": True} for c in load_ext()
             if (c.get("features") or {}).get("mic") and not (c.get("features") or {}).get("audio_ok", True)
             and c["id"] not in audio_level.monitors]
    return {"activ": sunete.activ(), "proba": bool(settings.get("sunete_proba")), "prag_geam": sunete.prag_geam(),
            "camere": cams, "lista": sunete.lista()[:50], "stare": sunete.stare()}


@bp.route("/api/sunete", methods=["GET", "POST"])
def api_sunete():
    """Doar admin (garda). POST {activ?, proba?, prag_geam?}."""
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        nou = {}
        for k in ("activ", "proba"):
            if k in b:
                if not isinstance(b[k], bool):
                    return jsonify({"error": t("valoare invalidă")}), 400
                nou["sunete_" + k] = b[k]
        if "prag_geam" in b:
            try:
                p = float(b["prag_geam"])
            except (TypeError, ValueError):
                p = -1
            if not 0.03 <= p <= 0.9:
                return jsonify({"error": t("valoare invalidă")}), 400
            nou["sunete_prag_geam"] = p
        if nou:
            settings.update(nou)
            audit.log("recunoasterea sunetelor", "", nou)
    return jsonify(_raspuns())


@bp.route("/api/sunete/<sid>.wav")
def api_sunet_wav(sid):
    if not any(x["id"] == sid for x in sunete.lista()) or not os.path.isfile(sunete.cale_wav(sid)):
        return jsonify({"error": t("nu există")}), 404
    r = send_file(sunete.cale_wav(sid), mimetype="audio/wav", conditional=True)
    r.headers["Cache-Control"] = "private, no-store"
    return r


@bp.route("/api/sunete/<sid>/verdict", methods=["POST"])
def api_sunet_verdict(sid):
    c = (request.get_json(silent=True) or {}).get("corect")
    if c not in (True, False, None) or isinstance(c, int) and not isinstance(c, bool):
        return jsonify({"error": t("valoare invalidă")}), 400
    x = sunete.verdict(sid, c)
    if x is None:
        return jsonify({"error": t("nu există")}), 404
    audit.log("verdict pe sunet", sid, {"corect": c})
    return jsonify({"ok": True, "intrare": x})
