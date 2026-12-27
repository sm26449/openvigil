"""Sanatatea gazdei (app/gazda.py): citirea din /sys si /proc false, regulile de alerta."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import gazda  # noqa: E402


def _scrie(cale, text):
    os.makedirs(os.path.dirname(cale), exist_ok=True)
    with open(cale, "w") as f:
        f.write(text)


def _sys_fals(r, ce=1234, ue=0):
    mc = os.path.join(r, "devices/system/edac/mc/mc2")
    _scrie(os.path.join(mc, "ce_count"), str(ce))
    _scrie(os.path.join(mc, "ue_count"), str(ue))
    _scrie(os.path.join(mc, "dimm1/dimm_ce_count"), str(ce))
    _scrie(os.path.join(mc, "dimm1/dimm_ue_count"), str(ue))
    _scrie(os.path.join(mc, "dimm1/dimm_label"), "CPU1_DIMM_A1")
    _scrie(os.path.join(mc, "dimm0/dimm_ce_count"), "0")
    h = os.path.join(r, "class/hwmon/hwmon2")
    _scrie(os.path.join(h, "name"), "coretemp")
    _scrie(os.path.join(h, "temp1_input"), "41000")
    _scrie(os.path.join(h, "temp2_input"), "58000")
    _scrie(os.path.join(h, "temp1_crit"), "100000")
    _scrie(os.path.join(r, "class/hwmon/hwmon0/name"), "acpitz")      # necunoscut: sarit
    _scrie(os.path.join(r, "class/hwmon/hwmon0/temp1_input"), "27000")


def test_citirea(tmp_path):
    r = str(tmp_path / "sys")
    _sys_fals(r)
    p = str(tmp_path / "proc")
    _scrie(os.path.join(p, "meminfo"), "MemTotal: 1 kB\nHardwareCorrupted:   50080 kB\n")
    e = gazda.ecc(r)
    assert e == {"ce": 1234, "ue": 0, "module": [{"eticheta": "CPU1_DIMM_A1", "ce": 1234, "ue": 0}]}
    assert gazda.memorie_scoasa_kb(p) == 50080
    assert gazda.temperaturi(r) == [{"senzor": "coretemp-hwmon2", "fel": "cpu", "c": 58.0, "prag": 95.0}]
    assert gazda.ecc(str(tmp_path / "gol")) is None and gazda.memorie_scoasa_kb(str(tmp_path / "gol")) is None


def test_memoria_se_anunta_la_crestere_cel_mult_o_data_pe_zi():
    ant, t0 = {}, 1_000_000.0
    s = {"ecc": {"ce": 0, "ue": 0, "module": []}, "memorie_scoasa_kb": 50 * 1024}
    assert [a["cheie"] for a in gazda.verifica(s, ant, t0)] == ["memorie-scoasa"]
    s["memorie_scoasa_kb"] = 80 * 1024
    assert gazda.verifica(s, ant, t0 + 3600) == []                       # aceeasi zi: tace
    a = gazda.verifica(s, ant, t0 + 25 * 3600)
    assert [x["cheie"] for x in a] == ["memorie-scoasa"] and "80 MB" in a[0]["text"]
    assert gazda.verifica(s, ant, t0 + 50 * 3600) == []                  # n-a mai crescut


def test_erorile_corectate_pe_zi_si_resetarea_contorului():
    ant, t0 = {}, 1_000_000.0
    mk = lambda ce: {"ecc": {"ce": ce, "ue": 0, "module": [{"eticheta": "DIMM1", "ce": ce, "ue": 0}]}}
    assert gazda.verifica(mk(10), ant, t0) == []
    a = gazda.verifica(mk(10 + gazda.CE_PE_ZI), ant, t0 + 3600)
    assert [x["cheie"] for x in a] == ["ecc-ce"] and "DIMM1" in a[0]["text"] and "60 minute" in a[0]["text"]
    assert gazda.verifica(mk(5), ant, t0 + 7200) == []                   # contor resetat: fara alerta falsa


def test_eroarea_necorectabila_e_critica():
    ant = {}
    a = gazda.verifica({"ecc": {"ce": 0, "ue": 1, "module": [{"eticheta": "DIMM1", "ce": 0, "ue": 1}]}}, ant, 1.0)
    assert a[0]["cheie"] == "ecc-ue" and a[0]["critic"]
    assert gazda.verifica({"ecc": {"ce": 0, "ue": 1, "module": []}}, ant, 2.0) == []


def test_temperatura_episod_si_revenire():
    ant = {}
    cald = {"temperaturi": [{"senzor": "gpu0", "fel": "gpu", "c": 90.0, "prag": 87}]}
    rece = {"temperaturi": [{"senzor": "gpu0", "fel": "gpu", "c": 70.0, "prag": 87}]}
    rez = [gazda.verifica(cald, ant, i) for i in range(gazda.VERIFICARI_LA_RAND)]
    assert [a for r in rez for a in r][0]["episod"] == "temp-gpu0"
    assert sum(len(r) for r in rez) == 1
    rez = [gazda.verifica(rece, ant, 100 + i) for i in range(gazda.VERIFICARI_LA_RAND)]
    assert [a["rezolvat"] for r in rez for a in r] == [True]


def test_smart_anunta_fiecare_inrautatire(tmp_path):
    f = tmp_path / "smart.json"
    f.write_text(json.dumps({"la": 1000.0, "discuri": [{"disc": "/dev/sg1", "ok": True, "realocate": 0}]}))
    ant = {}
    s = {"smart": gazda.smart(str(f), acum=1000.0)}
    assert gazda.verifica(s, ant, 1000.0) == []
    s["smart"]["discuri"][0]["realocate"] = 8
    a = gazda.verifica(s, ant, 2000.0)
    assert len(a) == 1 and "0 → 8" in a[0]["text"] and not a[0]["critic"]
    s["smart"]["discuri"][0]["ok"] = False
    assert gazda.verifica(s, ant, 3000.0)[0]["critic"]
    assert gazda.smart(str(f), acum=1000.0 + gazda.SMART_VECHI_S + 1)["vechi"]


def test_copia_veche_deschide_si_inchide_episodul():
    ant = {}
    a = gazda.verifica({}, ant, 100_000.0, backup_ok_la=100_000.0 - gazda.BACKUP_VECHI_S - 60)
    assert a[0]["cheie"] == "backup-vechi" and a[0]["episod"] == "backup-vechi"
    assert gazda.verifica({}, ant, 100_100.0, backup_ok_la=100_000.0 - gazda.BACKUP_VECHI_S - 60) == []
    a = gazda.verifica({}, ant, 100_200.0, backup_ok_la=100_150.0)
    assert a[0]["rezolvat"]


def test_nicio_copie_dupa_termen_si_directorul_lipsa():
    """O instalare fara nicio copie nu anunta din prima zi, dar nici nu tace la nesfarsit."""
    ant = {}
    assert gazda.verifica({}, ant, 1000.0, None, dir_ok=True) == []
    tarziu = 1000.0 + gazda.BACKUP_VECHI_S + 60
    a = gazda.verifica({}, ant, tarziu, None, dir_ok=True)
    assert len(a) == 1 and a[0]["cheie"] == "backup-vechi"
    assert gazda.verifica({}, ant, tarziu + 60, None, dir_ok=True) == []
    a = gazda.verifica({}, ant, tarziu + 120, tarziu + 100, dir_ok=True)
    assert a[0]["rezolvat"] and "fara_copie_de_la" not in ant
    ant = {}
    n = [len(gazda.verifica({}, ant, 1000.0 + i, 990.0, dir_ok=False)) for i in range(gazda.VERIFICARI_LA_RAND + 2)]
    assert sum(n) == 1 and n[0] == 0


def test_starile_copiei():
    v = gazda.BACKUP_VECHI_S
    assert gazda.stare_copie(v * 3, v * 3 - 10, True, None) == "ok"
    assert gazda.stare_copie(v * 3, 10, True, None) == "veche"
    assert gazda.stare_copie(v * 3, None, True, None) == "prima_neprogramata"
    assert gazda.stare_copie(v * 3, None, True, 10) == "fara_copie"
    assert gazda.stare_copie(v * 3, v * 3 - 10, False, None) == "director_indisponibil"
