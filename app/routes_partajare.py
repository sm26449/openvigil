#!/usr/bin/env python3
"""Rutele linkurilor de clip: crearea/lista/retragerea (admin) si pagina publica /p/<jeton>.

/p/ e scutit de login in garda (server.guard): tot ce serveste e pagina unui link activ si clipul
lui. Fara JavaScript, fara nume de camera, fara adrese catre restul aplicatiei.
"""
import html
import os
import time

from flask import Blueprint, jsonify, make_response, request, send_file

import audit
import config as C
import jobs
import partajare
import settings
from i18n import limba_curenta, t
from server import _run_ffmpeg, _ts, current_user, hw, record, render_clip, resolve_camera

bp = Blueprint("partajare", __name__)


def _link(jeton):
    baza = (settings.get("web_url") or "").strip().rstrip("/") or request.url_root.rstrip("/")
    return f"{baza}/p/{jeton}"


@bp.route("/api/partajari", methods=["GET", "POST"])
def api_partajari():
    """Doar admin (garda). POST {channel, start, end, ore, titlu, sunet, watermark} -> 202
    {link, id, job}: adresa se da ACUM si niciodata din nou; clipul e gata cand se termina jobul."""
    if request.method == "GET":
        return jsonify({"partajari": partajare.active(), "ore": list(partajare.ORE)})
    b = request.get_json(silent=True) or {}
    try:
        ch, ore = int(b.get("channel")), int(b.get("ore") or 24)
        start, end = str(b.get("start") or ""), str(b.get("end") or "")
        durata = _ts(end) - _ts(start)
    except (TypeError, ValueError, OverflowError):
        return jsonify({"error": t("interval invalid")}), 400
    if not 0 < durata <= partajare.MAX_SEC or ore not in partajare.ORE:
        return jsonify({"error": t("clipul unui link are cel mult {n} minute", n=partajare.MAX_SEC // 60)}), 400
    resolve_camera(ch)
    cine = (current_user() or {}).get("user")
    try:
        pid, jeton = partajare.creeaza(ch, start, end, ore, titlu=b.get("titlu"), who=cine)
    except partajare.PreaMulte:
        return jsonify({"error": t("sunt deja {n} linkuri active; retrage din ele", n=partajare.MAX_ACTIVE)}), 400
    try:
        j = jobs.submit("partajare", {"id": pid, "channel": ch, "start": start, "end": end,
                                      "sunet": bool(b.get("sunet")), "watermark": bool(b.get("watermark"))},
                        who=cine, cam=ch)
    except Exception:
        partajare.retrage(pid)
        raise
    audit.log("link de clip creat", f"cam {ch}", {"id": pid, "start": start, "end": end, "ore": ore})
    return jsonify({"id": pid, "link": _link(jeton), "job": j}), 202


@bp.route("/api/partajari/<pid>", methods=["DELETE"])
def api_partajare_retrage(pid):
    if not partajare.retrage(pid):
        return jsonify({"error": t("nu există")}), 404
    audit.log("link de clip retras", pid)
    return jsonify({"ok": True})


def _comanda(src, out, sunet, placa):
    """H.264 (merge pe orice telefon), cel mult 1280 px, fara metadate."""
    enc = (["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "27"] if placa
           else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26"])
    return (["ffmpeg", "-y", "-nostdin", "-loglevel", "error", "-i", src, "-map", "0:v:0"]
            + (["-map", "0:a:0?", "-c:a", "aac"] if sunet else ["-an"])
            + ["-vf", "scale='min(1280,iw)':-2:out_range=tv,format=yuv420p"] + enc
            + ["-map_metadata", "-1", "-movflags", "+faststart", out])


def _job_partajare(job):
    p = job.parametri
    brut, out = job.cale("brut.mp4"), job.cale("mp4")
    try:
        ok, err = render_clip(p["channel"], p["start"], p["end"], brut, wm=p.get("watermark"), job=job, exact=True)
        if not ok:
            raise jobs.JobError(err)
        durata = _ts(p["end"]) - _ts(p["start"])
        job.progres(50, t("pregătesc clipul pentru telefon"))
        for placa in ([True, False] if hw() else [False]):
            rc, err, _exp = _run_ffmpeg(_comanda(brut, out, p.get("sunet"), placa), durata=durata,
                                        timeout=durata * 3 + 120, job=job)
            if rc == 0 or job.anulat:
                break
        if job.anulat:
            raise jobs.JobError(t("anulat"))
        if rc != 0 or not os.path.exists(out) or os.path.getsize(out) < 1000:
            raise jobs.JobError(t("clipul nu s-a putut pregăti: {e}", e=str(err)[-120:]))
        octeti = os.path.getsize(out)
        if not partajare.publica(p["id"], out):
            raise jobs.JobError(t("linkul a fost retras între timp"))
        goluri = record.goluri(p["channel"], _ts(p["start"]), _ts(p["end"]))
        return {"octeti": octeti, "lipsa_s": int(sum(b - a for a, b in goluri))}
    except BaseException:
        partajare.retrage(p["id"])          # fara clip, linkul n-are ce arata
        raise
    finally:
        for f in (brut, out):
            if os.path.exists(f):
                os.remove(f)


jobs.register("partajare", _job_partajare)


# ---- pagina publica ----
_CSS = """body{margin:0;font-family:system-ui;background:#14171c;color:#e6e8eb;display:flex;justify-content:center}
main{width:min(960px,100%);padding:16px;box-sizing:border-box}h1{font-size:18px;margin:8px 0;overflow-wrap:anywhere}
video{width:100%;max-height:75vh;background:#000;border-radius:8px}p{color:#adbac7;font-size:15px;line-height:1.5}
a{display:inline-block;background:#316dca;color:#fff;text-decoration:none;padding:12px 18px;border-radius:6px;font-size:16px}"""


def _pagina(titlu, corp, cod=200, reincarca=False):
    e = html.escape
    r = make_response(
        f'<!DOCTYPE html><html lang="{e(limba_curenta())}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="dark">'
        '<meta name="robots" content="noindex,nofollow">' + ('<meta http-equiv="refresh" content="10">' if reincarca else "")
        + f"<title>{e(titlu)}</title><style>{_CSS}</style></head><body><main><h1>{e(titlu)}</h1>{corp}</main></body></html>", cod)
    return _antete(r)


def _antete(r):
    """Adresa e secreta: nu se tine in cache, nu se indexeaza, nu pleaca mai departe ca Referer."""
    r.headers["Cache-Control"] = "private, no-store"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["X-Robots-Tag"] = "noindex, nofollow"
    return r


def _inexistent():
    return _pagina(t("Linkul nu mai e valabil"), "<p>" + html.escape(
        t("A expirat, a fost retras sau adresa e scrisă greșit. Cere un link nou de la cine ți l-a trimis.")) + "</p>", 404)


@bp.route("/p/<jeton>")
def pagina_partajare(jeton):
    p = partajare.dupa_jeton(jeton)
    if not p:
        return _inexistent()
    titlu = p["titlu"] or t("Clip video — {nume}", nume=C.NUME)
    if not p["gata"]:
        return _pagina(titlu, "<p>" + html.escape(t("Clipul se pregătește. Pagina se reîncarcă singură.")) + "</p>", reincarca=True)
    if request.method == "GET" and partajare.deschisa(p["id"]) == 1:
        audit.log("link de clip deschis prima dată", p["id"])
    cand = time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(_ts(p["inceput"])))
    pana = time.strftime("%d.%m.%Y %H:%M", time.localtime(p["expira"]))
    e = html.escape
    return _pagina(titlu, f'<video controls playsinline preload="metadata" src="/p/{e(jeton)}/clip.mp4"></video>'
                   f'<p>{e(t("Filmat: {cand}", cand=cand))}<br>{e(t("Linkul merge până la {pana}.", pana=pana))}</p>'
                   f'<a href="/p/{e(jeton)}/clip.mp4?descarca=1">{e(t("Descarcă clipul"))}</a>')


@bp.route("/p/<jeton>/clip.mp4")
def clip_partajare(jeton):
    p = partajare.dupa_jeton(jeton)
    if not p or not p["gata"] or not os.path.exists(partajare.cale(p["id"])):
        return _inexistent()
    return _antete(send_file(partajare.cale(p["id"]), mimetype="video/mp4", conditional=True,
                             as_attachment=bool(request.args.get("descarca")), download_name=f"clip_{p['inceput'][:15]}.mp4"))
