#!/usr/bin/env python3
"""Locurile fixe ale unei camere: un lucru care nu se misca (brad, papusa, stalp) si e luat mereu drept om.

Le pune omul din panoul camerei („Fals” pe ceva ce apare mereu in acelasi loc) si le poate scoate tot de acolo.
Se compara CHENARUL intreg, nu zona din jur: cine trece pe langa lucrul fix are alt chenar si se vede in continuare.
Scrise de web, citite de nvr-ai in bucla de detectie (cache dupa mtime).
"""
import os
import threading
import time
import uuid

import store
from stationar import _iou

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ROOT, "data", "locuri_fixe.json")
ACELASI = 0.6            # suprapunerea de la care doua chenare sunt acelasi loc
MAX_CAM = 30
REPETAT_MIN, REPETAT_S = 5, 1800     # „mereu in acelasi loc”: macar 5 aparitii, pe macar jumatate de ora
_lock = threading.Lock()
_cache = {"m": None, "v": {}}


def _tot():
    d = store.load_json(FILE, {})
    return d if isinstance(d, dict) else {}


def toate(cam):
    """[{id, box, eticheta, cine, la}] pe o camera, recitit doar cand se schimba fisierul."""
    try:
        s = os.stat(FILE)
        m = (s.st_mtime_ns, s.st_ino, s.st_size)      # doua scrieri in aceeasi clipa au aceeasi ora, nu acelasi inod
    except OSError:
        return []
    if m != _cache["m"]:
        _cache.update(v=_tot(), m=m)
    return _cache["v"].get(str(cam), [])


def adauga(cam, box, eticheta, cine):
    """Intoarce locul; daca exista deja unul la fel, pe acela."""
    box = [round(float(v), 4) for v in box]
    with _lock:
        d = _tot()
        lst = d.setdefault(str(int(cam)), [])
        for x in lst:
            if _iou(x["box"], box) >= ACELASI:
                return x
        x = {"id": uuid.uuid4().hex[:8], "box": box, "eticheta": eticheta, "cine": cine, "la": int(time.time())}
        d[str(int(cam))] = (lst + [x])[-MAX_CAM:]
        store.atomic_write_json(FILE, d)
        return x


def scoate(cam, lid):
    with _lock:
        d = _tot()
        lst = d.get(str(int(cam)), [])
        ramase = [x for x in lst if x["id"] != lid]
        if len(ramase) == len(lst):
            return False
        d[str(int(cam))] = ramase
        store.atomic_write_json(FILE, d)
        return True


def ignorat(cam, box):
    return any(_iou(x["box"], box) >= ACELASI for x in toate(cam))


def traseu_in(traseu, box):
    """Pur: tot traseul unui episod ([centru x, centru y, jumatatea inaltimii]) sta in chenarul `box`?"""
    puncte = [p for p in traseu or [] if isinstance(p, (list, tuple)) and len(p) >= 3]
    x, y, w, h = box
    return bool(puncte) and all(x <= p[0] <= x + w and abs(p[1] - (y + h / 2)) <= h * .15
                                and abs(2 * p[2] - h) <= h * .3 for p in puncte)


def repetate(aparitii):
    """Pur: [(ts, box)] -> chenarele care revin mereu in acelasi loc."""
    grupuri = []
    for ts, box in aparitii:
        g = next((g for g in grupuri if _iou(g["box"], box) >= ACELASI), None)
        if g is None:
            grupuri.append({"box": box, "n": 1, "a": ts, "b": ts})
        else:
            g.update(n=g["n"] + 1, a=min(g["a"], ts), b=max(g["b"], ts))
    return [g["box"] for g in grupuri if g["n"] >= REPETAT_MIN and g["b"] - g["a"] >= REPETAT_S]
