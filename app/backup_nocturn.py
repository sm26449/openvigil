#!/usr/bin/env python3
"""Copia nocturna CRIPTATA a starii: tot ce nu se poate reface (configuratie, conturi,
reguli, jurnalul de evenimente, marcaje, dosare, biblioteca de fete, harta, amprentele
segmentelor), intr-o arhiva tar.gz criptata (Fernet: AES-128-CBC + HMAC), cu cheia
instalarii din data/backup_key (generata o data, 0600 — de pastrat SEPARAT, altfel
copia e inutila). Inregistrarile, pozele si modelele descarcabile NU intra.

Local: `backup_dir` (implicit data/backup), ultimele `backup_pastreaza` copii. In afara
casei: `backup_remote` = tinta rsync (user@host:/cale, cheia SSH a utilizatorului
serviciului) sau un director montat; copia pleaca imediat dupa ce e scrisa local.
Ruleaza zilnic la `backup_ora` dintr-un fir al nvr-web, sau la cerere (job „backup").
Refacerea: `restaureaza(fisier, cheie, destinatie)` — testata in tests/test_backup_nocturn.py
(creare -> refacere -> comparare), adica „testul de restaurare in CI".

Formatul (versiunea 2, din 2.2.1): arhiva se construieste IN FLUX — tar.gz -> bucati de 8 MB
criptate fiecare cu Fernet -> fisier. Memoria ramane cateva zeci de MB oricat de mare e copia
(versiunea 1 tinea toata arhiva in RAM de trei ori: ~20 GB pentru o copie de 2,6 GB), iar pe
discul copiilor nu ajunge nimic in clar. Fisierul: MAGIC_V2, apoi [lungime 4 octeti][jeton
Fernet] pe bucata; in clarul fiecarui jeton stau indexul bucatii si marcajul de final, deci o
bucata lipsa, mutata sau o copie taiata nu trece la refacere. Copiile vechi (un singur jeton
Fernet) se refac in continuare.
"""
import hashlib
import io
import json
import os
import shutil
import subprocess
import tarfile
import threading
import time
import csv
import re
import struct
import tempfile
import logare
from i18n import t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
KEY_FILE = os.path.join(DATA, "backup_key")
STARE_FILE = os.path.join(DATA, "backup_stare.json")
PREFIX = "nvr-backup-"
# ce intra: fisiere si directoare RELATIVE la data/ (cele care lipsesc se sar)
FISIERE = ["cameras.json", "settings.json", "detect.json", "users.json", "rules.json",
           "incidents.json", "cases.json", "mod.json", "harta.json", "continuity.json",
           "stationar.json", "rule_last_fire.json", "noise_stats.json", "changes.jsonl",
           "secret_key", "push_vapid.json", "vmd_backup.json", "stream_backup.json", "sunete/lista.json", "foc_verdicte.json",
           "locuri_fixe.json"]
DIRECTOARE = ["plates", "harta", "cases", "semantic-feedback"]  # exemplele umane se pastreaza cu baza
FETE = ["faces/persons", "faces/embeddings.json", "faces/log.jsonl", "faces/unknown"]
# Detectorul propriu: modelul activ (antrenat local, ~40 MB) si etichetele puse de om (nu se pot
# reface). Fara ele, o instalare refacuta isi recapata conturile, dar nu comportamentul detectorului.
# Pozele setului (sute de MB) doar cu `backup_dataset`; rularile vechi (runs/) nu intra.
MODEL = ["yolo11n.pt", "finetune/clase.json", "finetune/dataset.yaml", "finetune/nesigure.json",
         "finetune/labels"]
DATASET = ["finetune/images"]
# exemplele invatate din verdicte pentru „Invata scena”, pe camera (cativa MB in total)
SCENA_INVATATA = ("fundal_invatat.npy", "fundal_invatat.json")
# Baza de date (events, segmente, jobs, push, marcaje, vectori) e in PostgreSQL din 2.0.0:
# intra in arhiva ca pg/<tabel>.csv — dump logic prin COPY, fara binare externe (vezi
# _dump_pg_in_tar); refacerea cu incarca_pg().
_lock = threading.Lock()
_BINARY_TABLES = {'semantic_vectors'}
MAGIC_V2 = b"OVBK2\n"          # un jeton Fernet incepe cu „gAAAA”: nu se confunda cu v1
BUCATA = 8 * 1024 * 1024        # clarul unei bucati criptate
_ANTET = struct.Struct(">16sQB")  # id-ul copiei + indexul bucatii + 1 = ultima
ID_OCTETI = 16


class _ScriereCriptata:
    """Fisier doar-scriere pentru tarfile ("w|gz"): ce primeste se cripteaza pe bucati de BUCATA
    si se scrie imediat. `inchide()` scrie ultima bucata (marcata), chiar goala."""

    def __init__(self, f, fernet):
        self.f, self.fernet = f, fernet
        self.buf = bytearray()
        self.n = 0
        self.sha = hashlib.sha256()
        self.clar = 0
        # id-ul aleator al copiei, in clar dupa MAGIC si in clarul FIECAREI bucati: bucatile a doua
        # copii facute cu aceeasi cheie nu se pot amesteca (aceeasi pozitie, alta copie = refuzata)
        self.id = os.urandom(ID_OCTETI)
        f.write(MAGIC_V2 + self.id)

    def write(self, b):
        self.sha.update(b)
        self.clar += len(b)
        self.buf += b
        while len(self.buf) >= BUCATA:
            self._bucata(bytes(self.buf[:BUCATA]), False)
            del self.buf[:BUCATA]
        return len(b)

    def _bucata(self, date, ultima):
        jeton = self.fernet.encrypt(_ANTET.pack(self.id, self.n, ultima) + date)
        self.f.write(struct.pack(">I", len(jeton)))
        self.f.write(jeton)
        self.n += 1
        if self.n % 8 == 0:
            self._elibereaza_cache()

    def _elibereaza_cache(self):
        """Copia (~3,5 GB) nu se mai citeste dupa scriere: o scoatem din cache-ul de fisiere pe masura
        ce o scriem, altfel ar alunga din memorie ce chiar se foloseste (vectorii bazei, pozele
        recente) — pe o masina de 32 GB, cautarea semantica ar ramane rece dupa fiecare copie."""
        try:
            fd = self.f.fileno()
        except (AttributeError, OSError, ValueError):
            return                       # fisier fara descriptor (teste)
        # flush si fdatasync PROPAGA erorile: un disc plin sau o eroare de I/O raportata aici (pe
        # unele sisteme o singura data) altfel s-ar pierde, iar copia ar iesi „reusita” (revizia R-02)
        self.f.flush()
        os.fdatasync(fd)
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        except (AttributeError, OSError):
            pass                         # doar un sfat: lipsa lui nu strica nimic

    def inchide(self):
        self._bucata(bytes(self.buf), True)
        self.buf.clear()


