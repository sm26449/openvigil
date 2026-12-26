#!/usr/bin/env python3
"""Zgomotul „Invata scena” (ploaie, umbre, frunze, nimic, necunoscut): numarat, nu scris rand cu rand.

Peste jumatate din candidatii scenei n-au niciun obiect in ei. In jurnal ajunge un singur exemplu
pe loc si nume la PAUZA secunde (ca omul sa aiba ce eticheta, iar vocabularul sa se poata corecta);
restul se aduna aici, pe zile, dupa nume si dupa celula din cadru. Recomandarea „zona fierbinte”
citeste si aceste cifre, deci nu pierde nimic din ce stia din jurnal.

Scrie doar nvr-ai (firul de clasificare); web-ul citeste fisierul. Fisier stricat sau lipsa =
se porneste de la zero, niciodata o eroare in lantul de detectie.
"""
import os
import threading
import time

import logare
import store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENA_DIR = os.path.join(ROOT, "data", "scena")

GRILA = (6, 8)           # randuri x coloane: aceeasi grila ca recomandari.FIERBINTE_GRILA
PAUZA = 3 * 3600         # un exemplu scris pe (nume, celula) la trei ore
ZILE = 7                 # cat pastram cifrele

_lock = threading.Lock()


def _fisier(cam):
    return os.path.join(SCENA_DIR, str(int(cam)), "zgomot.json")


def _citeste(cam):
    d = store.load_json(_fisier(cam), {})
    d = d if isinstance(d, dict) else {}
    return {k: d[k] if isinstance(d.get(k), dict) else {} for k in ("zile", "scris")}


def _celula(nbox):
    x, y, w, h = nbox
    rr, cc = GRILA
    return (max(0, min(int((y + h / 2) * rr), rr - 1)), max(0, min(int((x + w / 2) * cc), cc - 1)))


def _zi(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def de_scris(cam, eticheta, nbox, now=None):
    """Un candidat fara obiect: True = se scrie in jurnal (primul de acest fel, pe locul acesta,
    in ultimele PAUZA secunde), False = a fost doar numarat."""
    now = time.time() if now is None else now
    r, c = _celula(nbox)
    cheie = f"{eticheta}|{r},{c}"
    with _lock:
        d = _citeste(cam)
        if not 0 <= now - float(d["scris"].get(cheie) or 0) < PAUZA:
            d["scris"] = {k: v for k, v in d["scris"].items() if 0 <= now - float(v or 0) < PAUZA}
            d["scris"][cheie] = now
            scrie = True
        else:
            zi = d["zile"].setdefault(_zi(now), {})
            zi[cheie] = int(zi.get(cheie) or 0) + 1
            scrie = False
        prag = _zi(now - ZILE * 86400)
        d["zile"] = {z: v for z, v in d["zile"].items() if z > prag}
        try:
            os.makedirs(os.path.dirname(_fisier(cam)), exist_ok=True)
            store.atomic_write_json(_fisier(cam), d)
        except OSError as e:
            logare.info(f"[scena] cam{cam}: zgomot: {str(e)[:80]}")
            return True                  # nu putem numara -> mai bine un rand in plus decat unul pierdut
    return scrie


def _numarate(cam, zile, now=None):
    now = time.time() if now is None else now
    prag = _zi(now - zile * 86400)
    for zi, chei in _citeste(cam)["zile"].items():
        if zi <= prag or not isinstance(chei, dict):
            continue
        for cheie, n in chei.items():
            eticheta, _, loc = cheie.rpartition("|")
            try:
                r, c = (int(v) for v in loc.split(","))
                yield eticheta, r, c, int(n)
            except ValueError:
                continue


def numar(cam, zile=ZILE, now=None):
    """{nume: cate au fost doar numarate} in ultimele `zile` zile."""
    out = {}
    for eticheta, _r, _c, n in _numarate(cam, zile, now):
        out[eticheta] = out.get(eticheta, 0) + n
    return out


def regiuni(cam, zile, now=None):
    """Chenare normalizate (x, y, w, h) cat celula, cate unul pentru fiecare candidat numarat."""
    rr, cc = GRILA
    out = []
    for _e, r, c, n in _numarate(cam, zile, now):
        out += [(c / cc, r / rr, 1 / cc, 1 / rr)] * n
    return out
