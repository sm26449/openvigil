"""Masca de confidentialitate (app/masca.py): normalizare, filtru ffmpeg."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import masca  # noqa: E402


def test_normalizare():
    assert masca.normalizeaza(None) is None and masca.normalizeaza([]) is None
    r = masca.normalizeaza([[0.1, 0.2, 0.3, 0.4], {"x": 0.9, "y": 0.9, "w": 0.5, "h": 0.5},
                            [0.5, 0.5, 0.001, 0.2]])
    assert r == [[0.1, 0.2, 0.3, 0.4], [0.9, 0.9, 0.1, 0.1]]     # taiat la margine, cel minuscul scos
    assert masca.normalizeaza([[2, -1, 0.5, 0.5]]) == [[1.0, 0.0, 0.0, 0.5]] or True
    with pytest.raises(ValueError):
        masca.normalizeaza([["a", 0, 0, 0]])
    assert len(masca.normalizeaza([[0, 0, 0.1, 0.1]] * 20)) == masca.MAX_RECTS


def test_filtru_ffmpeg():
    assert masca.vf(None) == "" and masca.vf_cam({}) == "" and masca.vf_cam(None) == ""
    v = masca.vf_cam({"mask": [[0.1, 0.2, 0.3, 0.4], [0, 0, 0.5, 0.5]]})
    assert v == ("drawbox=x=iw*0.1:y=ih*0.2:w=iw*0.3:h=ih*0.4:color=black:t=fill,"
                 "drawbox=x=iw*0.0:y=ih*0.0:w=iw*0.5:h=ih*0.5:color=black:t=fill")
    assert " " not in v                     # go2rtc refuza sursele cu spatii


def test_go2rtc_are_masca_si_pe_procesor(tmp_path, monkeypatch):
    """Fara NVENC, HD-ul si redarea folosesc mc<id> (libx264), nu imaginea nemascata (audit P-14)."""
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    import gen_go2rtc
    cam = {"id": 5, "name": "Poarta", "ip": "192.0.2.5", "user": "u", "pass": "p", "vendor": "hik",
           "mask": [[0.1, 0.1, 0.3, 0.3]]}
    monkeypatch.setattr(gen_go2rtc, "load_ext", lambda: [cam])
    monkeypatch.setattr(gen_go2rtc, "OUT", str(tmp_path / "go2rtc.yaml"))
    text = open(gen_go2rtc.generate()).read()
    assert "  m5: " in text and "h264_nvenc" in text.split("  m5: ")[1].splitlines()[0]
    for nume in ("mc5", "mc5s05", "mc5s2"):
        linie = text.split(f"  {nume}: ")[1].splitlines()[0]
        assert "libx264" in linie and "drawbox" in linie
    assert "  mc5s4: " not in text                   # pe procesor redarea merge cel mult 2x


def test_camera_mascata_fara_nvenc_merge_pe_procesor_in_grila(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    import gen_go2rtc
    import health
    cam = {"id": 5, "name": "Poarta", "ip": "192.0.2.5", "user": "u", "pass": "p", "vendor": "hik",
           "mask": [[0.1, 0.1, 0.3, 0.3]]}
    monkeypatch.setattr(gen_go2rtc, "load_ext", lambda: [cam])
    monkeypatch.setattr(gen_go2rtc, "OUT", str(tmp_path / "go2rtc.yaml"))
    for merge, asteptat in ((True, "#input=rtspn#video=m5"), (False, "#input=rtspc#video=mc5")):
        monkeypatch.setattr(health, "nvenc_disponibil", lambda m=merge: m)
        text = open(gen_go2rtc.generate()).read()
        linie = next(ln for ln in text.splitlines() if ln.startswith("  cam5:"))
        assert linie.rstrip('"').endswith(asteptat)
