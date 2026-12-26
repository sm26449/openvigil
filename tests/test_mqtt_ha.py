"""Home Assistant prin MQTT (app/mqtt_ha.py): descrierile, ce aprinde un senzor, stergerea si comenzile."""
import json
import os
import sys
import time
import types

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import incidents  # noqa: E402
import mod  # noqa: E402
import mqtt  # noqa: E402
import mqtt_ha  # noqa: E402
import notify  # noqa: E402
import settings  # noqa: E402

CAM = [{"id": 1, "name": 'Poartă "mare"', "model": "X"}, {"id": 2, "name": "Curte"}]


@pytest.fixture(autouse=True)
def mediu(tmp_path, monkeypatch):
    v = {"mqtt_enabled": True, "mqtt_host": "b", "mqtt_topic": "nvr", "mqtt_ha": True, "mqtt_mod_set": True}
    monkeypatch.setattr(settings, "get", v.get)
    monkeypatch.setattr(mqtt_ha, "FILE", str(tmp_path / "ha.json"))
    monkeypatch.setattr(mqtt_ha, "_ultim", {})
    monkeypatch.setattr(mqtt_ha, "_aprins", {})
    monkeypatch.setattr(mqtt_ha, "_incidente", {"la": 0.0, "n": None})
    cam = list(CAM)
    monkeypatch.setattr(mqtt_ha, "camere_fn", lambda: cam)
    monkeypatch.setattr(notify, "_cazute", lambda: {"2": {}})
    monkeypatch.setattr(incidents, "counts", lambda: {"noi": 4})
    monkeypatch.setitem(mqtt.state, "connected", True)
    pub = {}
    monkeypatch.setattr(mqtt, "publish", lambda tp, p, retain=False: pub.__setitem__(tp, (p, retain)) or True)
    return types.SimpleNamespace(v=v, cam=cam, pub=pub)


def test_prima_tura_descrie_tot_si_a_doua_tace(mediu):
    assert mqtt_ha.tura() > 0
    cfg = {tp: json.loads(p) for tp, (p, r) in mediu.pub.items() if tp.endswith("/config")}
    assert all(r for _p, r in mediu.pub.values())
    assert len(cfg) == 2 + 2 * 4 and len({c["unique_id"] for c in cfg.values()}) == len(cfg)
    om = cfg["homeassistant/binary_sensor/openvigil_nvr/cam1_om/config"]
    assert om["device"]["name"] == 'Poartă "mare"' and om["off_delay"] == 60 and om["availability_topic"] == "nvr/stare"
    assert mediu.pub["nvr/ha/cam/1/conexiune"][0] == "ON" and mediu.pub["nvr/ha/cam/2/conexiune"][0] == "OFF"
    assert mediu.pub["nvr/ha/incidente"][0] == "4" and mediu.pub["nvr/ha/cam/1/om"][0] == "OFF"
    mediu.pub.clear()
    assert mqtt_ha.tura() == 0 and not mediu.pub
    mqtt_ha.reia()
    assert mqtt_ha.tura() > 0                                  # Home Assistant repornit: totul din nou


def test_camera_stearsa_si_redenumita(mediu):
    mqtt_ha.tura()
    mediu.pub.clear()
    mediu.cam[:] = [{"id": 1, "name": "Alt nume"}]
    mqtt_ha.tura()
    assert mediu.pub["homeassistant/binary_sensor/openvigil_nvr/cam2_om/config"] == ("", True)
    assert "Alt nume" in mediu.pub["homeassistant/binary_sensor/openvigil_nvr/cam1_om/config"][0]
    assert not any("cam2" in x for x in mqtt_ha._publicate())


def test_modul_doar_de_citit(mediu):
    mqtt_ha.tura()
    sel = "homeassistant/select/openvigil_nvr/mod/config"
    assert json.loads(mediu.pub[sel][0])["command_topic"] == "nvr/mod/set"
    mediu.v["mqtt_mod_set"] = False
    mqtt_ha.tura()
    assert mediu.pub[sel] == ("", True)
    assert "command_topic" not in json.loads(mediu.pub["homeassistant/sensor/openvigil_nvr/mod_citire/config"][0])


@pytest.mark.parametrize("tip,date,f", [
    ("detectie", {"eticheta": "person"}, "om"), ("detectie", {"eticheta": "car"}, "vehicul"),
    ("intrus", {"eticheta": "person"}, "om"), ("detectie", {"eticheta": "dog"}, "animal"),
    ("persoana_necunoscuta", {}, "om"), ("detectie", {"eticheta": "chair"}, None), ("zgomot", {}, None)])
def test_ce_aprinde_senzorul(mediu, tip, date, f):
    mqtt_ha.eveniment(tip, 1, date)
    assert mediu.pub == ({f"nvr/ha/cam/1/{f}": ("ON", False)} if f else {})


def test_evenimentul_vechi_si_integrarea_oprita_nu_aprind(mediu):
    mqtt_ha.eveniment("detectie", 1, {"eticheta": "person", "_origine": time.time() - 600})
    mediu.v["mqtt_ha"] = False
    mqtt_ha.eveniment("detectie", 1, {"eticheta": "person"})
    assert not mediu.pub and mqtt_ha.tura() == 0


def test_retrimiterea_nu_stinge_un_senzor_abia_aprins(mediu):
    mqtt_ha.eveniment("detectie", 1, {"eticheta": "person"})
    mqtt_ha.tura()                                             # Home Assistant tocmai a pornit
    assert mediu.pub["nvr/ha/cam/1/om"] == ("ON", False) and mediu.pub["nvr/ha/cam/2/om"] == ("OFF", True)
    mqtt_ha._aprins["nvr/ha/cam/1/om"] -= 120
    mqtt_ha.reia()
    mqtt_ha.tura()
    assert mediu.pub["nvr/ha/cam/1/om"] == ("OFF", True)


def test_oprirea_sterge_tot(mediu):
    mqtt_ha.tura()
    toate = mqtt_ha._publicate()
    sterse = []
    mqtt_ha.retrage(lambda tp, p, retain: sterse.append((tp, p, retain)))
    assert {x[0] for x in sterse} == toate and all(p == "" and r for _t, p, r in sterse) and not mqtt_ha._publicate()


def test_comanda_de_mod(mediu, monkeypatch):
    puse = []
    monkeypatch.setattr(mod, "set", lambda m, cine=None, sursa=None: puse.append(m))
    msg = lambda **k: types.SimpleNamespace(**{"topic": "nvr/mod/set", "payload": b"plecat", "retain": False, **k})   # noqa: E731
    mqtt._on_message(None, None, msg())
    mqtt._on_message(None, None, msg(retain=True))             # ramasa pe broker: nu dezarmeaza la reconectare
    mediu.v["mqtt_mod_set"] = False
    mqtt._on_message(None, None, msg())
    assert puse == ["plecat"]
