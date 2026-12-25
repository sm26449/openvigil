"""Livrarea evenimentelor: nimic pierdut cu baza jos (E1), nimic repetat la un retry (E2),
regulile judeca dupa ora si modul producerii (E3), triajul recalculeaza (T1)."""
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import hooks  # noqa: E402
import incidents  # noqa: E402
import jurnal  # noqa: E402
import mqtt  # noqa: E402
import rules  # noqa: E402
import settings  # noqa: E402


@pytest.fixture(autouse=True)
def mediu(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "RULES_FILE", str(tmp_path / "rules.json"))
    monkeypatch.setattr(rules, "LAST_FIRE_FILE", str(tmp_path / "fire.json"))
    monkeypatch.setattr(jurnal, "porneste_restante", lambda: None)
    monkeypatch.setattr(incidents, "ACK_FILE", str(tmp_path / "ack.json"), raising=False)
    incidents._urcate_cache.clear()
    rules._last_fire.clear()


@pytest.fixture
def mqtt_primite(monkeypatch):
    out = []
    monkeypatch.setattr(mqtt, "enabled", lambda: True)
    monkeypatch.setattr(mqtt, "publish", lambda topic, p, **k: out.append((topic, p)))
    return out


def _cu_baza_jos(monkeypatch):
    real = jurnal.insert
    stare = {"jos": True, "apeluri": 0}

    def insert(entry, ts=None):
        stare["apeluri"] += 1
        if stare["jos"]:
            raise RuntimeError("PG jos")
        return real(entry, ts)
    monkeypatch.setattr(jurnal, "insert", insert)
    return stare


def test_baza_jos_evenimentul_se_recupereaza_o_singura_data(monkeypatch, mqtt_primite):
    pg = _cu_baza_jos(monkeypatch)
    t0 = time.time() - 60
    date = {"motiv": "x", "_eid": "e1", "_origine": t0}
    hooks.emit("zgomot", 5, **date)
    hooks.emit("zgomot", 5, **date)                       # raspuns pierdut -> retrimis
    hooks.emit("zgomot", 5, **{**date, "_eid": "e2"})
    assert pg["apeluri"] == 1                             # baza stiuta jos: nu mai asteptam dupa ea
    assert [p["id"] for topic, p in mqtt_primite if "/camera/" in topic] == ["e1", "e2"]
    assert jurnal.restante()["n"] == 2
    # repornire: coada se reciteste de pe disc
    jurnal.reset()
    assert jurnal.restante() == {"n": 2, "cel_mai_vechi": t0}
    assert jurnal.goleste_restante() == 2                 # inca jos
    pg["jos"] = False
    assert jurnal.goleste_restante() == 0 and not os.path.exists(jurnal.RESTANTE_FILE)
    evs = rules.journal()
    assert sorted(e["id"] for e in evs) == ["e1", "e2"]
    assert evs[0]["t"] == time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t0))
    hooks.emit("zgomot", 5, **date)                       # si dupa repornire e tot duplicat
    assert len(rules.journal()) == 2 and len(mqtt_primite) == 4


def test_rand_taiat_in_coada_nu_o_strica():
    with open(jurnal.RESTANTE_FILE, "w") as f:
        f.write(json.dumps({"ts": time.time(), "e": {"id": "a", "tip": "zgomot", "t": "2026-01-01 00:00:00"}}) + "\n{\"ts\": 2, \"e")
    jurnal.reset()
    assert jurnal.goleste_restante() == 0
    assert [e["id"] for e in rules.journal()] == ["a"]


