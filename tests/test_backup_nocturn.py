"""Copia nocturna criptata (app/backup_nocturn.py): creare -> refacere -> comparare (testul de
restaurare), cheie gresita, rotatie, trimitere externa (rsync fals / director)."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import backup_nocturn as bn  # noqa: E402
import db  # noqa: E402
import jurnal  # noqa: E402
import settings  # noqa: E402


@pytest.fixture
def mediu(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    (data / "cameras.json").write_text('[{"id": 1, "name": "Poarta", "pass": "secret"}]')
    (data / "settings.json").write_text('{"a": 1}')
    (data / "secret_key").write_bytes(b"\x01" * 32)
    (data / "plates").mkdir(); (data / "plates" / "known.json").write_text("{}")
    (data / "faces" / "persons" / "ana").mkdir(parents=True)
    (data / "faces" / "persons" / "ana" / "1.jpg").write_bytes(b"jpg")
    (data / "faces" / "insightface").mkdir(); (data / "faces" / "insightface" / "model.onnx").write_bytes(b"model")
    monkeypatch.setattr(bn, "DATA", str(data))
    monkeypatch.setattr(bn, "KEY_FILE", str(tmp_path / "backup_key"))
    monkeypatch.setattr(bn, "STARE_FILE", str(tmp_path / "stare.json"))
    cfg = {"backup_dir": str(tmp_path / "out"), "backup_remote": "", "backup_pastreaza": 2, "backup_fete": True}
    monkeypatch.setattr(settings, "get", lambda k: cfg.get(k))
    monkeypatch.setattr(settings, "load", lambda: dict(cfg))
    return data, tmp_path / "out", cfg


def test_creare_si_refacere(mediu, tmp_path):
    data, out, cfg = mediu
    if not _pg_ok():
        pytest.skip("PostgreSQL indisponibil")
    jurnal.insert({"id": "evb1", "t": "2026-10-20 10:00:00", "tip": "detectie", "cam": 5})
    k = bn.cheie()
    assert len(k) == 44 and bn.cheie() == k and oct(os.stat(bn.KEY_FILE).st_mode)[-3:] == "600"
    m = bn.creeaza(data_dir=str(data))
    f = out / m["fisier"]
    assert f.exists() and m["cheie"] == bn.amprenta_cheie() and oct(os.stat(f).st_mode)[-3:] == "600"
    # baza e in PostgreSQL -> in arhiva ca pg/<tabel>.csv, nu ca events.db
    assert "cameras.json" in m["continut"] and "pg/events.csv" in m["continut"] and "faces/persons" in m["continut"]
    assert b"secret" not in f.read_bytes()                      # criptat: parola nu apare in clar
    manifest = json.load(open(str(f)[:-len(".tar.gz.enc")] + ".json"))
    dest = tmp_path / "refacut"
    fis = bn.restaureaza(str(f), k, str(dest), manifest)
    assert (dest / "cameras.json").read_text() == (data / "cameras.json").read_text()
    assert (dest / "faces" / "persons" / "ana" / "1.jpg").read_bytes() == b"jpg"
    assert not (dest / "faces" / "insightface").exists()         # modelele descarcabile nu intra
    assert b"evb1" in (dest / "pg" / "events.csv").read_bytes()  # dump-ul PG contine evenimentul
    assert "cameras.json" in fis and "secret_key" in fis
    assert manifest.get("complet") and manifest.get("pg_randuri", {}).get("events") == 1
    # cheie gresita si continut neconform cu manifestul -> ValueError (nu ascunse)
    with pytest.raises(ValueError):
        bn.restaureaza(str(f), "A" * 43 + "=", str(tmp_path / "x"))
    with pytest.raises(ValueError):
        bn.restaureaza(str(f), k, str(tmp_path / "y"), {"sha256_clar": "0" * 64})


def test_incarca_pg_reface_baza(mediu, tmp_path):
    """Round-trip PostgreSQL: dump -> TRUNCATE -> incarca_pg reface randurile."""
    if not _pg_ok():
        pytest.skip("PostgreSQL indisponibil")
    jurnal.insert({"id": "rt1", "t": "2026-10-20 10:00:00", "tip": "zgomot", "cam": 7})
    pg = tmp_path / "pg"
    pg.mkdir()
    with db.conn() as c:
        cols = bn._coloane_ne_identity(c, "events")
    lista = ", ".join('"%s"' % x for x in cols)
    with db.conn() as c, c.cursor() as cur, cur.copy(
            f'COPY "events" ({lista}) TO STDOUT (FORMAT csv, HEADER)') as cp:
        (pg / "events.csv").write_bytes(b"".join(cp))
    with db.conn() as c:
        c.execute("TRUNCATE events")
    assert jurnal.query() == []
    rez = bn.incarca_pg(str(tmp_path))
    assert rez["events"] == 1 and jurnal.query()[0]["id"] == "rt1"


def test_incarca_pg_atomic(mediu, tmp_path):
    """incarca_pg e atomic: un CSV invalid in lot face rollback, baza ramane neatinsa
    (nu lasa events golit de TRUNCATE)."""
    if not _pg_ok():
        pytest.skip("PostgreSQL indisponibil")
    jurnal.insert({"id": "atom1", "t": "2026-10-20 10:00:00", "tip": "detectie", "cam": 3})
    pg = tmp_path / "pg"
    pg.mkdir()
    with db.conn() as c:
        cols = bn._coloane_ne_identity(c, "events")
    lista = ", ".join('"%s"' % x for x in cols)
    with db.conn() as c, c.cursor() as cur, cur.copy(
            f'COPY "events" ({lista}) TO STDOUT (FORMAT csv, HEADER)') as cp:
        (pg / "events.csv").write_bytes(b"".join(cp))
    # al doilea fisier (tabel existent, dar coloana inexistenta) -> COPY esueaza la mijloc
    (pg / "push.csv").write_bytes(b'"coloana_inexistenta"\nx\n')
    with pytest.raises(Exception):
        bn.incarca_pg(str(tmp_path))
    # events NU a fost golit: TRUNCATE-ul a fost rulat inaintea COPY-ului esuat, dar tranzactia
    # a facut rollback
    assert jurnal.query()[0]["id"] == "atom1"


def _pg_ok():
    try:
        db.ping()
        return True
    except Exception:
        return False


def test_rotatie_lista_si_trimitere(mediu, tmp_path):
    data, out, cfg = mediu
    for _ in range(3):
        m = bn.creeaza(data_dir=str(data), fete=False)
        os.utime(out / m["fisier"])
        import time; time.sleep(1.1)
    assert len(bn.lista()) == 3
    assert bn.roteste(pastreaza=2) == 1 and len(bn.lista()) == 2
    ultima = bn.lista()[0]
    assert "faces/persons" not in ultima["continut"]
    # director montat
    ok, msg = bn.trimite(str(out / ultima["fisier"]), str(tmp_path / "extern"))
    assert ok and (tmp_path / "extern" / ultima["fisier"]).exists()
    # rsync fals
    vazut = {}
    class R: returncode = 0; stderr = ""
    def run_fals(cmd, **kw): vazut["cmd"] = cmd; return R()
    ok, msg = bn.trimite(str(out / ultima["fisier"]), "stefan@casa:/backup/nvr", run=run_fals)
    assert ok and vazut["cmd"][0] == "rsync" and vazut["cmd"][-1] == "stefan@casa:/backup/nvr/"
    assert bn.trimite(str(out / ultima["fisier"]), "") == (None, "fără destinație externă")
    # ruleaza(): stare + manifest cu extern
    cfg["backup_remote"] = str(tmp_path / "extern2")
    m = bn.ruleaza(cine="test")
    assert m["extern"]["ok"] and bn.stare()["ok"] and bn.stare()["ultima"]["fisier"] == m["fisier"]


def _copie_mica(mediu, monkeypatch):
    """O copie v2 cu bucati mici (mai multe jetoane), fara PostgreSQL."""
    data, out, cfg = mediu
    (data / "changes.jsonl").write_bytes(os.urandom(5000))      # necompresibil: >1 bucata
    monkeypatch.setattr(bn, "BUCATA", 1024)
    monkeypatch.setattr(bn, "_dump_pg_in_tar", lambda tar, tmp_dir=None: {})
    m = bn.creeaza(data_dir=str(data), fete=False)
    f = out / m["fisier"]
    return data, f, m, json.load(open(str(f)[:-len(".tar.gz.enc")] + ".json"))


def _jetoane(f):
    import struct
    b = f.read_bytes()
    assert b.startswith(bn.MAGIC_V2)
    i, out = len(bn.MAGIC_V2) + bn.ID_OCTETI, []
    while i < len(b):
        (n,) = struct.unpack(">I", b[i:i + 4])
        out.append(b[i:i + 4 + n])
        i += 4 + n
    return out


def test_v2_in_flux_pe_bucati(mediu, monkeypatch, tmp_path):
    data, f, m, manifest = _copie_mica(mediu, monkeypatch)
    assert manifest["versiune"] == 2 and len(_jetoane(f)) > 3
    assert oct(os.stat(f).st_mode)[-3:] == "600" and not list(f.parent.glob("*.part"))
    fis = bn.restaureaza(str(f), bn.cheie(), str(tmp_path / "r"), manifest)
    assert "changes.jsonl" in fis
    assert (tmp_path / "r" / "changes.jsonl").read_bytes() == (data / "changes.jsonl").read_bytes()


@pytest.mark.parametrize("strica", ["taiata", "mutata", "lipsa", "coada"])
def test_v2_copie_stricata_nu_se_reface(mediu, monkeypatch, tmp_path, strica):
    data, f, m, manifest = _copie_mica(mediu, monkeypatch)
    j = _jetoane(f)
    if strica == "taiata":
        j = j[:-1]                      # fara bucata finala
    elif strica == "mutata":
        j[1], j[2] = j[2], j[1]
    elif strica == "lipsa":
        del j[1]
    else:
        j.append(b"\x00")               # date dupa final
    f.write_bytes(f.read_bytes()[:len(bn.MAGIC_V2) + bn.ID_OCTETI] + b"".join(j))
    dest = tmp_path / "r"
    with pytest.raises(ValueError):
        bn.restaureaza(str(f), bn.cheie(), str(dest))
    assert not dest.exists()            # verificarea integrala inainte de orice scriere


def test_v2_cheie_gresita(mediu, monkeypatch, tmp_path):
    data, f, m, manifest = _copie_mica(mediu, monkeypatch)
    with pytest.raises(ValueError):
        bn.restaureaza(str(f), "A" * 43 + "=", str(tmp_path / "x"))
    with pytest.raises(ValueError):
        bn.restaureaza(str(f), bn.cheie(), str(tmp_path / "y"), {"sha256_clar": "0" * 64})


def test_v1_se_reface_in_continuare(mediu, tmp_path):
    """Copiile scrise de versiunile dinainte (un singur jeton Fernet) raman restaurabile."""
    import io
    import tarfile
    from cryptography.fernet import Fernet
    data, out, cfg = mediu
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(str(data / "cameras.json"), arcname="cameras.json")
    out.mkdir(parents=True, exist_ok=True)
    f = out / "nvr-backup-20260101-000000.tar.gz.enc"
    f.write_bytes(Fernet(bn.cheie().encode()).encrypt(buf.getvalue()))
    fis = bn.restaureaza(str(f), bn.cheie(), str(tmp_path / "r"))
    assert fis == ["cameras.json"] and (tmp_path / "r" / "cameras.json").read_text() == (data / "cameras.json").read_text()


def test_v2_bucatile_altei_copii_sunt_refuzate(mediu, monkeypatch, tmp_path):
    """Doua copii cu aceeasi cheie: o bucata a uneia pusa in cealalta (aceeasi pozitie) e refuzata."""
    import time
    data, f1, m1, man1 = _copie_mica(mediu, monkeypatch)
    time.sleep(1.1)                                  # alt nume de fisier (secunde in nume)
    m2 = bn.creeaza(data_dir=str(data), fete=False)
    f2 = f1.parent / m2["fisier"]
    j1, j2 = _jetoane(f1), _jetoane(f2)
    j1[1] = j2[1]
    f1.write_bytes(f1.read_bytes()[:len(bn.MAGIC_V2) + bn.ID_OCTETI] + b"".join(j1))
    with pytest.raises(ValueError):
        bn.restaureaza(str(f1), bn.cheie(), str(tmp_path / "r"))


def test_v2_lungime_corupta_nu_se_citeste(mediu, monkeypatch, tmp_path):
    import struct
    data, f, m, manifest = _copie_mica(mediu, monkeypatch)
    cap = f.read_bytes()[:len(bn.MAGIC_V2) + bn.ID_OCTETI]
    f.write_bytes(cap + struct.pack(">I", 2**32 - 1) + b"x" * 100)
    with pytest.raises(ValueError):
        bn.restaureaza(str(f), bn.cheie(), str(tmp_path / "r"))


def test_refacerea_completa_incarca_baza_si_muta_fisierele(mediu, tmp_path):
    """Comanda de refacere (bn.refa): staging separat, schema, import atomic verificat, apoi fisierele
    la loc; directorul temporar dispare (revizia R-01)."""
    data, out, cfg = mediu
    if not _pg_ok():
        pytest.skip("PostgreSQL indisponibil")
    (data / "yolo11n.pt").write_bytes(b"model-propriu")
    (data / "finetune" / "labels").mkdir(parents=True)
    (data / "finetune" / "labels" / "a.txt").write_text("0 0.5 0.5 0.1 0.1")
    (data / "scena" / "7").mkdir(parents=True)
    (data / "scena" / "7" / "fundal_invatat.json").write_text("[]")
    jurnal.insert({"id": "ref1", "t": "2026-10-20 10:00:00", "tip": "detectie", "cam": 5})
    m = bn.creeaza(data_dir=str(data))
    assert {"yolo11n.pt", "finetune/labels", "scena/7/fundal_invatat.json"} <= set(m["continut"])
    manifest = json.load(open(str(out / m["fisier"])[:-len(".tar.gz.enc")] + ".json"))
    with db.conn() as c:
        c.execute("TRUNCATE events")
    nou = tmp_path / "instalare-noua"
    nou.mkdir()
    rez = bn.refa(str(out / m["fisier"]), bn.cheie(), str(nou), manifest)
    assert rez["randuri"]["events"] == manifest["pg_randuri"]["events"] and jurnal.query()[0]["id"] == "ref1"
    assert (nou / "yolo11n.pt").read_bytes() == b"model-propriu"
    assert (nou / "finetune" / "labels" / "a.txt").exists() and (nou / "cameras.json").exists()
    assert not (nou / "pg").exists() and not list(nou.glob(".refacere-*"))


def test_refacerea_cu_randuri_diferite_lasa_baza_neatinsa(mediu, tmp_path):
    data, out, cfg = mediu
    if not _pg_ok():
        pytest.skip("PostgreSQL indisponibil")
    jurnal.insert({"id": "atins", "t": "2026-10-20 10:00:00", "tip": "detectie", "cam": 5})
    m = bn.creeaza(data_dir=str(data))
    manifest = json.load(open(str(out / m["fisier"])[:-len(".tar.gz.enc")] + ".json"))
    manifest["pg_randuri"]["events"] += 1                      # manifestul nu se potriveste
    jurnal.insert({"id": "dupa", "t": "2026-10-20 11:00:00", "tip": "detectie", "cam": 5})
    nou = tmp_path / "n"
    nou.mkdir()
    with pytest.raises(ValueError):
        bn.refa(str(out / m["fisier"]), bn.cheie(), str(nou), manifest)
    assert {e["id"] for e in jurnal.query()} == {"atins", "dupa"}  # rollback: baza cum era
    assert not (nou / "cameras.json").exists()                   # fisierele nu s-au mutat


def test_eroarea_de_scriere_la_sincronizare_nu_publica_copia(mediu, monkeypatch, tmp_path):
    """ENOSPC raportat la fdatasync: copia NU iese „reusita”, temporarul dispare (revizia R-02)."""
    import errno
    data, f, m, manifest = _copie_mica(mediu, monkeypatch)
    inainte = sorted(p.name for p in f.parent.iterdir())

    def plin(fd):
        raise OSError(errno.ENOSPC, "disc plin")
    monkeypatch.setattr(os, "fdatasync", plin)
    (data / "changes.jsonl").write_bytes(os.urandom(30000))   # > 8 bucati: trece prin sincronizare
    with pytest.raises(OSError):
        bn.creeaza(data_dir=str(data), fete=False)
    assert sorted(p.name for p in f.parent.iterdir()) == inainte  # nicio copie noua, niciun .part


def test_prefix_necunoscut_respins_fara_citire_integrala(mediu, tmp_path):
    data, out, cfg = mediu
    out.mkdir(parents=True, exist_ok=True)
    f = out / "nvr-backup-20260101-000000.tar.gz.enc"
    f.write_bytes(b"OVBK3\n" + b"x" * 1000)                     # magie stricata
    with pytest.raises(ValueError):
        bn.restaureaza(str(f), bn.cheie(), str(tmp_path / "r"))


def test_v1_prea_mare_pentru_memoria_disponibila(mediu, monkeypatch, tmp_path):
    from cryptography.fernet import Fernet
    data, out, cfg = mediu
    out.mkdir(parents=True, exist_ok=True)
    f = out / "nvr-backup-20260101-000000.tar.gz.enc"
    f.write_bytes(Fernet(bn.cheie().encode()).encrypt(b"x" * 1000))
    monkeypatch.setattr(bn, "memorie_disponibila", lambda: 100)
    with pytest.raises(ValueError, match="WEB_MEM=0"):
        bn.restaureaza(str(f), bn.cheie(), str(tmp_path / "r"))


def test_copia_intrerupta_lasa_marcaj_si_partialele_se_curata(mediu, monkeypatch):
    data, out, cfg = mediu
    out.mkdir(parents=True, exist_ok=True)
    (out / "nvr-backup-20260101-000000.tar.gz.enc.part").write_bytes(b"jumatate")
    os.utime(out / "nvr-backup-20260101-000000.tar.gz.enc.part", (1, 1))   # veche: a unei copii moarte
    (out / "nvr-backup-20260102-000000.tar.gz.enc.part").write_bytes(b"in curs")  # proaspata: alt proces
    monkeypatch.setattr(bn, "creeaza", lambda **k: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):                     # oprire la mijloc (nu Exception)
        bn.ruleaza(cine="test")
    assert bn.intrerupta() and [p.name for p in out.glob("*.part")] == ["nvr-backup-20260102-000000.tar.gz.enc.part"]


def test_refacerea_peste_montari_separate_copiaza_si_pastreaza_cheia(mediu, tmp_path, monkeypatch):
    """os.replace intre doua montari da EXDEV (Compose monteaza finetune/, scena/, faces/ separat):
    _muta copiaza langa destinatie si redenumeste acolo (revizia 3, T-01); cheia copiei se salveaza
    ca cheie a instalarii (T-05); schema_versiuni nu se incarca din copie (T-12)."""
    import errno
    data, out, cfg = mediu
    if not _pg_ok():
        pytest.skip("PostgreSQL indisponibil")
    (data / "finetune" / "labels").mkdir(parents=True)
    (data / "finetune" / "labels" / "a.txt").write_text("0 0.5 0.5 0.1 0.1")
    m = bn.creeaza(data_dir=str(data))
    manifest = json.load(open(str(out / m["fisier"])[:-len(".tar.gz.enc")] + ".json"))
    real = os.replace

    def exdev(src, dst):
        if "/.refacere-" in str(src) and "/finetune/" in str(dst):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real(src, dst)
    monkeypatch.setattr(bn.os, "replace", exdev)
    nou = tmp_path / "noua"
    nou.mkdir()
    with db.conn() as c:
        inainte = c.execute("SELECT count(*) FROM schema_versiuni").fetchone()[0]
    rez = bn.refa(str(out / m["fisier"]), bn.cheie(), str(nou), manifest)
    assert (nou / "finetune" / "labels" / "a.txt").read_text().startswith("0 0.5")
    assert not list(nou.glob(".refacere-*")) and not list(nou.rglob("*.refacere-part"))
    assert (nou / "backup_key").read_text().strip() == bn.cheie() and oct(os.stat(nou / "backup_key").st_mode)[-3:] == "600"
    assert "schema_versiuni" not in rez["randuri"]
    with db.conn() as c:
        assert c.execute("SELECT count(*) FROM schema_versiuni").fetchone()[0] == inainte


def test_refacerea_cu_copie_ilizibila_nu_lasa_director_temporar(mediu, tmp_path):
    data, out, cfg = mediu
    out.mkdir(parents=True, exist_ok=True)
    f = out / "nvr-backup-20260101-000000.tar.gz.enc"
    f.write_bytes(b"OVBK2\n" + b"\0" * 20)
    nou = tmp_path / "n"
    nou.mkdir()
    with pytest.raises(ValueError):
        bn.refa(str(f), bn.cheie(), str(nou))
    assert list(nou.iterdir()) == []


def test_schemele_acopera_toate_modulele_cu_migrari():
    """Un modul nou care isi creeaza tabele (db.aplica) trebuie sa intre si in bn._SCHEME, altfel o
    refacere pe o baza goala n-ar avea unde incarca tabelele lui (revizia 3, T-12)."""
    import glob
    import re
    app = os.path.join(os.path.dirname(__file__), "..", "app")
    cu_migrari = set()
    for p in glob.glob(os.path.join(app, "*.py")):
        mod = os.path.basename(p)[:-3]
        if mod in ("db", "semantic_pg"):        # db: doar exemplul din docstring; semantic_pg: prototip pe baza de test
            continue
        if re.search(r"^\s+db\.aplica\(", open(p, encoding="utf-8").read(), re.M):
            cu_migrari.add(mod)
    assert cu_migrari == {m for m, _ in bn._SCHEME}


def test_refacerea_cu_baza_oprita_nu_despacheteaza_nimic(mediu, tmp_path, monkeypatch):
    """Q-01: baza nu raspunde -> mesaj clar, nimic despachetat (copia in clar nu ramane pe disc)."""
    data, out, cfg = mediu
    out.mkdir(parents=True, exist_ok=True)
    f = out / "nvr-backup-20260101-000000.tar.gz.enc"
    f.write_bytes(b"OVBK2\n" + b"\0" * 20)
    monkeypatch.setattr(db, "ping", lambda: (_ for _ in ()).throw(RuntimeError("PoolTimeout")))
    nou = tmp_path / "n"
    nou.mkdir()
    with pytest.raises(ValueError, match="baza de date nu răspunde"):
        bn.refa(str(f), bn.cheie(), str(nou))
    assert list(nou.iterdir()) == []


def test_eroare_postgres_dupa_despachetare_curata_directorul(mediu, tmp_path, monkeypatch):
    data, out, cfg = mediu
    if not _pg_ok():
        pytest.skip("PostgreSQL indisponibil")
    m = bn.creeaza(data_dir=str(data))
    monkeypatch.setattr(bn, "schema_completa", lambda: (_ for _ in ()).throw(RuntimeError("PoolTimeout")))
    nou = tmp_path / "n"
    nou.mkdir()
    (nou / ".refacere-20200101-000000").mkdir()               # incercare veche: se curata (Q-07)
    with pytest.raises(ValueError, match="înainte de a schimba ceva"):
        bn.refa(str(out / m["fisier"]), bn.cheie(), str(nou))
    assert list(nou.iterdir()) == []


def test_muta_peste_montare_nu_lasa_partial_la_disc_plin(tmp_path, monkeypatch):
    import errno
    src, dst = tmp_path / "a", tmp_path / "b"
    src.write_bytes(b"x" * 100)
    monkeypatch.setattr(bn.os, "replace", lambda a, b: (_ for _ in ()).throw(OSError(errno.EXDEV, "cross")))

    def plin(a, b):
        open(b, "wb").write(b"jum")
        raise OSError(errno.ENOSPC, "disc plin")
    monkeypatch.setattr(bn.shutil, "copy2", plin)
    with pytest.raises(OSError):
        bn._muta(str(src), str(dst))
    assert src.exists() and not (tmp_path / "b.refacere-part").exists()


def test_inlocuieste_cheia_pastreaza_vechea(tmp_path):
    (tmp_path / "backup_key").write_text("veche\n")
    spuse = []
    bn._pastreaza_cheia("noua", str(tmp_path), spuse.append)
    assert (tmp_path / "backup_key").read_text().strip() == "veche" and "--inlocuieste-cheia" in spuse[-1]
    bn._pastreaza_cheia("noua", str(tmp_path), spuse.append, inlocuieste=True)
    assert (tmp_path / "backup_key").read_text().strip() == "noua"
    assert [p.read_text().strip() for p in tmp_path.glob("backup_key.*")] == ["veche"]


def test_lacat_ocupat_refuza_fara_stare_si_director_nescriibil_alerteaza(mediu, monkeypatch, tmp_path):
    """Q-02: alt proces tine lacatul -> CopieInCurs, starea neatinsa; un director in care nu se poate
    scrie -> copie esuata + alerta (nu „ruleaza deja”)."""
    import fcntl
    import escaladare
    data, out, cfg = mediu
    alerte = []
    monkeypatch.setattr(escaladare, "alerta", lambda tip, text, **k: alerte.append(text))
    out.mkdir(parents=True, exist_ok=True)
    tinut = open(out / ".copie.lock", "a")
    fcntl.flock(tinut.fileno(), fcntl.LOCK_EX)
    try:
        with pytest.raises(bn.CopieInCurs):
            bn.ruleaza(cine="test")
        assert bn.stare() == {} and alerte == []
    finally:
        tinut.close()
    cfg["backup_dir"] = str(tmp_path / "nu-se-poate")
    real = open

    def refuz(p, *a, **k):
        if str(p).endswith(".copie.lock"):
            raise PermissionError(13, "doar citire")
        return real(p, *a, **k)
    monkeypatch.setattr("builtins.open", refuz)
    with pytest.raises(PermissionError):
        bn.ruleaza(cine="test")
    monkeypatch.setattr("builtins.open", real)
    assert bn.stare()["ok"] is False and alerte and "EȘUAT" in alerte[-1]


def test_reluarea_se_face_o_singura_data_si_episodul_se_inchide_la_orice_reusita(mediu, monkeypatch):
    """Q-03 / T-04: a doua intrerupere nu se reia si anunta fara episod; episodul deschis la prima se
    inchide la urmatoarea copie reusita, oricine o porneste."""
    import escaladare
    data, out, cfg = mediu
    alerte = []
    monkeypatch.setattr(escaladare, "alerta", lambda tip, text, **k: alerte.append((k.get("episod"), k.get("rezolvat"))))
    reluari = []
    monkeypatch.setattr(bn, "ruleaza", lambda **k: reluari.append(k.get("cine")))
    monkeypatch.setattr(bn.time, "sleep", lambda s: (_ for _ in ()).throw(SystemExit()) if s == 60 else None)
    bn._stare({"in_curs": 1.0, "in_curs_de": "reluare"})
    monkeypatch.setattr(bn.threading, "Thread", lambda target, **k: type("T", (), {"start": lambda self: target()})())
    with pytest.raises(SystemExit):
        bn.start()
    assert reluari == [] and alerte == [(None, None)]          # a doua: fara reluare, fara episod
    assert bn.stare()["episod_intrerupt"] and not bn.intrerupta()
    monkeypatch.undo()


def test_legatura_rupta_se_sare_si_copia_merge(mediu, monkeypatch, tmp_path):
    """V-02: cu dereference, o legatura rupta oprea toata copia de noapte."""
    data, out, cfg = mediu
    monkeypatch.setattr(bn, "_dump_pg_in_tar", lambda tar, tmp_dir=None: {})
    os.symlink(str(tmp_path / "nu-exista"), str(data / "plates" / "rupta.jpg"))
    m = bn.creeaza(data_dir=str(data), fete=False)
    fis = bn.restaureaza(str(out / m["fisier"]), bn.cheie(), str(tmp_path / "r"))
    assert "plates/known.json" in fis and "plates/rupta.jpg" not in fis


def test_copie_acum_cat_ruleaza_alta_raspunde_imediat(mediu, monkeypatch):
    """V-04: acelasi proces, copia de noapte in curs -> CopieInCurs pe loc, fara a doua copie."""
    data, out, cfg = mediu
    assert bn._lock.acquire(blocking=False)
    try:
        with pytest.raises(bn.CopieInCurs):
            bn.ruleaza(cine="admin")
    finally:
        bn._lock.release()


def test_fisier_sters_intre_listare_si_arhivare_nu_opreste_copia(mediu, monkeypatch, tmp_path):
    """W-03: o eticheta stearsa din interfata cat ruleaza copia se sare, copia reuseste."""
    import tarfile
    data, out, cfg = mediu
    monkeypatch.setattr(bn, "_dump_pg_in_tar", lambda tar, tmp_dir=None: {})
    (data / "plates" / "dispare.jpg").write_bytes(b"x")
    real = tarfile.TarFile.add

    def add(self, name, *a, **k):
        if str(name).endswith("dispare.jpg"):
            os.remove(name)
        return real(self, name, *a, **k)
    monkeypatch.setattr(tarfile.TarFile, "add", add)
    m = bn.creeaza(data_dir=str(data), fete=False)
    fis = bn.restaureaza(str(out / m["fisier"]), bn.cheie(), str(tmp_path / "r"))
    assert "plates/known.json" in fis and "plates/dispare.jpg" not in fis
