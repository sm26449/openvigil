"""Coada de joburi (app/jobs.py): rulare, progres, erori, dedup, anulare, repornire, curatare."""
import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import jobs  # noqa: E402
import db  # noqa: E402


@pytest.fixture(autouse=True)
def _lucratori(tmp_path, monkeypatch):
    # din 2.0.0 joburile stau in PostgreSQL (baza partajata): sare daca PG lipseste,
    # altfel goleste tabelul inainte de fiecare test ca sa fie izolat
    try:
        db.ping()
    except Exception as e:
        pytest.skip(f"PostgreSQL indisponibil: {e}")
    monkeypatch.setattr(jobs, "DIR", str(tmp_path / "joburi"))
    jobs._handlers.clear()
    jobs._init()
    with db.conn() as c:
        c.execute("TRUNCATE jobs")
    jobs.start(workers=2)
    yield
    jobs.stop()


def test_job_ruleaza_si_intoarce_rezultat():
    jobs.register("aduna", lambda j: {"suma": j.parametri["a"] + j.parametri["b"]})
    j = jobs.submit("aduna", {"a": 2, "b": 3}, who="admin")
    # un lucrator liber poate porni jobul inainte ca submit sa-i citeasca randul
    assert j["stare"] in ("asteapta", "ruleaza", "gata") and j["creat_de"] == "admin" and j["parametri"] == {"a": 2, "b": 3}
    j = jobs.asteapta(j["id"])
    assert j["stare"] == "gata" and j["progres"] == 100 and j["rezultat"] == {"suma": 5}
    assert j["pornit_t"] and j["terminat_t"]


def test_tip_necunoscut():
    with pytest.raises(ValueError):
        jobs.submit("nu-exista")


def test_progres_mesaj_si_fisier(tmp_path):
    def h(j):
        j.progres(10, "contactez camera")
        p = j.cale("txt")
        with open(p, "w") as f:
            f.write("salut")
        j.fisier(p, "rezultat.txt", "text/plain")
        j.progres(90)
        return {}
    jobs.register("f", h)
    j = jobs.asteapta(jobs.submit("f")["id"])
    assert j["stare"] == "gata" and j["are_fisier"] and j["nume_fisier"] == "rezultat.txt"
    assert "fisier" not in j                              # calea nu iese din server
    cale, nume, mime = jobs.cale_fisier(j["id"])
    assert open(cale).read() == "salut" and mime == "text/plain"
    assert j["mesaj"] == "contactez camera"


def test_joberror_e_eroare_pentru_utilizator_si_bugul_nu_omoara_lucratorul():
    def rau(j):
        raise jobs.JobError("nu exista inregistrari in interval")

    def bug(j):
        raise KeyError("x")
    jobs.register("rau", rau)
    jobs.register("bug", bug)
    jobs.register("ok", lambda j: {"ok": 1})
    a = jobs.asteapta(jobs.submit("rau")["id"])
    b = jobs.asteapta(jobs.submit("bug")["id"])
    c = jobs.asteapta(jobs.submit("ok")["id"])
    assert a["stare"] == "eroare" and a["mesaj"] == "nu exista inregistrari in interval"
    assert b["stare"] == "eroare" and b["mesaj"].startswith("eroare interna")
    assert c["stare"] == "gata"


def test_dedup_job_identic_in_coada():
    poarta = threading.Event()
    jobs.register("lent", lambda j: poarta.wait(5) and {})
    a = jobs.submit("lent", {"x": 1})
    b = jobs.submit("lent", {"x": 1})           # identic, inca ruleaza -> acelasi
    c = jobs.submit("lent", {"x": 2})           # alti parametri -> job nou
    assert a["id"] == b["id"] and c["id"] != a["id"]
    poarta.set()
    assert jobs.asteapta(a["id"])["stare"] == "gata"
    d = jobs.submit("lent", {"x": 1})           # primul s-a terminat -> job nou
    assert d["id"] != a["id"]


