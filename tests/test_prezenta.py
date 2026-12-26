"""Prezenta dupa telefoane (app/prezenta.py): cand trece pe „plecat”, cand revine, ce nu atinge."""
import errno
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import ipaddress  # noqa: E402

import mod  # noqa: E402
import notify  # noqa: E402
import prezenta  # noqa: E402
import settings  # noqa: E402
import users  # noqa: E402

A, B = "192.0.2.10", "192.0.2.11"


@pytest.fixture(autouse=True)
def mediu(tmp_path, monkeypatch):
    monkeypatch.setattr(prezenta, "FILE", str(tmp_path / "prezenta.json"))
    monkeypatch.setattr(prezenta, "_viu", {})
    monkeypatch.setattr(prezenta, "gateway", lambda: "192.0.2.1")
    monkeypatch.setattr(prezenta, "retele", lambda: [ipaddress.ip_network("192.0.2.0/24")])
    monkeypatch.setattr(mod, "FILE", str(tmp_path / "mod.json"))
    monkeypatch.setattr(mod, "PROGRAM_FILE", str(tmp_path / "mod_program.json"))
    monkeypatch.setattr(mod, "_anunta", lambda st: None)
    trimise = []
    monkeypatch.setattr(notify, "send", lambda text, **k: trimise.append(text))
    conturi = {"ana": {"user": "ana"}, "dan": {"user": "dan"}}
    monkeypatch.setattr(users, "get", conturi.get)
    cfg = {"prezenta_activ": True, "prezenta_minute": 15}
    monkeypatch.setattr(settings, "get", cfg.get)
    return cfg, conturi, trimise


def ture(start, minute, **stari):
    """Ture la 20 s; stari: {ip: stare}. Intoarce (ultimul moment, schimbarile de mod)."""
    s, out = stari["s"], []
    now = start
    for i in range(minute * 3 + 1):
        now = start + i * 20
        m = prezenta.tick(now, lambda ips: {ip: s.get(ip, "necunoscut") for ip in ips})
        if m:
            out.append(m)
    return now, out


def test_pleaca_doar_cand_lipsesc_toti_si_revine_la_primul(mediu):
    prezenta.inscrie("ana", A)
    prezenta.inscrie("dan", B)
    now, m = ture(1e9, 2, s={A: "prezent", B: "tace"})
    assert m == []
    now, m = ture(now + 20, 60, s={A: "absent", B: "tace"})       # unul doarme acasa
    assert m == [] and mod.curent() == "acasa"
    now, m = ture(now + 20, 14, s={A: "absent", B: "absent"})
    assert m == []
    now, m = ture(now + 20, 3, s={A: "absent", B: "absent"})
    assert m == ["plecat"] and prezenta.nimeni_acasa() and len(mediu[2]) == 1
    now, m = ture(now + 20, 2, s={A: "prezent", B: "absent"})
    assert m == ["acasa"] and not prezenta.nimeni_acasa()


def test_reteaua_cazuta_nu_inseamna_plecare():
    prezenta.inscrie("ana", A)
    now, _ = ture(1e9, 2, s={A: "prezent"})
    now, m = ture(now + 20, 120, s={A: "necunoscut"})
    assert m == []
    now, _ = ture(now + 20, 10, s={A: "absent"})
    now, _ = ture(now + 20, 30, s={A: "necunoscut"})              # golul nu se aduna la lipsa
    assert ture(now + 20, 10, s={A: "absent"})[1] == []


def test_schimbarea_facuta_de_om_ramane():
    prezenta.inscrie("ana", A)
    mod.set("plecat", cine="ana")                                  # armat de om, cu telefonul acasa
    now, m = ture(1e9, 5, s={A: "prezent"})
    assert m == [] and mod.curent() == "plecat"
    now, _ = ture(now + 20, 20, s={A: "absent"})
    mod.set("acasa", cine="dan")                                   # dezarmat de la distanta
    assert ture(now + 20, 60, s={A: "absent"})[1] == [] and mod.curent() == "acasa"


def test_nevazut_niciodata_acasa_nu_armeaza():
    prezenta.inscrie("ana", A)
    assert ture(1e9, 60, s={A: "absent"})[1] == []


def test_oprita_sau_cont_sters_nu_comuta(mediu):
    cfg, conturi, _ = mediu
    prezenta.inscrie("ana", A)
    now, _ = ture(1e9, 2, s={A: "prezent"})
    cfg["prezenta_activ"] = False
    assert ture(now + 20, 30, s={A: "absent"})[1] == []
    cfg["prezenta_activ"] = True
    conturi.pop("ana")
    assert prezenta.lista() == [] and ture(now + 9000, 30, s={A: "absent"})[1] == []


