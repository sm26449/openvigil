"""Lucrul greu in fundal (app/prioritate.py): plafonul de fire si prefixul nice/ionice."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import prioritate  # noqa: E402


def test_fire_plafon(monkeypatch):
    monkeypatch.delenv("OPENVIGIL_JOB_FIRE", raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: 56)
    assert prioritate.fire() == 4
    monkeypatch.setattr(os, "cpu_count", lambda: 2)
    assert prioritate.fire() == 2
    monkeypatch.setenv("OPENVIGIL_JOB_FIRE", "3")
    assert prioritate.fire() == 3


def test_ffmpeg_fire_pe_intrari_si_iesire(monkeypatch):
    monkeypatch.setenv("OPENVIGIL_JOB_FIRE", "3")
    monkeypatch.setattr(prioritate, "prefix", lambda: ["nice", "-n", "10"])
    cmd = ["ffmpeg", "-y", "-hwaccel", "cuda", "-f", "concat", "-i", "a.txt", "-i", "b.mp4", "-c:v", "libx264", "out.mp4"]
    out = prioritate.ffmpeg(cmd)
    assert out[:3] == ["nice", "-n", "10"] and out[3] == "ffmpeg"
    assert out[4:6] == ["-filter_threads", "3"]
    assert out[-3:] == ["-threads", "3", "out.mp4"]
    for i, a in enumerate(out):
        if a == "-i":
            assert out[i - 2:i] == ["-threads", "3"]
    assert cmd[0] == "ffmpeg" and len(cmd) == 13          # nu modifica pe loc
    assert prioritate.ffmpeg(["rsync", "a", "b"]) == ["rsync", "a", "b"]
