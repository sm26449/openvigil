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
