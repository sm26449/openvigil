#!/usr/bin/env python3
"""Linkuri de clip care expira: o copie a unui interval, vizibila fara cont, doar cat tine termenul.

Linkul duce la O SINGURA copie (data/partajari/<id>.mp4, H.264, cel mult 1280 px latime), nu la
camera, la inregistrari sau la restul interfetei. Jetonul (256 de biti) nu se pastreaza: in baza sta
doar amprenta lui, deci o copie de siguranta furata nu da linkuri valabile, iar adresa se vede o
singura data, la creare. La expirare sau retragere fisierul se sterge; pana trece curatenia
(la 10 minute), cererea verifica oricum termenul.

Pagina publica (routes_partajare.py) nu spune numele camerei; il vede doar cine cere filigranul.
"""
import hashlib
import os
import secrets
import shutil
import threading
import time
import uuid

import db
import logare

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "data", "partajari")
ORE = (1, 24, 168)            # termenele oferite: o ora, o zi, o saptamana
MAX_SEC = 600                 # durata maxima a clipului
MAX_ACTIVE = 20
NEGATA_SEC = 3 * 3600         # un clip negenerat in atat timp = job pierdut (repornire)
RAND_ZILE = 30                # randul ramane pentru istoric dupa ce fisierul a disparut

SCHEMA = """
CREATE TABLE IF NOT EXISTS partajari (
    id         TEXT    PRIMARY KEY,
    amprenta   TEXT    NOT NULL UNIQUE,
    cam        INTEGER NOT NULL,
    inceput    TEXT    NOT NULL,
    sfarsit    TEXT    NOT NULL,
    titlu      TEXT    NOT NULL DEFAULT '',
    creat_de   TEXT,
    creat      BIGINT  NOT NULL,
    expira     BIGINT  NOT NULL,
    gata       BOOLEAN NOT NULL DEFAULT FALSE,
    retras     BIGINT,
    deschideri INTEGER NOT NULL DEFAULT 0,
    ultima     BIGINT
);
"""
COLS = ("id", "cam", "inceput", "sfarsit", "titlu", "creat_de", "creat", "expira", "gata", "retras",
        "deschideri", "ultima")
MIGRARI = {}
_gata = False


class PreaMulte(ValueError):
    pass


def _init():
    global _gata
    if not _gata:
        db.aplica("partajari", SCHEMA, MIGRARI)
        _gata = True


def _amprenta(jeton):
    return hashlib.sha256(str(jeton).encode()).hexdigest()


def _dict(row):
    return dict(zip(COLS, row))


def cale(pid):
    return os.path.join(DIR, f"{pid}.mp4")


def creeaza(cam, inceput, sfarsit, ore, titlu="", who=None, now=None):
    """Randul nou si jetonul lui (intors o singura data). Clipul il face apoi jobul „partajare”."""
    _init()
    now = int(now or time.time())
    if ore not in ORE:
        raise ValueError("termen")
    jeton, pid = secrets.token_urlsafe(32), uuid.uuid4().hex[:12]
    with db.conn() as c:
        n = c.execute("SELECT COUNT(*) FROM partajari WHERE retras IS NULL AND expira > %s", (now,)).fetchone()[0]
        if n >= MAX_ACTIVE:
            raise PreaMulte("active")
        c.execute("INSERT INTO partajari (id, amprenta, cam, inceput, sfarsit, titlu, creat_de, creat, expira) "
                  "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                  (pid, _amprenta(jeton), cam, inceput, sfarsit, str(titlu or "").strip()[:80], who, now, now + ore * 3600))
    return pid, jeton


def get(pid):
    _init()
    with db.conn() as c:
        row = c.execute(f"SELECT {','.join(COLS)} FROM partajari WHERE id = %s", (pid,)).fetchone()
    return _dict(row) if row else None


def activa(p, now=None):
    return bool(p) and p["retras"] is None and p["expira"] > (now or time.time())


def dupa_jeton(jeton, now=None):
    """Partajarea activa a jetonului sau None — acelasi raspuns pentru gresit, expirat si retras."""
    if not jeton or len(jeton) > 100:
        return None
    _init()
    with db.conn() as c:
        row = c.execute(f"SELECT {','.join(COLS)} FROM partajari WHERE amprenta = %s", (_amprenta(jeton),)).fetchone()
    p = _dict(row) if row else None
    return p if activa(p, now) else None


def active(now=None):
    _init()
    with db.conn() as c:
        rows = c.execute(f"SELECT {','.join(COLS)} FROM partajari WHERE retras IS NULL AND expira > %s "
                         "ORDER BY creat DESC", (int(now or time.time()),)).fetchall()
    return [_dict(r) for r in rows]


def publica(pid, sursa):
    """Muta clipul gata la locul lui. False daca partajarea a fost retrasa sau a expirat intre timp."""
    if not activa(get(pid)):
        return False
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    shutil.move(sursa, cale(pid))        # data/tmp poate fi alta montare (EXDEV)
    with db.conn() as c:
        n = c.execute("UPDATE partajari SET gata = TRUE WHERE id = %s AND retras IS NULL", (pid,)).rowcount
    if not n:
        _sterge_fisier(pid)
    return bool(n)


def deschisa(pid):
    """O deschidere a paginii; intoarce a cata e."""
    with db.conn() as c:
        return c.execute("UPDATE partajari SET deschideri = deschideri + 1, ultima = %s WHERE id = %s "
                         "RETURNING deschideri", (int(time.time()), pid)).fetchone()[0]


def _sterge_fisier(pid):
    try:
        os.remove(cale(pid))
    except FileNotFoundError:
        pass


def retrage(pid):
    """Linkul nu mai merge din clipa asta, iar copia se sterge."""
    _init()
    with db.conn() as c:
        n = c.execute("UPDATE partajari SET retras = %s WHERE id = %s AND retras IS NULL",
                      (int(time.time()), pid)).rowcount
    _sterge_fisier(pid)
    return bool(n)


def curata(now=None):
    """Sterge clipurile fara partajare activa si randurile vechi. Intoarce cate fisiere a sters."""
    _init()
    now = int(now or time.time())
    with db.conn() as c:
        c.execute("UPDATE partajari SET retras = %s WHERE NOT gata AND retras IS NULL AND creat < %s",
                  (now, now - NEGATA_SEC))
        c.execute("DELETE FROM partajari WHERE expira < %s", (now - RAND_ZILE * 86400,))
    bune = {p["id"] + ".mp4" for p in active(now)}
    n = 0
    try:
        for fn in os.listdir(DIR):
            if fn not in bune:
                os.remove(os.path.join(DIR, fn))
                n += 1
    except FileNotFoundError:
        pass
    return n


def porneste():
    def bucla():
        while True:
            try:
                curata()
            except Exception as e:
                logare.info(f"[partajare] curatenie: {str(e)[:80]}")
            time.sleep(600)
    threading.Thread(target=bucla, daemon=True, name="partajari").start()
