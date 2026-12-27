"""Panoul camerei (app/vizite.py): evenimentele devin intamplari, iar vizita se tine pe cont si pe camera."""
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import db  # noqa: E402
import jurnal  # noqa: E402
import vizite  # noqa: E402


def ev(ts, tip, **d):
    return {"id": f"{tip}{ts}", "ts": ts, "t": "2026-01-10 12:00:00", "tip": tip, "sev": "info", "cam": 1, **d}


def f(evs, vazut=None):
    return [(g["fel"], g["n"], g["de_la"], g["pana_la"], g["nou"]) for g in
            vizite.intamplari(sorted(evs, key=lambda e: -e["ts"]), vazut)]


def test_aparitiile_apropiate_sunt_o_singura_intamplare():
    evs = [ev(t, "detectie", eticheta="car") for t in (1000, 1300, 1800)] + [ev(9000, "detectie", eticheta="truck")]
    assert f(evs) == [("vehicul", 1, 9000, 9000, False), ("vehicul", 3, 1000, 1800, False)]


def test_acelasi_obiect_in_mai_multe_evenimente_nu_se_aduna():
    evs = [ev(1000, "detectie", eticheta="car"), ev(1001, "trecere", eticheta="car"), ev(1002, "numar", numar="B01ABC")]
    g = vizite.intamplari(evs[::-1])
    assert len(g) == 1 and g[0]["n"] == 1 and g[0]["detalii"] == ["B01ABC"]


def test_episodul_spune_doar_ce_iese_din_comun():
    d = lambda **k: vizite._detaliu(ev(1, "episod", **k))
    assert d(comportament="a trecut prin cadru", nume=[]) is None
    assert d(comportament="a zabovit pe loc", nume=["Ana"]) == "Ana · a zăbovit pe loc"


def test_oameni_si_masini_se_tin_separat():
    evs = [ev(1000, "detectie", eticheta="car"), ev(1010, "detectie", eticheta="person"), ev(1020, "detectie", eticheta="car")]
    assert [x[0] for x in f(evs)] == ["vehicul", "om"]


def test_intamplarea_se_rupe_la_ultima_vizita():
    evs = [ev(t, "detectie", eticheta="person") for t in (1000, 1100, 1200)]
    assert f(evs, vazut=1100) == [("om", 1, 1200, 1200, True), ("om", 2, 1000, 1100, False)]


def test_zgomotul_nu_ajunge_in_panou():
    assert f([ev(1, "scena_candidat", eticheta="ploaie"), ev(2, "alarma_camera", subtip="VMD"), ev(3, "descriere", text="x")]) == []
    assert vizite.fel({**ev(2, "alarma_camera"), "sev": "atentie"}) == "sabotaj"


def test_gravitatea_e_cea_mai_mare_din_intamplare():
    a = ev(1000, "intrus", eticheta="person")
    a["sev"] = "critic"
    assert vizite.intamplari([ev(1010, "detectie", eticheta="person"), a])[0]["sev"] == "critic"


@pytest.fixture
def pg():
    try:
        db.ping()
    except Exception as e:
        pytest.skip(f"PostgreSQL indisponibil: {e}")
    vizite._init()
    jurnal._init()
    with db.conn() as c:
        c.execute("TRUNCATE vizite")
        c.execute("TRUNCATE events")
    yield


def test_vizita_nu_se_da_inapoi_si_e_pe_cont(pg):
    acum = int(time.time())
    assert vizite.ultima("ana", 1) is None
    vizite.pune("ana", 1, acum - 100)
    vizite.pune("ana", 1, acum - 500)
    assert vizite.ultima("ana", 1) == acum - 100
    vizite.pune("ana", 1, acum + 9999)                      # ceasul telefonului inainte: nu ascunde viitorul
    assert vizite.ultima("ana", 1) <= int(time.time())
    assert vizite.ultima("ion", 1) is None and vizite.ultima("ana", 2) is None


def test_sumarul(pg):
    acum = int(time.time())
    with db.conn() as c:
        for i, (ts, cam) in enumerate(((acum - 4000, 1), (acum - 60, 1), (acum - 50, 2))):
            c.execute("INSERT INTO events (id, ts, t, tip, sev, cam, date) VALUES (%s,%s,%s,'detectie','info',%s,%s)",
                      (f"e{i}", ts, time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)), cam, '{"eticheta": "person"}'))
    s = vizite.sumar("ana", 1)
    assert s["vazut"] is None and s["noi"] == 0 and len(s["intamplari"]) == 2
    vizite.pune("ana", 1, acum - 1000)
    s = vizite.sumar("ana", 1)
    assert s["noi"] == 1 and [g["nou"] for g in s["intamplari"]] == [True, False]
