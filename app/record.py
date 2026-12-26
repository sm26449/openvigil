#!/usr/bin/env python3
"""Inregistrare continua pe disc pentru camerele standalone (n-au SD/HDD propriu).

Un proces ffmpeg per camera: mainstream RTSP copiat (fara transcodare) in segmente MP4 de
5 minute, data/recordings/cam<id>/YYYY-MM-DD_HH-MM-SSZ.mp4 — ora UTC, marcata cu Z.
Numele in ora locala (fara Z, fisierele de dinainte de 2026-10-23) se citesc in continuare,
dar nu se mai scriu: la trecerea la ora de iarna ora 03:00-03:59 vine de doua ori si al
doilea rand de segmente le suprascria pe primele. Interfata afiseaza tot ora locala.
Supervizare cu restart, retentie dupa zile + garda de spatiu liber.

Playback-ul/exportul folosesc concat demuxer (lista de fisiere + inpoint pentru pornire
exacta in interiorul unui segment).
"""
import bisect
import calendar
import collections
import concurrent.futures
import errno
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse

import config as C
import json
import logare
from i18n import t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REC_DIR = os.path.join(ROOT, "data", "recordings")
TMP_DIR = os.path.join(ROOT, "data", "tmp")
SEGMENT = 300  # secunde per fisier
SOCKET_TIMEOUT = 20   # secunde fara date pe socket -> ffmpeg iese singur
STALL_SEC = 90        # secunde fara scriere pe disc -> il omoram noi
# Pe o sursa de rezerva (direct de pe camera, cu parola in linia de comanda) nu ramanem la
# nesfarsit: dupa atatea secunde, daca go2rtc raspunde din nou, revenim la el — la inceputul
# unui segment, ca sa pierdem cat mai putin (segmentul inchis e intreg).
REVENIRE_SEC = 600
                      # (in mod normal fisierul se actualizeaza la 1-18 secunde)
FN_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_(\d{2})-(\d{2})-(\d{2})(Z?)\.mp4$")
FN_FMT = "%Y-%m-%d_%H-%M-%S"


def fn_epoch(fn):
    """Epoch-ul de start dintr-un nume de segment: cu Z = UTC, fara = ora locala (vechi).
    None daca numele nu e al unui segment."""
    m = FN_RE.match(fn)
    if not m:
        return None
    # fara strptime: formatul e fix (YYYY-MM-DD_HH-MM-SS), iar strptime ia un lock global si
    # sub GIL, cu zeci de fire, 27.000 de nume costau 20+ s per apel (healthz, watchdog)
    st = (int(fn[0:4]), int(fn[5:7]), int(fn[8:10]),
          int(fn[11:13]), int(fn[14:16]), int(fn[17:19]), 0, 0, -1)
    return calendar.timegm(st) if m[5] else time.mktime(st)


def _rtsp(cam):
    """Mainstream-ul camerei, dupa producator (drivers.py: Hikvision sau ONVIF)."""
    import drivers
    return drivers.rtsp_main(cam)


GO2RTC_RTSP = getattr(C, "GO2RTC_RTSP", "rtsp://127.0.0.1:8554")


def go2rtc_are(nume):
    """go2rtc-ul cunoaste fluxul `nume` (HTTP, fara dependinte noi)."""
    import urllib.request
    api = getattr(C, "GO2RTC_API", "http://127.0.0.1:1984")
    try:
        with urllib.request.urlopen(f"{api}/api/streams?src={nume}", timeout=3) as r:
            return r.status == 200 and b'"error"' not in r.read()
    except Exception:
        return False


def revenire_la_preferata(idx, ruleaza_de, acum, segment=SEGMENT, prag=REVENIRE_SEC):
    """Pur: e momentul sa parasim sursa de rezerva `idx` (0 = preferata) pentru a reveni la
    cea preferata? Doar dupa `prag` secunde si doar in primele 10 s ale unui segment nou."""
    return idx != 0 and acum - ruleaza_de > prag and int(acum) % segment < 10


# Camera cazuta de-a binelea (scoasa din priza, retea picata): fara pauza, bucla de mai jos
# porneste un ffmpeg la 10 s pe fiecare sursa, iar go2rtc formeaza si el camera la fiecare
# incercare — 2026-11-17, o singura camera offline de 2 zile facea 85% din jurnalul `record`
# si jumatate din cel al go2rtc. Dupa fiecare tura completa de surse picate, pauza se dubleaza
# (10 s -> 5 min); in pauza, o sonda TCP tacuta pe portul camerei o scurteaza imediat ce
# camera raspunde din nou, ca reluarea sa nu astepte pauza intreaga.
PAUZA_MIN = 10
PAUZA_MAX = 300
SONDA_SEC = 10


def pauza_dupa(caderi, n_surse):
    """Secundele de asteptat dupa `caderi` rulari scurte la rand, cu `n_surse` surse in rotatie.
    Prima tura prin toate sursele ramane la PAUZA_MIN; fiecare tura picata in plus o dubleaza."""
    ture = max(0, caderi - 1) // max(1, n_surse)
    return min(PAUZA_MAX, PAUZA_MIN * 2 ** ture)


def tinta_sonda(urls):
    """(gazda, port) pentru sonda TCP: prima sursa care NU e go2rtc (camera sau NVR-ul).
    None pentru fluxurile care exista doar in go2rtc (sintetice) — acolo doar asteptam."""
    for url, _ in urls:
        if url.startswith(GO2RTC_RTSP):
            continue
        u = urllib.parse.urlsplit(url)
        if u.hostname:
            return u.hostname, u.port or 554
    return None


def raspunde(tinta, timeout=2):
    """Portul accepta o conexiune TCP (fara RTSP, fara jurnal la camera)."""
    import socket
    try:
        with socket.create_connection(tinta, timeout=timeout):
            return True
    except OSError:
        return False


