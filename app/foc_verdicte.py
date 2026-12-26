#!/usr/bin/env python3
"""Verdictele omului pe recunoasterile de foc si fum: le scrie nvr-web, le citeste nvr-ai."""
import os
import threading
import time

import store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ROOT, "data", "foc_verdicte.json")
MAX = 1000
_lock = threading.Lock()
_cache = {"m": None, "v": {}}


def toate():
    d = store.load_json(FILE, {})
    return d if isinstance(d, dict) else {}


def pune(foc_id, cam, box, corect):
    """True / False = verdict; None = il retrage."""
    with _lock:
        d = toate()
        if corect is None:
            d.pop(foc_id, None)
        else:
            d[foc_id] = {"cam": int(cam), "box": box, "corect": bool(corect), "ts": int(time.time())}
            for k in sorted(d, key=lambda k: d[k]["ts"])[:-MAX]:
                del d[k]
        store.atomic_write_json(FILE, d)


def respinse():
    """{cam: [chenare spuse „fals”]}, recitit doar cand se schimba fisierul."""
    try:
        s = os.stat(FILE)
        m = (s.st_mtime_ns, s.st_ino, s.st_size)      # doua scrieri in aceeasi clipa au aceeasi ora, nu acelasi inod
    except OSError:
        return {}
    if m != _cache["m"]:
        v = {}
        for x in toate().values():
            if not x.get("corect") and x.get("box"):
                v.setdefault(x["cam"], []).append(x["box"])
        _cache.update(m=m, v=v)
    return _cache["v"]
