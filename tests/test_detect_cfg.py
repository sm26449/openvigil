"""detect.load_cfg se reciteste doar cand fisierul se schimba (bucla de urmarire il cere pentru
fiecare camera la fiecare tura), iar apelantul nu poate strica cache-ul."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import detect  # noqa: E402


def test_cache_pe_mtime(monkeypatch, tmp_path):
    f = tmp_path / "detect.json"
    f.write_text(json.dumps({"3": {"on": True}, "4": True}))
    monkeypatch.setattr(detect, "CFG_FILE", str(f))
    monkeypatch.setattr(detect, "_cfg_cache", {"cheie": None, "cfg": {}})
    citiri = []
    real = open

    def numara(p, *a, **k):
        if str(p) == str(f):
            citiri.append(1)
        return real(p, *a, **k)
    monkeypatch.setattr("builtins.open", numara)
    assert detect.cam_cfg(3) == {"on": True} and detect.cam_cfg(4) == {"on": True, "auto_siren": False}
    detect.load_cfg()["3"]["on"] = False                  # copia apelantului
    assert detect.cam_cfg(3)["on"] is True and len(citiri) == 1
    f.write_text(json.dumps({"3": {"on": False, "x": 1}}))
    os.utime(f, ns=(1, 2))
    assert detect.cam_cfg(3) == {"on": False, "x": 1} and len(citiri) == 2
    f.unlink()
    assert detect.load_cfg() == {}