def _sources(cam):
    """Sursele de inregistrare, perechi (url, eticheta), in ordinea preferintei:
    1. go2rtc local (`camN_main`, vezi gen_go2rtc.py): parola camerei ramane in go2rtc.yaml,
       nu in linia de comanda a ffmpeg-ului (`ps` o arata oricui e logat pe masina);
    2. direct de pe camera — rezerva cand go2rtc nu raspunde (porneste, a cazut), ca
       inregistrarea sa nu depinda de el;
    3. prin NVR, doar daca a fost importata de acolo si NVR-ul nu e retras.
    Fara rezerva, o camera care refuza o sursa (blocare temporara, parola schimbata) ar
    inceta sa inregistreze."""
    import settings
    urls = [(f"{GO2RTC_RTSP}/cam{cam['id']}_main", "prin go2rtc")]
    if cam.get("vendor") == "demo":
        return urls                      # fluxul sintetic exista doar in go2rtc
    urls.append((_rtsp(cam), "direct de pe camera"))
    if cam.get("nvr_channel") and not settings.nvr_retras():
        pw = urllib.parse.quote(C.NVR_PASS, safe="")
        urls.append((f"rtsp://{C.NVR_USER}:{pw}@{C.NVR_IP}:{C.NVR_PORT}"
                     f"/Streaming/Channels/{cam['nvr_channel']}01", "prin NVR"))
    return urls


class Recorder(threading.Thread):
    def __init__(self, cam):
        super().__init__(daemon=True, name=f"rec-cam{cam['id']}")
        self.cam = cam
        self.stop_flag = False
        self.proc = None
        self.stalls = 0          # de cate ori l-am gasit blocat si l-am repornit
        self.started_at = 0
        self.rec_fails = 0       # caderi rapide consecutive (pt. alerta la fail-loop)
        self.in_pauza = False    # a anuntat deja pauza lunga (o singura linie de jurnal pe episod)

    def _asteapta(self, pauza, tinta):
        """Pauza dintre incercari. Peste PAUZA_MIN o anunta o data si sondeaza portul camerei la
        SONDA_SEC: cand camera raspunde din nou, pauza se termina pe loc."""
        if pauza <= PAUZA_MIN:
            time.sleep(pauza)
            return
        cam = self.cam["id"]
        if not self.in_pauza:
            logare.warning(f"[record] cam{cam}: indisponibila ({self.rec_fails} incercari picate); "
                           f"reincerc tot mai rar, pana la {PAUZA_MAX // 60} min"
                           + (f", si sondez {tinta[0]}:{tinta[1]} la {SONDA_SEC} s" if tinta else ""))
            self.in_pauza = True
        sfarsit = time.time() + pauza
        while not self.stop_flag and time.time() < sfarsit:
            time.sleep(min(SONDA_SEC, max(0, sfarsit - time.time())))
            if tinta and not self.stop_flag and time.time() < sfarsit and raspunde(tinta):
                logare.info(f"[record] cam{cam}: raspunde din nou pe retea, reiau inregistrarea")
                self.rec_fails = 0
                return

    def run(self):
        d = os.path.join(REC_DIR, f"cam{self.cam['id']}")
        os.makedirs(d, exist_ok=True)
        attempt = 0
        while not self.stop_flag:
            # recalculate la fiecare incercare: comutatorul „NVR retras” se aplica pe loc,
            # fara repornirea serviciului
            urls = _sources(self.cam)
            idx = attempt % len(urls)
            url, eticheta = urls[idx]
            if attempt and len(urls) > 1 and self.rec_fails < len(urls):
                logare.info(f"[record] cam{self.cam['id']}: sursa {eticheta}")
            attempt += 1
            revenire = False
            # video copiat; audio re-codat AAC (G.711 de pe unele camere nu intra in MP4)
            cmd = ["ffmpeg", "-nostdin", "-loglevel", "error",
                   "-rtsp_transport", "tcp",
                   # Fara asta, un flux care se opreste fara sa inchida conexiunea lasa
                   # ffmpeg viu si mut la nesfarsit: procesul pare sanatos, dar nu se mai
                   # scrie nimic pe disc. Exact asa s-au pierdut 3h46m pe cam4.
                   "-timeout", str(SOCKET_TIMEOUT * 1_000_000), "-i", url,
                   "-map", "0", "-c:v", "copy", "-c:a", "aac", "-b:a", "64k",
                   "-f", "segment", "-segment_time", str(SEGMENT),
                   "-segment_atclocktime", "1", "-reset_timestamps", "1",
                   # MP4 fragmentat: fisierul in curs de scriere e deja redabil (moov-ul
                   # clasic s-ar scrie abia la inchidere -> ultimele 5 min ar fi moarte)
                   "-segment_format_options",
                   "movflags=+frag_keyframe+empty_moov+default_base_moof",
                   "-strftime", "1", os.path.join(d, FN_FMT + "Z.mp4")]
            started = time.time()
            try:
                # TZ=UTC doar pentru ffmpeg: -strftime numeste fisierele cu ora locala a
                # procesului, iar in ora locala 03:xx exista de doua ori in octombrie
                self.proc = subprocess.Popen(cmd, stderr=subprocess.DEVNULL,
                                             env={**os.environ, "TZ": "UTC"})
                self.started_at = started
                while self.proc.poll() is None:
                    if self.stop_flag:
                        self.proc.terminate()
                        try:
                            self.proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            self.proc.kill()
                        return
                    # Singura dovada ca inregistram e ca fisierul creste. Un proces viu
                    # nu inseamna nimic — pe cam4 ffmpeg a rulat 9 ore peste un gol de
                    # aproape 4. Daca discul nu s-a miscat, il omoram si o luam de la capat.
                    age = time.time() - (last_write(self.cam["id"]) or started)
                    if age > STALL_SEC and time.time() - started > STALL_SEC:
                        self.stalls += 1
                        logare.warning(f"[record] cam{self.cam['id']}: BLOCAT — nimic scris de "
                              f"{age:.0f}s, repornesc lantul")
                        self.proc.kill()
                        try:
                            self.proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            pass
                        break
                    if (revenire_la_preferata(idx, started, time.time())
                            and go2rtc_are(f"cam{self.cam['id']}_main")):
                        logare.info(f"[record] cam{self.cam['id']}: go2rtc a revenit, "
                                    f"parasesc sursa „{eticheta}”")
                        revenire = True
                        self.proc.terminate()
                        try:
                            self.proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            self.proc.kill()
                        break
                    time.sleep(5)
            except Exception as e:
                logare.info(f"[record] cam{self.cam['id']}: {e}")
            # o rulare scurta = cadere; N consecutive = fail-loop -> alerta (throttled), ca
            # sa nu piardem inregistrarea unei camere in tacere.
            lifetime = time.time() - started
            if lifetime < 60:
                self.rec_fails += 1
                if self.rec_fails == 5:
                    try:
                        import escaladare
                        escaladare.alerta("nvr_inregistrare_bucla",
                                          t("⚠️ Înregistrarea cam{id} pică în buclă (5 căderi sub 60 s) — verifică camera/rețeaua",
                                            id=self.cam['id']),
                                          key=f"rec-fail-{self.cam['id']}", cam=f"cam{self.cam['id']}")
                    except Exception as e:
                        logare.info(f"[record] cam{self.cam['id']} alerta fail: {str(e)[:60]}")
            else:
                if self.in_pauza:
                    logare.info(f"[record] cam{self.cam['id']}: inregistreaza din nou ({eticheta})")
                self.rec_fails = 0
                self.in_pauza = False
            # daca sursa curenta a mers bine mult timp, la urmatoarea cadere reincepem
            # tot cu cea directa (preferata), nu continuam alternarea
            if lifetime > 300 or revenire:
                attempt = 0
            if not self.stop_flag and not revenire:
                self._asteapta(pauza_dupa(self.rec_fails, len(urls)) if lifetime < 60 else PAUZA_MIN,
                               tinta_sonda(urls))


