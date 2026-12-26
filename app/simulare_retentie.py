#!/usr/bin/env python3
"""Simularea retentiei: ce ar ramane, ce s-ar muta si ce s-ar sterge la urmatoarea curatare, cu alte setari.

Nu sterge si nu muta nimic. Deciziile sunt chiar cele din record.py (`soarta`, `are_eveniment`,
`de_sters_la_miscare`, `soarta_arhiva`), aplicate pe aceleasi fisiere, evenimente si probe, deci
simularea nu poate promite altceva decat face curatarea. Ce arata e starea de ACUM: pana la tura
urmatoare mai apar segmente noi si se mai schimba spatiul liber.

O eroare la citirea probelor sau a evenimentelor se ridica, nu se inlocuieste cu „nimic de sters”:
in situatia aia nici curatarea reala nu sterge.
"""
import json
import os
import shutil
import time

import probe
import record
import settings

GLOBALE = ("retention_days", "retention_event_days", "retention_snapshots_days", "retention_min_free_gb",
           "arhiva_dir", "arhiva_zile", "arhiva_min_free_gb")
GB = 2 ** 30


def _camere():
    try:
        with open(os.path.join(record.ROOT, "data", "cameras.json")) as f:
            return {c["id"]: c for c in json.load(f)}
    except (OSError, ValueError, KeyError):
        return {}


def _id_uri(director):
    try:
        return {int(n[3:]) for n in os.listdir(director) if n.startswith("cam") and n[3:].isdigit()}
    except OSError:
        return set()


def _spatiu(cale):
    """(octeti liberi, id-ul discului), sau (None, None) cand directorul nu exista."""
    try:
        return shutil.disk_usage(cale).free, os.stat(cale).st_dev
    except OSError:
        return None, None


class _Date:
    """Ce se citeste o singura data, pentru ambele variante (setarile de acum si cele propuse)."""

    def __init__(self):
        self.now = time.time()
        self.prot = probe.active_ranges(self.now)
        self.cam = {c: record._files(c, arhiva=False) for c in sorted(_id_uri(record.REC_DIR))}
        vechi = min((f[0][0] for f in self.cam.values() if f), default=self.now)
        ev = record.event_times_toate(days=max(3, (self.now - vechi) / 86400 + 1))
        self.ev = {c: sorted(x) for c, x in ev.items()}
        self.registru = _camere()
        self._marimi = {}

    def marime(self, p):
        if p not in self._marimi:
            try:
                self._marimi[p] = os.path.getsize(p)
            except OSError:              # sters intre timp de curatarea reala
                self._marimi[p] = 0
        return self._marimi[p]


