"""Bancul de proba (app/banc.py): izolarea de productie, bucla pe detectii sintetice, scorul."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import banc  # noqa: E402


def test_izolarea_prinde_evenimentele_si_se_strica_inapoi():
    import ai_analytics
    import episoade
    import stationar
    vechi = (ai_analytics.lines, episoade._llm_pornit, stationar.sosire, sys.modules.get("hooks"))
    with banc.Izolare({5: [{"name": "poarta"}]}) as iz:
        import hooks
        hooks.emit("obiect", 5, eticheta="person")
        stationar.sosire(5, 1, "car", (0, 0, 1, 1), 1.0)
        assert ai_analytics.lines(5) == [{"name": "poarta"}] and ai_analytics.lines(6) == []
        assert episoade._llm_pornit() is False
        assert iz.evenimente == [("obiect", 5, {"eticheta": "person"}), ("parcare_inceput", 5, {"eticheta": "car"})]
    assert (ai_analytics.lines, episoade._llm_pornit, stationar.sosire, sys.modules.get("hooks")) == vechi


def test_camtrack_in_izolare_numara_treceri_si_obiecte():
    """Bucla de productie (CamTrack + episoade) pe detectii sintetice: un om traverseaza o linie."""
    import ai_track
    linie = {"name": "poarta", "p1": [0.5, 0.0], "p2": [0.5, 1.0]}
    with banc.Izolare({9: [linie]}) as iz:
        ct = ai_track.CamTrack(9, lambda tip, c, d: iz.evenimente.append((tip, c, d)))
        ct._wh = (640, 480)
        now = 1_000_000.0
        for i in range(10):
            x = 100 + i * 50
            ct.update([(1, "person", x, 240, (x / 640 - 0.05, 0.3, 0.1, 0.4))], now + i * 0.4)
        for obj in ct.expire(now + 20):
            ct._emit(obj)
        r = banc.rezultat(iz.evenimente)
    assert r["obiecte"] == {"person": 1}
    assert sum(r["treceri"]["poarta"].values()) == 1


def test_detectii_din_randuri_bytetrack():
    import ai_track
    rows = [[64, 48, 128, 144, 7, 0.9, 0, 0], [0, 0, 1, 1, 8, 0.9, 99, 1], [1, 2, 3]]
    d = ai_track.detectii(rows, (480, 640, 3), {0: "person"})
    assert d == [(7, "person", 96.0, 96.0, (0.1, 0.1, 0.1, 0.2))]


def test_verificari_scor_si_comparatie():
    asteptat = {"obiecte": {"person": 2, "car": None}, "treceri": {"poarta": {"intra": 1, "iese": None}},
                "episoade": 1}
    obtinut = {"obiecte": {"person": 2, "car": 5}, "treceri": {"poarta": {"intra": 0}}, "episoade": 1}
    v = banc.verificari(asteptat, obtinut)
    assert v == [("obiecte.person", 2, 2), ("treceri.poarta.intra", 1, 0), ("episoade", 1, 1)]
    s = banc.scor({"a": {"verificari": v}, "b": {"verificari": [("episoade", 1, 1)]}})
    assert s == {"verificari": 4, "exacte": 3, "eroare_abs": 1, "clipuri": 2, "clipuri_exacte": 1}
    vechi = {"clipuri": {"a": {"verificari": v}}}
    nou = {"clipuri": {"a": {"verificari": [("obiecte.person", 2, 2), ("treceri.poarta.intra", 1, 1), ("episoade", 1, 1)]}}}
    assert banc.compara(vechi, nou) == [("a", "treceri.poarta.intra", 1, 0, 1)]


def test_segmente_intre():
    f = [(0, "a", "a"), (300, "b", "b"), (600, "c", "c")]
    assert [x[1] for x in banc.segmente_intre(f, 290, 350, 300)] == ["a", "b"]
    assert banc.segmente_intre(f, 1000, 1100, 300) == []


def test_obiectele_inca_in_cadru_la_final_nu_se_puncteaza():
    import ai_track
    with banc.Izolare() as iz:
        ct = ai_track.CamTrack(9, lambda tip, c, d: iz.evenimente.append((tip, c, d)))
        ct._wh = (640, 480)
        now = 1_000_000.0
        for i in range(8):     # masina 1 iese din cadru la jumatate; masina 2 sta pana la final
            dets = [(2, "car", 300, 200, (0.4, 0.3, 0.2, 0.2))]
            if i < 4:
                dets.append((1, "car", 50 + 40 * i, 400, (0.1, 0.7, 0.2, 0.2)))
            ct.update(dets, now + i * 2.0)
            for obj in ct.expire(now + i * 2.0):
                ct._emit(obj)
        la_final = banc.inchide_clip(ct, iz.evenimente, now + 14.0)
        r = banc.rezultat(iz.evenimente)
    assert r["obiecte"] == {"car": 1} and la_final == {"car": 1}


def _banc_fals(tmp_path):
    d = tmp_path / "banc"
    (d / "rezultate").mkdir(parents=True)
    meta = {"cam": 14, "inceput": "2026-12-08 08:00:00", "durata": 30, "latime": 640,
            "linii": [{"name": "Strada", "p1": [0.05, 0.5], "p2": [0.95, 0.5]}], "asteptat": {}}
    (d / "c1.json").write_text(__import__("json").dumps(meta))
    (d / "c1.mp4").write_bytes(b"x")
    return d


def test_numele_clipului_nu_iese_din_banc():
    for rau in ("../settings", "a/b", "", ".ascuns", "a..b", None):
        with pytest.raises(ValueError):
            banc.cale(rau, ".json")
    assert banc.cale("poarta-zi-1", ".mp4").endswith("poarta-zi-1.mp4")


def test_validarea_asteptarilor():
    meta = {"linii": [{"name": "Strada"}]}
    a = banc.valideaza_asteptat({"obiecte": {"car": "2", "person": None}, "treceri": {"Strada": {"intra": 1, "iese": ""}},
                                 "episoade": 0}, meta)
    assert a == {"obiecte": {"car": 2}, "treceri": {"Strada": {"intra": 1}}, "episoade": 0,
                 "persoane_max": None, "parcari": None, "zone": None}
    for rau in ({"obiecte": {"rachete": 1}}, {"treceri": {"Alta": {"intra": 1}}}, {"episoade": -1},
                {"episoade": 1.5}, {"obiecte": {"car": [1]}}):
        with pytest.raises(ValueError):
            banc.valideaza_asteptat(rau, meta)


def test_interfata_repuncteaza_pe_asteptarile_de_acum(tmp_path, monkeypatch):
    import json
    import store
    d = _banc_fals(tmp_path)
    monkeypatch.setattr(banc, "BANC_DIR", str(d))
    monkeypatch.setattr(store, "atomic_write_json", lambda p, data, indent=None: open(p, "w").write(json.dumps(data)))
    (d / "rezultate" / "r1.json").write_text(json.dumps({"la": "x", "clipuri": {"c1": {
        "obiecte": {"car": 1}, "treceri": {"Strada": {"intra": 1, "iese": 0}}, "episoade": 0, "verificari": []}}}))
    v = banc.pentru_interfata(str(d))
    assert v["clipuri"][0]["completat"] is False and v["rulare"]["scor"]["verificari"] == 0
    banc.salveaza("c1", {"obiecte": {"car": 2}, "treceri": {"Strada": {"intra": 1}}})
    v = banc.pentru_interfata(str(d))
    c = v["clipuri"][0]
    assert c["completat"] and c["diferente"] == [{"cheie": "obiecte.car", "asteptat": 2, "obtinut": 1}]
    assert v["rulare"]["scor"] == {"verificari": 2, "exacte": 1, "eroare_abs": 1, "clipuri": 1, "clipuri_exacte": 0}


def test_tracker_varianta_respinge_parametri_necunoscuti():
    pytest.importorskip("ultralytics")          # CI-ul nu are pachetele AI; ruleaza in imagine
    t = banc.tracker({"match_thresh": 0.95})
    assert t.args.match_thresh == 0.95
    with pytest.raises(ValueError):
        banc.tracker({"nu_exista": 1})


def test_tamponul_leaga_o_masina_rapida_pe_care_bytetrack_simplu_o_pierde():
    """Chenarele unei masini care vine spre camera la ~2,5 cadre/s (masurate pe clipul real): suprapunere
    0,28 → 0,07 intre cadre. Ca in clip, in cadru sta si o masina parcata (id 1, activata din primul
    cadru). ByteTrack simplu nu da niciodata un id celei care trece; cu tamponul, ii da unul."""
    pytest.importorskip("ultralytics")          # CI-ul nu are pachetele AI; ruleaza in imagine
    import numpy as np
    import ai_track
    from ultralytics.utils import IterableSimpleNamespace

    class Cutii:
        def __init__(self, lista):
            self.xyxy = np.array(lista, dtype=np.float32)
            self.conf = np.full(len(lista), 0.9, dtype=np.float32)
            self.cls = np.full(len(lista), 2.0, dtype=np.float32)
            self.xywh = np.array([[(a + c) / 2, (b + d) / 2, c - a, d - b] for a, b, c, d in lista], dtype=np.float32)
        def __len__(self):
            return len(self.xyxy)
        def __getitem__(self, i):
            sub = Cutii.__new__(Cutii)
            sub.xyxy, sub.conf, sub.cls, sub.xywh = self.xyxy[i], self.conf[i], self.cls[i], self.xywh[i]
            return sub
    parcata = [63, 144, 159, 221]
    trece = [[352, 87, 377, 109], [358, 94, 387, 119], [364, 103, 399, 133], [373, 116, 418, 156],
             [387, 134, 447, 188], [407, 164, 490, 251], [441, 220, 559, 354]]
    args = IterableSimpleNamespace(**dict(vars(ai_track._tracker_args())))
    for tampon, cu_masina in ((0.0, False), (0.5, True)):
        t = ai_track.tracker_cu_tampon(args, tampon)
        prima = {int(r[4]) for r in t.update(Cutii([parcata]), None)}
        ids = set()
        for b in trece:
            for row in t.update(Cutii([parcata, b]), None):
                ids.add(int(row[4]))
        assert (len(ids - prima) == 1) == cu_masina, (tampon, ids)
    assert ai_track.largeste([10, 10, 20, 30], 0.5) == [5.0, 0.0, 25.0, 40.0]


def test_rularea_veche_se_repuncteaza_pe_asteptarile_de_acum():
    vechi = {"clipuri": {"a": {"obiecte": {}, "treceri": {}, "verificari": []}}}
    r = banc.repuncteaza(vechi, {"a": {"obiecte": {"car": 2}}})
    assert r["clipuri"]["a"]["verificari"] == [("obiecte.car", 2, 0)] and r["scor"]["eroare_abs"] == 2
    nou = {"clipuri": {"a": {"verificari": [("obiecte.car", 2, 2)]}}}
    assert banc.compara(r, nou) == [("a", "obiecte.car", 2, 0, 2)]