recorders = {}


def semnatura(cam):
    """Ce conteaza pentru conexiunea de inregistrare: schimbarea oricarui camp cere un
    ffmpeg nou (inainte, o parola sau un IP nou ramaneau neaplicate pana la restart)."""
    o = cam.get("onvif") or {}
    return (cam.get("ip"), cam.get("port", 554), cam.get("user"), cam.get("pass"),
            cam.get("vendor") or "hik", o.get("main"))


def opreste_tot(timeout=12):
    """Oprirea serviciului (SIGTERM): toate ffmpeg-urile primesc SIGTERM deodata, ca segmentul in
    curs sa se inchida curat, apoi asteptam cel mult `timeout` secunde (Compose da 25) si omoram ce
    a ramas. Intoarce cate procese au trebuit omorate."""
    vii = []
    for r in list(recorders.values()):
        r.stop_flag = True
        p = getattr(r, "proc", None)
        if p is not None and p.poll() is None:
            try:
                p.terminate()
                vii.append(p)
            except OSError:
                pass
    limita = time.time() + timeout
    omorate = 0
    for p in vii:
        try:
            p.wait(timeout=max(0.1, limita - time.time()))
        except subprocess.TimeoutExpired:
            p.kill()
            omorate += 1
            try:
                p.wait(timeout=2)         # culegem procesul omorat (fara zombi)
            except subprocess.TimeoutExpired:
                pass
    return omorate


def sync(cams):
    """Porneste/opreste recorderele pentru lista curenta de camere standalone; o camera a
    carei conexiune s-a schimbat isi reporneste recorderul cu datele noi."""
    ids = {c["id"] for c in cams}
    for cid in list(recorders):
        if cid not in ids:
            recorders.pop(cid).stop_flag = True
    for c in cams:
        r = recorders.get(c["id"])
        if r is not None and getattr(r, "sig", None) != semnatura(c):
            logare.warning(f"[record] cam{c['id']}: conexiunea s-a schimbat, repornesc recorderul")
            recorders.pop(c["id"]).stop_flag = True
            r = None
        if r is None:
            r = Recorder(c)
            r.sig = semnatura(c)
            recorders[c["id"]] = r
            r.start()


def archive_dir():
    """Nivelul de arhiva (setarea `arhiva_dir`): un al doilea disc unde se muta segmentele
    CU evenimente cand expira retentia primara, in loc sa se stearga. Gol = oprit."""
    import settings
    d = (settings.get("arhiva_dir") or "").strip()
    return d or None


def blocat():
    """True cand in directorul de inregistrari nu se poate scrie desi exista: volum montat
    read-only, permisiuni gresite pe volum sau director criptat (fscrypt pe gazda) fara cheie
    (ENOKEY). Director lipsa sau scriibil -> False."""
    proba = os.path.join(REC_DIR, ".proba-cheie")
    try:
        fd = os.open(proba, os.O_WRONLY | os.O_CREAT, 0o600)
    except OSError as e:
        return e.errno in (errno.ENOKEY, errno.EACCES, errno.EPERM, errno.EROFS)
    os.close(fd)
    try:
        os.remove(proba)
    except OSError:
        pass
    return False


_listare_cache = {}     # director -> (mtime_dir, [(epoch, path, fn)]); se invalideaza singur
_listare_lock = threading.Lock()


def _listeaza(d, cam_id):
    """Segmentele din directorul camerei, cu cache pe mtime-ul directorului: un fisier nou
    sau sters schimba mtime-ul (ext4), deci lista se reface doar cand chiar s-a schimbat.
    Apelata de zeci de ori pe minut (healthz, watchdog, continuitate, redare, lant)."""
    dd = os.path.join(d, f"cam{cam_id}")
    try:
        mt = os.path.getmtime(dd)
    except OSError:
        return []
    with _listare_lock:
        c = _listare_cache.get(dd)
        if c and c[0] == mt:
            return list(c[1])
    out = []
    try:
        names = os.listdir(dd)
    except (FileNotFoundError, NotADirectoryError, PermissionError):
        return out
    for fn in names:
        t = fn_epoch(fn)
        if t is not None:
            out.append((t, os.path.join(dd, fn), fn))
    with _listare_lock:
        _listare_cache[dd] = (mt, out)
    return list(out)


