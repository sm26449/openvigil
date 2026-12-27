"""Bucla urmaririi (ai_track) nu are voie sa astepte nimic lent. Pe 21 nov 2026, „Invata scena”
cerea cadrul HD de la go2rtc si clasifica candidatii IN bucla comuna a celor 18 camere: bucla a
cazut la ~0,7 ture/s, iar oamenii care traversau cadrul nu mai deveneau track-uri (145 de
detectii de om intr-o zi, 0 episoade). Aici: pasul din bucla doar preda candidatul, firul
„ai-scena” il clasifica; un candidat in lucru nu e predat de doua ori; pragul de confirmare
al tracker-ului tine si cand cadenta scade."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
import ai_track  # noqa: E402
import scena  # noqa: E402
import track  # noqa: E402


class _Scena:
    """Motorul de schimbare redus la ce foloseste bucla: un candidat matur la fiecare feed."""
    w, h, vreme_rea = 640, 360, False

    def __init__(self, cand):
        self.cand = cand
        self.candidati = {cand.id: cand}

    def set_zona(self, z):
        pass

    def set_vreme_rea(self, v):
        pass

    def feed(self, frame, now):
        return [] if self.cand.in_lucru else [self.cand]

    def fundal(self):
        return None

    def instabil(self):
        return None

    def stare(self):
        return {}


def _bucla(monkeypatch, tmp_path):
    monkeypatch.setattr(ai_track, "_dir_scena", lambda c: str(tmp_path))
    monkeypatch.setattr(ai_track.detect, "cam_cfg", lambda c: {})
    b = ai_track.BatchLoop(lambda *a: None)
    cand = scena.Candidat(7, (100, 100, 40, 80), 0.0)
    b.schimbare[3] = _Scena(cand)
    b._zona_citita[3] = 1e12          # fara recitirea zonei/vremii in test
    b._scena_scris[3] = 1e12
    return b, cand


def test_bucla_nu_cere_cadrul_hd_si_nu_clasifica(monkeypatch, tmp_path):
    b, cand = _bucla(monkeypatch, tmp_path)

    def interzis(*a, **k):
        raise AssertionError("bucla urmaririi a facut un pas lent")
    monkeypatch.setattr(ai_track.detect, "_fetch_frame", interzis)
    monkeypatch.setattr(ai_track.scena_clasa, "clasifica", interzis)
    cadru = np.zeros((360, 640, 3), np.uint8)
    b._schimbare(3, cadru, 10.0, model=None)
    assert cand.in_lucru
    assert b._scena_coada.qsize() == 1
    b._schimbare(3, cadru, 10.4, model=None)      # tot in lucru: nu se preda inca o data
    assert b._scena_coada.qsize() == 1


def test_coada_plina_lasa_candidatul_pentru_mai_tarziu(monkeypatch, tmp_path):
    b, cand = _bucla(monkeypatch, tmp_path)
    for i in range(ai_track.SCENA_COADA):
        b._scena_coada.put_nowait(("alt", i))
    b._schimbare(3, np.zeros((360, 640, 3), np.uint8), 10.0, model=None)
    assert not cand.in_lucru and b._scena_aruncate == 1


def test_firul_scena_clasifica_si_elibereaza_candidatul(monkeypatch, tmp_path):
    b, cand = _bucla(monkeypatch, tmp_path)
    emise = []
    b.emit_fn = lambda tip, cam, date: emise.append((tip, cam, date))
    hd = np.full((720, 1280, 3), 90, np.uint8)
    monkeypatch.setattr(ai_track.detect, "_fetch_frame", lambda c, suf="": hd)
    monkeypatch.setattr(ai_track.detect, "amprenta", lambda: "test")
    monkeypatch.setattr(ai_track.scena_clasa, "clasifica",
                        lambda crop, *a, **k: {"eticheta": "om", "incredere": 0.9, "sursa": "yolo",
                                          "yolo": None, "vocab": None})
    monkeypatch.setattr(ai_track.scena_fundal, "aplica", lambda *a: None)
    monkeypatch.setattr(ai_track, "_taci_necunoscut", lambda *a: False)
    import time
    b._schimbare(3, np.zeros((360, 640, 3), np.uint8), time.time(), model=None)

    # o singura iteratie a firului: dupa job, oprim bucla lui
    def o_data(*a):
        b.stop_flag = True
        return orig(*a)
    orig = b._scena_clasifica
    monkeypatch.setattr(b, "_scena_clasifica", o_data)
    b._scena_lucrator(model=None)
    assert not cand.in_lucru
    assert cand.clasificat["eticheta"] == "om"
    assert emise and emise[0][0] == "scena_candidat" and emise[0][2]["hd"] is True


def test_eroarea_in_clasificare_nu_blocheaza_candidatul(monkeypatch, tmp_path):
    b, cand = _bucla(monkeypatch, tmp_path)
    b._schimbare(3, np.zeros((360, 640, 3), np.uint8), 10.0, model=None)

    def crapa(*a):
        b.stop_flag = True
        raise RuntimeError("go2rtc indisponibil")
    monkeypatch.setattr(b, "_scena_clasifica", crapa)
    b._scena_lucrator(model=None)
    assert not cand.in_lucru                   # reluat la o tura viitoare, nu pierdut


def test_scena_reala_nu_reda_candidatul_in_lucru():
    f = np.random.default_rng(1).integers(60, 120, (360, 640, 3), dtype=np.uint8)
    s = scena.Scena(1, {"istoric": 200})
    t = 0.0
    for _ in range(60):
        s.feed(f, now=t)
        t += 0.25
    maturi = []
    for i in range(40):
        g = f.copy()
        x = 100 + i * 8
        g[150:250, x:x + 60] = 230
        maturi = s.feed(g, now=t)
        t += 0.25
        if maturi:
            break
    assert maturi, "obiectul care trece trebuia sa devina matur"
    for c in maturi:
        c.in_lucru = True
    g2 = f.copy()
    g2[150:250, x + 8:x + 68] = 230
    assert not [c for c in s.feed(g2, now=t) if c.in_lucru]


@pytest.mark.parametrize("pas,cadre,asteptat", [
    (0.4, track.MIN_FRAMES, True),            # cadenta normala: 6 cadre
    (0.4, track.MIN_FRAMES - 1, False),       # sub prag, ~1,6 s
    (1.5, track.MIN_FRAMES_TIMP, True),       # bucla franata: 3 cadre pe 3 s
    (0.5, track.MIN_FRAMES_TIMP, False),      # 3 cadre pe 1 s: inca zgomot
    (5.0, track.MIN_FRAMES_TIMP - 1, False),  # 2 cadre, oricat de departe: zgomot
])
def test_confirmarea_tine_si_la_cadenta_scazuta(pas, cadre, asteptat):
    t = {"n": cadre, "t0": 100.0, "last": 100.0 + pas * (cadre - 1)}
    assert track.confirmat(t) is asteptat


def test_omul_vazut_rar_intra_in_episod(monkeypatch):
    import episoade
    vazute = []
    monkeypatch.setattr(episoade, "cadru", lambda cam, pers, now: vazute.append(now))
    t = track.Tracker(5)
    for i in range(4):                         # ~0,7 ture/s: un cadru la 1,5 s
        t.update([(1, "person", 0, 0, (0.5, 0.4, 0.05, 0.2))], now=100.0 + i * 1.5)
    assert vazute, "un om vazut 4 cadre pe 4,5 s e om, nu zgomot"


def test_alarma_urmarire_lenta_cu_prag_si_revenire():
    import notify
    st = {"lenta": False, "peste": 0, "sub": 0}
    lent, ok = notify.URMARIRE_LENTA_S + 0.3, notify.URMARIRE_LENTA_S - 0.5
    rez = [notify._urmarire_pas(st, lent) for _ in range(notify.URMARIRE_LENTA_DUPA)]
    assert rez[-1] == "lenta" and rez[:-1] == [None] * (notify.URMARIRE_LENTA_DUPA - 1)
    assert notify._urmarire_pas(st, lent) is None            # o singura alerta pe episod
    assert notify._urmarire_pas(st, ok) is None              # o tura buna nu ajunge
    assert notify._urmarire_pas(st, lent) is None            # si numaratoarea se reia
    rez = [notify._urmarire_pas(st, ok) for _ in range(notify.URMARIRE_LENTA_DUPA)]
    assert rez[-1] == "revenita"
    assert notify._urmarire_pas(st, None) is None            # ai indisponibil: nimic


# --- audit Codex 2026-11-27 ------------------------------------------------------------------
def test_cadrul_inghetat_nu_mai_ajunge_in_bucla():
    """17: cap.read() blocat lasa ultimul cadru pe loc; dat la fiecare tura, o singura observatie
    devenea om „confirmat” dupa timp. Dupa CADRU_VECHI_S cititorul nu mai da nimic."""
    r = ai_track.FrameReader(1)
    r._frame, r._t = np.zeros((4, 4, 3), np.uint8), 100.0
    assert r.latest(now=100.0 + ai_track.CADRU_VECHI_S - 0.1) is not None
    assert r.latest(now=100.0 + ai_track.CADRU_VECHI_S + 0.1) is None


def test_aceeasi_captura_ajunge_o_singura_data_la_tracker():
    """Audit Codex N03: in cele 3 s de prospetime, sase ture pe aceeasi captura confirmau un om
    (track.confirmat: 3 cadre pe 2,4 s). Acum o captura e data trackerului o singura data."""
    import track
    r = ai_track.FrameReader(1)
    r._frame, r._t, r._seq = np.zeros((4, 4, 3), np.uint8), 100.0, 7
    folosite, n = {}, 0
    for t in (100, 100.5, 101, 101.5, 102, 102.5):
        valid, seq = ai_track.cadre_noi({1: r.ultimul(now=t)}, folosite)
        folosite.update(seq)
        n += len(valid)
    assert n == 1
    assert not track.confirmat({"n": n, "t0": 100, "last": 102.5})
    r._seq = 8                                                   # captura noua: trece
    assert len(ai_track.cadre_noi({1: r.ultimul(now=102.6)}, folosite)[0]) == 1
    assert ai_track.cadre_noi({1: r.ultimul(now=110)}, {})[0] == []   # veche: nimic


def test_bucla_cazuta_opreste_cititoarele_si_firul_scenei(monkeypatch, tmp_path):
    """10: o exceptie scapata din bucla lasa in viata cititoarele RTSP si ai-scena, iar sync()
    pornea alta bucla peste ele."""
    b, _ = _bucla(monkeypatch, tmp_path)

    class _Cititor:
        stop_flag = False
    cit = _Cititor()
    b.readers[3] = cit
    monkeypatch.setattr(ai_track, "_get_model", lambda: None)
    monkeypatch.setattr(b, "_scena_lucrator", lambda model: None)

    def crapa(model):
        raise KeyError("cam_cfg")
    monkeypatch.setattr(b, "_bucla", crapa)
    b.run()
    assert b.stop_flag and cit.stop_flag


def test_progresul_bucla_blocata_si_scena_blocata(monkeypatch, tmp_path):
    """04 + 18: /health spune de cand n-a mai terminat bucla o tura si de cand asteapta coada
    scenei; alerta foloseste varsta cand e mai mare decat tura medie."""
    import notify
    b, _ = _bucla(monkeypatch, tmp_path)
    b.tura_la, b.scena_la = 1000.0, 1000.0
    assert b.progres(now=1030.0)["tura_varsta_s"] == 0.0 and b.progres()["pornire"]   # model in incarcare
    b.pornita = True
    assert b.progres(now=1030.0) == {"tura_varsta_s": 30.0, "scena_blocata_s": 0.0,
                                     "scena_erori": 0, "pornire": False}
    b._scena_coada.put_nowait("job")
    assert b.progres(now=1400.0)["scena_blocata_s"] == 400.0
    assert notify.tura_efectiva({"tura_s": 0.35, "tura_varsta_s": 0.2}) == 0.35
    assert notify.tura_efectiva({"tura_s": 0.35, "tura_varsta_s": 90}) == 90
    assert notify.tura_efectiva({}) is None


def test_jobul_scenei_blocat_se_vede_si_cu_coada_goala(monkeypatch, tmp_path):
    """Audit Codex N06: un singur job agatat (coada goala) parea liber; erorile la rand miscau
    ceasul ca o reusita; lucrul venit dupa repaus parea blocat de la inceputul repausului."""
    b, _ = _bucla(monkeypatch, tmp_path)
    b.pornita, b.scena_la, b._scena_job_la = True, 1000.0, 1100.0
    assert b.progres(now=1500.0)["scena_blocata_s"] == 400.0         # de la inceputul jobului
    b._scena_job_la = None
    assert b.progres(now=1500.0)["scena_blocata_s"] == 0.0

    class _Cand:
        id, in_lucru = 1, False
    b.stop_flag = False
    joburi = iter([(3, None, _Cand(), None, None, 0.0)] * 2)

    def get(timeout=1):
        try:
            return next(joburi)
        except StopIteration:
            b.stop_flag = True
            raise ai_track.queue.Empty
    monkeypatch.setattr(b._scena_coada, "get", get)
    monkeypatch.setattr(b, "_scena_clasifica", lambda *a: 1 / 0)
    b._scena_lucrator(None)
    assert b.scena_erori == 2 and b.scena_la == 1000.0               # erorile nu sunt progres


def test_scena_blocata_alerteaza_o_data_si_revine(monkeypatch):
    import escaladare
    import notify
    trimise = []
    monkeypatch.setattr(escaladare, "alerta", lambda tip, text, **k: trimise.append((tip, k.get("rezolvat"))))
    monkeypatch.setattr(notify, "_scena_blocata", {"lenta": False, "peste": 0, "sub": 0})
    for _ in range(notify.URMARIRE_LENTA_DUPA + 2):
        notify._check_scena({"scena_blocata_s": notify.SCENA_BLOCATA_S + 1, "scena_coada": 24})
    for _ in range(notify.URMARIRE_LENTA_DUPA):
        notify._check_scena({"scena_blocata_s": 0.0})
    assert trimise == [("nvr_scena_blocata", False), ("nvr_scena_blocata", True)]


def test_jobul_vechi_nu_ia_cadrul_hd_de_acum(monkeypatch, tmp_path):
    """09: cu coada plina, cadrul HD cerut la clasificare arata alt moment; jobul vechi se
    decupeaza din cadrul predat, iar candidatul disparut intre timp nu se mai clasifica."""
    b, cand = _bucla(monkeypatch, tmp_path)
    sc = b.schimbare[3]
    cerute, clasificate = [], []
    monkeypatch.setattr(ai_track.detect, "_fetch_frame", lambda c, suf="": cerute.append(c))
    monkeypatch.setattr(ai_track.scena_clasa, "clasifica",
                        lambda crop, *a, **k: clasificate.append(crop.shape) or {
                            "eticheta": "om", "incredere": 0.9, "sursa": "yolo", "yolo": None, "vocab": None})
    monkeypatch.setattr(ai_track.scena_fundal, "aplica", lambda *a: None)
    monkeypatch.setattr(ai_track, "_taci_necunoscut", lambda *a: False)
    monkeypatch.setattr(ai_track.detect, "amprenta", lambda: "test")
    b.emit_fn = lambda *a: None
    cadru = np.full((360, 640, 3), 50, np.uint8)
    import time
    vechi = time.time() - 30
    b._scena_clasifica(3, sc, cand, cand.nbox(sc.w, sc.h), cadru, vechi, None)
    assert cerute == [] and clasificate                    # din cadrul predat, fara HD
    sc.candidati.clear()
    clasificate.clear()
    b._scena_clasifica(3, sc, cand, cand.nbox(sc.w, sc.h), cadru, time.time(), None)
    assert cerute == [] and clasificate == []              # disparut: nimic


def test_ai_indisponibil_rupe_seria_turelor_lente(monkeypatch):
    """Audit Codex N09: patru ture lente, ai repornit, o tura lenta = nu „lenta”."""
    import ai_client
    import escaladare
    import notify
    trimise = []
    monkeypatch.setattr(escaladare, "alerta", lambda *a, **k: trimise.append(a))
    monkeypatch.setattr(notify, "_urmarire", {"lenta": False, "peste": 0, "sub": 0})
    lent = {"tura_s": 5.0, "tura_varsta_s": 0.1, "scena_blocata_s": 0.0}
    sus = {"v": True}
    monkeypatch.setattr(ai_client, "remote", lambda: sus["v"])
    monkeypatch.setattr(ai_client, "health", lambda: lent)
    for _ in range(notify.URMARIRE_LENTA_DUPA - 1):
        notify._check_urmarire()
    sus["v"] = False
    notify._check_urmarire()                      # repornire: seria se rupe
    sus["v"] = True
    notify._check_urmarire()
    assert trimise == [] and notify._urmarire["peste"] == 1


def test_erorile_la_rand_ale_scenei_alerteaza(monkeypatch):
    import escaladare
    import notify
    trimise = []
    monkeypatch.setattr(escaladare, "alerta", lambda tip, text, **k: trimise.append(tip))
    monkeypatch.setattr(notify, "_scena_blocata", {"lenta": False, "peste": 0, "sub": 0})
    for _ in range(notify.URMARIRE_LENTA_DUPA):
        notify._check_scena({"scena_blocata_s": 0.0, "scena_erori": notify.SCENA_ERORI_MAX})
    assert trimise == ["nvr_scena_blocata"]


def test_ritmul_cititorului_pe_ferestre():
    """Ritmul decodarii (media fluxului / ceas) se masoara pe ferestre; un salt al marcajelor
    (reconectare) incepe o fereastra noua fara masuratoare (audit de performanta P-06)."""
    r = ai_track.FrameReader(1)
    w = ai_track.RITM_FEREASTRA_S
    r._masoara_ritm(100.0, 1000.0)
    r._masoara_ritm(100.0 + w * 0.5, 1000.0 + w)           # fluxul a avansat doar jumatate
    assert r.ritm == 0.5
    r._masoara_ritm(10.0, 1000.0 + 2 * w)                  # PTS resetat: fara masuratoare noua
    assert r.ritm == 0.5 and r._fereastra == (10.0, 1000.0 + 2 * w)
    r._masoara_ritm(10.0 + w, 1000.0 + 3 * w)
    assert r.ritm == 1.0
    r._masoara_ritm(0.0, 1000.0 + 4 * w)                   # fara marcaj: ignorat
    assert r.ritm == 1.0


def test_cititoare_lente_si_fara_cadre(monkeypatch, tmp_path):
    loop = ai_track.BatchLoop(lambda *a: None)
    a, b = ai_track.FrameReader(1), ai_track.FrameReader(2)
    a.ritm, a._t, a._creat = 0.7, 1000.0, 0.0
    b.ritm, b._t, b._creat = 1.0, 1000.0 - ai_track.FARA_CADRE_S - 1, 0.0
    loop.readers = {1: a, 2: b}
    assert loop.cititoare(now=1000.0) == {"cititoare_lente": {1: 0.7}, "fara_cadre": [2], "ritm_necunoscut": []}
    a.ritm = None                                            # da cadre, dar fara marcaje de timp
    assert loop.cititoare(now=1000.0)["ritm_necunoscut"] == [1]


def test_cititoarele_lente_alerteaza_o_data_si_revin(monkeypatch):
    import escaladare
    import notify
    trimise = []
    monkeypatch.setattr(escaladare, "alerta", lambda tip, text, **kw: trimise.append((tip, kw.get("episod"), kw.get("rezolvat"))))
    monkeypatch.setattr(notify, "_cititoare", {"lenta": False, "peste": 0, "sub": 0})
    for _ in range(notify.URMARIRE_LENTA_DUPA + 2):
        notify._check_cititoare({"cititoare_lente": {"3": 0.6}})
    for _ in range(notify.URMARIRE_LENTA_DUPA):
        notify._check_cititoare({"cititoare_lente": {}})
    assert trimise == [("nvr_urmarire_lenta", "cititoare", False), ("nvr_urmarire_lenta", "cititoare", True)]


def test_fara_cadre_alerteaza_doar_camerele_necazute(monkeypatch):
    import escaladare
    import notify
    trimise = []
    monkeypatch.setattr(escaladare, "alerta", lambda tip, text, **kw: trimise.append((kw.get("episod"), kw.get("rezolvat"), text)))
    monkeypatch.setattr(notify, "_fara_cadre", {"lenta": False, "peste": 0, "sub": 0})
    monkeypatch.setattr(notify, "_cazute", lambda: {"4": {"de_la": 0}})
    for _ in range(notify.URMARIRE_LENTA_DUPA + 1):
        notify._check_fara_cadre({"fara_cadre": [4]})          # cazuta: are alerta ei
    assert trimise == []
    for _ in range(notify.URMARIRE_LENTA_DUPA):
        notify._check_fara_cadre({"fara_cadre": [4, 9]})
    for _ in range(notify.URMARIRE_LENTA_DUPA):
        notify._check_fara_cadre({"fara_cadre": []})
    assert [(e, r) for e, r, _ in trimise] == [("fara-cadre", False), ("fara-cadre", True)]
    assert "cam9" in trimise[0][2] and "cam4" not in trimise[0][2]


def test_cititor_nou_nu_e_fara_cadre_de_la_inceput():
    loop = ai_track.BatchLoop(lambda *a: None)
    r = ai_track.FrameReader(1)
    loop.readers = {1: r}
    assert loop.cititoare(now=r._creat + 5)["fara_cadre"] == []
    assert loop.cititoare(now=r._creat + ai_track.FARA_CADRE_S + 1)["fara_cadre"] == [1]


def test_lacatul_placii_tine_minte_cine_l_a_tinut():
    """W-01: o tura lunga poate spune dupa cine a asteptat placa."""
    with ai_track.LacatPlaca("scena"):
        assert ai_track._predict_lock.locked()
    assert not ai_track._predict_lock.locked()
    assert ai_track._lacat_ultimul["cine"] == "scena" and ai_track._lacat_ultimul["tinut_s"] >= 0
    lacat = ai_track.LacatPlaca("analiza-adanca")          # reutilizabil (analiza_adanca il ia de mai multe ori)
    for _ in range(2):
        with lacat:
            pass
    assert ai_track._lacat_ultimul["cine"] == "analiza-adanca"


def test_imparte_tura():
    """Fiecare camera intra de cate ori s-a cerut, cele obisnuite exact o data; fara cereri, tura intreaga."""
    ids = [1, 2, 3, 4, 5, 6]
    assert ai_track.impart_tura(ids, {}, 0) == ids
    for ori in ({3: 2}, {3: 3}, {3: 3, 5: 2}):
        n = max(ori.values())
        toate = [c for p in range(n) for c in ai_track.impart_tura(ids, ori, p)]
        assert {c: toate.count(c) for c in ids} == {c: ori.get(c, 1) for c in ids}
        assert all(c in ai_track.impart_tura(ids, ori, 0) for c in ori)     # scena lor se hraneste in partea 0
    assert ai_track.impart_tura([3], {3: 2}, 1) == [3]


def test_cadre_cerute():
    import detect
    assert [detect.cadre_cerute(c) for c in ({}, {"rapida": True}, {"cadre_s": 7.5}, {"cadre_s": "x"}, {"cadre_s": 99})] == \
        [2.5, 5.0, 7.5, 2.5, 7.5]


def test_cadrele_obtinute_se_masoara(monkeypatch, tmp_path):
    from types import SimpleNamespace
    b, _ = _bucla(monkeypatch, tmp_path)
    b.cams = {1: SimpleNamespace(frames=10), 2: SimpleNamespace(frames=0)}
    b._masoara_cadre(100.0)
    b.cams[1].frames, b.cams[2].frames = 90, 40
    b.cams[3] = SimpleNamespace(frames=7)                # aparuta in fereastra: inca nemasurata
    b._masoara_cadre(110.0)
    assert b.cadre_s == {}                               # fereastra neincheiata
    b._masoara_cadre(120.0)
    assert b.cadre_s == {1: 4.0, 2: 2.0}


def test_bucla_da_camerei_rapide_de_doua_ori_mai_multe_cadre(monkeypatch, tmp_path):
    from types import SimpleNamespace
    b, _ = _bucla(monkeypatch, tmp_path)
    cfg = {"1": {"cadre_s": 5.0}}
    monkeypatch.setattr(ai_track.detect, "load_cfg", lambda: cfg)
    monkeypatch.setattr(ai_track.track, "enabled_cams", lambda: {1, 2, 3, 4, 5})
    monkeypatch.setattr(ai_track.settings, "get", lambda k: [1, 2] if k == "scena_cams" else None)
    monkeypatch.setattr(ai_track.time, "sleep", lambda s: None)
    monkeypatch.setattr(ai_track, "_tracker_cam", lambda c: SimpleNamespace(update=lambda boxes, f: []))
    b._sync = lambda want: None
    seq = {c: 0 for c in range(1, 6)}

    def ultimul(c):
        seq[c] += 1
        return np.zeros((36, 64, 3), np.uint8), seq[c]
    b.readers = {c: SimpleNamespace(ultimul=lambda c=c: ultimul(c)) for c in seq}
    b.cams = {c: SimpleNamespace(update=lambda d, n: None, reid_sample=lambda f, n: None, frames=0,
                                 expire=lambda n: [], _emit=lambda o: None) for c in seq}
    scena_la = []
    b._schimbare = lambda c, f, n, m: scena_la.append(c)
    ture = []

    class Model:
        def predict(self, cadre, **k):
            ture.append(len(cadre))
            b.stop_flag = len(ture) >= 8                 # 4 ture intregi
            return [SimpleNamespace(boxes=SimpleNamespace(cpu=lambda: [])) for _ in cadre]
    b._bucla(Model())
    assert {c: b.cams[c].frames for c in seq} == {1: 8, 2: 4, 3: 4, 4: 4, 5: 4}
    assert sorted(scena_la) == [1] * 4 + [2] * 4         # scena isi pastreaza cadenta
    cfg["1"]["cadre_s"] = 2.5                           # oprita din interfata: tura intreaga, fara repornire
    b.stop_flag, ture[:] = False, [0] * 7
    b._bucla(Model())
    assert ture[-1] == 5


def test_trackerul_camerei_se_reface_cand_se_schimba_setarea(monkeypatch):
    pytest.importorskip("ultralytics")          # CI-ul nu are pachetele AI; ruleaza in imagine
    cfg = {}
    monkeypatch.setattr(ai_track.detect, "cam_cfg", lambda c: cfg)
    monkeypatch.setattr(ai_track.settings, "get", lambda k: 0.0)
    monkeypatch.setattr(ai_track, "_cam_trackers", {})
    t1 = ai_track._tracker_cam(9)
    assert ai_track._tracker_cam(9) is t1 and t1.ov_tampon == 0.0 and ai_track.pas_cam(9) == ai_track.FRAME_INTERVAL
    cfg["cadre_s"] = 7.5
    t2 = ai_track._tracker_cam(9)
    assert t2 is not t1 and t2.ov_tampon == ai_track.TAMPON_RAPID and ai_track._tracker_cam(9) is t2
    assert ai_track.pas_cam(9) == ai_track.FRAME_INTERVAL / 3


def test_zgomotul_scenei_se_scrie_o_data_apoi_doar_se_numara(monkeypatch, tmp_path):
    import scena_zgomot
    b, cand = _bucla(monkeypatch, tmp_path)
    sc = b.schimbare[3]
    monkeypatch.setattr(scena_zgomot, "SCENA_DIR", str(tmp_path / "zg"))
    monkeypatch.setattr(ai_track.detect, "_fetch_frame", lambda c, suf="": None)
    monkeypatch.setattr(ai_track.scena_clasa, "clasifica", lambda crop, *a, **k: {
        "eticheta": "ploaie", "incredere": 0.1, "sursa": "vocabular", "yolo": None, "vocab": None})
    monkeypatch.setattr(ai_track.scena_fundal, "aplica", lambda *a: None)
    monkeypatch.setattr(ai_track.detect, "amprenta", lambda: "test")
    emise = []
    b.emit_fn = lambda *a: emise.append(a)
    cadru = np.full((360, 640, 3), 50, np.uint8)
    import time
    for _ in range(3):
        b._scena_clasifica(3, sc, cand, cand.nbox(sc.w, sc.h), cadru, time.time(), None)
    assert len(emise) == 1 and scena_zgomot.numar(3) == {"ploaie": 2}