def test_programul_nu_dezarmeaza_casa_goala(monkeypatch):
    mod.set("plecat")
    monkeypatch.setattr(mod, "_tranzitie_curenta", lambda p, n: (n, "acasa"))
    monkeypatch.setattr(prezenta, "nimeni_acasa", lambda: True)
    assert mod._tick_program({"last_aplicat": 0}, 1e9) is None and mod.curent() == "plecat"
    monkeypatch.setattr(prezenta, "nimeni_acasa", lambda: False)
    assert mod._tick_program({"last_aplicat": 0}, 2e9) == "acasa"


def test_inscrierea():
    x = prezenta.inscrie("ana", A, nume="Telefon")
    assert prezenta.inscrie("ana", A)["id"] == x["id"]             # acelasi, nu dublura
    with pytest.raises(ValueError):
        prezenta.inscrie("dan", A)
    for ip in ("198.51.100.7", "192.0.2.1", "127.0.0.1", "::1", ""):   # VPN, router, local
        with pytest.raises(ValueError):
            prezenta.inscrie("ana", ip)
    assert prezenta.inscrie("ana", B, tid=x["id"])["ip"] == B      # adresa noua, acelasi telefon
    with pytest.raises(ValueError):
        prezenta.inscrie("dan", A, tid=x["id"])                    # telefonul altuia
    assert prezenta.scoate(x["id"], "dan") is None
    assert prezenta.scoate(x["id"], "ana") and prezenta.lista() == []


def test_verdictul_si_poarta(monkeypatch):
    assert prezenta._verdict(errno.ECONNREFUSED) == "prezent"
    assert prezenta._verdict(errno.EHOSTUNREACH) == "absent"
    assert prezenta._verdict(errno.ENETUNREACH) == "necunoscut"
    monkeypatch.setattr(prezenta, "sonda", lambda ip: "absent")
    assert prezenta._citeste([A]) == {A: "necunoscut"}             # nici routerul nu raspunde
    monkeypatch.setattr(prezenta, "sonda", lambda ip: "prezent" if ip == "192.0.2.1" else "absent")
    assert prezenta._citeste([A]) == {A: "absent"}


def _client(monkeypatch, rol, user):
    import server
    monkeypatch.setattr(users, "setup_permis", lambda: False)
    monkeypatch.setattr(users, "load", lambda: [{"user": user, "role": rol}])
    eu = lambda: {"user": user, "role": rol, "cameras": None}   # noqa: E731
    monkeypatch.setattr(server, "current_user", eu)
    try:
        server._register_blueprints()
    except Exception:
        pass                                   # deja inregistrate de alt test
    import routes_operare
    monkeypatch.setattr(routes_operare, "current_user", eu)
    c = server.app.test_client()
    with c.session_transaction() as s:
        s["csrf"] = "j"
    return c


def test_rutele_pe_roluri(monkeypatch):
    H = {"X-CSRF": "j"}
    c = _client(monkeypatch, "viewer", "ana")
    acasa = {"environ_base": {"REMOTE_ADDR": A}}
    vpn = {"environ_base": {"REMOTE_ADDR": "198.51.100.7"}}
    assert c.post("/api/me/telefon", json={}, **acasa).status_code == 403          # fara CSRF
    r = c.post("/api/me/telefon", json={}, headers=H, **vpn)
    assert r.status_code == 400 and "198.51.100.7" in r.get_json()["error"]
    tid = c.post("/api/me/telefon", json={"nume": "Tel"}, headers=H, **acasa).get_json()["id"]
    assert c.post("/api/me/telefon", json={"id": tid}, headers=H, **vpn).get_json() == {"ok": True}
    assert c.post("/api/me/telefon", json={"id": "altul"}, headers=H, **acasa).get_json()["scos"]
    assert [x["ip"] for x in c.get("/api/me/telefon", **acasa).get_json()["telefoane"]] == [A]
    assert c.get("/api/prezenta").status_code == 403
    assert c.post("/api/prezenta", json={"activ": False}, headers=H).status_code == 403
    assert _client(monkeypatch, "viewer", "dan").delete("/api/me/telefon/" + tid, headers=H).status_code == 404
    adm = _client(monkeypatch, "admin", "sef")
    salvat = {}
    monkeypatch.setattr(settings, "update", salvat.update)
    assert adm.post("/api/prezenta", json={"activ": True, "retele": ["aiurea"]}, headers=H).status_code == 400
    assert adm.post("/api/prezenta", json={"activ": True, "minute": 1}, headers=H).status_code == 200
    assert salvat["prezenta_activ"] is True and salvat["prezenta_minute"] == prezenta.MINUTE_MIN
    assert adm.delete("/api/me/telefon/" + tid, headers=H).status_code == 200
    assert adm.post("/api/prezenta", json={"activ": True}, headers=H).status_code == 400   # niciun telefon