def _files(cam_id, arhiva=True):
    """Fisierele unei camere, sortate: [(epoch_start, path, fname)]. Cu arhiva=True (implicit)
    intra si segmentele mutate pe nivelul de arhiva — redarea, exportul si acoperirea le vad
    ca pe oricare altele; retentia si supravegherea scrierii cer doar discul primar."""
    out = _listeaza(REC_DIR, cam_id)
    ad = archive_dir() if arhiva else None
    if ad:
        # acelasi segment pe ambele niveluri (oprire intre copiere si stergere): o singura data
        primare = {fn for _, _, fn in out}
        out += [f for f in _listeaza(ad, cam_id) if f[2] not in primare]
    out.sort()
    return out


def last_write(cam_id):
    """Epoch-ul ultimei scrieri pe disc pentru camera. Numele fisierelor sunt marcaje de
    timp, deci cel mai nou fisier e ultimul dupa epoch — nu are rost sa dam stat pe toate.
    (Ordinea alfabetica nu mai ajunge: numele UTC si cele vechi, locale, se amesteca.)"""
    files = _files(cam_id, arhiva=False)
    if not files:
        return None
    try:
        return os.path.getmtime(files[-1][1])
    except OSError:
        return None


def has_recordings(cam_id):
    return bool(_files(cam_id))


_codec_cache = {}


def reset_codec(cam_id):
    """Dupa schimbarea codecului pe camera, uitam ce stiam despre inregistrari."""
    _codec_cache.pop(cam_id, None)


def video_codec(cam_id):
    """Codecul video al inregistrarilor camerei ("h264"/"hevc"), din ultimul segment."""
    files = _files(cam_id)
    if not files:
        return None
    # tinut minte pe SEGMENT, nu pe camera: codecul se poate schimba si din interfata camerei, iar
    # atunci redarea cerea alt decodor pana la repornire
    # (cel mai nou poate fi in curs de scriere, inca necitibil: atunci cel dinaintea lui)
    for _, cale, _ in files[-1:-3:-1]:
        if _codec_cache.get(cam_id, (None, None))[0] == cale:
            return _codec_cache[cam_id][1]
        try:
            r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                "-show_entries", "stream=codec_name", "-of", "csv=p=0",
                                cale], capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            continue
        codec = r.stdout.strip()
        if codec:
            _codec_cache[cam_id] = (cale, codec)
            return codec
    return None


def list_segments(cam_id, day):
    """Segmentele unei zile (YYYY-MM-DD), unite in intervale continue, format ca ISAPI:
    [{"start": iso, "end": iso, "type": "continuous"}]."""
    try:
        zi_a, zi_b = limite_zi(day)
    except (ValueError, OverflowError):
        return []
    now = time.time()
    runs = []
    for t0, _, _ in _files(cam_id):
        # orice segment care ATINGE ziua, taiat la marginile ei: cel inceput la 23:58 are material
        # si in ziua urmatoare (altfel primele minute pareau neinregistrate)
        t, end = max(t0, zi_a), min(t0 + SEGMENT, now, zi_b - 1)
        if end <= t:
            continue
        if runs and t - runs[-1][1] < 15:  # lipite (tolereaza restarturi scurte)
            runs[-1][1] = end
        else:
            runs.append([t, end])
    iso = lambda ts: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.localtime(ts))
    return [{"start": iso(a), "end": iso(b), "type": "continuous"} for a, b in runs]


def _selectie(cam_id, start_ts, end_ts=None):
    """Segmentele care ating intervalul: [(inceput, sfarsit, cale, nume, sigur)]. Sfarsitul e inceputul
    segmentului urmator cat timp sunt lipite: taierea se face la cadru-cheie, deci un segment continuu
    are 285–315 s, nu fix SEGMENT. `sigur` = False cand urmeaza un gol: durata reala trebuie masurata."""
    files = _files(cam_id)
    out = []
    for i, (t, p, fn) in enumerate(files):
        d = files[i + 1][0] - t if i + 1 < len(files) else None
        sigur = d is not None and abs(d - SEGMENT) <= GOL_MIN
        capat = t + (SEGMENT + GOL_MIN if d is None else d)      # limita de sus, cand nu e `sigur`
        if min(capat, t + SEGMENT + GOL_MIN) > start_ts and (end_ts is None or t < end_ts):
            out.append((t, capat, p, fn, sigur))
    return out


def _cu_durate(sel, ultimul=True):
    """Aceeasi lista, cu sfarsitul REAL al segmentelor dinaintea unui gol (ffprobe, mai multe odata:
    redarea asteapta raspunsul). Segmentul in curs de scriere nu se masoara. ultimul=False: nici cel
    din coada listei (la redare durata lui nu schimba nimic)."""
    now = time.time()
    lista = sel if ultimul else sel[:-1]
    taiate = [p for t, _, p, _, sigur in lista
              if not sigur and now - t > SEGMENT + GOL_MIN][:SONDE_MAX]
    masurate = {}
    if taiate:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            masurate = dict(zip(taiate, ex.map(_durata, taiate)))
    return [(t, min(t + masurate[p], capat) if masurate.get(p) else min(capat, t + SEGMENT)
             if not sigur else capat, p, fn, sigur) for t, capat, p, fn, sigur in sel]


def build_playlist(cam_id, start_ts, end_ts=None):
    """Scrie fisierul concat (cu inpoint in primul segment) pentru redare/export de la
    start_ts (epoch). Intoarce calea listei sau None daca nu exista inregistrari."""
    # un segment oprit INAINTE de start_ts n-are ce cauta in lista: ar aduce cadre din alt moment
    sel = [s for s in _cu_durate(_selectie(cam_id, start_ts, end_ts)) if s[1] > start_ts]
    if not sel:
        return None
    os.makedirs(TMP_DIR, exist_ok=True)
    path = os.path.join(TMP_DIR, f"play_{cam_id}_{int(start_ts)}_{int(end_ts or 0)}.txt")
    with open(path, "w") as f:
        for i, (t, capat, p, _, _) in enumerate(sel):
            f.write(f"file '{p}'\n")
            if i == 0 and start_ts > t:
                f.write(f"inpoint {start_ts - t:.2f}\n")
            if end_ts and i == len(sel) - 1 and end_ts < capat:
                f.write(f"outpoint {end_ts - t:.2f}\n")
    return path


