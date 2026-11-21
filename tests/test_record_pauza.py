"""record: o camera cazuta de-a binelea e reincercata tot mai rar (pana la PAUZA_MAX), iar o
sonda TCP tacuta pe portul ei termina pauza imediat ce camera raspunde din nou."""
import os
import socket
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import record  # noqa: E402


def test_pauza_creste_pe_ture_si_se_opreste_la_maxim():
    # doua surse (go2rtc + direct): prima tura completa ramane la 10 s, apoi se dubleaza pe tura
    p = [record.pauza_dupa(n, 2) for n in range(1, 15)]
    assert p[:2] == [10, 10]                      # prima tura: ca inainte
    assert p[2:4] == [20, 20] and p[4:6] == [40, 40]
    assert max(p) == record.PAUZA_MAX and p[-1] == record.PAUZA_MAX
    assert all(a <= b for a, b in zip(p, p[1:]))  # nu scade niciodata
    assert record.pauza_dupa(0, 2) == record.PAUZA_MIN
    assert record.pauza_dupa(3, 0) == 40          # fara surse: nu imparte la zero


def test_sonda_tinteste_camera_nu_go2rtc():
    g = record.GO2RTC_RTSP
    urls = [(f"{g}/cam7_main", "prin go2rtc"), ("rtsp://u:p@10.0.0.7:8554/Streaming/Channels/101", "direct")]
    assert record.tinta_sonda(urls) == ("10.0.0.7", 8554)
    assert record.tinta_sonda([("rtsp://u:p@10.0.0.8/x", "direct")]) == ("10.0.0.8", 554)
    assert record.tinta_sonda([(f"{g}/demo1", "prin go2rtc")]) is None   # flux sintetic


def test_raspunde_doar_cand_portul_e_deschis():
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
    port = srv.getsockname()[1]
    try:
        assert record.raspunde(("127.0.0.1", port), timeout=1)
    finally:
        srv.close()
    assert not record.raspunde(("127.0.0.1", port), timeout=1)


class _Ceas:
    """time.time/time.sleep simulate: pauzele lungi ruleaza instant in test."""
    def __init__(self):
        self.t = 1000.0; self.dormit = []
    def time(self): return self.t
    def sleep(self, s): self.dormit.append(s); self.t += s


def _recorder(monkeypatch, raspunsuri):
    ceas = _Ceas()
    monkeypatch.setattr(record.time, "time", ceas.time)
    monkeypatch.setattr(record.time, "sleep", ceas.sleep)
    sonde = []
    def raspunde(tinta, timeout=2):
        sonde.append(tinta); return raspunsuri.pop(0) if raspunsuri else False
    monkeypatch.setattr(record, "raspunde", raspunde)
    r = record.Recorder({"id": 102, "ip": "10.0.0.9"})
    return r, ceas, sonde


def test_pauza_scurta_nu_sondeaza(monkeypatch):
    r, ceas, sonde = _recorder(monkeypatch, [])
    r._asteapta(record.PAUZA_MIN, ("10.0.0.9", 554))
    assert ceas.dormit == [record.PAUZA_MIN] and sonde == [] and not r.in_pauza


def test_pauza_lunga_se_termina_cand_camera_raspunde(monkeypatch):
    r, ceas, sonde = _recorder(monkeypatch, [False, False, True])
    r.rec_fails = 12
    r._asteapta(record.PAUZA_MAX, ("10.0.0.9", 554))
    assert len(sonde) == 3                                  # a sondat la 10, 20, 30 s
    assert sum(ceas.dormit) == 3 * record.SONDA_SEC         # nu a asteptat 5 minute
    assert r.rec_fails == 0                                 # urmatoarea pauza porneste de jos


def test_pauza_lunga_fara_raspuns_asteapta_tot_si_anunta_o_data(monkeypatch):
    linii = []
    monkeypatch.setattr(record.logare, "warning", lambda m, *a, **k: linii.append(m))
    r, ceas, sonde = _recorder(monkeypatch, [])
    r.rec_fails = 12
    r._asteapta(120, ("10.0.0.9", 554))
    r._asteapta(240, ("10.0.0.9", 554))
    assert sum(ceas.dormit) == 360
    assert len(linii) == 1 and "indisponibila" in linii[0]   # o singura linie pe episod


def test_flux_sintetic_doar_asteapta(monkeypatch):
    r, ceas, sonde = _recorder(monkeypatch, [])
    r.rec_fails = 12
    r._asteapta(80, None)
    assert sonde == [] and sum(ceas.dormit) == 80


def test_oprirea_intrerupe_pauza(monkeypatch):
    r, ceas, sonde = _recorder(monkeypatch, [])
    r.rec_fails = 12
    def sleep(s):
        ceas.dormit.append(s); ceas.t += s; r.stop_flag = True    # sync() opreste recorderul
    monkeypatch.setattr(record.time, "sleep", sleep)
    r._asteapta(record.PAUZA_MAX, ("10.0.0.9", 554))
    assert sum(ceas.dormit) == record.SONDA_SEC
