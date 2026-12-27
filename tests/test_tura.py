"""Raportul de tura din „Cât ai lipsit”: goluri, camere fara analiza, evenimente tarzii, copia."""
import time

import pytest

import absenta
import acoperire_ai
import continuity
import gazda
import jurnal
import mqtt
import rules

ACUM = time.mktime(time.strptime("2026-12-20 08:00:00", "%Y-%m-%d %H:%M:%S"))
SEARA = ACUM - 10 * 3600


@pytest.fixture(autouse=True)
def _curat(_izolare, tmp_path, monkeypatch):
    monkeypatch.setattr(acoperire_ai, "FISIER", str(tmp_path / "fa.json"))
    monkeypatch.setattr(mqtt, "publish_event", lambda *a: None)
    monkeypatch.setattr(gazda, "ultima_copie_la", lambda: ACUM - 3600)
    monkeypatch.setattr(gazda, "stare_copie_acum", lambda: "ok")
    monkeypatch.setattr(continuity, "_cams", lambda: [
        {"id": 1}, {"id": 2}, {"id": 3, "record": "motion"}, {"id": 4, "record": "off"}])
    monkeypatch.setattr(continuity, "gaps", lambda cam, zi: [])


def test_golul_peste_miezul_noptii_e_unul_singur_si_se_taie_la_interval(monkeypatch):
    miez = continuity._day_bounds("2026-12-20")[0]
    g = {("2026-12-19", 1): [(SEARA - 3600, SEARA + 600), (miez - 900, miez)], ("2026-12-20", 1): [(miez, miez + 900)],
         ("2026-12-20", 3): [(miez, miez + 900)], ("2026-12-20", 2): [(miez, miez + 800)]}
    monkeypatch.setattr(continuity, "gaps", lambda cam, zi: [{"start": a, "end": b, "sec": b - a} for a, b in g.get((zi, cam), [])])
    r = absenta.tura(SEARA, ACUM)["goluri"]
    assert [(x["cam"], x["n"], x["sec"]) for x in r] == [(1, 2, 2400), (2, 1, 800)]     # „la miscare” nu e gol
    assert r[0]["primul"] == "2026-12-19 22:00:00"
    assert [x["cam"] for x in absenta.tura(SEARA, ACUM, visible={2})["goluri"]] == [2]


def test_camerele_fara_analiza_devin_intervale():
    for i in range(11):
        acoperire_ai.pas([5] if i < 6 else [], SEARA + i * 60)
    acoperire_ai.pas(["*"], SEARA + 3600)                         # o tura: repornire, nu lipsa
    acoperire_ai.pas([], SEARA + 3660)
    for i in range(5):
        acoperire_ai.pas([7], SEARA + 7200 + i * 60)              # inca deschis
    r = absenta.tura(SEARA, ACUM)["fara_analiza"]
    assert [(x["cam"], x["sec"]) for x in r] == [(5, 360), (7, 240)]
    assert absenta.tura(SEARA, ACUM, visible={7})["fara_analiza"][0]["cam"] == 7
    acoperire_ai.pas([7], SEARA + 9000)                           # web oprit intre timp: nu presupunem lipsa
    assert [x[2] - x[1] for x in acoperire_ai.intervale(SEARA, ACUM) if x[0] == "7"] == [240]


def test_serviciul_ai_oprit_inseamna_toate_camerele_si_pentru_contul_restrans():
    for i in range(5):
        acoperire_ai.pas(["*"], SEARA + i * 60)
    assert absenta.tura(SEARA, ACUM, visible={2})["fara_analiza"][0]["cam"] is None


def test_evenimentele_recuperate_tarziu_se_numara_si_se_filtreaza():
    acum = time.time()
    rules._journal("detectie", 1, {"_origine": acum - 900, "_eid": "a", "eticheta": "person"})
    rules._journal("detectie", 2, {"_origine": acum - 900, "_eid": "b", "text": "intarziere_s"})
    rules._journal("detectie", 1, {"_origine": acum - 5, "_eid": "c", "text": 'x "intarziere_s": 3'})
    evs = rules.journal(cu="intarziere_s")
    assert {e["id"] for e in evs} == {"a", "b"} and all(890 < e["intarziere_s"] < 960 for e in evs)
    assert absenta.tura(acum - 3600, acum, visible={1})["tarzii"] == 1


def test_o_parte_necitibila_nu_e_zero_iar_copia_e_doar_a_adminului(monkeypatch):
    monkeypatch.setattr(continuity, "gaps", lambda *a: (_ for _ in ()).throw(OSError("disc")))
    r = absenta.tura(SEARA, ACUM, admin=True)
    assert r["goluri"] is None and r["fara_analiza"] == [] and r["copie"] == {"la": "2026-12-20 07:00:00", "ok": True}
    assert "copie" not in absenta.tura(SEARA, ACUM)
    monkeypatch.setattr(gazda, "stare_copie_acum", lambda: "veche")
    assert absenta.tura(SEARA, ACUM, admin=True)["copie"]["ok"] is False


def test_jurnalul_filtrat_nu_atinge_restul():
    assert jurnal.query(cu="intarziere_s") == []