_durate = {}       # cale -> durata reala (s) a unui segment inchis


def _durata(cale):
    """Durata reala a unui segment (ffprobe, tinuta minte), sau None. Doar pentru cele taiate de o
    oprire; restul au durata nominala."""
    if cale not in _durate:
        try:
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", cale], capture_output=True, text=True, timeout=5)
            d = float(r.stdout.strip())
        except (ValueError, OSError, subprocess.TimeoutExpired):
            return None
        if len(_durate) > 5000:
            _durate.clear()
        _durate[cale] = d
    return _durate[cale]


def secunda_zilei(ts, start_ts):
    """Ora locala a lui `ts` in secunde, numarata din ziua lui `start_ts`: redarea care trece de miezul
    noptii continua peste 86400, nu o ia de la 0 sub data veche."""
    a, b = time.localtime(start_ts), time.localtime(ts)
    zile = (calendar.timegm(b[:3] + (0, 0, 0)) - calendar.timegm(a[:3] + (0, 0, 0))) // 86400
    return zile * 86400 + b.tm_hour * 3600 + b.tm_min * 60 + b.tm_sec


SONDE_MAX = 60     # cate segmente scurte masuram la o pornire a redarii


def harta_redare(cam_id, start_ts, end_ts=None):
    """Corespondenta dintre timpul MATERIALULUI din lista concat (build_playlist) si ora reala:
    [(secunda in material, epoch)], cate o pereche la inceput si dupa fiecare gol. Lista lipeste
    fisierele cap la cap, deci fara harta cursorul ramanea in urma cu durata golurilor sarite."""
    sel = [s for s in _cu_durate(_selectie(cam_id, start_ts, end_ts), ultimul=False) if s[1] > start_ts]
    out, material = [], 0.0
    for i, (t, capat, _, _, _) in enumerate(sel):
        inceput = max(t, start_ts) if i == 0 else t
        if not out or abs(out[-1][1] + (material - out[-1][0]) - inceput) > 1.5:
            out.append((round(material, 2), inceput))
        material += max(0.0, capat - inceput)
    return out


GOL_MIN = 15   # sub atat intre doua segmente e doar granita dintre fisiere, nu un gol


def acoperire(cam_id, start_ts, end_ts):
    """Ce material exista in [start_ts, end_ts) si din ce fisier vine fiecare secunda:
    [(de_la, pana_la, cale, nume)], cu duratele reale ale segmentelor intrerupte."""
    now = time.time()      # segmentul in curs acopera pana acum, nu pana la t+SEGMENT (in viitor)
    out = []
    for t, capat, p, fn, _ in _cu_durate(_selectie(cam_id, start_ts, end_ts)):
        a, b = max(t, start_ts), min(capat, end_ts, now)
        if b > a:
            out.append((a, b, p, fn))
    return out


def goluri(cam_id, start_ts, end_ts, material=None):
    """Golurile de inregistrare din [start_ts, end_ts): [(de_la, pana_la)] epoch, inclusiv
    lipsa materialului la inceput/sfarsit. Lista concat lipeste segmentele cap la cap, deci
    un gol INTOARCE timpul in clip: filigranul (pts:localtime) ar arata o ora gresita, iar
    timeline-ul s-ar desincroniza — apelantii refuza filigranul peste un gol sau il declara.
    `material` = rezultatul lui acoperire(), daca apelantul il are deja."""
    out = []
    cursor = start_ts
    for a, b, *_ in (acoperire(cam_id, start_ts, end_ts) if material is None else material):
        if a - cursor > GOL_MIN:
            out.append((cursor, a))
        cursor = max(cursor, b)
    if end_ts - cursor > GOL_MIN:
        out.append((cursor, end_ts))
    return out


def harvest_frames(out_dir, interval=60):
    """Extrage cate un cadru la `interval` secunde din toate inregistrarile existente,
    in out_dir (nume compatibile cu data/dataset: cam<id>-YYYYMMDD-HHMMSS.jpg).
    Idempotent — sare peste cadrele deja extrase. Intoarce cate cadre noi a scris."""
    os.makedirs(out_dir, exist_ok=True)
    made = 0
    now = time.time()
    for name in sorted(os.listdir(REC_DIR) if os.path.isdir(REC_DIR) else []):
        if not name.startswith("cam"):
            continue
        cid = name[3:]
        for t, p, _ in _files(int(cid)):
            usable = min(SEGMENT, max(0, now - t - 2))
            for off in range(0, int(usable), interval):
                ts = time.strftime("%Y%m%d-%H%M%S", time.localtime(t + off))
                out = os.path.join(out_dir, f"cam{cid}-{ts}.jpg")
                if os.path.exists(out):
                    continue
                try:
                    r = subprocess.run(
                        ["ffmpeg", "-y", "-nostdin", "-loglevel", "error",
                         "-ss", str(off), "-i", p, "-frames:v", "1", "-q:v", "3", out],
                        capture_output=True, timeout=60)
                    if r.returncode == 0 and os.path.exists(out):
                        made += 1
                except subprocess.TimeoutExpired:
                    pass
    return made


def cadru_jpeg(cam_id, ts, timeout=20):
    """Cadrul inregistrat al camerei la momentul `ts` (epoch), ca JPEG, sau None daca nu e
    inregistrare atunci. Folosit de verificarea parcarii: „cum arata locul cand masina era
    sigur acolo”, comparat cu acum (2026-11-17: soarele de dimineata orbea modelul)."""
    sel = [(t, p) for t, p, _ in _files(cam_id) if t <= ts < t + SEGMENT + 5]
    if not sel:
        return None
    t0, p = sel[-1]
    try:
        r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", f"{max(0.0, ts - t0):.1f}",
                            "-i", p, "-frames:v", "1", "-q:v", "3", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                           capture_output=True, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError):
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


