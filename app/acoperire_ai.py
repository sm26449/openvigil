#!/usr/bin/env python3
"""Istoricul camerelor ramase fara analiza: de cand pana cand urmarirea n-a primit imagine de la ele.

`/health` al serviciului ai spune doar starea de acum; raportul de la intoarcere are nevoie de
intervale. Watchdog-ul din web cheama `pas()` la fiecare tura; „*” = tot serviciul ai nu a raspuns.
Se scrie doar cand e ceva deschis sau se schimba ceva (`data/fara_analiza.json`).
"""
import os
import threading
import time

import store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FISIER = os.path.join(ROOT, "data", "fara_analiza.json")
TOATE = "*"
MIN_S = 180            # o repornire a serviciului ai nu e o lipsa de raportat
PAUZA_WEB_S = 600      # web oprit mai mult de atat: intervalul deschis se inchide unde a fost vazut
KEEP_S = 14 * 86400
_lock = threading.Lock()


def _citeste():
    d = store.load_json(FISIER, None)
    return d if isinstance(d, dict) and "deschise" in d else {"deschise": {}, "vazut": 0, "inchise": []}


def pas(fara, acum=None):
    """`fara` = camerele fara cadre acum (id-uri sau „*”)."""
    acum = acum or time.time()
    fara = {str(c) for c in fara}
    with _lock:
        d = _citeste()
        if not fara and not d["deschise"]:
            return
        intrerupt = acum - d["vazut"] > PAUZA_WEB_S
        for c, de_la in list(d["deschise"].items()):
            if intrerupt or c not in fara:
                d["inchise"].append([c, de_la, d["vazut"] if intrerupt else acum])
                del d["deschise"][c]
        for c in fara:
            d["deschise"].setdefault(c, acum)
        d["vazut"] = acum
        d["inchise"] = [x for x in d["inchise"] if x[2] - x[1] >= MIN_S and x[2] > acum - KEEP_S]
        store.atomic_write_json(FISIER, d, mode=0o600)


def intervale(de_la, pana_la):
    """[(camera sau "*", inceput, sfarsit)] din [de_la, pana_la], taiate la margini."""
    d = _citeste()
    toate = d["inchise"] + [[c, a, max(a, d["vazut"])] for c, a in d["deschise"].items()]
    return sorted((c, max(a, de_la), min(b, pana_la)) for c, a, b in toate
                  if b - a >= MIN_S and b > de_la and a < pana_la)