def test_dedup_pe_proprietar():
    # acelasi export cerut de doi utilizatori -> joburi DIFERITE: altfel al doilea primea jobul
    # primului, pe care verificarile de acces i-l refuzau apoi (audit #6)
    poarta = threading.Event()
    jobs.register("lent", lambda j: poarta.wait(5) and {})
    a1 = jobs.submit("lent", {"x": 1}, who="alice")
    a2 = jobs.submit("lent", {"x": 1}, who="alice")   # acelasi user + parametri -> acelasi job
    b1 = jobs.submit("lent", {"x": 1}, who="bob")     # alt user -> job propriu
    assert a2["id"] == a1["id"]
    assert b1["id"] != a1["id"] and b1["creat_de"] == "bob"
    poarta.set()


def test_anulare_in_asteptare_si_in_rulare():
    poarta = threading.Event()

    def lent(j):
        poarta.set()
        for _ in range(100):
            if j.anulat:
                raise jobs.JobError("oprit")
            time.sleep(0.02)
        return {}
    jobs.register("lent", lent)
    jobs.register("blocat", lambda j: time.sleep(2) or {})
    a = jobs.submit("lent", {"n": 1})
    poarta.wait(2)
    assert jobs.cancel(a["id"]) is True
    assert jobs.asteapta(a["id"])["stare"] == "anulat"
    # ocupam ambii lucratori, al treilea job asteapta -> anulat inainte sa porneasca
    jobs.submit("blocat", {"n": 1})
    jobs.submit("blocat", {"n": 2})
    c = jobs.submit("lent", {"n": 3})
    assert jobs.get(c["id"])["stare"] == "asteapta"
    assert jobs.cancel(c["id"]) is True
    assert jobs.get(c["id"])["stare"] == "anulat"
    assert jobs.cancel(c["id"]) is False          # deja final
    assert jobs.cancel("nuexista") is False


def test_anularea_intre_citire_si_pornire_castiga():
    """J1: jobul anulat dupa ce lucratorul l-a scos din coada nu mai porneste."""
    jobs.stop()
    rulat = []
    jobs.register("x", lambda j: rulat.append(1) or {})
    a = jobs.submit("x")
    job = jobs._q.get_nowait()
    assert jobs.cancel(a["id"]) is True
    jobs._ruleaza(job)
    assert not rulat and jobs.get(a["id"])["stare"] == "anulat" and not jobs._active


def test_anulare_si_pornire_simultane_au_un_singur_rezultat():
    jobs.stop()
    jobs.register("x", lambda j: {})
    for i in range(20):
        a = jobs.submit("x", {"i": i})
        job = jobs._q.get_nowait()
        bariera, rez = threading.Barrier(2), []
        f1 = threading.Thread(target=lambda: (bariera.wait(), jobs._ruleaza(job)))
        f2 = threading.Thread(target=lambda: (bariera.wait(), rez.append(jobs.cancel(a["id"]))))
        f1.start(); f2.start(); f1.join(); f2.join()
        assert jobs.get(a["id"])["stare"] == ("anulat" if rez[0] else "gata")


def test_lista_pe_utilizator_si_active():
    jobs.register("ok", lambda j: {})
    jobs.asteapta(jobs.submit("ok", {"a": 1}, who="ana")["id"])
    jobs.asteapta(jobs.submit("ok", {"a": 2}, who="ion")["id"])
    assert len(jobs.lista()) == 2
    assert [j["creat_de"] for j in jobs.lista(who="ana")] == ["ana"]
    assert jobs.lista(doar_active=True) == []


def test_repornirea_marcheaza_joburile_ramase():
    jobs.register("ok", lambda j: {})
    jobs.stop()
    j = jobs.submit("ok", {"r": 1})            # fara lucratori: ramane in asteptare
    assert jobs.get(j["id"])["stare"] == "asteapta"
    jobs.start(workers=1)
    j2 = jobs.get(j["id"])
    assert j2["stare"] == "eroare" and "repornit" in j2["mesaj"]