def _bucati(f, fernet):
    """Bucatile in clar ale unei copii v2 (dupa MAGIC_V2), in ordine; ridica ValueError la cheie
    gresita, bucata corupta, lipsa, mutata, din alta copie, copie taiata sau date dupa final."""
    from cryptography.fernet import InvalidToken
    id_copie = f.read(ID_OCTETI)
    if len(id_copie) < ID_OCTETI:
        raise ValueError(t("copia e incompletă sau are bucăți lipsă"))
    n = 0
    while True:
        h = f.read(4)
        if len(h) < 4:
            raise ValueError(t("copia e incompletă sau are bucăți lipsă"))
        (lung,) = struct.unpack(">I", h)
        if lung > 2 * BUCATA:            # inainte de citire: o lungime corupta nu aduce GB in memorie
            raise ValueError(t("copia e incompletă sau are bucăți lipsă"))
        jeton = f.read(lung)
        if len(jeton) < lung:
            raise ValueError(t("copia e incompletă sau are bucăți lipsă"))
        try:
            clar = fernet.decrypt(jeton)
        except InvalidToken:
            raise ValueError(t("cheie greșită sau fișier corupt"))
        if len(clar) < _ANTET.size:
            raise ValueError(t("copia e incompletă sau are bucăți lipsă"))
        idc, idx, ultima = _ANTET.unpack_from(clar)
        if idc != id_copie or idx != n:
            raise ValueError(t("copia e incompletă sau are bucăți lipsă"))
        yield memoryview(clar)[_ANTET.size:]
        n += 1
        if ultima:
            if f.read(1):
                raise ValueError(t("copia e incompletă sau are bucăți lipsă"))
            return


class _CitireCriptata:
    """Fisier doar-citire pentru tarfile ("r|gz") peste _bucati; tine SHA-256 al clarului."""

    def __init__(self, f, fernet):
        self.it = _bucati(f, fernet)
        self.cur = memoryview(b"")
        self.sha = hashlib.sha256()

    def read(self, size=-1):
        parti = []
        while size != 0:
            if not self.cur:
                try:
                    self.cur = next(self.it)
                except StopIteration:
                    break
                self.sha.update(self.cur)
                continue
            n = len(self.cur) if size < 0 else min(size, len(self.cur))
            parti.append(self.cur[:n])
            self.cur = self.cur[n:]
            if size > 0:
                size -= n
        return b"".join(parti)


def _copy_in_tar(tar, c, query, arcname, tmp_dir):
    """Rezultatul unui COPY ... TO STDOUT ca membru al arhivei. tarfile cere marimea inainte de
    continut, deci trece printr-un fisier temporar (in RAM pana la 8 MB) in `tmp_dir` — sub
    DATA, care e criptat pe disc, nu in /tmp."""
    with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024, dir=tmp_dir) as date:
        with c.cursor() as cur, cur.copy(query) as cp:
            for chunk in cp:
                date.write(chunk)
        info = tarfile.TarInfo(name=arcname)
        info.size = date.tell()
        info.mtime = int(time.time())
        date.seek(0)
        tar.addfile(info, date)


def _pg_arcname(table):
    return f"pg/{table}.{'bin' if table in _BINARY_TABLES else 'csv'}"


def cheie(genereaza=True):
    """Cheia Fernet a instalarii (base64, 44 caractere)."""
    try:
        with open(KEY_FILE) as f:
            k = f.read().strip()
            if k:
                return k
    except FileNotFoundError:
        pass
    if not genereaza:
        return None
    from cryptography.fernet import Fernet
    k = Fernet.generate_key().decode()
    fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(k + "\n")
    return k


def amprenta_cheie(k=None):
    k = k or cheie()
    return hashlib.sha256(k.encode()).hexdigest()[:12]


def backup_dir():
    import settings
    return (settings.get("backup_dir") or "").strip() or os.path.join(DATA, "backup")


def _coloane(c, tabel):
    """(coloane ne-identity, coloane identity) ale unui tabel, in ordinea definitiei.
    La refacere pastram doar coloanele ne-identity (identity-ul il regenereaza PostgreSQL);
    coloanele identity le folosim doar ca sa ORDONAM dump-ul, ca refacerea sa pastreze
    ordinea randurilor (ex. evenimente din aceeasi secunda)."""
    rows = c.execute(
        "SELECT column_name, is_identity FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position",
        (tabel,)).fetchall()
    ne = [r[0] for r in rows if r[1] == "NO"]
    ident = [r[0] for r in rows if r[1] == "YES"]
    return ne, ident


