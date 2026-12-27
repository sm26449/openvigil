"""render_clip taie la secunda ceruta si filigranul nu minte: cu cadre complete rare, lista concat aduce
si cadrele dinaintea inceputului (pts negativ), pe care ffmpeg le muta la 0 daca nu e oprit."""
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import masca  # noqa: E402
import server  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="fara ffmpeg")


def _luma(f, frame):
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vf", f"select=eq(n\\,{frame}),scale=1:1,format=gray",
                          "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True).stdout
    return out[0]


@pytest.fixture
def sursa(tmp_path, monkeypatch):
    """30 s la 10 cadre/s, un singur cadru complet (la 0), sunet; negru pana la secunda 20, apoi alb."""
    seg, lst = tmp_path / "seg.mp4", tmp_path / "l.txt"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=320x240:r=10:d=30",
                    "-f", "lavfi", "-i", "sine=d=30", "-vf", "drawbox=c=white:t=fill:enable='gte(t,20)'",
                    "-c:v", "libx264", "-g", "1000", "-sc_threshold", "0", "-bf", "0", "-pix_fmt", "yuv420p", "-c:a", "aac", str(seg)], check=True)
    lst.write_text(f"file '{seg}'\ninpoint 20.00\noutpoint 25.00\n")
    monkeypatch.setattr(server.record, "build_playlist", lambda *a: str(lst))
    monkeypatch.setattr(server.record, "has_recordings", lambda ch: True)
    monkeypatch.setattr(server.record, "goluri", lambda *a: [])
    monkeypatch.setattr(server.record, "video_codec", lambda ch: "h264")
    monkeypatch.setattr(server, "nvr_history_cam", lambda ch: None)
    monkeypatch.setattr(server, "_cam_entry", lambda ch: {})
    monkeypatch.setattr(masca, "vf_cam", lambda c: None)
    monkeypatch.setattr(server, "HW", False)
    return tmp_path


@pytest.mark.parametrize("cum", [{"exact": True}, {"wm": True}])
def test_incepe_exact_la_secunda_ceruta(sursa, monkeypatch, cum):
    # filigranul inlocuit cu ceva vizibil dupa pts: patrat negru cat timp ora ar fi inainte de start
    monkeypatch.setattr(server, "_watermark_vf", lambda ch, t0: "drawbox=c=black:t=fill:enable='gte(t,4)'")
    out = str(sursa / "out.mp4")
    ok, err = server.render_clip(1, "20260101T100020Z", "20260101T100025Z", out, **cum)
    assert ok, err
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                             capture_output=True, text=True).stdout)
    assert 4.8 <= d <= 5.3                       # nu 25: fara cele 20 s de dinainte
    assert _luma(out, 0) > 200                   # primul cadru e chiar cel cerut
    if cum.get("wm"):
        assert _luma(out, 35) > 200 and _luma(out, 45) < 50     # timpul filigranului porneste la 0
