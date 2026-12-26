"""Explicatia unei alerte: pasii consemnati cand se petrec, motivele, verdictul si filtrul."""
import json
import time

import pytest
import requests

import camctl
import db
import escaladare
import explicatie
import hooks
import incidents
import jurnal
import mqtt
import notify
import push
import rules
import settings


@pytest.fixture(autouse=True)
def _curat(_izolare, tmp_path, monkeypatch):
    explicatie.reset()
    explicatie._init()
    with db.conn() as c:
        c.execute("TRUNCATE alerta_pasi")
    monkeypatch.setattr(explicatie._coada, "pune", lambda fn, *a: fn(*a) or True)
    monkeypatch.setattr(incidents, "ACK_FILE", str(tmp_path / "ack.json"))
    monkeypatch.setattr(incidents, "COADA_FILE", str(tmp_path / "coada.json"))
    monkeypatch.setattr(incidents, "porneste_invatarea", lambda: None)
    monkeypatch.setattr(mqtt, "publish_event", lambda *a: None)
    monkeypatch.setattr(rules, "RULES_FILE", str(tmp_path / "rules.json"))
    monkeypatch.setattr(rules, "LAST_FIRE_FILE", str(tmp_path / "lf.json"))
    monkeypatch.setattr(rules, "_last_fire", {})
    rules._cache["mtime"] = None
    monkeypatch.setattr(rules._actiuni, "pune", lambda fn, *a: fn(*a) or True)
    monkeypatch.setattr(push, "eveniment", lambda e: None)
    import scena_web
    monkeypatch.setattr(scena_web, "SCENA_DIR", str(tmp_path))


def _regula(**over):
    return {"nume": "r", "activ": True, "declansator": {"tip": "zgomot", "valoare": ""}, "camere": [],
            "interval": None, "cooldown": 60, "actiuni": [{"tip": "notificare"}], **over}


def _ex(eid):
    return explicatie.explica(jurnal.dupa_id([eid])[0])


def _texte(eid, fel):
    return [f"{r['ce']} | {r['text']}" for r in _ex(eid)["randuri"] if r["fel"] == fel]


def test_regula_pornita_apoi_in_pauza_si_oprita_de_mod(monkeypatch):
    trimise = []
    monkeypatch.setattr(escaladare, "alerta", lambda *a, **k: trimise.append(k.get("eid")))
    rules.upsert(_regula(nume="galagie"))
    rules.upsert(_regula(nume="doar plecat", moduri=["plecat"]))
    rules.upsert(_regula(nume="alta camera", camere=[9]))
    for i in ("z1", "z2"):
        hooks.emit("zgomot", 5, motiv="x", _eid=i, _mod="acasa")
    assert trimise == ["z1"]
    unu, doi = _texte("z1", "regula"), _texte("z2", "regula")
    assert any("galagie" in x and "a pornit: notificare ok" in x for x in unu)
    assert any("galagie" in x and "60 s" in x for x in doi)
    assert any("doar plecat" in x and "Acasă" in x for x in unu)
    assert not any("alta camera" in x for x in unu + doi)       # regula altei camere nu e un motiv
    r = [e for e in rules.journal(tip="regula")][0]
    assert r["declansat_de"] == "z1" and any("galagie" in x for x in _texte(r["id"], "regula"))


def test_canalele_sunt_independente_si_jetonul_nu_se_scrie(monkeypatch):
    cfg = {"telegram_token": "SECRET123", "telegram_chat": "1", "email_enabled": True, "email_smtp": "s",
           "email_to": "x", "notify_cooldown": 300}
    monkeypatch.setattr(settings, "load", lambda: cfg)
    monkeypatch.setattr(notify, "_last", {})
    trimise, scrise = [], []
    monkeypatch.setattr(notify, "_send_email", lambda *a, **k: trimise.append("email"))

    def cade(*a, **k):
        r = requests.Response()
        r.status_code = 401
        raise requests.HTTPError("401 url: https://api.telegram.org/botSECRET123/sendMessage", response=r)
    monkeypatch.setattr(notify, "_send_telegram", cade)
    monkeypatch.setattr(notify.logare, "info", lambda *a: scrise.append(str(a)))
    with pytest.raises(requests.HTTPError):
        notify.send("x", key="k", sync=True, eid="c1")
    assert trimise == ["email"]
    notify.send("x", key="k", sync=True, eid="c1")               # in pauza: niciun canal
    notify.send("x", eid="c2")
    for _ in range(50):
        if scrise:
            break
        time.sleep(0.05)
    assert scrise and "SECRET123" not in str(scrise)
    p = explicatie.pasi("c1")
    assert [(x["nume"], x["stare"], x["cod"]) for x in p] == [
        ("telegram", "esuat", "eroare"), ("email", "plecat", ""), ("telegram", "oprit", "pauza"), ("email", "oprit", "pauza")]
    assert p[0]["eroare"] == "HTTP 401" and "SECRET" not in json.dumps(p)


