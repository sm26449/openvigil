"""Cache-urile din calea /api/incidents (audit UX 2026-11-27 U03): o cerere ajunsese la 50 s.

- indexul pozelor pe zi nu se mai goleste complet cand incidentele acopera peste 8 zile;
- settings.json se reciteste doar cand s-a schimbat pe disc (inainte de 3 ori pe eveniment).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))


def test_indexul_pozelor_tine_minte_mai_multe_zile(monkeypatch, tmp_path):
    import snaps
    zile = [f"2026-11-{z:02d}" for z in range(1, 16)]      # 15 zile, ca triajul real (13)
    for z in zile:
        (tmp_path / z).mkdir()
        (tmp_path / z / "120000_cam1_person.jpg").write_bytes(b"x")
    monkeypatch.setattr(snaps, "SNAP_DIR", str(tmp_path))
    monkeypatch.setattr(snaps, "_index", {})
    listari = []
    real = os.listdir
    monkeypatch.setattr(snaps.os, "listdir", lambda p: (listari.append(p), real(p))[1])
    for _ in range(3):                                      # trei reimprospatari ale listei
        for z in zile:
            assert snaps.cel_mai_apropiat(1, z, 43000, 44000) == "120000_cam1_person.jpg"
    assert len(listari) == len(zile)                        # fiecare zi listata o singura data


def test_indexul_pozelor_scoate_ziua_cea_mai_veche_folosita(monkeypatch, tmp_path):
    import snaps
    monkeypatch.setattr(snaps, "SNAP_DIR", str(tmp_path))
    monkeypatch.setattr(snaps, "_index", {})
    monkeypatch.setattr(snaps, "_INDEX_MAX", 3)
    for z in ("2026-01-01", "2026-01-02", "2026-01-03"):
        snaps._index_zi(z)
    snaps._index_zi("2026-01-01")                           # folosita recent
    snaps._index_zi("2026-01-04")
    assert set(snaps._index) == {"2026-01-03", "2026-01-01", "2026-01-04"}


def test_setarile_se_recitesc_doar_cand_fisierul_se_schimba(monkeypatch, tmp_path):
    import settings
    import store
    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"incident_gap_sec": 111}))
    monkeypatch.setattr(settings, "FILE", str(f))
    monkeypatch.setattr(settings, "_cache", (None, None))
    citiri = []
    real = store.load_json
    monkeypatch.setattr(store, "load_json", lambda p, d=None: (citiri.append(p), real(p, d))[1])
    for _ in range(50):
        assert settings.get("incident_gap_sec") == 111
    assert len(citiri) == 1
    settings.update({"incident_gap_sec": 222})               # scriere atomica = alt inode
    assert settings.get("incident_gap_sec") == 222
    tmp = tmp_path / "alt.json"                               # si o scriere din alt proces
    tmp.write_text(json.dumps({"incident_gap_sec": 333}))
    os.replace(tmp, f)
    assert settings.get("incident_gap_sec") == 333


def test_setarile_modificabile_se_dau_ca_o_copie(monkeypatch, tmp_path):
    """Fisierul parsat e refolosit: cine modifica pe loc o lista primita nu-l strica pentru
    ceilalti (a doua trecere UX, V09)."""
    import settings
    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"notify_labels": ["person"]}))
    monkeypatch.setattr(settings, "FILE", str(f))
    monkeypatch.setattr(settings, "_cache", (None, None))
    settings.get("notify_labels").append("car")
    settings.load()["notify_labels"].append("dog")
    assert settings.get("notify_labels") == ["person"]
