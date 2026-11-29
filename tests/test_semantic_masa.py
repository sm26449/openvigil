"""Paza la stergerea in masa din reconcilierea semantica (revizia 5, V-01): un director din care
lipsesc aproape toate pozele (mai multe decat sunt, >= PRAG) nu-si pierde vectorii — nici cand
directorul exista deja (decupajele scenei il creeaza la prima detectie noua)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
semantic = pytest.importorskip("semantic")


def _ruleaza(monkeypatch, tmp_path, prezente, lipsa, forteaza=False):
    import semantic_store
    d = tmp_path / "scena" / "7"
    d.mkdir(parents=True)
    metas = []
    for i in range(prezente + lipsa):
        fn = f"{i:05d}.jpg"
        if i < prezente:
            (d / fn).write_bytes(b"x")
        metas.append({"cam": 7, "fn": fn, "sursa": "scena", "label": "x"})
    sterse = []
    monkeypatch.setattr(semantic, "SNAP_DIR", str(tmp_path / "snapshots"))
    monkeypatch.setattr(semantic, "SCENA_DIR", str(tmp_path / "scena"))
    monkeypatch.setattr(semantic, "_scene_assets", lambda since=None: [])
    monkeypatch.setattr(semantic, "_feedback", lambda: {})
    monkeypatch.setattr(semantic, "_current_meta", lambda m, fb: m)
    monkeypatch.setattr(semantic, "remove_asset", lambda day, m: sterse.append(m["fn"]))
    monkeypatch.setattr(semantic_store, "control", lambda: {"backend": "postgres", "mirror": False})
    monkeypatch.setattr(semantic_store, "metadata", lambda day=None: [("2099-01-01", len(metas))] if day is None else metas)
    monkeypatch.setattr(semantic_store, "task_records", lambda day: [])
    monkeypatch.setattr(semantic.search_time, "bounds", lambda keep: (0, 0))
    semantic._reconcile_persistent(forteaza=forteaza)
    return sterse


def test_director_gol_creat_de_o_detectie_noua_nu_sterge_vectorii(monkeypatch, tmp_path):
    assert _ruleaza(monkeypatch, tmp_path, prezente=1, lipsa=300) == []
    assert any(n == 300 for n in semantic.reconcilieri["amanate"].values())


def test_cateva_poze_sterse_dintr_un_director_plin_se_curata(monkeypatch, tmp_path):
    assert len(_ruleaza(monkeypatch, tmp_path, prezente=400, lipsa=5)) == 5


def test_forteaza_sterge_si_ce_era_amanat(monkeypatch, tmp_path):
    assert len(_ruleaza(monkeypatch, tmp_path, prezente=1, lipsa=300, forteaza=True)) == 300
