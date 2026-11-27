"""Autorizare per-camera pe dosarele de caz — un operator restrans nu trebuie sa vada
cazuri cu probe de pe camere neautorizate. (Reviewerii au semnalat clasa asta de bug;
tinta reala e /api/cases, care nu filtra.)"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import routes_incidents  # noqa: E402  (_case_visible s-a mutat aici la spargerea server.py)

_case_visible = routes_incidents._case_visible


def _caz(*cams):
    return {"id": "x", "probe": [{"cam": c} for c in cams]}


def test_admin_vede_tot():
    # vis = None => admin/viewer nerestrans -> vede orice caz
    assert _case_visible(_caz(5, 9), None) is True


def test_operator_vede_doar_camerele_lui():
    vis = {5, 6}
    assert _case_visible(_caz(5), vis) is True
    assert _case_visible(_caz(5, 6), vis) is True
    assert _case_visible(_caz(5, 9), vis) is False   # 9 nu e permisa -> ascuns tot cazul
    assert _case_visible(_caz(9), vis) is False


def test_caz_gol_e_vizibil():
    # caz proaspat, fara probe -> nimic de scurs, vizibil
    assert _case_visible({"probe": []}, {5}) is True
    assert _case_visible({}, {5}) is True


def test_csrf_sesiune_fara_jeton_nu_trece():
    import server
    assert server.csrf_ok("abc", "abc") is True
    assert server.csrf_ok("abc", "abd") is False
    assert server.csrf_ok(None, "abc") is False
    assert server.csrf_ok("", "") is False          # sesiune fara jeton + cerere fara antet
    assert server.csrf_ok(None, None) is False


@pytest.mark.parametrize("rol,cod", [("operator", 403), ("viewer", 403), ("admin", 200)])
def test_doar_adminul_aproba_propunerile_de_filtru(monkeypatch, rol, cod):
    """Audit Codex 03: aprobarea verdictelor pentru filtrul invatat e a adminului (garda)."""
    import server
    import users
    monkeypatch.setattr(users, "setup_permis", lambda: False)
    monkeypatch.setattr(users, "load", lambda: [{"user": "x", "role": rol}])
    monkeypatch.setattr(server, "current_user", lambda: {"user": "x", "role": rol, "cameras": None})
    import incidents
    monkeypatch.setattr(incidents, "_load", lambda: {})
    monkeypatch.setattr(incidents, "_write", lambda d: None)
    monkeypatch.setattr(routes_incidents, "current_user", server.current_user)
    try:
        server._register_blueprints()
    except Exception:
        pass                                   # deja inregistrate de alt test
    c = server.app.test_client()
    with c.session_transaction() as s:
        s["csrf"] = "j"
    r = c.post("/api/incidents/aproba", json={"ids": ["e1"], "revs": {"e1": ""}}, headers={"X-CSRF": "j"})
    assert r.status_code == cod
