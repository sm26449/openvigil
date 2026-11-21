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
                        lambda crop, *a: {"eticheta": "om", "incredere": 0.9, "sursa": "yolo",
                                          "yolo": None, "vocab": None})
    monkeypatch.setattr(ai_track.scena_fundal, "aplica", lambda *a: None)
    monkeypatch.setattr(ai_track, "_taci_necunoscut", lambda *a: False)
    b._schimbare(3, np.zeros((360, 640, 3), np.uint8), 10.0, model=None)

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
