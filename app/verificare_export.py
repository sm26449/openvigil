#!/usr/bin/env python3
"""Verificarea dinaintea unui export: ce material exista in interval, din ce segmente vine si in ce stare sunt.

Raspunde, inainte sa se randeze ceva, la intrebarile care altfel se afla dupa predarea fisierului:
lipseste ceva din interval, e materialul protejat de retentie, a fost recomprimat, are amprenta de la
inchidere. Pentru orice secunda din clip se poate spune segmentul-sursa si starea lui: acelasi
rezultat intra in dialogul din interfata, in fisa probatorie si in manifestul dosarului.

Aici NU se recalculeaza amprente (sute de MB de citit): asta face `lant.verifica`, la cerere.
"""
import time

import lant
import probe
import record

ASTEPTARE = 600     # cat poate intarzia firul din nvr-record (lant.tur) pana amprenteaza un segment inchis
PIESA_MIN = 1       # sub o secunda nu e o bucata de exportat


def compact(ts):
    """epoch -> 'YYYYMMDDTHHMMSSZ' (ora locala), formatul din /api/export si din dosare."""
    return time.strftime("%Y%m%dT%H%M%SZ", time.localtime(ts))


def _bucati(t0, t1, goluri):
    out, cursor = [], t0
    for a, b in list(goluri) + [(t1, t1)]:
        if a - cursor >= PIESA_MIN:
            out.append((cursor, a))
        cursor = b
    return out


def _stare(rand, inceput, acum):
    if rand is not None:
        return "recodat" if rand["recodat"] else "amprentat"
    return "asteapta" if acum < inceput + record.SEGMENT + ASTEPTARE else "fara_amprenta"


def analiza(cam, t0, t1):
    """Starea materialului camerei in [t0, t1) epoch. `protejat` / starea "necunoscut" a segmentelor =
    baza nu raspunde: nu stim, si nu pretindem ca e bine."""
    acum = time.time()
    material = record.acoperire(cam, t0, t1)
    goluri = record.goluri(cam, t0, t1, material)
    try:
        amprente = {r["nume"]: r for r in lant.lista(cam, since=t0 - record.GOL_MIN, until=t1)}
    except Exception:
        amprente = None
    try:
        protejat = probe.acopera_complet(probe.active_ranges().get(int(cam)), t0, t1)
    except Exception:
        protejat = None
    segmente, clip = [], 0.0
    for a, b, _, nume in material:
        r = (amprente or {}).get(nume)
        segmente.append({
            "nume": nume, "de_la": int(a), "pana_la": int(b),
            "start": compact(a), "end": compact(b), "secunda_in_clip": round(clip, 1),
            "stare": "necunoscut" if amprente is None else _stare(r, record.fn_epoch(nume) or a, acum),
            "arhivat": bool(r and r["arhivat"]),
            "sha256": (r["sha256_orig"] or r["sha256"]) if r else None})
        clip += b - a
    return {
        "camera": int(cam), "start": compact(t0), "end": compact(t1),
        "de_la": int(t0), "pana_la": int(t1),
        "fus": time.strftime("%Z (UTC%z)", time.localtime(t0)),
        "secunde": int(t1 - t0), "secunde_material": int(sum(b - a for a, b in _bucati(t0, t1, goluri))) if material else 0,
        "goluri": [{"start": compact(a), "end": compact(b), "secunde": int(b - a)} for a, b in goluri],
        "bucati": [{"start": compact(a), "end": compact(b), "secunde": int(b - a)}
                   for a, b in _bucati(t0, t1, goluri)] if material else [],
        "protejat": protejat, "segmente": segmente,
    }
