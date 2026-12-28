"""Registrul de stationare (episoade E1): parcarea e o stare cu doua tranzitii.

Masina care sta pe loc STATIONAR_MIN devine parcare (un eveniment), nu re-alerteaza
cat sta, si emite plecarea cu durata. Track-ID-urile ByteTrack se schimba — aceeasi
parcare se ADOPTA prin suprapunere, fara evenimente duplicate.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import stationar  # noqa: E402
import track  # noqa: E402

BOX = (0.40, 0.40, 0.10, 0.08)          # box normalizat: masina "parcata"
CX, CY = 450.0, 280.0                    # centrul in pixeli (doar bookkeeping)


@pytest.fixture
def curat(monkeypatch, tmp_path):
    """Registru gol, persistat in tmp, cu evenimentele capturate."""
    emise = []
    import hooks
    monkeypatch.setattr(hooks, "emit",
                        lambda tip, cam=None, **d: emise.append((tip, cam, d)))
    monkeypatch.setattr(stationar, "FILE", str(tmp_path / "stationar.json"))
    monkeypatch.setattr(stationar, "_reg", {})
    monkeypatch.setattr(stationar, "_pierdute", {})
    monkeypatch.setattr(stationar, "_bind", {})
    monkeypatch.setattr(stationar, "_repetate", {})
    monkeypatch.setattr(stationar, "_loaded", True)
    monkeypatch.setattr(stationar, "_tick_last", 0.0)
    return emise


def _tracker():
    t = track.Tracker.__new__(track.Tracker)
    t.cam_id = 7
    t.tracks = {}
    return t


def _sta(tr, tid, now, box=BOX):
    tr.update([(tid, "car", CX, CY, box)], now)


def test_parcarea_incepe_dupa_stationar_min(curat):
    tr = _tracker()
    _sta(tr, 1, 1000.0)
    _sta(tr, 1, 1000.0 + stationar.STATIONAR_MIN - 1)
    assert curat == []                                    # inca nu e parcare
    _sta(tr, 1, 1000.0 + stationar.STATIONAR_MIN + 1)
    assert [e[0] for e in curat] == ["parcare_inceput"]
    assert stationar.suprapune(7, BOX) == "car"           # detectia o va suprima


def test_plecarea_emite_durata(curat):
    tr = _tracker()
    _sta(tr, 1, 1000.0)
    _sta(tr, 1, 1000.0 + stationar.STATIONAR_MIN + 1)
    mutat = (BOX[0] + 0.2, BOX[1], BOX[2], BOX[3])        # s-a urnit serios
    _sta(tr, 1, 1000.0 + 600, box=mutat)
    tipuri = [e[0] for e in curat]
    assert tipuri == ["parcare_inceput", "parcare_sfarsit"]
    assert curat[1][2]["durata_min"] == pytest.approx(10, abs=0.1)
    assert stationar.suprapune(7, BOX) is None            # nu se mai suprima


def test_track_nou_pe_aceeasi_parcare_se_adopta(curat):
    tr = _tracker()
    _sta(tr, 1, 1000.0)
    _sta(tr, 1, 1000.0 + stationar.STATIONAR_MIN + 1)
    # ByteTrack pierde ID-ul (ocluzie); track NOU pe acelasi loc devine si el stationar
    _sta(tr, 2, 2000.0)
    _sta(tr, 2, 2000.0 + stationar.STATIONAR_MIN + 1)
    assert [e[0] for e in curat] == ["parcare_inceput"]   # UNA singura, adoptata


def test_pierduta_din_vedere_se_inchide_cu_nota(curat):
    tr = _tracker()
    _sta(tr, 1, 1000.0)
    _sta(tr, 1, 1000.0 + stationar.STATIONAR_MIN + 1)
    stationar.tick(1000.0 + stationar.STATIONAR_MIN + stationar.NEVAZUT_MAX + 20)
    assert curat[-1][0] == "parcare_sfarsit"
    assert curat[-1][2]["nota"] == "pierdut din vedere"
    # durata pana la ULTIMA vedere (t0=1000 -> ultima _sta la +121s ~= 2 min),
    # nu pana la tick — gratia de nevazut nu e timp parcat
    assert curat[-1][2]["durata_min"] == pytest.approx(2.0, abs=0.1)


def test_vederea_din_detectie_tine_parcarea_vie(curat, monkeypatch):
    """REGRESIE 2026-09-10 11:28: track-ul a murit pe masina nemiscata si registrul
    a expirat "pierdut din vedere" desi detectia o suprima (deci o VEDEA) continuu.
    suprapune(refresh=True) e dovada de prezenta — tine `last` proaspat."""
    tr = _tracker()
    _sta(tr, 1, 1000.0)
    _sta(tr, 1, 1000.0 + stationar.STATIONAR_MIN + 1)     # parcata; track-ul moare apoi
    tarziu = 1000.0 + stationar.STATIONAR_MIN + stationar.NEVAZUT_MAX + 60
    monkeypatch.setattr(stationar.time, "time", lambda: tarziu)  # refresh scrie time.time()
    assert stationar.suprapune(7, BOX, refresh=True) == "car"    # detectia o vede
    stationar.tick(tarziu + 5)
    assert [e[0] for e in curat] == ["parcare_inceput"]   # NU s-a inchis "pierdut"
    assert stationar.suprapune(7, BOX) == "car"


def test_omul_nu_devine_parcare(curat):
    tr = _tracker()
    tr.update([(1, "person", CX, CY, BOX)], 1000.0)
    tr.update([(1, "person", CX, CY, BOX)], 1000.0 + stationar.STATIONAR_MIN + 5)
    assert curat == []


def test_camtrack_accepta_tuple_cu_box(curat, monkeypatch):
    """REGRESIE 2026-09-09: CamTrack.update (linii/zone) facea unpack pe 4 campuri;
    tuplele de 5 (cu box, pentru stationare) i-au omorat firul ai-batch o zi intreaga."""
    import ai_track
    monkeypatch.setattr(ai_track.ai_analytics, "lines",
                        lambda cid: [{"name": "l", "p1": [0.5, 0.0], "p2": [0.5, 1.0]}])
    monkeypatch.setattr(ai_track.ai_analytics, "zones", lambda cid: [])
    ct = ai_track.CamTrack(14, lambda tip, cam, date: curat.append((tip, cam, date)))
    ct._wh = (640, 360)
    ct.update([(1, "car", 200.0, 180.0, BOX)], 1000.0)          # apare in stanga
    ct.update([(1, "car", 500.0, 180.0, BOX)], 1001.5)          # trece linia
    treceri = [e for e in curat if e[0] == "trecere"]
    assert len(treceri) == 1                                    # analitica merge cu 5-tuple


def test_expire_camtrack_nu_numara_parcarea(curat):
    """Si expirarea BOGATA (CamTrack, cu viteza/zabovire) sare track-urile parcate —
    dublase scheletul si pierduse skip-ul (2026-09-09)."""
    import ai_track
    ct = ai_track.CamTrack(7, lambda *a: None)
    for i in range(7):
        ct.update([(1, "car", CX, CY, BOX)], 1000.0 + i)
    ct.update([(1, "car", CX, CY, BOX)], 1000.0 + stationar.STATIONAR_MIN + 1)
    assert ct.expire(1000.0 + stationar.STATIONAR_MIN + 100) == []


def test_expire_nu_numara_parcarea_ca_obiect(curat):
    tr = _tracker()
    for i in range(7):                                    # peste MIN_FRAMES
        _sta(tr, 1, 1000.0 + i)
    _sta(tr, 1, 1000.0 + stationar.STATIONAR_MIN + 1)
    gata = tr.expire(1000.0 + stationar.STATIONAR_MIN + 100)
    assert gata == []                                     # episodul il acopera


# ---- 2026-11-16: „pierdut din vedere” nu e plecare (amurg, IR) ----

def _parcata_apoi_pierduta(tr, curat):
    _sta(tr, 1, 1000.0)
    _sta(tr, 1, 1000.0 + stationar.STATIONAR_MIN + 1)
    stationar.tick(1000.0 + stationar.STATIONAR_MIN + stationar.NEVAZUT_MAX + 20)
    return curat[-1]


def test_pierduta_e_doar_consemnata(curat):
    """REGRESIE 2026-11-16 17:10: la amurg doua camere au „pierdut” masinile parcate si
    triajul a primit „o mașină plecata după ~620.1 min”. Nevazut nu inseamna plecat."""
    import rules
    tip, _, d = _parcata_apoi_pierduta(_tracker(), curat)
    assert tip == "parcare_sfarsit" and d["pierdut"] is True
    assert rules.severity(tip, d, is_night=False) == "info"         # nu intra in triaj
    assert "plecare neconfirmată" in d["text"] and "plecat" not in d["text"].split("(")[0]


def test_plecarea_vazuta_ramane_incident(curat):
    import rules
    tr = _tracker()
    _sta(tr, 1, 1000.0)
    _sta(tr, 1, 1000.0 + stationar.STATIONAR_MIN + 1)
    _sta(tr, 1, 1000.0 + 600, box=(BOX[0] + 0.2, BOX[1], BOX[2], BOX[3]))
    tip, _, d = curat[-1]
    assert rules.severity(tip, d, is_night=False) == "atentie"
    assert d["text"] == "o mașină plecată după 10 min"


def test_regasita_pe_loc_continua_fara_fals_a_parcat(curat):
    """Seara se pierde pe IR, dimineata reapare in acelasi loc: aceeasi parcare, fara un
    al doilea „a parcat”; plecarea de dupa masoara de la sosirea reala."""
    tr = _tracker()
    _parcata_apoi_pierduta(tr, curat)
    dimineata = 1000.0 + 14 * 3600
    _sta(tr, 2, dimineata)
    _sta(tr, 2, dimineata + stationar.STATIONAR_MIN + 1)
    assert [e[0] for e in curat] == ["parcare_inceput", "parcare_sfarsit"]   # niciun „a parcat” nou
    assert stationar.suprapune(7, BOX) == "car"
    _sta(tr, 2, dimineata + 600, box=(BOX[0] + 0.2, BOX[1], BOX[2], BOX[3]))
    assert curat[-1][2]["durata_min"] == pytest.approx((dimineata + 600 - 1000.0) / 60, abs=0.1)


def test_pierduta_prea_demult_e_parcare_noua(curat):
    tr = _tracker()
    _parcata_apoi_pierduta(tr, curat)
    tarziu = 1000.0 + stationar.PASTRARE_PIERDUTE + 3600
    stationar.tick(tarziu)                                       # uitata
    _sta(tr, 2, tarziu)
    _sta(tr, 2, tarziu + stationar.STATIONAR_MIN + 1)
    assert [e[0] for e in curat][-1] == "parcare_inceput"


def test_alt_vehicul_pe_locul_pierdut_e_parcare_noua(curat):
    tr = _tracker()
    _parcata_apoi_pierduta(tr, curat)
    t0 = 1000.0 + 3600
    tr.update([(3, "truck", CX, CY, BOX)], t0)
    tr.update([(3, "truck", CX, CY, BOX)], t0 + stationar.STATIONAR_MIN + 1)
    assert curat[-1][0] == "parcare_inceput" and curat[-1][2]["eticheta"] == "truck"


def test_pierdutele_supravietuiesc_repornirii(curat, monkeypatch):
    _parcata_apoi_pierduta(_tracker(), curat)
    monkeypatch.setattr(stationar, "_reg", {})
    monkeypatch.setattr(stationar, "_pierdute", {})
    monkeypatch.setattr(stationar, "_loaded", False)
    stationar._load()
    assert list(stationar._pierdute[7].values())[0]["lbl"] == "car"
    assert stationar._reg == {}                                   # nu redevine parcare activa


def test_textul_parcarii_se_reface_din_campuri():
    """Durata in ore si minute (nu „620.1 min”), diacritice, si evenimentele vechi (doar `nota`)
    primesc forma noua la citire."""
    assert stationar.durata_text(620.1) == "10 h 20 min"
    assert stationar.durata_text(120) == "2 h"
    assert stationar.durata_text(9.7) == "10 min"
    vechi = {"tip": "parcare_sfarsit", "eticheta": "car", "durata_min": 620.1,
             "nota": "pierdut din vedere", "vazut_ultima": "17:10:37",
             "text": "o mașină plecata după ~620.1 min (pierdut din vedere)"}
    assert stationar.text_eveniment(vechi) == \
        "o mașină nu se mai vede din 17:10, după 10 h 20 min pe loc (plecare neconfirmată)"
    assert stationar.text_eveniment({"tip": "parcare_inceput", "eticheta": "truck"}) == "un camion a parcat"


def test_textul_parcarii_in_engleza(monkeypatch):
    import i18n
    monkeypatch.setattr(stationar, "t", lambda k, **p: i18n.t(k, "en", **p))
    e = {"tip": "parcare_sfarsit", "eticheta": "car", "durata_min": 620.1, "pierdut": True,
         "vazut_ultima": "17:10:37"}
    assert stationar.text_eveniment(e) == \
        "a car no longer visible since 17:10, after 10 h 20 min in place (departure not confirmed)"


# ---- F1 (2026-11-16): verificarea activa a locului, inainte de orice „a plecat” ----

class _Ochi:
    """VERIFICATOR fals: raspunsurile date pe rand, plus apelurile primite."""
    def __init__(self, *raspunsuri):
        self.raspunsuri, self.apeluri = list(raspunsuri), []

    def __call__(self, cam, box, lbl, ref_t=None):
        self.apeluri.append((cam, tuple(box), lbl))
        self.ref_t = ref_t
        r = self.raspunsuri.pop(0) if len(self.raspunsuri) > 1 else self.raspunsuri[0]
        return r, "test"


@pytest.fixture
def ochi(curat, monkeypatch):
    """Verificare sincrona (fara fir) si ceas controlat pentru raspunsul ei."""
    ceas = {"t": 0.0}
    monkeypatch.setattr(stationar, "_porneste", lambda fn, *a: fn(*a))
    monkeypatch.setattr(stationar.time, "time", lambda: ceas["t"])

    def pune(*raspunsuri):
        o = _Ochi(*raspunsuri)
        monkeypatch.setattr(stationar, "VERIFICATOR", o)
        return o
    return pune, ceas


def _parcata(tr):
    _sta(tr, 1, 1000.0)
    _sta(tr, 1, 1000.0 + stationar.STATIONAR_MIN + 1)
    return 1000.0 + stationar.STATIONAR_MIN + 1               # ultima vedere


def _tick(ceas, t):
    ceas["t"] = t
    stationar.tick(t)


def test_verificarea_o_gaseste_pe_loc_fara_niciun_eveniment(curat, ochi):
    pune, ceas = ochi
    o = pune("prezent")
    ultima = _parcata(_tracker())
    _tick(ceas, ultima + stationar.NEVAZUT_MAX + 20)
    assert o.apeluri and o.apeluri[0][0] == 7
    assert [e[0] for e in curat] == ["parcare_inceput"]           # nici macar consemnare
    assert stationar.suprapune(7, BOX) == "car"


def test_doua_lipsuri_pe_imagine_clara_confirma_plecarea(curat, ochi):
    import rules
    pune, ceas = ochi
    pune("absent")
    ultima = _parcata(_tracker())
    t1 = ultima + stationar.NEVAZUT_MAX + 20
    _tick(ceas, t1)
    assert [e[0] for e in curat] == ["parcare_inceput"]           # o singura lipsa: inca nimic
    _tick(ceas, t1 + 30)                                          # prea repede: nu reverifica
    assert [e[0] for e in curat] == ["parcare_inceput"]
    _tick(ceas, t1 + stationar.PAUZA_ABSENT + 10)
    tip, _, d = curat[-1]
    assert tip == "parcare_sfarsit" and d["verificat"] is True and d["confirmat_la"]
    assert rules.severity(tip, d, is_night=False) == "atentie"   # plecare reala: incident
    assert "verificat pe imagine" in d["text"] and "între" in d["text"]
    assert stationar.suprapune(7, BOX) is None


def test_o_lipsa_apoi_prezenta_nu_e_plecare(curat, ochi):
    pune, ceas = ochi
    pune("absent", "prezent")
    ultima = _parcata(_tracker())
    t1 = ultima + stationar.NEVAZUT_MAX + 20
    _tick(ceas, t1)
    _tick(ceas, t1 + stationar.PAUZA_ABSENT + 10)
    assert [e[0] for e in curat] == ["parcare_inceput"]


def test_noaptea_nesigur_consemnat_o_data_apoi_regasita(curat, ochi):
    pune, ceas = ochi
    o = pune("nesigur", "nesigur", "prezent")
    ultima = _parcata(_tracker())
    t1 = ultima + stationar.NEVAZUT_MAX + 20
    _tick(ceas, t1)
    assert [e[0] for e in curat] == ["parcare_inceput", "parcare_sfarsit"]
    assert curat[-1][2]["pierdut"] is True                        # doar consemnat (info)
    _tick(ceas, t1 + stationar.REVERIFICA + 10)                   # tot nesigur: nimic nou
    assert len(curat) == 2
    _tick(ceas, t1 + 2 * stationar.REVERIFICA + 20)               # dimineata: e acolo
    assert len(curat) == 2 and len(o.apeluri) == 3
    assert stationar.suprapune(7, BOX) == "car"                   # parcarea continua


def test_noaptea_prezent_nesigur_alternant_o_singura_nota(curat, ochi):
    """2026-11-17: aceeasi masina, noaptea, verificata alternativ prezent/nesigur -> 4 note
    „nu se mai vede” in jurnal. Nota se scrie o data pe episod."""
    pune, ceas = ochi
    o = pune("nesigur", "prezent", "nesigur", "prezent", "nesigur")
    ultima = _parcata(_tracker())
    t = ultima + stationar.NEVAZUT_MAX + 20
    _tick(ceas, t)                                                # nesigur: consemnata
    for _ in range(2):
        t += stationar.REVERIFICA + 10
        _tick(ceas, t)                                            # prezent: inapoi in registru
        t += stationar.NEVAZUT_MAX + 20
        _tick(ceas, t)                                            # nesigur din nou
    assert len(o.apeluri) == 5
    assert [e[0] for e in curat] == ["parcare_inceput", "parcare_sfarsit"]


def test_noaptea_nesigur_dimineata_lipsa_confirmata(curat, ochi):
    pune, ceas = ochi
    pune("nesigur", "absent", "absent")
    ultima = _parcata(_tracker())
    t1 = ultima + stationar.NEVAZUT_MAX + 20
    _tick(ceas, t1)
    _tick(ceas, t1 + stationar.REVERIFICA + 10)
    _tick(ceas, t1 + 2 * stationar.REVERIFICA + 20)
    tipuri = [e[0] for e in curat]
    assert tipuri == ["parcare_inceput", "parcare_sfarsit", "parcare_sfarsit"]
    assert curat[-1][2].get("confirmat_la") and not curat[1][2].get("confirmat_la")


def test_urmarirea_care_o_revede_bate_verificarea(curat, ochi, monkeypatch):
    """Verificarea a pornit, dar intre timp urmarirea a revazut masina: verdictul vechi se ignora."""
    pune, ceas = ochi
    ultima = _parcata(_tracker())
    t1 = ultima + stationar.NEVAZUT_MAX + 20

    def ochi_lent(cam, box, lbl, ref_t=None):
        stationar.vazut(7, 1, BOX, now=t1)                        # tracker-ul o vede chiar acum
        return "nesigur", "test"
    monkeypatch.setattr(stationar, "VERIFICATOR", ochi_lent)
    _tick(ceas, t1)
    assert [e[0] for e in curat] == ["parcare_inceput"]
    assert stationar.suprapune(7, BOX) == "car"


def test_verdictul_locului():
    loc = (0.40, 0.40, 0.10, 0.08)
    pe_loc = [("car", 0.31, (0.41, 0.405, 0.09, 0.07))]
    alaturi = [("car", 0.8, (0.70, 0.40, 0.10, 0.08))]
    om = [("person", 0.9, (0.42, 0.40, 0.03, 0.08))]
    assert stationar.verdict_loc(pe_loc, loc) == "prezent"
    assert stationar.verdict_loc(pe_loc, loc, ir=True) == "prezent"   # o vede si pe IR: e acolo
    assert stationar.verdict_loc(alaturi, loc) == "absent"
    assert stationar.verdict_loc(om, loc) == "absent"
    assert stationar.verdict_loc([], loc, ir=True) == "nesigur"
    assert stationar.verdict_loc([], loc, intuneric=True) == "nesigur"
    assert stationar.verdict_loc([], loc) == "absent"


def test_cadrul_ir_se_recunoaste():
    import numpy as np
    import ai_track
    gri = np.full((40, 40, 3), 90, np.uint8)
    color = np.zeros((40, 40, 3), np.uint8)
    color[..., 2] = 200                                           # rosu saturat (BGR)
    assert ai_track.e_ir(gri) is True and ai_track.e_ir(color) is False


def test_textul_plecarii_confirmate():
    e = {"tip": "parcare_sfarsit", "eticheta": "car", "durata_min": 615, "vazut_ultima": "23:40:05",
         "confirmat_la": "07:31:10"}
    assert stationar.text_eveniment(e) == \
        "o mașină plecată între 23:40 și 07:31 (verificat pe imagine), după 10 h 15 min pe loc"


# --- „Absent” cere si un loc schimbat (2026-11-17: soarele in obiectiv orbea modelul) ---------

LOC = [0.4, 0.4, 0.2, 0.2]


def _scena(masina=True, soare=False, ir=False, seed=0):
    """Curte sintetica 300x400: asfalt cu textura, o masina (dreptunghi cu geamuri) pe LOC.
    soare = voal alb peste tot (negrul ridicat, contrastul scazut), ca la 07:47 pe cam15."""
    import cv2
    import numpy as np
    rng = np.random.default_rng(seed)
    g = cv2.GaussianBlur(rng.integers(70, 130, (300, 400)).astype(np.float32), (0, 0), 2)
    if masina:
        g[125:175, 165:235] = 40                                  # caroseria
        g[130:145, 175:200] = 160                                 # geamuri
        g[130:145, 205:228] = 160
        g[165:178, 172:186] = 15                                  # roti
        g[165:178, 214:228] = 15
    if soare:
        g = g * 0.35 + 150
    img = np.clip(np.dstack([g, g, g]), 0, 255).astype(np.uint8)
    if not ir:
        img[..., 2] = np.clip(img[..., 2].astype(int) + 40, 0, 255)   # culoare: ziua
    return img


def test_forma_recunoaste_masina_orbita_si_locul_gol():
    import ai_track
    clar, orbit, gol = _scena(), _scena(soare=True, seed=1), _scena(masina=False, seed=2)
    f = lambda img: ai_track.forma(ai_track._loc(img, LOC))
    assert ai_track.asemanare(f(clar), f(orbit)) >= ai_track.VERIF_ASEMANARE
    assert ai_track.asemanare(f(clar), f(gol)) < ai_track.VERIF_ASEMANARE


def test_locul_s_a_schimbat():
    import ai_track
    ref = _scena()
    assert ai_track.locul_s_a_schimbat(_scena(masina=False, seed=3), ref, LOC)[0] is True
    assert ai_track.locul_s_a_schimbat(_scena(soare=True, seed=4), ref, LOC)[0] is False
    assert ai_track.locul_s_a_schimbat(_scena(masina=False), None, LOC)[0] is False   # fara referinta
    # referinta de noapte (IR), acum zi: nu se pot compara
    assert ai_track.locul_s_a_schimbat(_scena(masina=False), _scena(ir=True), LOC)[0] is False


def _model_orb(monkeypatch, acum, ref):
    """verifica_parcare cu modelul care nu vede nimic, cadrul `acum` si referinta `ref`."""
    import ai_track
    import detect
    import rules
    import verify
    monkeypatch.setattr(detect, "_fetch_frame", lambda cam, suf="": acum)
    monkeypatch.setattr(verify, "_get_model", lambda: None)
    monkeypatch.setattr(ai_track, "_vehicule_gasite", lambda *a: [])
    monkeypatch.setattr(rules, "_e_intuneric", lambda *a: False)
    cereri = []
    monkeypatch.setattr(ai_track, "_referinta", lambda cam, ts: cereri.append(ts) or ref)
    return ai_track, cereri


def test_soarele_in_obiectiv_nu_inseamna_plecare(monkeypatch):
    ai_track, cereri = _model_orb(monkeypatch, _scena(soare=True, seed=5), _scena())
    verdict, detaliu = ai_track.verifica_parcare(15, LOC, "car", ref_t=1000.0)
    assert verdict == "nesigur" and "arata la fel" in detaliu
    assert cereri == [1000.0]


def test_locul_gol_ramane_absent(monkeypatch):
    ai_track, _ = _model_orb(monkeypatch, _scena(masina=False, seed=6), _scena())
    assert ai_track.verifica_parcare(15, LOC, "car", ref_t=1000.0)[0] == "absent"


def test_verificarea_primeste_ultima_vedere(curat, ochi):
    pune, ceas = ochi
    o = pune("prezent")
    ultima = _parcata(_tracker())
    _tick(ceas, ultima + stationar.NEVAZUT_MAX + 20)
    assert o.ref_t == ultima


# ---- aceeasi tranzitie pe mai multe camere (19 nov 2026: 5 camere, 10 incidente pentru 2 fapte)

def test_aceeasi_plecare_pe_alta_camera_e_dublura(monkeypatch):
    monkeypatch.setattr(stationar, "_tranzitii", [])
    g = "curte"
    assert stationar._dublura("parcare_sfarsit", 4, 1000.0, g) is None       # prima: incidentul
    assert stationar._dublura("parcare_sfarsit", 5, 1060.0, g) == 4
    assert stationar._dublura("parcare_sfarsit", 14, 1290.0, g) == 4         # tot in fereastra primei
    assert stationar._dublura("parcare_inceput", 5, 1100.0, g) is None       # alt fel de tranzitie
    assert stationar._dublura("parcare_sfarsit", 4, 1100.0, g) is None       # aceeasi camera: alta masina


def test_camere_fara_grup_comun_nu_sunt_dubluri(monkeypatch):
    """Audit Codex 06: doua plecari reale din locuri diferite, in 5 minute, erau comasate."""
    monkeypatch.setattr(stationar, "_tranzitii", [])
    assert stationar._dublura("parcare_sfarsit", 4, 1000.0, "curte") is None
    assert stationar._dublura("parcare_sfarsit", 9, 1010.0, "strada") is None    # alt grup
    assert stationar._dublura("parcare_sfarsit", 11, 1020.0, None) is None       # fara grup
    assert stationar._dublura("parcare_sfarsit", 12, 1030.0, None) is None


def test_fereastra_se_socoteste_de_la_prima(monkeypatch):
    monkeypatch.setattr(stationar, "_tranzitii", [])
    stationar._dublura("parcare_sfarsit", 4, 1000.0, "curte")
    assert stationar._dublura("parcare_sfarsit", 5, 1000.0 + stationar.GRUP_CAMERE_SEC + 1, "curte") is None


def test_dublura_e_info_si_spune_a_cui_e(monkeypatch):
    import rules
    monkeypatch.setattr(stationar, "_tranzitii", [])
    monkeypatch.setattr(stationar, "_nume_cam", lambda c: f"Camera {c}")
    monkeypatch.setattr(stationar, "grup_parcare", lambda c: "curte")
    emise = []
    monkeypatch.setattr(stationar, "_emit", lambda tip, cam, **d: emise.append((tip, cam, d)))
    for cam in (7, 15):
        stationar._emit_tranzitie("parcare_sfarsit", cam, eticheta="car", durata_min=30.0,
                                  vazut_ultima="10:38:00", confirmat_la="10:40:00", verificat=True)
    (_, _, prima), (_, _, a_doua) = emise
    assert "dublura_de" not in prima
    assert rules.severity("parcare_sfarsit", prima, False) == "atentie"
    assert a_doua["dublura_de"] == 7
    assert rules.severity("parcare_sfarsit", a_doua, False) == "info"
    assert "Camera 7" in stationar.text_eveniment({"tip": "parcare_sfarsit", **a_doua})


# ---- decupajul HD (regiune): masina parcata, vazuta intreaga sau pe jumatate ----
DECUPAJ = (0.47, 0.30, 0.90, 0.90)       # taie masina parcata (0.40..0.50) la x = 0.47


def _parcheaza(registru):
    registru[7] = {"a": {"lbl": "car", "box": list(BOX), "t0": 1.0, "last": 1.0, "absente": 0}}


def test_decupaj_masina_parcata_intreaga_sau_taiata(curat):
    _parcheaza(stationar._reg)
    assert stationar.parcat_in_decupaj(7, (0.47, 0.41, 0.03, 0.06), DECUPAJ) == "car"
    assert stationar._reg[7]["a"]["last"] == 1.0                 # o bucata nu dovedeste prezenta
    assert stationar.parcat_in_decupaj(7, BOX, (0.1, 0.1, 0.9, 0.9)) == "car"
    assert stationar._reg[7]["a"]["last"] > 1.0


def test_decupaj_masina_mica_din_spatele_celei_parcate_trece(curat):
    _parcheaza(stationar._reg)
    assert stationar.parcat_in_decupaj(7, (0.44, 0.41, 0.03, 0.02), (0.1, 0.1, 0.9, 0.9)) is None
    assert stationar.parcat_in_decupaj(7, (0.47, 0.60, 0.03, 0.06), DECUPAJ) is None   # taiata, dar alt loc


def test_parcarea_pierduta_din_vedere_tace_la_detectie_nu_la_intrus(curat):
    _parcheaza(stationar._pierdute)
    assert stationar.parcat_in_decupaj(7, BOX, DECUPAJ) == "car"
    assert stationar.suprapune(7, BOX, refresh=True, pierdute=True) == "car"
    assert stationar.suprapune(7, BOX) is None                   # confirmarea de intrus


# ---- chenarul care tremura (masina taiata de marginea cadrului, masurat 2026-12-26) ----
def test_chenarul_care_isi_schimba_inaltimea_nu_e_o_plecare(curat):
    tr = _tracker()
    jos, tot = (0.0, 0.70, 0.073, 0.295), (0.0, 0.555, 0.073, 0.44)
    _sta(tr, 1, 1000.0, box=jos)
    _sta(tr, 1, 1130.0, box=jos)
    for i in range(20):
        _sta(tr, 1, 1140.0 + 10 * i, box=tot if i % 2 else jos)
    assert [e[0] for e in curat] == ["parcare_inceput"]


def test_plecarea_lenta_se_consemneaza(curat):
    tr = _tracker()
    _sta(tr, 1, 1000.0)
    _sta(tr, 1, 1130.0)
    for i in range(1, 11):                                # 1% din cadru pe secunda
        _sta(tr, 1, 1130.0 + i, box=(BOX[0] + 0.01 * i, *BOX[1:]))
    assert [e[0] for e in curat] == ["parcare_inceput", "parcare_sfarsit"]


def test_masina_vazuta_din_cand_in_cand_se_anunta_de_cateva_ori_apoi_tace(curat):
    """Noaptea detectorul o pierde si o regaseste la ~30 s: niciun track nu ajunge parcare."""
    anunturi = 0
    for i in range(100):
        b = (0.197 + 0.002 * (i % 3), 0.413, 0.164, 0.095)
        if not stationar.loc_repetat(7, b, 1000.0 + 30 * i):
            anunturi += 1
            stationar.anuntat(7, b, 1000.0 + 30 * i)
    assert anunturi == 4                                  # pana trec cele STATIONAR_MIN secunde
    assert not stationar.loc_repetat(15, b, 4000.0)       # alta camera, alta memorie
    assert not stationar.loc_repetat(7, (0.6, 0.4, 0.16, 0.09), 4000.0)       # alt loc
    assert not stationar.loc_repetat(7, b, 3970.0 + stationar.REPET_PAUZA + 1)  # dupa pauza: din nou


def test_strada_cu_trafic_nu_e_un_loc_repetat(curat):
    """Masini care trec, vazute de fiecare data in alta pozitie a drumului lor."""
    for i in range(60):
        b = (0.05 + 0.13 * (i % 7), 0.30 + 0.01 * (i % 4), 0.10, 0.08)
        t0 = 1000.0 + 700 * i
        assert not stationar.loc_repetat(6, b, t0)
        stationar.anuntat(6, b, t0)


def test_locul_repetat_nu_opreste_confirmarea_de_intrus(curat):
    for i in range(6):
        stationar.anuntat(7, BOX, 1000.0 + 60 * i)
    assert stationar.loc_repetat(7, BOX, 1400.0)
    assert stationar.suprapune(7, BOX) is None            # detect.confirm_* intreaba doar aici
