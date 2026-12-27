"""Modul demo: camere sintetice (vendor „demo”) — filme desenate sau surse lavfi, fara actiuni, fara retea."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import drivers  # noqa: E402

CAM = {"id": 7, "vendor": "demo", "demo": "smptebars", "ip": "demo-smptebars", "user": "", "pass": "", "name": "Garaj (demo)"}


def test_sursele_sunt_sintetice_si_diferite_pe_marime():
    assert drivers.rtsp_main(CAM) == "ffmpeg:virtual?video=smptebars&size=1280x720&rate=15#video=h264"
    assert drivers.rtsp_sub(CAM).startswith("ffmpeg:virtual?video=smptebars&size=640x360")
    # tipar necunoscut -> cel implicit, nu o comanda arbitrara catre ffmpeg
    assert "video=testsrc2&" in drivers.rtsp_main({**CAM, "demo": "; rm -rf /"})


def test_filmele_casei_exista_si_au_doua_marimi():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    import gen_go2rtc
    for film in drivers.DEMO_FILME:
        cam = {**CAM, "demo": film}
        cale = os.path.join(drivers.DEMO_DIR, film + ".mp4")
        assert os.path.getsize(cale) > 100_000                       # filmul e livrat cu aplicatia
        assert drivers.rtsp_main(cam) == f"ffmpeg:{cale}#input=demo#video=copy"
        assert drivers.rtsp_sub(cam) == f"ffmpeg:{cale}#input=demo#video=h264#width=640"
    with open(gen_go2rtc.__file__, encoding="utf-8") as f:            # sablonul cerut de #input=demo
        assert 'demo: "-re -stream_loop -1 -i {input}"' in f.read()


def test_fara_retea_si_fara_actiuni():
    assert drivers.ping(CAM) is True
    assert drivers.snapshot(CAM) is None
    assert drivers.device_info(CAM)["model"] == "Demo"
    assert drivers.are_evenimente(CAM) is False
    f = drivers.probe_features(CAM)
    assert not any(v for k, v in f.items() if k not in ("sounds", "smart", "io_out"))
    with pytest.raises(drivers.Nesuportat):
        drivers.ptz_move(CAM, pan=1)
    with pytest.raises(drivers.Nesuportat):
        drivers.trigger_siren(CAM)


def test_vendorul_demo_e_cunoscut():
    assert "demo" in drivers.VENDORI and drivers.vendor(CAM) == "demo"
