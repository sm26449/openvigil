"""Metricile Prometheus (app/metrici_prom.py): formatul textului, maparea datelor, jetonul."""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import metrici_prom as M  # noqa: E402

LINIE = re.compile(r'^openvigil_[a-z0-9_]+(\{([a-z_]+="([^"\\]|\\.)*",?)*\})? (-?[0-9.e+]+|NaN|[+-]Inf)$')


def _probe():
    return M.din_stare(
        sistem={"cpu": 12.5, "cores": 12, "load": [3.2, 2, 1], "ram_used_gb": 8, "ram_total_gb": 32,
                "disk_free_gb": 100, "disk_total_gb": 1000, "rec_gb": 500, "uptime_h": 2,
                "inregistrari_blocate": None},
        camere=[{"id": 1, "name": 'Curte "fata"', "rec": True, "age": 12, "online": True},
                {"id": 2, "name": "Poarta", "rec": False, "age": None, "online": None}],
        urmarire={"tura_s": 0.4, "fara_cadre": [2], "cititoare_lente": ["1"], "emit_coada": 0, "urmarite": 5},
        metrici_ai={"face": {"apeluri": 10, "pe_min": 0.5, "ms_mediu": 120}, "detect_cadre": {"inferate": 3}},
        video_gpu=True,
        gazda={"ecc": {"ce": 7, "ue": 0}, "memorie_scoasa_kb": 2048,
               "temperaturi": [{"senzor": "gpu0", "fel": "gpu", "c": 61.0, "prag": 87, "mem_mb": 1024,
                                "mem_total_mb": 16384}],
               "smart": {"la": 900.0, "discuri": [{"disc": "/dev/sg1", "model": "X", "ok": True, "realocate": 0,
                                                    "necorectabile": None, "temp": 33}]}},
        backup={"in_curs": None, "ultima_la": 500.0, "octeti": 123}, versiune="9.9.9", acum=1000.0)


def test_textul_e_valid_si_fiecare_metrica_are_help_si_type():
    txt = M.text(_probe())
    nume_vazute = []
    for ln in txt.strip().splitlines():
        if ln.startswith("# HELP "):
            nume_vazute.append(ln.split()[2])
        elif ln.startswith("# TYPE "):
            assert ln.split()[2] == nume_vazute[-1]
        else:
            assert LINIE.match(ln), ln
    assert len(nume_vazute) == len(set(nume_vazute))


def test_valori_si_etichete():
    txt = M.text(_probe())
    assert 'openvigil_info{version="9.9.9"} 1' in txt
    assert 'openvigil_camera_online{cam="1",name="Curte \\"fata\\""} 1' in txt
    assert 'openvigil_camera_online{cam="2"' not in txt                 # necunoscut: lipsa, nu 0
    assert 'openvigil_camera_no_frames{cam="2",name="Poarta"} 1' in txt
    assert 'openvigil_camera_reader_slow{cam="1",name="Curte \\"fata\\""} 1' in txt
    assert 'openvigil_model_latency_seconds{model="face"} 0.12' in txt
    assert 'model="detect_cadre"' not in txt                            # nu e un model cu apeluri
    assert "openvigil_memory_total_bytes 34359738368" in txt
    assert 'openvigil_gpu_memory_used_bytes{gpu="gpu0"} 1073741824' in txt
    assert "openvigil_host_memory_retired_bytes 2097152" in txt
    assert 'openvigil_host_disk_uncorrectable' not in txt               # None peste tot
    assert "openvigil_host_smart_report_age_seconds 100" in txt
    assert "openvigil_backup_last_success_timestamp_seconds 500" in txt
    assert "openvigil_backup_running 0" in txt
    assert "openvigil_recording_blocked 0" in txt


def test_ai_cazut():
    p = M.din_stare({}, [{"id": 1, "name": "a", "rec": True, "age": 1, "online": True}], None, None,
                    None, None, None, "x", 0)
    txt = M.text(p)
    assert "openvigil_ai_up 0" in txt and "camera_no_frames" not in txt and "tracking_turn" not in txt


def test_jetonul():
    assert not M.jeton_ok("abc", "")                    # oprit
    assert not M.jeton_ok("", "abc")
    assert not M.jeton_ok("abd", "abc")
    assert M.jeton_ok("abc", "abc")
    assert M.jeton_din_cerere({"Authorization": "Bearer  abc "}) == "abc"
    assert M.jeton_din_cerere({"X-Token": "abc"}) == "abc"