def _ruleaza(d, s, camera=None):
    """O tura de curatare cu setarile `s`. `camera` = {id, record?, days?, event_days?} propuse."""
    ad = (s["arhiva_dir"] or "").strip()
    liber, disc = _spatiu(record.REC_DIR)
    liber_arh, disc_arh = _spatiu(ad) if ad else (None, None)
    arhiva_ok = disc_arh is not None
    zp = int(s["retention_snapshots_days"] or 0) or None
    soarta = {}                          # cale -> (cam, ce, are eveniment, motiv)
    note = {}
    plain, cu_ev, in_arhiva = [], [], []

    def muta(cid, ts, p, ev, motiv):
        nonlocal liber, liber_arh
        soarta[p] = (cid, "muta", ev, motiv)
        if disc_arh != disc:
            liber += d.marime(p)
            liber_arh -= d.marime(p)

    def sterge(cid, p, ev, motiv):
        nonlocal liber
        soarta[p] = (cid, "sterge", ev, motiv)
        liber += d.marime(p)

    for cid, files in d.cam.items():
        reg = d.registru.get(cid, {})
        if camera and camera["id"] == cid:
            own = {k: camera[k] for k in ("days", "event_days") if camera.get(k)}
            zile = own.get("days") or s["retention_days"]
            ev_zile = max(own.get("event_days") or s["retention_event_days"], zile)
            mod = camera.get("record") or reg.get("record")
        else:
            zile, ev_zile = record._cam_retention(cid, s)
            mod = reg.get("record")
        ev, pr = d.ev.get(cid, []), d.prot.get(cid)
        n = note[cid] = {"protejate": 0, "nesigure": 0, "detectie_tacuta": False, "zile": zile, "zile_evenimente": ev_zile}
        goale = set()
        if mod == "motion":
            recente = [e for e in ev if e >= d.now - 3 * 86400]
            sel = record.de_sters_la_miscare(files, recente, d.now, pr, zp)
            n["detectie_tacuta"] = sel is None or (bool(files) and not recente)
            goale = {p for _, p, _ in sel or []}
        for ts, p, _ in files:
            if p in goale:
                sterge(cid, p, False, "miscare")
                continue
            protejat = probe.acopera(pr, ts, ts + record.SEGMENT)
            e = record.are_eveniment(ev, ts, d.now, zp)
            n["protejate"] += protejat
            n["nesigure"] += e is None
            ce = record.soarta(d.now - ts, zile, ev_zile, e, protejat, bool(ad))
            if ce == "muta" and arhiva_ok:
                muta(cid, ts, p, e is not False, "varsta")
                if not protejat:
                    # mutat si, daca a depasit si termenul arhivei, sters de acolo in aceeasi tura
                    if record.soarta_arhiva(d.now - ts, s["arhiva_zile"]) == "sterge":
                        soarta[p] = (cid, "sterge", e is not False, "arhiva")
                        if disc_arh != disc:
                            liber_arh += d.marime(p)
                        else:
                            liber += d.marime(p)
                    else:
                        in_arhiva.append((ts, p, cid))
            elif ce == "sterge":
                sterge(cid, p, e is not False, "varsta")
            else:
                soarta[p] = (cid, "pastreaza", e is not False, "arhiva_lipsa" if ce == "muta" else "")
                if not protejat:
                    (plain if e is False else cu_ev).append((ts, p, cid))
    # arhiva: varsta, apoi garda ei de spatiu (inclusiv peste ce tocmai s-a mutat)
    if arhiva_ok:
        for cid in _id_uri(ad):
            for ts, p, _ in record._listeaza(ad, cid):
                if probe.acopera(d.prot.get(cid), ts, ts + record.SEGMENT):
                    continue
                if record.soarta_arhiva(d.now - ts, s["arhiva_zile"]) == "sterge":
                    soarta[p] = (cid, "sterge", True, "arhiva")
                    liber_arh += d.marime(p)
                else:
                    in_arhiva.append((ts, p, cid))
        for ts, p, cid in sorted(in_arhiva):
            if liber_arh >= s["arhiva_min_free_gb"] * GB:
                break
            soarta[p] = (cid, "sterge", True, "spatiu_arhiva")
            liber_arh += d.marime(p)
    # garda de spatiu de pe discul principal: intai cele fara evenimente, cele mai vechi
    for galeata, ev in ((plain, False), (cu_ev, True)):
        for ts, p, cid in sorted(galeata):
            if liber is None or liber >= s["retention_min_free_gb"] * GB:
                break
            if ev and arhiva_ok and disc_arh != disc:
                muta(cid, ts, p, True, "spatiu")
            else:
                sterge(cid, p, ev, "spatiu")
    return soarta, note, {"arhiva_lipsa": bool(ad) and not arhiva_ok}


def _aduna(d, soarta, note, extra):
    zero = lambda: {"n": 0, "gb": 0.0}
    cam, tot = {}, {k: zero() for k in ("pastreaza", "muta", "sterge", "sterge_evenimente", "sterge_spatiu")}
    for p, (cid, ce, ev, motiv) in soarta.items():
        c = cam.setdefault(cid, {k: zero() for k in tot})
        chei = [ce]
        if ce == "sterge":
            chei += ["sterge_evenimente"] * bool(ev) + ["sterge_spatiu"] * motiv.startswith("spatiu")
        g = d.marime(p) / GB
        for k in chei:
            for x in (c[k], tot[k]):
                x["n"] += 1
                x["gb"] += g
    rotund = lambda x: {k: {"n": v["n"], "gb": round(v["gb"], 1)} for k, v in x.items()}
    return {"total": rotund(tot), **extra,
            "camere": [{"id": cid, **rotund(c), **note.get(cid, {})} for cid, c in sorted(cam.items())]}


def simuleaza(propus=None, camera=None):
    """{"acum": tura cu setarile salvate, "nou": tura cu cele propuse, "in_plus": ce s-ar sterge doar din
    cauza schimbarii, pe camere}."""
    s = {k: settings.get(k) for k in GLOBALE}
    nou = {**s, **{k: v for k, v in (propus or {}).items() if k in GLOBALE}}
    d = _Date()
    a, b = _ruleaza(d, s), _ruleaza(d, nou, camera)
    plus = {}
    for p, (cid, ce, ev, _) in b[0].items():
        if ce == "sterge" and a[0].get(p, (0, ""))[1] != "sterge":
            x = plus.setdefault(cid, {"id": cid, "n": 0, "gb": 0.0, "evenimente": 0})
            x["n"] += 1
            x["gb"] += d.marime(p) / GB
            x["evenimente"] += bool(ev)
    lista = [{**x, "gb": round(x["gb"], 1)} for _, x in sorted(plus.items())]
    return {"acum": _aduna(d, *a), "nou": _aduna(d, *b),
            "in_plus": {"n": sum(x["n"] for x in lista), "gb": round(sum(x["gb"] for x in plus.values()), 1),
                        "evenimente": sum(x["evenimente"] for x in lista), "camere": lista}}
