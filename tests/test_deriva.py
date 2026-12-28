"""Alarma pentru detectie (app/deriva.py): fiecare camera fata de saptamana ei."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import deriva  # noqa: E402

ACUM = 1_800_000_000.0
ZI = deriva.ZI


def _zile(cam, eticheta, numere):
    """numere[0] = ultimele 24 h, numere[1] = cele dinainte..."""
    return [(cam, eticheta, ACUM - i * ZI - 60 - k) for i, n in enumerate(numere) for k in range(n)]


def test_masina_parcata_anuntata_iar_si_iar():
    ev = _zile(15, "car", [369, 12, 10, 14, 0, 2, 9, 11, 3])
    assert deriva.analiza(ev, ACUM) == [{"cam": 15, "fel": "vehicul", "ce": "mult", "azi": 369, "obisnuit": 10}]


def test_camera_aglomerata_de_obicei_nu_e_neobisnuita():
    assert deriva.analiza(_zile(7, "car", [500, 450, 480, 400, 510, 390, 470, 440, 500]), ACUM) == []
    # o zi plina a mai fost in saptamana: pragul fata de maxim o tine
    assert deriva.analiza(_zile(7, "car", [150, 140, 20, 20, 20, 20, 20, 20, 20]), ACUM) == []


def test_putine_anunturi_nu_deranjeaza():
    assert deriva.analiza(_zile(3, "person", [40, 1, 0, 1, 0, 2, 0, 1, 1]), ACUM) == []


def test_camera_care_n_a_mai_vazut_nimic():
    r = deriva.analiza(_zile(12, "person", [0, 0, 9, 12, 8, 7, 15, 10, 11]), ACUM)
    assert [(p["cam"], p["ce"], p["obisnuit"]) for p in r] == [(12, "tacut", 10)]
    assert deriva.analiza(_zile(12, "person", [0, 3, 9, 12, 8, 7, 15, 10, 11]), ACUM) == []   # o zi nu ajunge
    assert deriva.analiza(_zile(12, "person", [0, 0, 9, 0, 0, 7, 0, 10, 0]), ACUM) == []      # asa e ea


def test_fara_istoric_sau_cu_detectia_oprita_nu_se_judeca():
    assert deriva.analiza(_zile(9, "car", [300, 5, 5]), ACUM) == []
    ev = _zile(15, "car", [369, 12, 10, 14, 0, 2, 9, 11, 3])
    assert deriva.analiza(ev, ACUM, camere={7}) == []


def test_o_problema_se_anunta_o_data_si_din_nou_dupa_ce_a_trecut():
    p, ant = [{"cam": 7, "fel": "om", "ce": "mult", "azi": 90, "obisnuit": 5}], {}
    assert deriva.noi(p, ant, ACUM) == p
    assert deriva.noi(p, ant, ACUM + ZI) == [] and deriva.noi(p, ant, ACUM + 2 * ZI) == []
    assert deriva.noi([], ant, ACUM + 6 * ZI) == [] and ant == {}
    assert deriva.noi(p, ant, ACUM + 6 * ZI) == p


def test_modelul_schimbat():
    vechi = [("a", ACUM - 3 * ZI)] * 5
    assert deriva.model_schimbat(vechi + [("b", ACUM - 60)], ACUM)
    assert not deriva.model_schimbat(vechi + [("a", ACUM - 60)], ACUM)
    assert not deriva.model_schimbat([("b", ACUM - 60)], ACUM)


def test_un_singur_mesaj_pe_zi_dupa_ora(monkeypatch, tmp_path):
    import detect
    import escaladare
    import notify
    trimise = []
    monkeypatch.setattr(deriva, "STARE_FILE", str(tmp_path / "s.json"))
    monkeypatch.setattr(detect, "enabled", lambda: {7, 15})
    monkeypatch.setattr(notify, "_cam_name", lambda c: f"cam {c}")
    monkeypatch.setattr(escaladare, "alerta", lambda tip, text, **k: trimise.append((tip, text)))
    baza = time.mktime((2026, 12, 28, 10, 0, 0, 0, 0, -1))
    ev = [(c, e, ts - ACUM + baza, "m") for c, e, ts in
          _zile(15, "car", [369, 12, 10, 14, 0, 2, 9, 11, 3]) + _zile(7, "person", [120, 9, 5, 4, 6, 7, 5, 3, 9])]
    monkeypatch.setattr(deriva, "_citeste", lambda acum: ev)
    assert deriva.stare() is None
    assert deriva.verifica_si_anunta(baza - 3 * 3600) is None             # 07:00: inca nu
    assert len(deriva.verifica_si_anunta(baza)) == 2
    assert deriva.verifica_si_anunta(baza + 600) is None                  # azi s-a uitat deja
    assert len(trimise) == 1 and trimise[0][0] == "nvr_detectie"
    assert "cam 15" in trimise[0][1] and "369" in trimise[0][1] and "cam 7" in trimise[0][1]
    assert len(deriva.stare()) == 2


def test_citirea_din_jurnal():
    import jurnal  # noqa: F401  (schema)
    import db
    with db.conn() as c:
        c.execute("DELETE FROM events WHERE id = 'deriva-1'")
        c.execute("INSERT INTO events (id, ts, t, tip, cam, date) VALUES "
                  "('deriva-1', %s, 'x', 'detectie', 7, '{\"eticheta\": \"car\", \"model\": \"m@1\"}')", (int(ACUM) - 5,))
    try:
        assert (7, "car", int(ACUM) - 5, "m@1") in deriva._citeste(ACUM)
    finally:
        with db.conn() as c:
            c.execute("DELETE FROM events WHERE id = 'deriva-1'")
