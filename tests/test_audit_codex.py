"""Reparatiile din a doua opinie asupra 2.2.0 (audit Codex, 2026-11-27): fiecare test e scenariul
concret din constatare, ca regresia sa pice aici, nu pe instalatie."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


# --- 05: firul cam-watchdog nu moare dintr-o configurare ilizibila ---------------------------
class _Gata(Exception):
    pass


def test_watchdog_supravietuieste_configurarii_ilizibile(monkeypatch):
    import notify
    for f in ("_check_nvr", "_check_disk", "_check_streams", "_check_urmarire"):
        monkeypatch.setattr(notify, f, lambda: None)

    def ilizibil():
        raise PermissionError("data/ blocat")
    monkeypatch.setattr(notify, "_watchdog_camere", ilizibil)
    ture = []

    def dormi(s):
        ture.append(s)
        if len(ture) >= 2:
            raise _Gata()
    monkeypatch.setattr(notify.time, "sleep", dormi)
    monkeypatch.setattr(notify, "WATCHDOG_ULTIMA", 0.0)
    with pytest.raises(_Gata):
        notify._watchdog()
    assert len(ture) == 2 and notify.WATCHDOG_ULTIMA > 0      # a trecut de eroare, de doua ori


def test_watchdog_mort_se_vede_in_sanatate(monkeypatch):
    import notify
    monkeypatch.setattr(notify, "WATCHDOG_PORNIT", 0.0)
    assert notify.watchdog_viu() is None                       # nu ruleaza in procesul asta
    monkeypatch.setattr(notify, "WATCHDOG_PORNIT", 1000.0)
    monkeypatch.setattr(notify, "WATCHDOG_ULTIMA", 1100.0)
    assert notify.watchdog_viu(now=1200.0) is True
    assert notify.watchdog_viu(now=1100.0 + notify.WATCHDOG_MORT_DUPA + 1) is False
    monkeypatch.setattr(notify, "WATCHDOG_ULTIMA", 0.0)       # n-a terminat nicio tura
    assert notify.watchdog_viu(now=1000.0 + notify.WATCHDOG_MORT_DUPA + 1) is False


# --- 07: dublura de parcare ramane dublura la recitire ---------------------------------------
def test_dublura_ramane_info_la_recitire(monkeypatch):
    import rules
    monkeypatch.setattr(rules, "_is_night", lambda *a: False)
    monkeypatch.setattr(rules, "_e_intuneric", lambda *a: False)
    e = {"tip": "parcare_sfarsit", "cam": 5, "t": "2026-11-19 08:00:00", "confirmat_la": "08:00"}
    assert rules.event_severity(e) == "atentie"
    assert rules.event_severity(dict(e, dublura_de=4)) == "info"


# --- 12: o zona fara arie nu se salveaza ------------------------------------------------------
@pytest.mark.parametrize("pts,ok", [
    ([[0, 0.2], [1, 0.2], [1, 1], [0, 1]], True),
    ([[0.1, 0.5], [0.5, 0.5], [0.9, 0.5]], False),                 # in linie: fara arie
    ([[0.2, 0.2], [0.2, 0.2], [0.2, 0.2]], False),                 # acelasi punct
    ([[0, 0], [1.5, 0], [1, 1]], False),                            # in afara cadrului
    ([[0, 0], [float("nan"), 0], [1, 1]], False),
    ([[0, 0], ["x", 0], [1, 1]], False),
    ([[0, 0], [1], [1, 1]], False),
    ([[0, 0, 0], [1, 0, 0], [1, 1, 0]], False),                    # triplete (N10)
])
def test_zona_valida(pts, ok):
    pytest.importorskip("numpy")
    import detect
    assert detect.zona_valida(pts) is ok


def test_zona_veche_invalida_nu_mai_taie_intrusii():
    """Audit Codex N10: o zona in linie salvata inainte de validare era folosita la citire si
    elimina toate confirmarile camerei; acum se ignora (tot cadrul), cea valida ramane."""
    pytest.importorskip("numpy")
    import detect
    linie = [[0.1, 0.5], [0.5, 0.5], [0.9, 0.5]]
    buna = [[0, 0.2], [1, 0.2], [1, 1], [0, 1]]
    assert detect.zona_activa(99, {"zone": linie}) is None
    assert detect.zona_activa(99, {"zone": buna}) == buna
    assert detect.zona_activa(99, {}) is None


# --- 15: verdictul de pe Telegram isi gaseste incidentul si pe o camera agitata ---------------
def test_verdictul_cauta_doar_incidentele_de_om(monkeypatch):
    import incidents
    import jurnal
    cereri = []

    t = 1795770000.0

    def query(limit, tip=None, cam=None, since=None, until=None, **k):
        cereri.append(tip)
        if tip == "episod":
            return [{"id": "ep9", "tip": "episod", "cam": 3, "ts": t + 30, "durata_sec": 40,
                     "inceput": "10:00:00", "comportament": "a zăbovit pe loc"}]
        return []
    monkeypatch.setattr(jurnal, "query", query)
    monkeypatch.setattr(incidents, "_load", lambda: {})
    monkeypatch.setattr(incidents, "_write", lambda d: None)
    assert incidents.din_verdict(3, t, "person", "gresit", "v1") == ["ep9"]
    assert set(cereri) == set(incidents.TIPURI_VERDICT) and None not in cereri
