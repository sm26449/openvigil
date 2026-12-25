"""Harta redarii: timpul materialului concatenat fata de ora reala, si zilele la granita."""
import time

import record


def _segmente(monkeypatch, *start):
    monkeypatch.setattr(record, "_files", lambda ch: [(t, f"/x/{t}.mp4", f"{t}.mp4") for t in start])


def test_continuu_o_singura_bucata(monkeypatch):
    _segmente(monkeypatch, 1000, 1300, 1600)
    assert record.harta_redare(1, 1100) == [(0.0, 1100)]


def test_golul_e_sarit_dar_ora_ramane(monkeypatch):
    # segmentul dinaintea golului a fost taiat la 120 s; urmatorul incepe la 2000
    _segmente(monkeypatch, 1000, 1300, 2000)
    monkeypatch.setattr(record, "_durata", lambda p: 120.0 if "1300" in p else 300.0)
    assert record.harta_redare(1, 1000) == [(0.0, 1000), (420.0, 2000)]


def test_inceputul_in_gol_da_primul_moment_disponibil(monkeypatch):
    _segmente(monkeypatch, 1000, 2000)
    monkeypatch.setattr(record, "_durata", lambda p: 300.0)
    assert record.harta_redare(1, 1700) == [(0.0, 2000)]
    assert record.harta_redare(1, 5000) == []


def test_segmentul_peste_miezul_noptii_apare_in_ambele_zile(monkeypatch):
    miez = time.mktime((2026, 12, 20, 0, 0, 0, 0, 0, -1))
    _segmente(monkeypatch, miez - 120)
    ieri, azi = record.list_segments(1, "2026-12-19"), record.list_segments(1, "2026-12-20")
    assert len(ieri) == 1 and len(azi) == 1
    assert "T23:58:00" in ieri[0]["start"] and "T00:00:00" in azi[0]["start"] and "T00:03:00" in azi[0]["end"]


def test_zi_invalida(monkeypatch):
    _segmente(monkeypatch, 1000)
    assert record.list_segments(1, "2026-13-45") == []


def test_codecul_se_reciteste_la_segment_nou(monkeypatch):
    class R:
        def __init__(self, o):
            self.stdout = o
    record._codec_cache.clear()
    codec = {"/x/1000.mp4": "h264", "/x/1300.mp4": "", "/x/1600.mp4": "hevc"}
    monkeypatch.setattr(record.subprocess, "run", lambda cmd, **k: R(codec[cmd[-1]]))
    _segmente(monkeypatch, 1000)
    assert record.video_codec(9) == "h264"
    _segmente(monkeypatch, 1000, 1300)        # cel nou inca se scrie
    assert record.video_codec(9) == "h264"
    _segmente(monkeypatch, 1000, 1300, 1600)
    assert record.video_codec(9) == "hevc"


def test_segmentele_taiate_la_cadru_cheie_nu_sunt_goluri(monkeypatch):
    # lungimi reale 295/309/291 s: continuu, fara nicio masurare cu ffprobe
    _segmente(monkeypatch, 1000, 1295, 1604, 1895)
    monkeypatch.setattr(record, "_durata", lambda p: (_ for _ in ()).throw(AssertionError("nu se masoara")))
    assert record.harta_redare(1, 1100) == [(0.0, 1100)]


def test_dupa_miezul_noptii_ora_continua():
    seara = time.mktime((2026, 12, 25, 23, 50, 0, 0, 0, -1))
    assert record.secunda_zilei(seara, seara) == 85800
    assert record.secunda_zilei(seara + 1200, seara) == 86400 + 600
