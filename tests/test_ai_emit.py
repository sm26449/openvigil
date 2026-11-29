"""emit() din nvr-ai nu asteapta web-ul: bucla de urmarire pune evenimentul in coada si merge mai
departe; firul „ai-emit” il livreaza; coada plina sau web indisponibil = spool pe disc."""
import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
ai_main = pytest.importorskip("ai_main")


def test_emit_nu_blocheaza_si_livreaza_in_ordine(monkeypatch):
    poarta, livrate, spool = threading.Event(), [], []
    monkeypatch.setattr(ai_main, "_trimite", lambda p, timeout=5: (poarta.wait(5), livrate.append(p["tip"]))[0])
    monkeypatch.setattr(ai_main, "_spool_add", lambda p: spool.append(p["tip"]))
    t0 = time.monotonic()
    for i in range(3):
        ai_main.emit(f"e{i}", 1, {})
    assert time.monotonic() - t0 < 0.5                   # web-ul „lent” nu tine bucla
    poarta.set()
    for _ in range(50):
        if len(livrate) == 3:
            break
        time.sleep(0.05)
    assert livrate == ["e0", "e1", "e2"] and spool == []


def test_web_indisponibil_si_coada_plina_merg_in_spool(monkeypatch):
    import queue
    spool = []
    monkeypatch.setattr(ai_main, "_spool_add", lambda p: spool.append(p["tip"]))
    monkeypatch.setattr(ai_main, "_trimite", lambda p, timeout=5: False)
    ai_main.emit("jos", 1, {})
    for _ in range(50):
        if spool:
            break
        time.sleep(0.05)
    assert spool == ["jos"]
    monkeypatch.setattr(ai_main, "_emit_coada", queue.Queue(maxsize=0 + 1))
    monkeypatch.setattr(ai_main, "_porneste_emitatorul", lambda: None)   # nimeni nu goleste coada
    ai_main.emit("a", 1, {})
    ai_main.emit("plina", 1, {})
    assert spool[-1] == "plina"


def test_la_oprire_coada_trece_in_spool(monkeypatch):
    import queue
    spool = []
    monkeypatch.setattr(ai_main, "_spool_add", lambda p: spool.append(p["tip"]))
    q = queue.Queue()
    for tip in ("a", "b"):
        q.put({"tip": tip})
    monkeypatch.setattr(ai_main, "_emit_coada", q)
    assert ai_main._goleste_coada() == 2 and spool == ["a", "b"] and q.empty()


def test_sigterm_trece_coada_si_evenimentul_in_zbor_in_spool_si_iese(monkeypatch):
    """PID 1 nu moare din actiunea implicita a lui SIGTERM: handlerul iese explicit (revizia R-09)."""
    import queue
    spool, iesiri = [], []
    monkeypatch.setattr(ai_main, "_spool_add", lambda p: spool.append(p["tip"]))
    q = queue.Queue()
    q.put({"tip": "in_coada"})
    monkeypatch.setattr(ai_main, "_emit_coada", q)
    monkeypatch.setattr(ai_main, "_in_zbor", {"tip": "in_zbor"})
    monkeypatch.setattr(ai_main.os, "_exit", lambda c: iesiri.append(c))
    oprire = threading.Event()
    monkeypatch.setattr(ai_main, "_oprire", oprire)
    ai_main._la_oprire(15, None)
    assert iesiri == [0] and spool == ["in_coada", "in_zbor"] and oprire.is_set()
    ai_main.emit("dupa_semnal", 1, {})                       # dupa semnal: direct pe disc
    assert spool[-1] == "dupa_semnal"


def test_web_cazut_ocolit_spre_spool(monkeypatch):
    spool, incercari = [], []
    monkeypatch.setattr(ai_main, "_spool_add", lambda p: spool.append(p["tip"]))
    monkeypatch.setattr(ai_main, "_trimite", lambda p, timeout=5: (incercari.append(p["tip"]), False)[1])
    monkeypatch.setattr(ai_main, "_web_jos_pana", 0.0)
    for i in range(4):
        ai_main.emit(f"e{i}", 1, {})
    for _ in range(50):
        if len(spool) == 4:
            break
        time.sleep(0.05)
    assert spool == ["e0", "e1", "e2", "e3"] and incercari == ["e0"]   # o singura asteptare
    monkeypatch.setattr(ai_main, "_web_jos_pana", 0.0)


def test_cat_exista_spool_evenimentele_noi_merg_tot_acolo(monkeypatch, tmp_path):
    """Ordinea: dupa revenirea web, un eveniment nou nu trece inaintea celor din spool (T-10)."""
    spool, trimise = [], []
    f = tmp_path / "spool.jsonl"
    f.write_text("{}\n")
    monkeypatch.setattr(ai_main, "SPOOL_FILE", str(f))
    monkeypatch.setattr(ai_main, "_spool_add", lambda p: spool.append(p["tip"]))
    monkeypatch.setattr(ai_main, "_trimite", lambda p, timeout=5: (trimise.append(p["tip"]), True)[1])
    monkeypatch.setattr(ai_main, "_web_jos_pana", 0.0)
    ai_main.emit("nou", 1, {})
    for _ in range(50):
        if spool:
            break
        time.sleep(0.05)
    assert spool == ["nou"] and trimise == []


def test_spool_nescriibil_incearca_direct(monkeypatch, tmp_path):
    """Q-05: fisierul de spool exista, dar nu se poate scrie -> evenimentul pleaca direct."""
    f = tmp_path / "spool.jsonl"
    f.write_text("{}\n")
    trimise = []
    monkeypatch.setattr(ai_main, "SPOOL_FILE", str(f))
    monkeypatch.setattr(ai_main, "_spool_add", lambda p: False)
    monkeypatch.setattr(ai_main, "_trimite", lambda p, timeout=5: (trimise.append(p["tip"]), True)[1])
    monkeypatch.setattr(ai_main, "_web_jos_pana", 0.0)
    ai_main.emit("direct", 1, {})
    for _ in range(50):
        if trimise:
            break
        time.sleep(0.05)
    assert trimise == ["direct"]


def test_la_oprire_coada_inaintea_evenimentului_in_zbor(monkeypatch):
    """T-03: coada se goleste inaintea citirii lui _in_zbor (ordinea din handler)."""
    import queue
    ordine = []
    q = queue.Queue()
    q.put({"tip": "coada"})
    monkeypatch.setattr(ai_main, "_emit_coada", q)
    monkeypatch.setattr(ai_main, "_in_zbor", {"tip": "zbor"})
    monkeypatch.setattr(ai_main, "_spool_add", lambda p: ordine.append(p["tip"]))
    monkeypatch.setattr(ai_main.os, "_exit", lambda c: None)
    monkeypatch.setattr(ai_main, "_oprire", threading.Event())
    ai_main._la_oprire(15, None)
    assert ordine == ["coada", "zbor"]
