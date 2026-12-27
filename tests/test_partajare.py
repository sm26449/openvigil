"""Linkuri de clip care expira (app/partajare.py + routes_partajare.py): cine creeaza, ce se vede fara
cont, expirarea, retragerea, curatenia si faptul ca jetonul nu ramane nicaieri in clar."""
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import db  # noqa: E402
import jobs  # noqa: E402
import partajare  # noqa: E402
import server  # noqa: E402
import users  # noqa: E402

A, Z = "20260101T100000Z", "20260101T100030Z"
H = {"X-CSRF": "j"}


@pytest.fixture(autouse=True)
def mediu(tmp_path, monkeypatch):
    monkeypatch.setattr(partajare, "DIR", str(tmp_path / "partajari"))
    partajare._init()
    with db.conn() as c:
        c.execute("DELETE FROM partajari")
    monkeypatch.setattr(users, "setup_permis", lambda: False)
    monkeypatch.setattr(users, "load", lambda: [{"user": "x", "role": "admin"}])
    try:
        server._register_blueprints()
    except Exception:
        pass                                   # deja inregistrate de alt test
    import routes_partajare
    monkeypatch.setattr(routes_partajare, "resolve_camera", lambda ch: {"id": ch})
    return tmp_path


def client(monkeypatch, rol=None):
    u = {"user": "x", "role": rol, "cameras": None} if rol else None
    monkeypatch.setattr(server, "current_user", lambda: u)
    import routes_partajare
    monkeypatch.setattr(routes_partajare, "current_user", lambda: u)
    c = server.app.test_client()
    with c.session_transaction() as s:
        s["csrf"] = "j"
    return c


def gata(tmp_path, ore=24, titlu="", continut=b"0123456789" * 200):
    pid, jeton = partajare.creeaza(1, A, Z, ore, titlu=titlu, who="x")
    src = tmp_path / "src.mp4"
    src.write_bytes(continut)
    assert partajare.publica(pid, str(src))
    return pid, jeton


def test_doar_adminul(monkeypatch, tmp_path):
    pid, _ = gata(tmp_path)
    for rol, cod in (("viewer", 403), ("operator", 403), (None, 401)):
        c = client(monkeypatch, rol)
        assert c.get("/api/partajari").status_code == cod
        assert c.post("/api/partajari", json={"channel": 1, "start": A, "end": Z}, headers=H).status_code in (cod, 401)
        assert c.delete("/api/partajari/" + pid, headers=H).status_code in (cod, 401)
    assert partajare.activa(partajare.get(pid))


def test_crearea_da_linkul_o_data_si_nu_tine_jetonul(monkeypatch):
    puse = []
    monkeypatch.setattr(jobs, "submit", lambda tip, p, who=None, cam=None: puse.append((tip, p)) or {"id": "j1"})
    c = client(monkeypatch, "admin")
    r = c.post("/api/partajari", json={"channel": 1, "start": A, "end": Z, "ore": 1}, headers=H)
    d = r.get_json()
    jeton = d["link"].rsplit("/p/", 1)[1]
    assert r.status_code == 202 and len(jeton) >= 43 and partajare.dupa_jeton(jeton)["id"] == d["id"]
    with db.conn() as con:
        rand = con.execute("SELECT * FROM partajari").fetchall()
    assert jeton not in str(rand) and jeton not in json.dumps(puse) and jeton not in c.get("/api/partajari").get_data(as_text=True)
    for rau in ({"end": "20260101T101500Z"}, {"end": A}, {"ore": 9999}, {"start": "../x"}, {"channel": None}):
        assert c.post("/api/partajari", json={"channel": 1, "start": A, "end": Z, "ore": 1, **rau}, headers=H).status_code == 400
    monkeypatch.setattr(partajare, "MAX_ACTIVE", 1)
    assert c.post("/api/partajari", json={"channel": 1, "start": A, "end": Z, "ore": 1}, headers=H).status_code == 400


def test_pagina_publica(monkeypatch, tmp_path):
    pid, jeton = gata(tmp_path, titlu="<script>alert(1)</script>")
    c = client(monkeypatch)                    # fara cont
    r = c.get("/p/" + jeton)
    txt = r.get_data(as_text=True)
    assert r.status_code == 200 and "<script" not in txt and "&lt;script&gt;" in txt
    assert r.headers["Referrer-Policy"] == "no-referrer" and "no-store" in r.headers["Cache-Control"] and "noindex" in r.headers["X-Robots-Tag"]
    v = c.get(f"/p/{jeton}/clip.mp4", headers={"Range": "bytes=0-9"})
    assert v.status_code == 206 and v.data == b"0123456789" and "no-store" in v.headers["Cache-Control"]
    assert "attachment" in c.get(f"/p/{jeton}/clip.mp4?descarca=1").headers["Content-Disposition"]
    assert partajare.get(pid)["deschideri"] == 1
    # jetonul nu deschide nimic altceva
    assert c.get("/api/cameras").status_code == 401 and c.get("/p/../api/cameras").status_code in (302, 401, 404)
    assert c.post("/p/" + jeton).status_code in (302, 405)
    for gresit in (jeton[:-1], "x", pid, "a" * 500):
        assert c.get("/p/" + gresit).status_code == 404 and c.get(f"/p/{gresit}/clip.mp4").status_code == 404


def test_expirat_retras_si_negata(monkeypatch, tmp_path):
    c = client(monkeypatch)
    pid, jeton = gata(tmp_path, ore=1)
    with db.conn() as con:
        con.execute("UPDATE partajari SET expira = %s WHERE id = %s", (int(time.time()) - 1, pid))
    assert c.get("/p/" + jeton).status_code == 404 and c.get(f"/p/{jeton}/clip.mp4").status_code == 404
    assert os.path.exists(partajare.cale(pid)) and partajare.curata() == 1 and not os.path.exists(partajare.cale(pid))
    pid, jeton = gata(tmp_path)
    assert partajare.curata() == 0 and c.get("/p/" + jeton).status_code == 200
    assert partajare.retrage(pid) and not os.path.exists(partajare.cale(pid)) and c.get("/p/" + jeton).status_code == 404
    pid, jeton = partajare.creeaza(1, A, Z, 24)
    r = c.get("/p/" + jeton)
    assert r.status_code == 200 and "refresh" in r.get_data(as_text=True) and c.get(f"/p/{jeton}/clip.mp4").status_code == 404
    partajare.retrage(pid)                     # retras cat se pregatea: clipul nu mai apare
    (tmp_path / "t.mp4").write_bytes(b"x")
    assert partajare.publica(pid, str(tmp_path / "t.mp4")) is False and not os.path.exists(partajare.cale(pid))


def test_jobul_picat_retrage_linkul(monkeypatch, tmp_path):
    import routes_partajare as rp
    pid, jeton = partajare.creeaza(1, A, Z, 24)
    monkeypatch.setattr(rp, "render_clip", lambda *a, **k: (False, "nu exista inregistrari in interval"))

    class J:
        parametri = {"id": pid, "channel": 1, "start": A, "end": Z}
        anulat = False
        cale = staticmethod(lambda ext: str(tmp_path / ("j." + ext)))
        progres = staticmethod(lambda *a: None)
    with pytest.raises(jobs.JobError):
        rp._job_partajare(J)
    assert partajare.dupa_jeton(jeton) is None