def _coloane_ne_identity(c, tabel):
    """Doar coloanele ne-identity (pastrata pentru compatibilitate / teste)."""
    return _coloane(c, tabel)[0]


def _dump_pg_in_tar(tar, tmp_dir=None):
    """Dump logic al bazei PostgreSQL in arhiva: pg/<tabel>.csv (COPY ... CSV HEADER, fara
    coloanele IDENTITY, fara binare externe gen pg_dump). Toate tabelele se citesc din ACELASI
    snapshot (o singura tranzactie REPEATABLE READ READ ONLY), ordonate dupa identity ca
    refacerea sa pastreze ordinea. Orice eroare se PROPAGA — o copie fara baza relationala nu
    trebuie sa para reusita. Intoarce {tabel: nr_randuri}."""
    import db
    import fcntl
    import semantic_feedback
    randuri = {}
    # Incepem snapshotul relational si copiem imaginile sub lock-ul scurt al
    # editorului. Restul dumpului (vectorii mari) continua dupa eliberarea lui.
    with semantic_feedback.write_lock() as feedback_lock, db.tx() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        tabele = sorted(r[0] for r in c.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname='public'").fetchall())
        if 'semantic_feedback' in tabele:
            for image_id, in c.execute('SELECT DISTINCT image_id FROM semantic_feedback').fetchall():
                if not re.fullmatch(r'[a-f0-9]{64}',image_id):
                    raise ValueError('identificator de imagine invatat invalid')
                image=semantic_feedback.IMAGE_DIR/(image_id+'.jpg')
                tar.add(image,arcname='semantic-feedback/'+image_id+'.jpg',recursive=False)
        fcntl.flock(feedback_lock.fileno(),fcntl.LOCK_UN)
        for tabel in tabele:
            cols, ident = _coloane(c, tabel)
            if not cols:
                continue
            lista = ", ".join(f'"{x}"' for x in cols)
            ordine = (" ORDER BY " + ", ".join(f'"{x}"' for x in ident)) if ident else ""
            if tabel in _BINARY_TABLES:
                # COPY binar pastreaza float32; nu dilatam vectorii in miliarde de cifre CSV.
                _copy_in_tar(tar, c, f'COPY (SELECT {lista} FROM "{tabel}"{ordine}) TO STDOUT (FORMAT BINARY)',
                             _pg_arcname(tabel), tmp_dir)
                header=json.dumps(cols).encode()
                info=tarfile.TarInfo(name=f'pg/{tabel}.columns.json');info.size=len(header)
                tar.addfile(info,io.BytesIO(header))
                randuri[tabel]=c.execute(f'SELECT count(*) FROM "{tabel}"').fetchone()[0]
                continue
            _copy_in_tar(tar, c, f'COPY (SELECT {lista} FROM "{tabel}"{ordine}) TO STDOUT (FORMAT csv, HEADER)',
                         f"pg/{tabel}.csv", tmp_dir)
            randuri[tabel] = c.execute(f'SELECT count(*) FROM "{tabel}"').fetchone()[0]
    return randuri


def incarca_pg(dir_sursa, asteptat=None, sari=()):
    """Incarca inapoi in PostgreSQL CSV-urile pg/<tabel>.csv dintr-un director extras de
    restaureaza() (refacere / cutover). ATOMIC: validam toate fisierele INAINTE de orice
    mutatie, apoi TRUNCATE + COPY FROM pentru toate tabelele INTR-O SINGURA TRANZACTIE — un CSV
    invalid sau o cadere la mijloc face rollback si lasa baza NEATINSA (altfel un TRUNCATE in
    autocommit ar lasa un tabel gol). Intoarce {tabel: nr_randuri}."""
    import db
    d = os.path.join(dir_sursa, "pg")
    if not os.path.isdir(d):
        d = dir_sursa
    fisiere = sorted(fn for fn in os.listdir(d) if fn.endswith((".csv",'.bin')) and fn[:-4] not in sari)
    if not fisiere:
        raise ValueError("nicio tabela de incarcat (pg/*.csv lipseste)")
    # Validam antetele inainte de mutatie; datele mari se transmit in flux, nu integral in RAM.
    incarcari = []
    for fn in fisiere:
        path=os.path.join(d,fn)
        table=fn[:-4]
        if fn.endswith('.bin'):
            if table not in _BINARY_TABLES:
                raise ValueError('tabel binar necunoscut')
            with open(path,'rb') as f:
                if f.read(11)!=b'PGCOPY\n\xff\r\n\0':
                    raise ValueError('antet COPY binar invalid')
            with open(os.path.join(d,table+'.columns.json')) as f:
                columns=json.load(f)
            fmt='BINARY'
        else:
            with open(path,'r',newline='') as f:
                columns=next(csv.reader(f),[])
            fmt='csv, HEADER'
        if not isinstance(columns,list) or not columns or not all(isinstance(x,str) for x in columns):
            raise ValueError(f'{fn}: antet lipsa sau invalid')
        with db.conn() as c:
            allowed=_coloane_ne_identity(c,table)
        if not set(columns)<=set(allowed) or len(columns)!=len(set(columns)):
            raise ValueError(f'{fn}: coloane necunoscute sau repetate')
        incarcari.append((table,columns,path,fmt))
    rez = {}
    from psycopg import sql
    with db.tx() as c:                                   # rollback automat la orice exceptie
        # Golirea simultana respecta relatiile FK; la incarcare, parintii preced copiii.
        dependencies = c.execute(
            "SELECT conrelid::regclass::text, confrelid::regclass::text "
            "FROM pg_constraint WHERE contype='f'"
        ).fetchall()
        pending = {item[0]: item for item in incarcari}
        ordered = []
        while pending:
            ready = [name for name in pending if not any(
                child == name and parent in pending and parent != child
                for child, parent in dependencies)]
            if not ready:
                raise ValueError('relatii circulare intre tabelele din backup')
            for name in ready:
                ordered.append(pending.pop(name))
        incarcari = ordered
        c.execute(sql.SQL('TRUNCATE {}').format(
            sql.SQL(',').join(sql.Identifier(t) for t,_,_,_ in incarcari)))
        for tabel,cols,path,fmt in incarcari:
            query=sql.SQL('COPY {} ({}) FROM STDIN (FORMAT '+fmt+')').format(
                sql.Identifier(tabel),sql.SQL(',').join(map(sql.Identifier,cols)))
            with open(path,'rb') as f,c.cursor() as cur,cur.copy(query) as cp:
                while chunk:=f.read(1024*1024):
                    cp.write(chunk)
        if any(t=='semantic_tasks' for t,_,_,_ in incarcari):
            c.execute("UPDATE semantic_tasks SET state='pending',generation=generation+1,lease_token=NULL,lease_until=NULL, "
                      "available_at=clock_timestamp() WHERE state='running'")
        for tabel,_,_,_ in incarcari:
            rez[tabel] = c.execute(sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier(tabel))).fetchone()[0]
        # `asteptat` = pg_randuri din manifest: o diferenta ridica INAINTE de commit (rollback, baza
        # ramane cum era), nu dupa ce a fost deja inlocuita
        dif = {tb: (n, rez.get(tb)) for tb, n in (asteptat or {}).items() if tb not in sari and rez.get(tb) != n}
        if dif:
            raise ValueError(t("rândurile încărcate nu corespund manifestului: {d}", d=dif))
    return rez


