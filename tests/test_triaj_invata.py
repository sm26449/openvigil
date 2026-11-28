"""Triajul invata filtrul (incidents.invata_filtrul): un „fals” / „confirmat” dat in triaj pe un
episod sau intrus ajunge in memoria scorer_fp, ca ✕ / ✓ de pe Telegram. 14–21 nov 2026: 42 de
episoade false pe acelasi loc (o tulpina uscata), iar memoria filtrului era goala — triajul nu
invata nimic. Plus: regimul zi/noapte al unui verdict e al detectiei, nu al orei verdictului."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import incidents  # noqa: E402
import recomandari  # noqa: E402
import scorer_fp  # noqa: E402

EP = {"id": "ep1", "tip": "episod", "cam": 16, "t": "2026-11-16 13:20:00",
      # aceeasi tulpina: trei puncte in acelasi patratel, unul alaturi
      "traseu": [[0.41, 0.62, 0.05], [0.411, 0.621, 0.05], [0.412, 0.62, 0.05], [0.47, 0.62, 0.05]]}


def test_episod_fals_da_locuri_distincte_cu_ora_detectiei():
    r = incidents.randuri_invatare(EP, "fals", cine="stefan")
    assert len(r) == 2                                  # patratele distincte, nu puncte
    assert {x["verdict"] for x in r} == {"gresit"}
    assert all(x["eticheta_initiala"] == "person" and x["t_eveniment"] == EP["t"] for x in r)
    x, y, w, h = r[0]["regiune"]
    assert abs((x + w / 2) - 0.41) < 1e-3 and abs((y + h / 2) - 0.62) < 1e-3   # centrul = punctul
    assert [q["id"] for q in r] == ["tr-ep1-0", "tr-ep1-1"]


def test_confirmat_da_ok_iar_nou_anuleaza_toate_locurile():
    assert {x["verdict"] for x in incidents.randuri_invatare(EP, "confirmat")} == {"ok"}
    nou = incidents.randuri_invatare(EP, "nou")
    assert len(nou) == incidents.INVATA_MAX_LOCURI
    assert {x["verdict"] for x in nou} == {"necunoscut"} and "regiune" not in nou[0]


def test_traseul_lung_e_esantionat():
    ep = dict(EP, traseu=[[0.05 + i * 0.03, 0.5, 0.05] for i in range(30)])
    assert len(incidents.randuri_invatare(ep, "fals")) == incidents.INVATA_MAX_LOCURI


def test_intrusul_invata_din_chenarul_pus_in_eveniment():
    e = {"id": "i1", "tip": "intrus", "cam": 8, "t": "2026-11-27 07:25:15", "eticheta": "car",
         "chenar": [0.6, 0.0, 0.1, 0.07]}
    r = incidents.randuri_invatare(e, "fals")
    assert len(r) == 1 and r[0]["regiune"] == [0.6, 0.0, 0.1, 0.07]
    assert r[0]["eticheta_initiala"] == "car" and r[0]["verdict"] == "gresit"


def test_intrusul_vechi_cauta_cadrul_cu_chenare(monkeypatch, tmp_path):
    """Poza „intrus” e cadrul adnotat, fara .json: chenarul vine din cel mai apropiat cadru
    care are chenare CU eticheta intrusului (nu din primul chenar gasit)."""
    import snaps
    zi = tmp_path / "2026-11-27"
    zi.mkdir()
    for fn, boxes in [("072515_cam8_intrus.jpg", None),
                      ("072512_cam8_person.jpg", [{"cls": "person", "x": 0.1, "y": 0.5,
                                                   "w": 0.05, "h": 0.2, "conf": 0.9}]),
                      ("072530_cam8_car.jpg", [{"cls": "car", "x": 0.6, "y": 0.0,
                                                "w": 0.1, "h": 0.07, "conf": 0.8}])]:
        (zi / fn).write_bytes(b"")
        if boxes:
            (zi / (fn + ".json")).write_text(json.dumps({"boxes": boxes}))
    monkeypatch.setattr(snaps, "SNAP_DIR", str(tmp_path))
    snaps._index.clear()
    e = {"id": "i2", "tip": "intrus", "cam": 8, "t": "2026-11-27 07:25:15", "eticheta": "car"}
    assert incidents._loc_intrus(e) == [0.6, 0.0, 0.1, 0.07]
    assert incidents._loc_intrus(dict(e, eticheta="truck")) is None
    snaps._index.clear()


def test_alte_tipuri_nu_invata():
    assert incidents.randuri_invatare(dict(EP, tip="parcare_sfarsit"), "fals") == []


class _Coada:
    """Coada de invatare de pe disc, citita ca o coada: get_nowait() da (ids, stare, cine)."""
    def __init__(self, cale):
        self.cale = cale

    def _items(self):
        return incidents._coada_load()

    def empty(self):
        return not self._items()

    def get_nowait(self):
        items = self._items()
        incidents._coada_write(items[1:])
        x = items[0]
        return (x["ids"], x["stare"], x["cine"])


def _coada_goala(monkeypatch, tmp_path=None):
    import tempfile
    d = tmp_path or tempfile.mkdtemp()
    monkeypatch.setattr(incidents, "COADA_FILE", os.path.join(str(d), "triaj_invata.json"))
    monkeypatch.setattr(incidents, "porneste_invatarea", lambda: None)
    return _Coada(incidents.COADA_FILE)


def test_doar_deciziile_omului_invata(monkeypatch):
    q = _coada_goala(monkeypatch)
    incidents._invata_in_fundal(["a"], "fals", "auto")
    incidents._invata_in_fundal(["a"], "fals", incidents._DIN_VERDICT + "telegram")
    assert q.empty()
    incidents._invata_in_fundal(["a"], "fals", "stefan")
    assert q.get_nowait() == (["a"], "fals", "stefan")


def test_fals_apoi_anuleaza_ramane_anulat(monkeypatch):
    """Audit Codex 02: deciziile se invata in ordinea lor, iar filtrul se reface o data pe camera."""
    q = _coada_goala(monkeypatch)
    monkeypatch.setattr(incidents, "_write", lambda d: None)
    monkeypatch.setattr(incidents, "_load", lambda: {})
    incidents.set_state("ep1", "fals", who="stefan")
    incidents.set_state_bloc(["ep1"], "nou", who="stefan")
    lot = [q.get_nowait(), q.get_nowait()]
    assert [x[1] for x in lot] == ["fals", "nou"]
    scrise, refacute = [], []
    monkeypatch.setattr(incidents, "_scrie_invatare", lambda ids, st, c: (scrise.append(st) or 1, {16}))
    monkeypatch.setattr(incidents, "_reincarca_filtrul", lambda cams: refacute.append(sorted(cams)))
    assert incidents._invata_lot(lot) == 2
    assert scrise == ["fals", "nou"] and refacute == [[16]]


def test_filtrul_citeste_si_triajul_si_ora_detectiei(monkeypatch, tmp_path):
    fb = tmp_path / "feedback.jsonl"
    fb.write_text(json.dumps({"cam": 6, "id": "d-1", "verdict": "gresit", "regiune": [0.1, 0.1, 0.1, 0.2],
                              "eticheta_initiala": "person", "t": "2026-11-17 09:00:00",
                              "t_eveniment": "2026-11-17 02:10:00"}) + "\n")
    rand = incidents.randuri_invatare(EP, "fals")
    (tmp_path / scorer_fp.TRIAJ_FISIER).write_text("".join(json.dumps(r) + "\n" for r in rand))
    scrise = []

    class _Cn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, sql, args=None):
            if sql.startswith("INSERT"):
                scrise.append(args)
            return type("R", (), {"fetchall": lambda s: []})()
    monkeypatch.setattr(scorer_fp, "_init", lambda: None)
    monkeypatch.setattr(scorer_fp.db, "tx", lambda: _Cn())
    monkeypatch.setattr(scorer_fp.db, "conn", lambda: _Cn())
    n = scorer_fp.incarca_din_feedback(str(fb))
    assert n == 3
    regim = {(a[0], a[5]): a[2] for a in scrise}
    assert regim[(6, "gresit")] == "noapte"            # ora detectiei (02:10), nu a verdictului (09:00)
    assert {a[0] for a in scrise} == {6, 16}


@pytest.mark.parametrize("cfg,n,asteptat", [({}, 5, True), ({}, 4, False), ({"scorer_fp": True}, 40, False)])
def test_recomandarea_filtrului(cfg, n, asteptat):
    r = recomandari.r_filtru(16, cfg, n)
    assert bool(r) is asteptat
    if r:
        assert r["actiune"] == {"tip": "filtru", "activ": True}


def _ep(eid, mod, comportament="a zăbovit pe loc", durata=60, tip="episod", **k):
    return {"id": eid, "tip": tip, "cam": 16, "t": "2026-11-16 13:20:00", "ts": 1794835200,
            "mod": mod, "comportament": comportament, "durata_sec": durata, **k}


def test_triajul_acasa_arata_doar_ce_a_coborat_modul(monkeypatch):
    """Pe „acasa” omul necunoscut coboara la info si iese din triaj; lista „Acasa” il readuce
    ca sa poata fi marcat fals (si filtrul sa invete) inainte sa sune pe „plecat”."""
    import rules
    jurnal = {"episod": [_ep("a1", "acasa"),                                # coborat: apare
                         _ep("p1", "plecat"),                               # e deja in triaj
                         _ep("t1", "acasa", "a trecut prin cadru", 10)],    # info oricum
              "intrus": [_ep("i1", "acasa", tip="intrus", eticheta="car")],  # vehicul: neatins
              "persoana_necunoscuta": []}
    monkeypatch.setattr(rules, "journal", lambda limit, tip, cams=None, since=None: [dict(e) for e in jurnal[tip]])
    incidents._coborate_cache.clear()
    monkeypatch.setattr(rules, "_is_night", lambda *a: False)
    monkeypatch.setattr(rules, "_e_intuneric", lambda *a: False)
    monkeypatch.setattr(incidents, "_load", lambda: {})
    assert rules.event_severity(_ep("x", "acasa")) == "info"
    assert rules.event_severity(_ep("x", "acasa"), fara_mod=True) == "atentie"
    lista = incidents.coborate_acasa()
    assert [e["id"] for e in lista] == ["a1"]
    assert lista[0]["coborat_acasa"] and lista[0]["sev"] == "info" and lista[0]["stare"] == "nou"
    assert incidents.coborate_acasa(visible={3}) == []
    # a doua cerere vine din cache, dar starea de tratare e citita proaspat
    monkeypatch.setattr(incidents, "_load", lambda: {"a1": {"stare": "fals", "cine": "stefan"}})
    jurnal["episod"] = []
    assert [e["stare"] for e in incidents.coborate_acasa()] == ["fals"]


def _stare_in_memorie(monkeypatch):
    mem = {}
    monkeypatch.setattr(incidents, "_load", lambda: {k: dict(v) for k, v in mem.items()})
    monkeypatch.setattr(incidents, "_write", lambda d: (mem.clear(), mem.update(d)))
    return mem


def test_operatorul_propune_adminul_aproba(monkeypatch):
    """Audit Codex 03: operatorul trateaza incidente, dar filtrul (care poate face sistemul orb
    intr-un loc) invata din verdictul lui abia dupa aprobarea adminului."""
    q = _coada_goala(monkeypatch)
    mem = _stare_in_memorie(monkeypatch)
    incidents.set_state_bloc(["e1", "e2"], "fals", who="paznic", rol="operator")
    assert q.empty() and mem["e1"]["propunere"] and mem["e1"]["stare"] == "fals"
    incidents.set_state("e3", "fals", who="stefan", rol="admin")
    assert q.get_nowait() == (["e3"], "fals", "stefan") and "propunere" not in mem["e3"]
    assert incidents.aproba(["e1", "e3"], "stefan") == (1, [])         # e3 nu era propunere
    assert q.get_nowait() == (["e1"], "fals", "paznic ✓ stefan")
    assert "propunere" not in mem["e1"] and mem["e1"]["aprobat_de"] == "stefan"
    assert incidents.aproba(["e2"], "stefan", da=False) == (1, [])     # respinsa: filtrul neatins
    assert q.empty() and mem["e2"]["stare"] == "fals" and mem["e2"]["respins_de"] == "stefan"
    assert incidents.aproba(["e2"], "stefan") == (0, [])               # nu se aproba de doua ori


def test_aprobarea_cere_verdictul_vazut(monkeypatch):
    """Audit Codex N02: adminul vede „confirmat”, operatorul il schimba in „fals” inainte de clic;
    aprobarea veche nu aplica suprimarea pe nevazute, iar propunerea noua ramane de aprobat."""
    q = _coada_goala(monkeypatch)
    mem = _stare_in_memorie(monkeypatch)
    incidents.set_state("e1", "confirmat", who="paznic", rol="operator")
    vazut = mem["e1"]["rev"]
    incidents.set_state("e1", "fals", who="paznic", rol="operator")
    assert incidents.aproba(["e1"], "stefan", revs={"e1": vazut}) == (0, ["e1"])
    assert q.empty() and mem["e1"]["propunere"] and mem["e1"]["stare"] == "fals"
    assert incidents.aproba(["e1"], "stefan", revs={"e1": mem["e1"]["rev"]}) == (1, [])
    assert q.get_nowait() == (["e1"], "fals", "paznic ✓ stefan")


def test_doar_tipurile_care_invata_cer_aprobare(monkeypatch):
    """Audit Codex N12: o parcare tratata de operator nu apare „De aprobat” (filtrul n-ar invata)."""
    mem = _stare_in_memorie(monkeypatch)
    _coada_goala(monkeypatch)
    incidents.set_state_bloc(["ep", "pk"], "fals", who="paznic", rol="operator")
    evs = incidents.annotate([{"id": "ep", "tip": "episod"}, {"id": "pk", "tip": "parcare_sfarsit"}])
    assert [bool(e.get("propunere")) for e in evs] == [True, False]
    assert evs[0]["rev"] == mem["ep"]["rev"]


def test_invatarea_supravietuieste_erorii_si_repornirii(monkeypatch, tmp_path):
    """Audit Codex N11 + durabilitate: PG cade la primul din doua verdicte; nimic nu se pierde, iar
    la reluare (fara clic nou, ca dupa o repornire) ambele ajung in filtru, in ordine."""
    _coada_goala(monkeypatch, tmp_path)
    _stare_in_memorie(monkeypatch)
    incidents.set_state("e1", "fals", who="stefan")
    incidents.set_state("e1", "nou", who="stefan")                 # anularea care ridica suprimarea
    scrise, pg = [], {"jos": True}

    def scrie(ids, st, c):
        if pg["jos"]:
            raise RuntimeError("PG indisponibil")
        scrise.append(st)
        return 1, {16}
    monkeypatch.setattr(incidents, "_scrie_invatare", scrie)
    monkeypatch.setattr(incidents, "_reincarca_filtrul", lambda cams: None)
    with pytest.raises(RuntimeError):
        incidents.invata_restantele()
    assert len(incidents._coada_load()) == 2                         # lotul a ramas pe disc
    pg["jos"] = False
    assert incidents.invata_restantele() == 2
    assert scrise == ["fals", "nou"] and incidents._coada_load() == []


def test_anularea_operatorului_nu_atinge_filtrul(monkeypatch):
    q = _coada_goala(monkeypatch)
    _stare_in_memorie(monkeypatch)
    incidents.set_state("e1", "nou", who="paznic", rol="operator")
    assert q.empty()
