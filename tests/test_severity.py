"""Teste pentru severitatea evenimentelor (app/rules.severity) — logica pura."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import rules  # noqa: E402


def test_fata_falsa_mereu_critic():
    assert rules.severity("fata_falsa", {}, is_night=False) == "critic"
    assert rules.severity("fata_falsa", {}, is_night=True) == "critic"


def test_persoana_necunoscuta_dupa_ora():
    assert rules.severity("persoana_necunoscuta", {}, is_night=True) == "critic"
    assert rules.severity("persoana_necunoscuta", {}, is_night=False) == "atentie"


def test_persoana_cunoscuta_e_info():
    assert rules.severity("persoana", {"nume": "ion"}, is_night=True) == "info"


def test_numar_cunoscut_vs_necunoscut():
    assert rules.severity("numar", {"numar": "B1", "nume": "duba"}, is_night=True) == "info"
    assert rules.severity("numar", {"numar": "B1"}, is_night=True) == "atentie"
    assert rules.severity("numar", {"numar": "B1"}, is_night=False) == "info"


def test_detectiile_brute_sunt_info():
    # din 2026-09-10, si person: prezenta umana e acoperita de EPISOADE (tranzit/
    # zabovire, zi/noapte) si de "intrus" — triajul nu vede acelasi om de doua ori
    assert rules.severity("detectie", {"eticheta": "person"}, is_night=True) == "info"
    assert rules.severity("detectie", {"eticheta": "person"}, is_night=False) == "info"
    assert rules.severity("detectie", {"eticheta": "car"}, is_night=True) == "info"
    assert rules.severity("detectie", {"eticheta": "chicken"}, is_night=True) == "info"


def test_obiect_urmarit_e_info():
    assert rules.severity("obiect", {"eticheta": "person"}, is_night=True) == "info"
    assert rules.severity("obiect", {"eticheta": "car"}, is_night=True) == "info"


def test_alarma_camera_bruta_e_info():
    # alarmele BRUTE ale camerei raman info (semnalul real e evenimentul 'intrus',
    # confirmat de AI); asa incidentele nu se umplu de fals-pozitive de la pomi/vant
    assert rules.severity("alarma_camera", {"tip": "VMD"}, is_night=True) == "info"
    assert rules.severity("alarma_camera", {}, is_night=True) == "info"
    assert rules.severity("alarma_camera", {"tip": "linedetection"}, is_night=True) == "info"
    assert rules.severity("alarma_camera", {"tip": "fielddetection"}, is_night=True) == "info"


def test_intrus_confirmat_urca():
    # intrus CONFIRMAT de AI la perimetru: om noaptea = critic, ziua = atentie
    assert rules.severity("intrus", {"eticheta": "person"}, is_night=True) == "critic"
    assert rules.severity("intrus", {"eticheta": "person"}, is_night=False) == "atentie"
    # vehicul la perimetru -> atentie (indiferent de ora)
    assert rules.severity("intrus", {"eticheta": "car"}, is_night=True) == "atentie"
    assert rules.severity("intrus", {"eticheta": "truck"}, is_night=False) == "atentie"


def test_zgomot_si_camera_cazuta():
    assert rules.severity("zgomot", {}, is_night=False) == "atentie"
    assert rules.severity("camera_offline", {}, is_night=False) == "atentie"
    assert rules.severity("camera_online", {}, is_night=False) == "info"


def test_necunoscut_default_info():
    assert rules.severity("ceva_nou", {}, is_night=True) == "info"


def test_journal_stocheaza_si_filtreaza_severitatea(monkeypatch):
    monkeypatch.setattr(rules, "_is_night", lambda *a: True)
    monkeypatch.setattr(rules, "_mod_acum", lambda: "plecat")
    rules._journal("detectie", 5, {"eticheta": "person"})            # info (episoadele preiau)
    rules._journal("persoana_necunoscuta", 5, {})                    # critic (noapte)
    rules._journal("zgomot", 5, {"motiv": "prag"})                   # atentie
    assert {e["sev"] for e in rules.journal()} == {"info", "critic", "atentie"}
    assert len(rules.journal(min_sev="atentie")) == 2
    assert len(rules.journal(min_sev="critic")) == 1
    assert rules.journal(min_sev="critic")[0]["tip"] == "persoana_necunoscuta"


# ---- 2026-11-16: intunericul vine de la apus/rasarit, nu din orele de noapte ----

def test_schimbarea_de_scena_la_amurg_e_info(monkeypatch):
    """REGRESIE 2026-11-16 17:04–17:09: trecerea pe IR a dat „schimbare de scena” pe trei
    camere, ca incidente, pentru ca „noaptea” incepea la 22:00 din Setari."""
    import vreme
    monkeypatch.setattr(vreme, "locatie", lambda: {"lat": 44.43, "lon": 26.10, "nume": ""})
    monkeypatch.setattr(rules.settings, "get",
                        lambda k: {"night_start": "22:00", "night_end": "06:00"}.get(k))
    amurg = {"tip": "alarma_camera", "subtip": "scenechangedetection", "t": "2026-11-16 17:05:42"}
    zi = dict(amurg, t="2026-11-16 12:00:00")
    zori = dict(amurg, t="2026-11-16 06:50:00")
    assert rules.event_severity(amurg) == "info"
    assert rules.event_severity(zori) == "info"
    assert rules.event_severity(zi) == "atentie"                     # sabotaj ziua: de triat


def test_gravitatea_oamenilor_ramane_pe_orele_din_setari(monkeypatch):
    """Intunericul explica artefactele camerei; cat de grav e un om ramane pe orele de noapte
    din Setari (altfel orice venire acasa la 18:00 devenea „critic”)."""
    import vreme
    monkeypatch.setattr(vreme, "locatie", lambda: {"lat": 44.43, "lon": 26.10, "nume": ""})
    monkeypatch.setattr(rules.settings, "get",
                        lambda k: {"night_start": "22:00", "night_end": "06:00"}.get(k))
    om = {"tip": "persoana_necunoscuta", "t": "2026-11-16 18:00:00"}
    assert rules.event_severity(om) == "atentie"
    assert rules.event_severity(dict(om, t="2026-11-16 23:00:00")) == "critic"


def test_fara_locatie_intunericul_cade_pe_orele_din_setari(monkeypatch):
    import vreme
    monkeypatch.setattr(vreme, "locatie", lambda: None)
    monkeypatch.setattr(rules.settings, "get",
                        lambda k: {"night_start": "22:00", "night_end": "06:00"}.get(k))
    e = {"tip": "alarma_camera", "subtip": "scenechangedetection", "t": "2026-11-16 17:05:00"}
    assert rules.event_severity(e) == "atentie"
    assert rules.event_severity(dict(e, t="2026-11-16 23:05:00")) == "info"


def test_parcarea_pierduta_e_info_si_retroactiv():
    vechi = {"tip": "parcare_sfarsit", "eticheta": "car", "durata_min": 620.1,
             "nota": "pierdut din vedere", "vazut_ultima": "17:10:37", "t": "2026-11-16 17:20:39"}
    assert rules.event_severity(vechi) == "info"
    vazuta = {"tip": "parcare_sfarsit", "eticheta": "car", "durata_min": 49.3, "t": "2026-11-16 13:52:36"}
    assert rules.event_severity(vazuta) == "atentie"


# ---- 2026-11-17: pe „acasa”, omul necunoscut coboara o treapta ----

def test_acasa_omul_necunoscut_coboara_o_treapta():
    om = [("episod", {"durata_sec": 90, "comportament": "a zăbovit pe loc"}),
          ("persoana_necunoscuta", {}), ("intrus", {"eticheta": "person"})]
    for tip, d in om:
        assert rules.severity(tip, d, is_night=True, mod="acasa") == "atentie"
        assert rules.severity(tip, d, is_night=False, mod="acasa") == "info"
        for alt in ("plecat", "noapte", None):                    # restul: gravitate intreaga
            assert rules.severity(tip, d, is_night=True, mod=alt) == "critic"


def test_acasa_nu_atinge_ce_nu_e_om():
    assert rules.severity("intrus", {"eticheta": "car"}, is_night=True, mod="acasa") == "atentie"
    assert rules.severity("cadere", {}, is_night=False, mod="acasa") == "critic"
    assert rules.severity("fata_falsa", {}, is_night=False, mod="acasa") == "critic"
    assert rules.severity("camera_offline", {}, is_night=False, mod="acasa") == "atentie"


def test_modul_se_scrie_in_eveniment_si_conteaza_retroactiv(monkeypatch):
    monkeypatch.setattr(rules, "_is_night", lambda *a: True)
    monkeypatch.setattr(rules, "_mod_acum", lambda: "acasa")
    rules._journal("persoana_necunoscuta", 5, {})
    e = rules.journal()[0]
    assert e["mod"] == "acasa" and e["sev"] == "atentie"
    assert rules.event_severity(e) == "atentie"
    assert rules.event_severity(dict(e, mod="plecat")) == "critic"   # modul de ATUNCI, nu de acum


def test_eveniment_vechi_fara_mod_ia_modul_activ_atunci(monkeypatch):
    import mod
    monkeypatch.setattr(rules, "_is_night", lambda *a: True)
    monkeypatch.setattr(mod, "get", lambda: {"mod": "acasa", "de_cand": 1000.0})
    e = {"tip": "persoana_necunoscuta", "t": "2026-11-10 22:30:00"}
    assert rules.event_severity(dict(e, ts=2000.0)) == "atentie"      # acasa era deja activ
    assert rules.event_severity(dict(e, ts=500.0)) == "critic"        # dinainte: necunoscut