# modulele care isi creeaza schema in PostgreSQL (fiecare cu MIGRARI proprii): o baza goala le
# primeste pe toate inainte de import, ca la prima pornire a serviciilor
_SCHEME = (("jurnal", "_init"), ("marcaje", "_init"), ("cases", "_init"), ("jobs", "_init"),
           ("probe", "_init"), ("lant", "_init"), ("push", "_init"), ("explicatie", "_init"), ("scorer_fp", "_init"),
           ("partajare", "_init"), ("vizite", "_init"),
           ("semantic_store", "init"), ("semantic_feedback", "init"))


def schema_completa():
    import importlib
    for mod, fn in _SCHEME:
        getattr(importlib.import_module(mod), fn)()


def _muta(src, dst):
    """Muta un fisier la locul lui, atomic. In Compose, finetune/, scena/, faces/ si celelalte
    directoare mari sunt montari separate chiar sub acelasi DATA_DIR: redenumirea dintre doua montari
    pica (EXDEV). Atunci copiem langa destinatie (aceeasi montare), sincronizam si redenumim acolo
    (revizia 3, T-01)."""
    import errno
    try:
        os.replace(src, dst)
        return
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
    tmp = dst + ".refacere-part"
    try:
        shutil.copy2(src, tmp)
        with open(tmp, "rb") as f:
            os.fsync(f.fileno())
        os.replace(tmp, dst)
    except BaseException:
        try:
            os.remove(tmp)               # nu lasam o copie partiala langa destinatie (Q-07)
        except OSError:
            pass
        raise
    os.remove(src)