# Deciziile retentiei, pe segment. Aceleasi functii le folosesc curatarea reala (mai jos) si simularea
# din Setari (simulare_retentie.py): ce arata simularea e ce se va intampla.
def are_eveniment(ev, ts, now, zile_poze=None):
    """True/False = segmentul atinge un eveniment din `ev` (epoch-uri sortate, +/- MOTION_PAD);
    None = pozele zilei au expirat, deci nu mai stim — si nu il socotim gol."""
    a, b = ts - MOTION_PAD, ts + SEGMENT + MOTION_PAD
    i = bisect.bisect_left(ev, a)
    if i < len(ev) and ev[i] <= b:
        return True
    return None if zile_poze and now - ts > zile_poze * 86400 else False


def soarta(varsta, days, ev_days, eveniment, protejat, arhiva):
    """"pastreaza" / "muta" (in arhiva) / "sterge" pentru un segment de pe discul principal."""
    if protejat:                      # proba: niciodata stearsa; cu arhiva, se muta la termen
        return "muta" if arhiva and varsta > days * 86400 else "pastreaza"
    if eveniment is not False:        # si „nu stim” e tratat ca eveniment
        if arhiva and varsta > days * 86400:
            return "muta"
        return "sterge" if varsta > ev_days * 86400 else "pastreaza"
    return "sterge" if varsta > days * 86400 else "pastreaza"


def soarta_arhiva(varsta, zile):
    return "sterge" if varsta > zile * 86400 else "pastreaza"


def de_sters_la_miscare(files, ev, now, protejat=None, zile_poze=None):
    """Segmentele pe care curatarea „la miscare” le-ar sterge acum, sau None cand detectia pare
    picata (niciun eveniment de peste 3 h desi inregistram): atunci nu se sterge nimic."""
    import probe
    if not files or not ev:
        return []
    if files[-1][0] - ev[-1] > 3 * 3600:
        return None
    fereastra = min(MOTION_FEREASTRA, zile_poze * 86400) if zile_poze else MOTION_FEREASTRA
    out = []
    for f in files[:-1]:              # ultimul = segmentul care se scrie acum
        t = f[0]
        if now - t > fereastra:       # judecat deja cand era recent; de aici decide retentia
            continue
        if now - t < SEGMENT * 2:     # prea proaspat: evenimentele pot inca sa apara
            continue
        if probe.acopera(protejat, t, t + SEGMENT) or are_eveniment(ev, t, now):
            continue
        out.append(f)
    return out


def _prune_arhiva(now=None, prot=None):
    """Retentia nivelului de arhiva: `arhiva_zile` dupa inregistrare, plus garda de spatiu
    `arhiva_min_free_gb` (cele mai vechi primele). Intoarce cate a sters. `prot` = protectiile
    active ({cam: [(ts, ts_end)]}): o proba mutata in arhiva ramane si aici, scutita."""
    import probe
    import settings
    ad = archive_dir()
    if not ad or not os.path.isdir(ad):
        return 0
    now = now or time.time()
    prot = prot or {}
    v_zile = settings.get("arhiva_zile")
    zile = 180 if v_zile is None else int(v_zile)
    toate = []
    try:
        cams = [int(n[3:]) for n in os.listdir(ad) if n.startswith("cam") and n[3:].isdigit()]
    except OSError:
        return 0
    sterse = 0
    for cid in cams:
        pr = prot.get(cid)
        for t, p, fn in _listeaza(ad, cid):
            if probe.acopera(pr, t, t + SEGMENT):
                continue  # proba: nu se sterge nici din arhiva, nici de garda de spatiu
            if soarta_arhiva(now - t, zile) == "sterge":
                try:
                    os.remove(p)
                    sterse += 1
                except OSError:
                    pass
            else:
                toate.append((t, p))
    toate = collections.deque(sorted(toate))
    try:
        v = settings.get("arhiva_min_free_gb")            # 0 inseamna „fara garda”, nu „implicit”
        min_free = (20.0 if v is None else float(v)) * 2**30
        while toate and shutil.disk_usage(ad).free < min_free:
            os.remove(toate.popleft()[1])
            sterse += 1
    except OSError:
        pass
    if sterse:
        logare.warning(f"[record] arhiva: {sterse} segmente expirate sterse")
    return sterse


MOTION_PAD = 30  # secunde pastrate inainte/dupa un eveniment, in modul "la miscare"
# Curatarea „la miscare” judeca doar segmentele recente: ce are eveniment ramane apoi in seama
# retentiei. Fara limita, un segment mai vechi decat fereastra de evenimente citita parea gol si
# se stergea la ~4 zile, cu poza evenimentului inca pe disc (2026-12-25).
MOTION_FEREASTRA = 2 * 86400
SNAP_DIR = os.path.join(ROOT, "data", "snapshots")
SNAP_RE = re.compile(r"^(\d{6})_cam(\d+)_")


def limite_zi(day):
    """(inceput, sfarsit) epoch pentru ziua LOCALA 'YYYY-MM-DD': 23 sau 25 de ore la schimbarea
    orei. ValueError daca nu e o data."""
    z = time.strptime(day, "%Y-%m-%d")
    return (time.mktime((z.tm_year, z.tm_mon, z.tm_mday, 0, 0, 0, 0, 0, -1)),
            time.mktime((z.tm_year, z.tm_mon, z.tm_mday + 1, 0, 0, 0, 0, 0, -1)))


def _momente(day, hms, a, b):
    """Epoch-urile posibile ale orei locale 'HHMMSS' din ziua [a, b): unul, sau doua in ora
    repetata din octombrie (numele pozei nu spune care e, deci le luam pe amandoua)."""
    hh, mm, ss = int(hms[:2]), int(hms[2:4]), int(hms[4:])
    if b - a == 86400:
        return (a + hh * 3600 + mm * 60 + ss,)
    z = time.strptime(day, "%Y-%m-%d")
    out = set()
    for vara in (0, 1):
        e = time.mktime((z.tm_year, z.tm_mon, z.tm_mday, hh, mm, ss, 0, 0, vara))
        if time.strftime("%H%M%S", time.localtime(e)) == hms:
            out.add(e)
    return tuple(sorted(out)) or (time.mktime((z.tm_year, z.tm_mon, z.tm_mday, hh, mm, ss, 0, 0, -1)),)