def test_webhook_un_singur_id_fara_campuri_de_transport(monkeypatch):
    corpuri = []

    class Fir:
        def __init__(self, target, args, daemon=None):
            corpuri.append(args[2])

        def start(self):
            pass
    monkeypatch.setattr(hooks.threading, "Thread", Fir)
    monkeypatch.setattr(settings, "load", lambda: {"webhook_urls": ["http://x"], "webhook_secret": ""})
    for _ in range(2):
        hooks.emit("zgomot", None, motiv="x", _eid="w1", _origine=1793000000.0, _mod="acasa")
    assert len(corpuri) == 1
    assert corpuri[0]["id"] == "w1" and not [k for k in corpuri[0] if k.startswith("_")]


def _regula(**over):
    return {"nume": "r", "activ": True, "declansator": {"tip": "detectie", "valoare": ""}, "camere": [],
            "interval": None, "cooldown": 5, "actiuni": [{"tip": "notificare"}], **over}


def test_regula_judeca_dupa_ora_si_modul_producerii(monkeypatch):
    pornite = []

    class Fir:
        def __init__(self, target, args, daemon=None):
            pornite.append(args[0]["nume"])

        def start(self):
            pass
    monkeypatch.setattr(rules.threading, "Thread", Fir)
    produs = time.mktime(time.strptime("2026-12-20 23:30:00", "%Y-%m-%d %H:%M:%S"))   # duminica
    rules.upsert(_regula(nume="noaptea plecat", interval=["23:00", "23:59"], zile=[6], moduri=["plecat"]))
    rules.upsert(_regula(nume="acasa", moduri=["acasa"]))
    import mod
    monkeypatch.setattr(mod, "curent", lambda: "acasa")
    rules.on_event("detectie", 1, {"eticheta": "person", "_eid": "m1", "_origine": produs, "_mod": "plecat"})
    assert pornite == ["noaptea plecat"]
    assert rules.journal()[0]["mod"] == "plecat"


def test_actiune_fizica_intarziata_se_omite(monkeypatch):
    import audit
    import escaladare
    trimise = []
    monkeypatch.setattr(escaladare, "alerta", lambda *a, **k: trimise.append(a[0]))
    monkeypatch.setattr(audit, "log", lambda *a, **k: None)
    monkeypatch.setattr(rules, "_cam_entry", lambda c: {"id": 1, "features": {"siren": True}})
    import drivers
    monkeypatch.setattr(drivers, "trigger_siren", lambda *a, **k: trimise.append("SIRENA"), raising=False)
    r = {"id": "x", "nume": "r", "actiuni": [{"tip": "sirena"}, {"tip": "notificare"}]}
    rules._run_actions(r, "detectie", 1, {"_origine": time.time() - 3600})
    assert trimise == ["nvr_regula"]
    rules._run_actions(r, "detectie", 1, {"_origine": time.time() - 2})
    assert "SIRENA" in trimise


def test_triajul_vede_incidentul_devenit_grav_dupa_schimbarea_noptii(monkeypatch):
    cfg = {"night_start": "22:00", "night_end": "06:00"}
    monkeypatch.setattr(settings, "get", lambda k: cfg.get(k))
    monkeypatch.setattr(rules, "_e_intuneric", lambda *a: False)
    zi = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
    jurnal.insert({"id": "n1", "t": f"{zi} 20:00:00", "tip": "numar", "sev": "info", "cam": 3, "numar": "B1"})
    assert incidents.feed() == []
    cfg["night_start"] = "19:00"
    incidents._urcate_cache.clear()
    assert [(e["id"], e["sev"]) for e in incidents.feed()] == [("n1", "atentie")]


@pytest.mark.parametrize("n", [119, 120, 121, 801])
def test_coada_critica_se_vede_toata(n):
    t0 = time.time() - 40000
    for i in range(n):
        ts = t0 + i
        jurnal.insert({"id": f"c{i}", "t": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)),
                       "tip": "cadere", "sev": "critic", "cam": 1}, ts=ts)
    info = {}
    assert len(incidents.feed(limit=None, info=info, fereastra=1200)) == n and not info["plin"]
    incidents.feed(limit=None, info=info)
    assert info["plin"] == (n > 800)