def _pastreaza_cheia(k, data_dir, spune, inlocuieste=False):
    """Cheia data la refacere devine cheia instalarii: fara ea, copiile de dupa refacere s-ar cripta
    cu o cheie noua, generata in tacere, pe care nu o are nimeni notata (revizia 3, T-05)."""
    cale = os.path.join(data_dir, "backup_key")
    k = (k or "").strip()
    try:
        with open(cale) as f:
            exista = f.read().strip()
    except FileNotFoundError:
        exista = None
    if exista is None:
        fd = os.open(cale, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(k + "\n")
        spune(t("cheia copiei a fost salvată ca cheie a instalării (data/backup_key)"))
    elif exista != k and inlocuieste:
        vechi = cale + "." + time.strftime("%Y%m%d-%H%M%S")
        os.replace(cale, vechi)
        fd = os.open(cale, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(k + "\n")
        spune(t("cheia copiei a înlocuit cheia instalării; cea veche e în {v}", v=vechi))
    elif exista != k:
        spune(t("ATENȚIE: data/backup_key există și e alta decât cheia acestei copii (probabil generată de instalarea goală); copiile următoare folosesc cheia existentă. Ca să folosească și ele cheia copiei, rulează din nou cu --inlocuieste-cheia."))


def refa(cale, k, data_dir, manifest=None, baza=True, spune=None, inlocuieste_cheia=False):
    """Refacerea COMPLETA a unei instalari dintr-o copie, cu serviciile oprite (web, ai, record,
    go2rtc; baza pornita), gandita pentru o instalare GOALA (peste una existenta e o contopire:
    ce nu e in copie ramane):

    1. verifica si despacheteaza copia intr-un director nou `<data>/.refacere-<ora>` (nu peste data/;
       acolo `pg/` s-ar suprapune cu directorul bazei, iar o eroare la mijloc ar lasa jumatate scris);
    2. creeaza schema in PostgreSQL (o baza goala o primeste ca la prima pornire);
    3. incarca tabelele intr-o singura tranzactie si compara randurile cu manifestul inainte de commit
       (`schema_versiuni` nu: schema tocmai creata e a versiunii instalate, nu a copiei — T-12);
    4. abia apoi muta fisierele la locul lor (fiecare atomic, si peste montari separate) si sterge
       directorul temporar; cheia copiei devine cheia instalarii daca aceasta nu are una.

    O eroare inainte de pasul 4 sterge directorul temporar si lasa data/ si baza cum erau. O eroare
    in pasul 4 lasa baza refacuta si fisierele ramase in directorul temporar: comanda se poate relua
    (incarcarea e idempotenta). Erorile ies ca ValueError cu mesaj. Intoarce {fisiere, randuri}."""
    spune = spune or (lambda m: None)
    if baza:
        import db
        try:
            db.ping()                    # inainte sa despachetam GB in clar: baza chiar raspunde?
        except Exception as e:
            raise ValueError(t("baza de date nu răspunde ({e}); pornește-o (docker compose up -d db) și rulează din nou. Nu am schimbat nimic.",
                               e=str(e)[:120]))
    for vechi in sorted(os.listdir(data_dir)):
        if vechi.startswith(".refacere-"):  # o incercare anterioara oprita la mijloc (Q-07)
            shutil.rmtree(os.path.join(data_dir, vechi), ignore_errors=True)
            spune(t("am șters directorul unei încercări anterioare: {d}", d=vechi))
    staging = os.path.join(data_dir, ".refacere-" + time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(staging)
    spune(t("verific și despachetez copia în {d}", d=staging))
    try:
        fisiere = restaureaza(cale, k, staging, manifest)
        randuri = {}
        if baza and os.path.isdir(os.path.join(staging, "pg")):
            spune(t("creez schema bazei și încarc tabelele"))
            schema_completa()
            randuri = incarca_pg(staging, asteptat=(manifest or {}).get("pg_randuri"), sari=("schema_versiuni",))
    except Exception as e:
        # orice eroare inainte de commit (citire, despachetare, PostgreSQL): nimic din data/ si din baza
        # nu s-a schimbat, iar copia despachetata in clar nu ramane pe disc (revizia 4, Q-01)
        shutil.rmtree(staging, ignore_errors=True)
        if isinstance(e, ValueError):
            raise
        raise ValueError(t("refacerea s-a oprit înainte de a schimba ceva ({e}); instalarea a rămas neatinsă",
                           e=str(e)[:160]))
    mutate = 0
    try:
        for rel in fisiere:
            if rel.split("/", 1)[0] == "pg":
                continue
            src, dst = os.path.join(staging, rel), os.path.join(data_dir, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            _muta(src, dst)
            mutate += 1
    except OSError as e:
        raise ValueError(t("baza e refăcută, dar fișierele nu s-au putut pune toate la loc ({e}); restul sunt în {d} — după ce rezolvi cauza, rulează din nou comanda",
                           e=str(e)[:160], d=staging))
    shutil.rmtree(staging)
    _pastreaza_cheia(k, data_dir, spune, inlocuieste=inlocuieste_cheia)
    spune(t("{n} fișiere puse la loc, {t} tabele încărcate", n=mutate, t=len(randuri)))
    return {"fisiere": mutate, "randuri": randuri}


def _adauga(tar, cale_abs, nume_arh):
    """Fisierele unui director (sau un fisier) in arhiva. O legatura simbolica rupta se sare, cu un
    rand in jurnal: cu dereference, tar.add ar fi oprit toata copia de noapte (revizia 5, V-02)."""
    def unul(p, arc):
        if os.path.islink(p) and not os.path.exists(p):
            logare.info(f"[backup] sar legatura rupta {arc}")
            return
        try:
            tar.add(p, arcname=arc)
        except FileNotFoundError:
            # sters intre listare si arhivare (o eticheta, o fata necunoscuta, din interfata, cat ruleaza
            # copia): nu e o copie ratata; tarfile citeste fisierul inainte sa scrie antetul, deci
            # arhiva ramane valida (revizia 6, W-03)
            logare.info(f"[backup] sar {arc}: nu mai exista")
    if os.path.isdir(cale_abs):
        for rad, _, fis in os.walk(cale_abs):
            for f in fis:
                p = os.path.join(rad, f)
                unul(p, os.path.join(nume_arh, os.path.relpath(p, cale_abs)))
    elif os.path.isfile(cale_abs):
        unul(cale_abs, nume_arh)


def creeaza(dest_dir=None, fete=None, data_dir=None, progres=None):
    """Scrie <dest>/nvr-backup-YYYYMMDD-HHMMSS.tar.gz.enc (+ .json manifest). Intoarce manifestul."""
    import settings
    from cryptography.fernet import Fernet
    data_dir = data_dir or DATA
    dest_dir = dest_dir or backup_dir()
    if fete is None:
        fete = bool(settings.get("backup_fete"))
    dataset = bool(settings.get("backup_dataset"))
    os.makedirs(dest_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    nume = f"{PREFIX}{stamp}.tar.gz.enc"
    cale = os.path.join(dest_dir, nume)
    tmp = cale + ".part"
    continut = []
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            w = _ScriereCriptata(f, Fernet(cheie().encode()))
            pg_randuri = _arhiveaza(w, data_dir, fete, continut, dataset=dataset)
            w.inchide()
            f.flush()
            os.fsync(f.fileno())
        if progres:
            progres(40, t("arhiva construita"))
        os.replace(tmp, cale)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    manifest = {"fisier": nume, "creat": stamp, "octeti": os.path.getsize(cale), "octeti_clar": w.clar,
                "sha256_clar": w.sha.hexdigest(), "cheie": amprenta_cheie(), "continut": continut,
                "pg_randuri": pg_randuri, "complet": True, "versiune": 2}
    _scrie_manifest(cale[:-len(".tar.gz.enc")] + ".json", manifest)
    if progres:
        progres(70, t("criptată și scrisa local"))
    return manifest


def _scrie_manifest(cale, manifest):
    """Atomic si sincronizat: o oprire intre arhiva si manifest nu lasa un JSON gol/taiat langa o
    copie buna (refacerea il citeste inaintea arhivei)."""
    tmp = cale + ".part"
    with open(tmp, "w") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, cale)
    try:
        fd = os.open(os.path.dirname(cale) or ".", os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def curata_partiale(dest_dir=None, mai_vechi_de=3600):
    """Sterge fisierele .part ramase de la o copie oprita la mijloc (pana la o arhiva intreaga,
    invizibile rotatiei). Chemata sub lacatul de copie, inaintea unei copii noi; doar cele mai vechi
    de o ora (o copie pornita din alt proces, cu alt lacat, isi scrie .part-ul chiar acum — T-09).
    Intoarce cate a sters."""
    dest_dir = dest_dir or backup_dir()
    n = 0
    prag = time.time() - mai_vechi_de
    try:
        for fn in os.listdir(dest_dir):
            if fn.startswith(PREFIX) and fn.endswith(".part") and os.path.getmtime(os.path.join(dest_dir, fn)) < prag:
                try:
                    os.remove(os.path.join(dest_dir, fn))
                    n += 1
                except OSError:
                    pass
    except FileNotFoundError:
        pass
    return n


def _arhiveaza(w, data_dir, fete, continut, dataset=False):
    """Scrie tar.gz-ul in flux in `w`; completeaza `continut`, intoarce randurile din PG."""
    # dereference: o legatura (tare sau simbolica) intra ca fisier obisnuit — la refacere se pun la loc
    # doar fisierele, deci legaturile s-ar fi pierdut in tacere (revizia 4, Q-06)
    with tarfile.open(fileobj=w, mode="w|gz", dereference=True) as tar:
        scena = []
        try:
            for cam in sorted(os.listdir(os.path.join(data_dir, "scena"))):
                scena += [f"scena/{cam}/{fn}" for fn in SCENA_INVATATA]
        except OSError:
            pass
        for rel in FISIERE + DIRECTOARE + MODEL + scena + (FETE if fete else []) + (DATASET if dataset else []):
            if rel=='semantic-feedback':
                continue  # copiat cu snapshotul PostgreSQL, nu separat de verdicte
            p = os.path.join(data_dir, rel)
            if os.path.exists(p):
                _adauga(tar, p, rel)
                continut.append(rel)
        # dump-ul PostgreSQL: orice eroare OPRESTE copia (creeaza arunca -> ruleaza nu mai
        # roteste peste copiile bune si marcheaza ok:False) — o arhiva fara baza relationala
        # nu trebuie sa para reusita
        pg_randuri = _dump_pg_in_tar(tar, tmp_dir=data_dir)
        if pg_randuri.get('semantic_feedback'):
            continut.append('semantic-feedback')
        continut += [_pg_arcname(tb) for tb in pg_randuri]
    return pg_randuri


def lista(dest_dir=None):
    """Copiile locale, cele mai noi primele: [{fisier, creat, octeti, manifest}]."""
    dest_dir = dest_dir or backup_dir()
    out = []
    try:
        for fn in os.listdir(dest_dir):
            if fn.startswith(PREFIX) and fn.endswith(".tar.gz.enc"):
                p = os.path.join(dest_dir, fn)
                m = {}
                try:
                    with open(p[:-len(".tar.gz.enc")] + ".json") as f:
                        m = json.load(f)
                except (OSError, ValueError):
                    pass
                out.append({"fisier": fn, "octeti": os.path.getsize(p),
                            "creat": m.get("creat") or fn[len(PREFIX):-len(".tar.gz.enc")],
                            "continut": m.get("continut", []), "cheie": m.get("cheie")})
    except OSError:          # lipsa sau disc nemontat/inaccesibil: gazda.stare_copie spune care
        pass
    out.sort(key=lambda x: x["fisier"], reverse=True)
    return out


def roteste(dest_dir=None, pastreaza=14):
    """Pastreaza ultimele `pastreaza` copii locale."""
    dest_dir = dest_dir or backup_dir()
    sterse = 0
    for b in lista(dest_dir)[max(1, int(pastreaza)):]:
        for suf in (".tar.gz.enc", ".json"):
            try:
                os.remove(os.path.join(dest_dir, b["fisier"][:-len(".tar.gz.enc")] + suf))
            except OSError:
                pass
        sterse += 1
    return sterse


def trimite(cale, remote, run=subprocess.run):
    """Copia pleaca in afara casei: rsync la user@host:/cale (SSH neinteractiv) sau copiere
    intr-un director montat. Intoarce (ok, mesaj)."""
    remote = (remote or "").strip()
    if not remote:
        return None, t("fără destinație externă")
    fisiere = [cale, cale[:-len(".tar.gz.enc")] + ".json"]
    if ":" in remote and not os.path.isdir(remote):
        cmd = ["rsync", "-a", "--partial", "--timeout=120",
               "-e", "ssh -o BatchMode=yes -o ConnectTimeout=15", *fisiere, remote.rstrip("/") + "/"]
        try:
            r = run(cmd, capture_output=True, text=True, timeout=1800)
        except Exception as e:
            return False, f"rsync: {str(e)[:120]}"
        return (r.returncode == 0), (t("trimis") if r.returncode == 0 else (r.stderr or t("rsync a esuat"))[-200:])
    try:
        os.makedirs(remote, exist_ok=True)
        for f in fisiere:
            shutil.copy2(f, os.path.join(remote, os.path.basename(f)))
        return True, t("copiat")
    except OSError as e:
        return False, t("copiere: {e}", e=str(e)[:120])


def restaureaza(cale, k, dest_dir, manifest=None):
    """Decripteaza si despacheteaza o copie in dest_dir (un director GOL sau data/ cu
    serviciile oprite). Verifica SHA-256 fata de manifest daca e dat. Intoarce lista."""
    from cryptography.fernet import Fernet, InvalidToken
    try:
        fernet = Fernet((k or "").strip().encode())
    except ValueError:
        raise ValueError(t("cheie greșită sau fișier corupt"))
    with open(cale, "rb") as f:
        cap = f.read(len(MAGIC_V2))
    if cap == MAGIC_V2:
        return _restaureaza_v2(cale, fernet, dest_dir, manifest)
    if not cap.startswith(b"gAAAA"):
        # nici v2, nici jeton Fernet: nu-l citim integral in memorie (un octet stricat in magie
        # ar trimite o copie de GB pe calea v1)
        raise ValueError(t("cheie greșită sau fișier corupt"))
    # versiunea 1: un singur jeton Fernet, refacut integral in memorie (~2,5 x marimea fisierului)
    nevoie = int(os.path.getsize(cale) * 2.5)
    liber = memorie_disponibila()
    if liber is not None and nevoie > liber:
        raise ValueError(t("Copia e în formatul vechi (dinainte de 2.2.1) și cere ~{n} GB de memorie la refacere; aici sunt liberi ~{l} GB. Refă-o fără plafon: WEB_MEM=0 docker compose run --rm web …",
                           n=round(nevoie / 1e9, 1), l=round(liber / 1e9, 1)))
    with open(cale, "rb") as f:
        cript = f.read()
    try:
        clar = fernet.decrypt(cript)
    except (InvalidToken, ValueError):
        raise ValueError(t("cheie greșită sau fișier corupt"))
    if manifest and manifest.get("sha256_clar") and hashlib.sha256(clar).hexdigest() != manifest["sha256_clar"]:
        raise ValueError(t("conținutul nu corespunde manifestului (sha256)"))
    os.makedirs(dest_dir, exist_ok=True)
    out = []
    with tarfile.open(fileobj=io.BytesIO(clar), mode="r:gz") as tar:
        for m in tar.getmembers():
            _sigur(m)
        tar.extractall(dest_dir, filter="data")
        out = [m.name for m in tar.getmembers() if m.isfile()]
    return out


def memorie_disponibila():
    """Octetii pe care ii mai poate aloca procesul: plafonul cgroup-ului (containerului) minus ce
    foloseste, sau MemAvailable fara plafon. None daca nu se poate afla."""
    try:
        with open("/sys/fs/cgroup/memory.max") as f:
            maxim = f.read().strip()
        if maxim != "max":
            with open("/sys/fs/cgroup/memory.current") as f:
                return max(0, int(maxim) - int(f.read()))
    except (OSError, ValueError):
        pass
    try:
        with open("/proc/meminfo") as f:
            for ln in f:
                if ln.startswith("MemAvailable:"):
                    return int(ln.split()[1]) * 1024
    except (OSError, ValueError):
        pass
    return None


def _sigur(m):
    if m.name.startswith("/") or ".." in m.name.split("/"):
        raise ValueError(t("cale periculoasă în arhiva: {cale}", cale=m.name))


def _restaureaza_v2(cale, fernet, dest_dir, manifest):
    """Doua treceri in flux: intai verifica TOATA copia (bucatile, finalul, SHA-256 fata de
    manifest) fara sa scrie nimic — o copie corupta nu lasa jumatate de data/ suprascris —,
    apoi despacheteaza membru cu membru."""
    with open(cale, "rb") as f:
        f.seek(len(MAGIC_V2))
        r = _CitireCriptata(f, fernet)
        while r.read(BUCATA):
            pass
    if manifest and manifest.get("sha256_clar") and r.sha.hexdigest() != manifest["sha256_clar"]:
        raise ValueError(t("conținutul nu corespunde manifestului (sha256)"))
    os.makedirs(dest_dir, exist_ok=True)
    out = []
    with open(cale, "rb") as f:
        f.seek(len(MAGIC_V2))
        with tarfile.open(fileobj=_CitireCriptata(f, fernet), mode="r|gz") as tar:
            for m in tar:
                _sigur(m)
                tar.extract(m, dest_dir, filter="data")
                if m.isfile():
                    out.append(m.name)
    return out


def _stare(d):
    try:
        import store
        store.atomic_write_json(STARE_FILE, d, mode=0o600, indent=2)
    except OSError:
        pass


def stare():
    try:
        with open(STARE_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def ruleaza(progres=None, cine="program"):
    """O copie completa: creare, rotatie, trimitere externa, stare + audit. Intoarce manifestul
    (+ `extern`)."""
    import settings
    # „Fa o copie acum” cat ruleaza cea de noapte (acelasi proces): raspuns imediat, nu inca o copie
    # intreaga dupa ce se termina prima (revizia 5, V-04)
    if not _lock.acquire(blocking=False):
        raise CopieInCurs(t("rulează deja o copie de siguranță"))
    try:
        return _ruleaza(progres, cine, settings)
    finally:
        _lock.release()


def _ruleaza(progres, cine, settings):
    t0 = time.time()
    anterior = stare()
    lacat = None
    try:
        # lacatul si curatarea IN try: un director de copii nescriibil sau doar-citire trebuie sa
        # dea stare esuata + alerta, nu o copie care tace (revizia 4, Q-02)
        lacat = _lacat_copie().__enter__()
        curata_partiale()
        _stare({**anterior, "in_curs": t0, "in_curs_de": cine})
        m = creeaza(progres=progres)
        roteste(pastreaza=int(settings.get("backup_pastreaza") or 14))
        ok_ext, msg_ext = trimite(os.path.join(backup_dir(), m["fisier"]), settings.get("backup_remote"))
        m["extern"] = {"ok": ok_ext, "mesaj": msg_ext}
        m["durata_s"] = round(time.time() - t0, 1)
        m["de"] = cine
        _stare({"ultima": m, "ok": True, "la": time.time()})
        # episodul „copie intrerupta” se inchide la ORICE copie reusita (reluarea automata, cea din
        # Setari, cea de noapte), nu doar la reluare — altfel ramanea deschis luni (revizia 4, Q-03)
        if anterior.get("episod_intrerupt") or cine == "reluare":
            try:
                import escaladare
                escaladare.alerta("nvr_backup_esuat", t("✅ Copia de siguranță reluată după întrerupere a reușit."),
                                  episod="backup-intrerupt", rezolvat=True)
            except Exception:
                pass
        try:
            import audit
            audit.log("copie de siguranță", m["fisier"], {"octeti": m["octeti"], "extern": msg_ext}, who=cine)
        except Exception:
            pass
        if ok_ext is False:
            try:
                import escaladare
                escaladare.alerta("nvr_backup_esuat",
                                  t("⚠️ Copia de siguranță s-a scris local, dar NU a plecat în afara: {motiv}", motiv=msg_ext),
                                  key="backup-extern")
            except Exception:
                pass
        if progres:
            progres(100, t("gata"))
        return m
    except CopieInCurs:
        raise                          # alt proces face copia: nu e un esec al ei
    except Exception as e:
        _stare({"ok": False, "eroare": str(e)[:200], "la": time.time(),
                **({"episod_intrerupt": True} if anterior.get("episod_intrerupt") else {})})
        try:
            import escaladare
            escaladare.alerta("nvr_backup_esuat", t("⚠️ Copia de siguranță a EȘUAT: {e}", e=str(e)[:120]),
                              key="backup-esuat")
        except Exception:
            pass
        raise
    finally:
        if lacat is not None:
            lacat.__exit__(None, None, None)


class CopieInCurs(RuntimeError):
    """Alt proces tine lacatul copiei: nu e o eroare a copiei, deci fara stare esuata si fara alerta."""


class _lacat_copie:
    """Lacat pe fisier in directorul copiilor (flock): doua copii din procese diferite (programata +
    `docker compose exec`, doua instalari cu acelasi BACKUP_DIR) nu ruleaza deodata."""

    def __enter__(self):
        import fcntl
        d = backup_dir()
        os.makedirs(d, exist_ok=True)
        self.f = open(os.path.join(d, ".copie.lock"), "a")   # director nescriibil: OSError, deci copie esuata
        try:
            fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            import errno
            if e.errno in (errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES):
                self.f.close()
                raise CopieInCurs(t("rulează deja o copie de siguranță (alt proces)"))
            # lacat nesuportat pe montare (NFS fara serviciu de lacate, unele CIFS): continuam fara el
            logare.info(f"[backup] lacat indisponibil pe {d} ({e}); continui fara el")
        return self

    def __exit__(self, *exc):
        self.f.close()                     # inchiderea elibereaza lacatul
        return False


def intrerupta(st=None):
    """Ultima copie a pornit si n-a terminat (web oprit la mijloc): momentul pornirii, sau None."""
    st = stare() if st is None else st
    return st.get("in_curs")


def start():
    """Firul zilnic: la `backup_ora` (HH:MM), o data pe zi. O copie intrerupta de o oprire a
    serviciului se anunta si se reia la pornire (dupa 5 minute), nu se trece drept facuta."""
    def bucla():
        import settings
        ultima_zi = stare().get("ultima", {}).get("creat", "")[:8]
        # la pornire NU facem o copie „pentru ca a trecut ora": serviciul reporneste des;
        # daca ora de azi a trecut deja, prima copie e maine la ora ei
        if time.strftime("%H:%M") >= (settings.get("backup_ora") or "03:30").strip():
            ultima_zi = time.strftime("%Y%m%d")
        st = stare()
        if intrerupta(st):
            # o singura reluare automata: daca si reluarea a fost intrerupta (copia insasi doboara
            # serviciul?), nu intram in bucla — anuntam si asteptam o copie pornita de om (T-04)
            a_doua = st.get("in_curs_de") == "reluare"
            try:
                import escaladare
                if a_doua:
                    # alerta proprie, nu pe episodul deja deschis: acolo serviciul ar raspunde „repeat”
                    # si n-ar livra tocmai mesajul care cere omul (revizia 4, Q-03)
                    escaladare.alerta("nvr_backup_esuat",
                                      t("⚠️ Copia de siguranță a fost întreruptă din nou, la reluare; nu o mai reiau automat (următoarea rulează la ora obișnuită). Poți face una din Setări → Unelte; urmărește memoria lui web."),
                                      key="backup-intrerupt-2")
                else:
                    escaladare.alerta("nvr_backup_esuat",
                                      t("⚠️ Copia de siguranță a fost întreruptă de o oprire a serviciului; o reiau acum."),
                                      key="backup-intrerupt", episod="backup-intrerupt",
                                      revenire="nvr_backup_esuat")
            except Exception:
                pass
            if a_doua:
                _stare({k: v for k, v in st.items() if k not in ("in_curs", "in_curs_de")} |
                       {"ok": False, "eroare": t("întreruptă de două ori"), "la": time.time(), "episod_intrerupt": True})
            else:
                _stare({**st, "episod_intrerupt": True})
                time.sleep(300)
                try:
                    ruleaza(cine="reluare")
                except Exception as e:
                    logare.info(f"[backup] reluarea copiei intrerupte: {str(e)[:80]}")
        while True:
            try:
                import settings
                ora = (settings.get("backup_ora") or "03:30").strip()
                azi = time.strftime("%Y%m%d")
                if time.strftime("%H:%M") >= ora and ultima_zi != azi:
                    ultima_zi = azi
                    ruleaza()
            except Exception as e:
                logare.info(f"[backup] {str(e)[:80]}")
            time.sleep(60)
    threading.Thread(target=bucla, daemon=True, name="backup-nocturn").start()