def event_times_toate(days=3):
    """{cam_id: [epoch]} — momentele evenimentelor tuturor camerelor, dintr-o singura parcurgere
    a numelor de poze (marcaje persistente, vizibile si din serviciul de inregistrare). Un
    director care nu se poate citi ARUNCA: apelantul amana stergerea, nu crede ca nu a fost nimic."""
    out = {}
    cutoff = time.time() - days * 86400
    try:
        zile = os.listdir(SNAP_DIR)
    except FileNotFoundError:
        return out
    for day in zile:
        try:
            a, b = limite_zi(day)
        except (ValueError, OverflowError):
            continue
        if b < cutoff:
            continue
        try:
            nume = os.listdir(os.path.join(SNAP_DIR, day))
        except FileNotFoundError:
            continue                     # ziua tocmai a expirat; celelalte se citesc in continuare
        for fn in nume:
            m = SNAP_RE.match(fn)
            if m:
                out.setdefault(int(m[2]), []).extend(_momente(day, m[1], a, b))
    return out


def event_times(cam_id, days=3):
    """Momentele evenimentelor unei camere (epoch). Pentru mai multe camere: event_times_toate."""
    return event_times_toate(days).get(cam_id, [])


def _zile_poze():
    """Cate zile traiesc pozele evenimentelor (None = fara limita): dincolo de ele nu mai putem
    sti daca un segment a avut eveniment."""
    import settings
    try:
        return int(settings.get("retention_snapshots_days") or 0) or None
    except (TypeError, ValueError):
        return None


def prune_motion(cam_id, event_times, protejat=None):
    """Modul 'la miscare': pastreaza doar segmentele care ating un eveniment (+/- padding).
    Inregistram continuu si stergem dupa — asa nu pierdem nimic dintr-un eveniment
    (pre-roll gratuit) si evitam pornirea/oprirea repetata a ffmpeg-ului.
    event_times = epoch-uri ale evenimentelor camerei, citite pe cel putin MOTION_FEREASTRA.
    Segmentul in curs si cele mai vechi decat fereastra nu se ating.
    `protejat` = intervale (ts, ts_end) marcate ca proba: segmentele care le ating raman."""
    files = _files(cam_id, arhiva=False)
    sel = de_sters_la_miscare(files, sorted(event_times or []), time.time(), protejat, _zile_poze())
    # SIGURANTA: daca nu am primit NICIUN eveniment in ultimele ore desi inregistram,
    # inseamna ca detectia e picata (camera nereachable, ISAPI blocat, watcher mort) —
    # in acest caz NU stergem nimic, altfel am rade inregistrarile fara sa stim.
    if sel is None:
        logare.info(f"[record] cam{cam_id}: fara evenimente de peste 3h — nu sterg nimic "
              f"(verifica detectia pe camera)")
        return 0
    removed = 0
    for _, p, _ in sel:
        try:
            os.remove(p)
            removed += 1
        except OSError:
            pass
    return removed


def _cam_retention(cam_id, setari=None):
    """Zilele de pastrare pentru o camera: setarea globala, cu posibilitate de exceptie
    per camera (campul "retention" din registru). `setari` = valori globale propuse (simulare)."""
    import settings
    days, ev_days = ((setari or {}).get(k) or settings.get(k) for k in ("retention_days", "retention_event_days"))
    try:
        with open(os.path.join(ROOT, "data", "cameras.json")) as f:
            for c in json.load(f):
                if c["id"] == cam_id and isinstance(c.get("retention"), dict):
                    days = c["retention"].get("days", days)
                    ev_days = c["retention"].get("event_days", ev_days)
    except (FileNotFoundError, ValueError, KeyError):
        pass
    return days, max(ev_days, days)   # evenimentele nu se pastreaza mai putin decat restul


def prune():
    """Retentie in doua trepte: segmentele care contin evenimente traiesc mai mult decat
    cele goale. Daca spatiul liber scade sub prag, stergem intai segmentele fara
    evenimente (cele mai vechi), si abia apoi pe cele cu evenimente. Reprogramat orar.

    Reprogramarea e in FINALLY: cu Timer-ul pus abia la coada functiei, o singura
    exceptie neprinsa omora curatarea pentru totdeauna, in tacere — s-a intamplat:
    discul a ajuns la 100% (18 GB liberi, segmente de 11 zile la retentie de 7)
    pentru ca lantul murise candva dupa 13 august."""
    try:
        _prune_body()
    except Exception as e:
        logare.error(f"[record] CURATAREA A ESUAT: {e}")
        try:
            import escaladare
            escaladare.alerta("nvr_curatare_esuata",
                              t("⚠️ Curățarea înregistrărilor a eșuat ({e}) — reîncerc peste o oră", e=str(e)[:80]),
                              key="prune-esuat")
        except Exception:
            pass
    finally:
        timer = threading.Timer(3600, prune)
        timer.daemon = True
        timer.start()


def _fara_cache(cale):
    """Copia din arhiva nu se mai citeste curand: o scoatem din cache-ul de fisiere. Arhivarea scrie
    zeci de GB pe zi; tinuti in cache, ar alunga din memorie ce chiar se foloseste (vectorii bazei,
    modelele) pe o masina de 32 GB. Doar un sfat catre nucleu: o eroare nu conteaza."""
    try:
        fd = os.open(cale, os.O_RDONLY)
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)
    except (AttributeError, OSError):
        pass


