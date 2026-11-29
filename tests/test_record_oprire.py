"""record.opreste_tot: la SIGTERM toate ffmpeg-urile primesc semnalul deodata, iar cele care nu ies
in termen sunt omorate (revizia 5, V-03)."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import record  # noqa: E402


class _R:
    def __init__(self, cmd):
        self.stop_flag = False
        self.proc = subprocess.Popen(cmd)


def test_opreste_tot(monkeypatch):
    blând = _R(["sleep", "30"])
    incapatanat = _R(["sh", "-c", "trap '' TERM; sleep 30"])
    monkeypatch.setattr(record, "recorders", {1: blând, 2: incapatanat})
    import time
    time.sleep(0.2)
    assert record.opreste_tot(timeout=1) == 1
    assert blând.stop_flag and incapatanat.stop_flag
    assert blând.proc.poll() is not None and incapatanat.proc.poll() is not None