@pytest.mark.parametrize("raspuns,stare,cod", [
    ({"status": "sent"}, "plecat", ""), ({"status": "suppressed", "suppressed_reason": "quiet_hours"}, "oprit", "serviciu"),
    ({"status": "repeat"}, "oprit", "episod_deschis"), ({"status": "failed"}, "esuat", ""), (None, "esuat", "")])
def test_raspunsul_serviciului(monkeypatch, raspuns, stare, cod):
    monkeypatch.setattr(escaladare, "activ", lambda: True)
    monkeypatch.setattr(escaladare, "fire", lambda p: raspuns)
    monkeypatch.setattr(notify, "send", lambda *a, **k: None)
    escaladare.alerta("nvr_regula", "x", eid="s1", sync=True)
    assert [(p["nume"], p["stare"], p["cod"]) for p in explicatie.pasi("s1")] == [("serviciu", stare, cod)]


def test_alarma_de_perimetru_oprita_de_ai(monkeypatch):
    import ai_client
    monkeypatch.setattr(settings, "get", lambda k: {"3": "strict"} if k == "intrus_mode" else None)
    monkeypatch.setattr(ai_client, "remote", lambda: True)
    monkeypatch.setattr(camctl, "_intrus_last", {})
    for eid, gasit, asteptat in (("a1", {}, "nimic"), ("a2", {"car": .9}, ""), ("a3", {"car": .9}, "pauza")):
        monkeypatch.setattr(ai_client, "detect_confirm", lambda c, g=gasit: {"gasit": g})
        camctl._confirm_intrus(3, "linedetection", "", eid)
        assert [p["cod"] for p in explicatie.pasi(eid)] == [asteptat]


def test_verdictul_operatorului_asteapta_apoi_ajunge_in_filtru():
    acum = time.strftime("%Y-%m-%d %H:%M:%S")
    jurnal.insert({"id": "i1", "t": acum, "tip": "intrus", "sev": "critic", "cam": 5, "eticheta": "person",
                   "eticheta_ro": "persoana", "incredere": 0.91, "chenar": [.1, .1, .1, .3]})
    assert not _texte("i1", "verdict") and "91%" in _texte("i1", "conditie")[0]
    incidents.set_state("i1", "fals", who="paznic", rol="operator")
    assert "așteaptă aprobarea" in _texte("i1", "filtru")[0]
    incidents.aproba(["i1"], "sef")
    assert "se aplică acum" in _texte("i1", "filtru")[0]
    incidents._scrie_invatare(["i1"], "fals", "paznic")
    incidents._coada_write([])
    assert "locuri reținute de filtru: 1" in _texte("i1", "filtru")[0]
    incidents.set_state("i1", "fals", who="paznic", rol="operator")
    incidents.aproba(["i1"], "sef", da=False)
    assert "respins" in _texte("i1", "filtru")[0]


def test_fara_consemnari_spune_asta_si_curata_dupa_termen():
    acum = time.strftime("%Y-%m-%d %H:%M:%S")
    jurnal.insert({"id": "v1", "t": acum, "tip": "zgomot", "sev": "atentie", "cam": 5})
    assert "Nu e consemnată" in _ex("v1")["nota"]
    explicatie._scrie("vechi", time.time() - 40 * 86400, "canal", "push", "plecat", "", {})
    explicatie._curatat = 0
    explicatie.noteaza("nou", "canal", "push", "plecat", n=1, din=2)
    assert not explicatie.pasi("vechi") and explicatie.pasi("nou")[0]["din"] == 2


def test_baza_jos_nu_opreste_alerta(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(explicatie, "_init", lambda: (_ for _ in ()).throw(RuntimeError("jos")))
    explicatie.noteaza("x", "canal", "push", "plecat")            # firul lui esueaza, apelantul nu


def test_jetonul_telegram_nu_ajunge_in_jurnalul_serverului(monkeypatch):
    import logare
    scrise = []
    monkeypatch.setattr(logare._logger, "error", scrise.append)
    logare.error("[bot]", "esec: https://api.telegram.org/bot123456:AAbb-Cc_9/getUpdates")
    assert scrise == ["[bot] esec: https://api.telegram.org/bot***/getUpdates"]