def _arhiveaza(cid, t, p, fn):
    """Muta un segment cu evenimente pe nivelul de arhiva (copie + verificare hash +
    stergere). Intoarce True daca a ajuns acolo; la orice problema fisierul ramane unde e."""
    ad = archive_dir()
    if not ad or not os.path.isdir(ad):      # disc nemontat: nu cream arhiva in alt loc
        return False
    try:
        import lant
        dest_dir = os.path.join(ad, f"cam{cid}")
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, fn)
        tmp = dest + ".part"
        shutil.copyfile(p, tmp)
        amprenta = lant.get(cid, fn)
        if lant.hash_fisier(tmp) != (amprenta["sha256"] if amprenta else lant.hash_fisier(p)):
            os.remove(tmp)
            logare.info(f"[record] arhiva cam{cid} {fn}: copia nu are acelasi hash — ramane pe primar")
            return False
        os.replace(tmp, dest)
        _fara_cache(dest)
        # registrul INAINTE de stergerea sursei: daca PG pica intre mutare si stergere,
        # fisierul e in arhiva (dest), registrul il indica acolo, iar sursa ramane — tura
        # urmatoare reconciliaza idempotent. Invers (sterge apoi muta) pierdea referinta la
        # o cadere la mijloc. Prindem si exceptiile PG din lant.muta, nu doar OSError.
        if amprenta:
            lant.muta(cid, fn, dest)
        os.remove(p)
        return True
    except Exception as e:
        logare.info(f"[record] arhiva cam{cid} {fn}: {str(e)[:80]}")
        return False


def _prune_body():
    import settings
    import probe
    now = time.time()
    # Probele („pastreaza ca proba") nu se sterg niciodata automat. Daca baza nu raspunde,
    # NU curatam in tura asta: mai bine pastram mai mult o ora decat sa taiem o proba din
    # greseala. Reincearca la urmatorul Timer (finally din prune()).
    try:
        prot = probe.active_ranges(now)
    except Exception as e:
        logare.error(f"[record] nu pot citi probele — amân curățarea o oră: {e}")
        return
    keep_ev, keep_plain = [], []
    arhivate = nearhivate = 0
    try:
        cams = [int(n[3:]) for n in os.listdir(REC_DIR) if n.startswith("cam")]
    except FileNotFoundError:
        cams = []
    pe_cam = {cid: _files(cid, arhiva=False) for cid in cams}
    # evenimentele se citesc de la cel mai vechi segment incoace, nu doar pe retentia configurata:
    # un segment ramas in urma (serviciu oprit, arhiva picata) nu are voie sa para gol
    vechi = min((f[0][0] for f in pe_cam.values() if f), default=now)
    toate_ev = event_times_toate(days=(now - vechi) / 86400 + 1)
    zp = _zile_poze()
    for cid in cams:
        days, ev_days = _cam_retention(cid)
        ev = sorted(toate_ev.get(cid, []))
        pr = prot.get(cid)
        for ts, p, fn in pe_cam[cid]:
            # proba: niciodata stearsa, niciodata data garzii de spatiu. Daca exista arhiva
            # si a depasit retentia primara, o mutam acolo (ramane accesibila + verificata la
            # hash, elibereaza primarul); altfel ramane pe primar, in afara buchetelor keep_*.
            protejat = probe.acopera(pr, ts, ts + SEGMENT)
            has_event = are_eveniment(ev, ts, now, zp)
            # cu nivel de arhiva, segmentele cu evenimente parasesc primarul dupa
            # `retention_days` (ca cele goale) — dar se MUTA, nu se sterg; traiesc acolo
            # `arhiva_zile`. Fara arhiva: ca inainte, ev_days pe primar.
            ce = soarta(now - ts, days, ev_days, has_event, protejat, bool(archive_dir()))
            if ce == "muta":
                if _arhiveaza(cid, ts, p, fn):
                    arhivate += 1
                elif not protejat:       # ramane pe primar pana merge arhiva (sau garda de spatiu)
                    nearhivate += 1
                    keep_ev.append((ts, p))
            elif ce == "sterge":
                try:
                    os.remove(p)
                except OSError:
                    pass
            elif not protejat:
                (keep_plain if has_event is False else keep_ev).append((ts, p))
    if arhivate:
        logare.info(f"[record] {arhivate} segmente mutate in arhiva")
    if nearhivate:
        logare.error(f"[record] {nearhivate} segmente cu evenimente nu s-au putut muta in arhiva — "
                     f"raman pe discul principal")
        try:
            import escaladare
            escaladare.alerta("nvr_curatare_esuata",
                              t("⚠️ {n} segmente cu evenimente nu s-au putut muta în arhivă — rămân pe discul principal", n=nearhivate),
                              key="arhiva-esuata")
        except Exception:
            pass
    _prune_arhiva(now, prot)
    # garda de spatiu: intai cele fara evenimente, cele mai vechi
    keep_plain, keep_ev = collections.deque(sorted(keep_plain)), collections.deque(sorted(keep_ev))
    fortat = 0     # cate segmente am sters DESI erau mai tinere decat retentia promisa
    try:
        min_free = settings.get("retention_min_free_gb") * 2**30
        for bucket in (keep_plain, keep_ev):
            while bucket and shutil.disk_usage(REC_DIR).free < min_free:
                try:
                    ts, p = bucket.popleft()
                    # un segment cu evenimente scos de garda de spatiu merge in arhiva, nu la gunoi
                    if bucket is keep_ev and _arhiveaza(int(os.path.basename(os.path.dirname(p))[3:]),
                                                        ts, p, os.path.basename(p)):
                        continue
                    os.remove(p)
                    fortat += 1
                except OSError:
                    pass
    except FileNotFoundError:
        pass
    # Astea NU expirasera — le-a taiat lipsa de spatiu. Adica retentia scrisa in setari
    # nu se respecta, iar asta e exact genul de lucru care nu trebuie sa treaca in tacere.
    if fortat:
        logare.info(f"[record] Spatiu insuficient: am sters {fortat} segmente care nu expirasera. "
                    f"Retentia configurata nu se poate respecta.")
        try:
            import escaladare
            escaladare.alerta("nvr_spatiu_insuficient",
                              "⚠️ " + t("Spațiu insuficient: am șters {n} segmente care nu expiraseră. Retenția configurată nu se poate respecta.", n=fortat),
                              key="retentie-fortata")
        except Exception:
            pass
    # curata listele concat vechi
    try:
        for fn in os.listdir(TMP_DIR):
            p = os.path.join(TMP_DIR, fn)
            # DOAR fisiere: un director aparut in tmp (s-a intamplat: model-eval)
            # facea os.remove sa arunce si omora tot lantul de curatare
            if os.path.isfile(p) and time.time() - os.path.getmtime(p) > 86400:
                os.remove(p)
    except FileNotFoundError:
        pass