def test_curatare_fisiere_si_randuri(tmp_path):
    def h(j):
        p = j.cale("bin")
        open(p, "wb").write(b"x")
        j.fisier(p, "x.bin")
        return {}
    jobs.register("f", h)
    j = jobs.asteapta(jobs.submit("f")["id"])
    assert j["are_fisier"]
    assert jobs.curata() == (0, 0)                       # proaspat: nimic
    fis, rand = jobs.curata(acum=time.time() + jobs.FILE_TTL + 1)
    assert fis == 1 and rand == 0 and not jobs.get(j["id"])["are_fisier"]
    fis, rand = jobs.curata(acum=time.time() + jobs.ROW_TTL + 1)
    assert rand == 1 and jobs.get(j["id"]) is None


def test_eroarea_ffmpeg_nu_scapa_parola_camerei():
    """ffmpeg repeta URL-ul de intrare in erori; mesajul jobului ajunge pe ecran si in jurnal."""
    import server
    err = (b"[tcp @ 0x1] Connection to tcp://192.168.1.253:554?timeout=0 failed: No route to host\n"
           b"Error opening input file rtsp://admin:Parola%21secreta@192.168.1.253:554/Streaming/tracks/601.\n"
           b"Error opening input files: No route to host\n")
    curat = server._fara_parole(err)
    assert "Parola" not in curat and "admin:" not in curat
    assert "rtsp://***@192.168.1.253:554/Streaming/tracks/601" in curat
    assert "tcp://192.168.1.253:554?timeout=0 failed" in curat   # fara user:parola ramane cum e


def test_plafon_joburi_grele_per_utilizator():
    """Un cont nu poate pune la coada mai mult de MAX_ACTIVE_PER_USER joburi grele; alt cont da."""
    poarta = threading.Event()
    jobs.register("clip", lambda j: poarta.wait(5))
    try:
        for i in range(jobs.MAX_ACTIVE_PER_USER):
            jobs.submit("clip", {"channel": 1, "time": 1000 + i}, who="ana")
        with pytest.raises(jobs.PreaMulte):
            jobs.submit("clip", {"channel": 1, "time": 2000}, who="ana")
        assert jobs.submit("clip", {"channel": 1, "time": 2000}, who="ion")["stare"] in ("asteapta", "ruleaza")
        # un job identic cu unul deja activ nu e refuzat: se intoarce acelasi
        assert jobs.submit("clip", {"channel": 1, "time": 1000}, who="ana")["parametri"]["time"] == 1000
    finally:
        poarta.set()


def test_descarcarea_dosarului_reverifica_toate_camerele(tmp_path, monkeypatch):
    """audit S5: ZIP-ul unui dosar (fara `cam`, cu clipuri din mai multe camere) nu se mai
    serveste dupa ce contului i s-a retras una dintre camerele din el."""
    from flask import Flask
    import routes_jobs
    f = tmp_path / "caz.zip"
    f.write_bytes(b"ZIP")
    job = {"id": "j1", "tip": "dosar", "creat_de": "op", "cam": None, "rezultat": {"camere": [1, 2]}}
    vis = {"v": {1, 2}}
    monkeypatch.setattr(routes_jobs.jobs, "get", lambda jid: job if jid == "j1" else None)
    monkeypatch.setattr(routes_jobs.jobs, "cale_fisier", lambda jid: (str(f), "caz.zip", "application/zip"))
    monkeypatch.setattr(routes_jobs, "current_user", lambda: {"user": "op", "role": "operator"})
    monkeypatch.setattr(routes_jobs, "_visible_ids", lambda: vis["v"])
    app = Flask(__name__)
    app.register_blueprint(routes_jobs.bp)
    c = app.test_client()
    assert c.get("/api/jobs/j1/fisier").status_code == 200
    vis["v"] = {1}                                   # adminul ii retrage camera 2
    assert c.get("/api/jobs/j1/fisier").status_code == 404
    vis["v"] = None                                  # (adminul vede tot)
    assert c.get("/api/jobs/j1/fisier").status_code == 200
