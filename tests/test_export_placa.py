"""Reluarea exportului pe procesor doar la erorile placii (revizia 4, Q-04; revizia 3, T-08)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
server = pytest.importorskip("server")


@pytest.mark.parametrize("err,placa", [
    ("[vost#0:0/h264_nvenc @ 0x55] Error submitting a packet to the muxer: No space left on device", False),
    ("[in#0 @ 0x1] Error opening input: No such file or directory", False),
    ("Cannot load libcuda.so.1\nDevice creation failed: -542398533.", True),
    ("[h264_nvenc @ 0x2] OpenEncodeSessionEx failed: out of memory (10)", True),
    ("[hevc @ 0x3] Failed setup for format cuda: hwaccel initialisation returned error.", True),
    ("Invalid data found when processing input", False),
])
def test_eroarea_placii(err, placa):
    assert server._eroare_placa(err) is placa


def test_veghea_nvenc_histerezis_regenerare_si_episod_persistent(monkeypatch, tmp_path):
    """Q-11 / T-07 / R-08: o proba picata nu comuta; doua da (si regenereaza go2rtc cu camere mascate);
    a treia deschide alerta, salvata pe disc; revenirea o inchide, si dupa o repornire a web-ului."""
    import escaladare
    import store
    probe = iter([False, False, False, True])
    pasi = {"n": 0}

    def somn(s):
        pasi["n"] += 1
        if pasi["n"] > 4:
            raise SystemExit()
    monkeypatch.setattr(server.time, "sleep", somn)
    monkeypatch.setattr(server, "detect_hwaccel", lambda: next(probe))
    monkeypatch.setattr(server.health, "placa_nvidia", lambda: True)
    monkeypatch.setattr(server, "ROOT", str(tmp_path))
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(server, "load_ext", lambda: [{"id": 5, "mask": [[0.1, 0.1, 0.2, 0.2]]}])
    regenerari, alerte = [], []
    monkeypatch.setattr(server, "reload_streams", lambda: regenerari.append(server.HW))
    monkeypatch.setattr(escaladare, "alerta", lambda tip, text, **k: alerte.append(k.get("rezolvat")))
    monkeypatch.setattr(server, "HW", True)
    with pytest.raises(SystemExit):
        server._veghe_hw()
    assert regenerari == [False, True]                    # jos dupa 2 probe, sus la revenire
    assert alerte == [False, True]                         # deschisa la a 3-a, inchisa la revenire
    assert store.load_json(str(tmp_path / "data" / "video_gpu.json"), {})["alertat"] is False
