"""Verificarea dinaintea exportului: goluri cu durate reale, bucati continue, segmentul-sursa al fiecarei secunde."""
import json
import os
import types
import zipfile

import pytest

import lant
import probe
import record
import verificare_export as ve

T0 = 1_790_000_100


@pytest.fixture
def seg(monkeypatch):
    """Segmente la T0, +300, gol, +900; al doilea s-a oprit dupa 100 s."""
    fis = [(T0 + d, f"/x/{d}.mp4", f"{d}.mp4") for d in (0, 300, 900, 1200)]
    monkeypatch.setattr(record, "_files", lambda cam, arhiva=True: fis)
    monkeypatch.setattr(record, "_durata", lambda p: 100.0 if p == "/x/300.mp4" else 300.0)
    monkeypatch.setattr(record.time, "time", lambda: T0 + 100_000)
    monkeypatch.setattr(lant, "lista", lambda cam, since=None, until=None: [
        {"nume": "0.mp4", "recodat": None, "arhivat": None, "sha256": "a", "sha256_orig": None},
        {"nume": "900.mp4", "recodat": 5.0, "arhivat": 6.0, "sha256": "nou", "sha256_orig": "orig"}])
    monkeypatch.setattr(probe, "active_ranges", lambda: {1: [(T0, T0 + 2000)]})
    return fis


def test_golul_din_mijlocul_unui_segment_se_vede(seg):
    # nominal, segmentul al doilea ar acoperi pana la +600: golul adevarat incepe la +400
    assert record.goluri(1, T0, T0 + 1200) == [(T0 + 400, T0 + 900)]


def test_segmentul_oprit_inainte_de_inceput_nu_intra_in_lista(seg, tmp_path, monkeypatch):
    monkeypatch.setattr(record, "TMP_DIR", str(tmp_path))
    assert record.build_playlist(1, T0 + 450, T0 + 550) is None
    with open(record.build_playlist(1, T0 + 450, T0 + 1000)) as f:
        text = f.read()
    assert "/x/300.mp4" not in text and "/x/900.mp4" in text and "inpoint" not in text and "outpoint 100.00" in text


def test_analiza_bucati_si_sursa_fiecarei_secunde(seg):
    r = ve.analiza(1, T0 + 50, T0 + 1000)
    assert [(b["secunde"]) for b in r["bucati"]] == [350, 100]
    assert r["goluri"][0]["secunde"] == 500 and r["secunde"] == 950 and r["secunde_material"] == 450
    assert r["protejat"] is True
    s = r["segmente"]
    assert [(x["nume"], x["secunda_in_clip"], x["stare"]) for x in s] == [
        ("0.mp4", 0.0, "amprentat"), ("300.mp4", 250.0, "fara_amprenta"), ("900.mp4", 350.0, "recodat")]
    assert s[2]["sha256"] == "orig" and s[2]["arhivat"]


def test_fara_material(monkeypatch, seg):
    r = ve.analiza(1, T0 - 5000, T0 - 4900)
    assert r["bucati"] == [] and r["segmente"] == [] and r["secunde_material"] == 0 and len(r["goluri"]) == 1


def test_baza_cazuta_nu_inseamna_in_regula(seg, monkeypatch):
    def pica(*a, **k):
        raise RuntimeError("baza oprita")
    monkeypatch.setattr(lant, "lista", pica)
    monkeypatch.setattr(probe, "active_ranges", pica)
    r = ve.analiza(1, T0, T0 + 200)
    assert r["protejat"] is None and {x["stare"] for x in r["segmente"]} == {"necunoscut"}


def test_segmentul_recent_isi_asteapta_amprenta(monkeypatch, seg):
    monkeypatch.setattr(record.time, "time", lambda: T0 + 1260)
    r = ve.analiza(1, T0 + 1210, T0 + 1250)
    assert r["goluri"] == [] and r["segmente"][0]["stare"] == "asteapta"


@pytest.mark.parametrize("bucati,clipuri,partial", [(True, 2, False), (False, 0, None)])
def test_dosarul_pe_bucati_continue(seg, tmp_path, monkeypatch, bucati, clipuri, partial):
    import jobs
    import routes_incidents as ri
    p = {"id": "p1", "cam": 1, "start": ve.compact(T0), "end": ve.compact(T0 + 1100), "nota": "n"}
    monkeypatch.setattr(ri.cases_mod, "get", lambda cid: {"id": cid, "titlu": "Caz", "descriere": "", "creat": "", "creat_de": "", "probe": [p]})
    monkeypatch.setattr(ri, "ROOT", str(tmp_path))
    monkeypatch.setattr(ri, "get_cameras", lambda: [{"id": 1, "name": "Poarta"}])
    monkeypatch.setattr(ri, "nvr_history_cam", lambda c: None)
    monkeypatch.setattr(ri.audit, "log", lambda *a, **k: None)

    def render(ch, start, end, out, wm=False, job=None):
        if record.goluri(ch, ri._ts(start), ri._ts(end)):
            return False, "gol"
        with open(out, "wb") as f:
            f.write(b"clip")
        return True, None
    monkeypatch.setattr(ri, "render_clip", render)
    job = types.SimpleNamespace(id="j", parametri={"cid": "c", "vis": None, "bucati": bucati}, creat_de="x", anulat=False,
                                progres=lambda *a: None, cale=lambda ext: str(tmp_path / ("d." + ext)), fisier=lambda *a: None)
    if not clipuri:
        with pytest.raises(jobs.JobError):
            ri._job_dosar(job)
        return
    r = ri._job_dosar(job)
    assert r["probe"] == 1 and r["partial"] is partial
    with zipfile.ZipFile(os.path.join(tmp_path, "d.zip")) as z:
        man = json.loads(z.read("manifest.json"))
        assert len(z.namelist()) == clipuri + 1
    a, b = man["probe"]
    assert a["fisier"].endswith("_1.mp4") and b["interval_cerut"]["start"] == p["start"] and b["din_bucati"] == 2
    assert [s["nume"] for s in a["segmente_sursa"]] == ["0.mp4", "300.mp4"]
