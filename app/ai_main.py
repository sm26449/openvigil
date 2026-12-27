#!/usr/bin/env python3
"""Serviciul de inferenta nvr-ai: modelele AI intr-un singur proces.

Frate cu nvr-record/nvr-go2rtc: proces separat, pornit de systemd, isi trage singur
cadrele. Detine modelele o singura data: YOLO partajat (tracking + chenare pe clip),
iar de la #9 pas 1 si Face ID (InsightFace + anti-spoof), LPR (fast-alpr) si
descrierea VLM (Qwen, lazy) — servite on-demand catre nvr-web (/face, /lpr,
/describe). NU detine motorul de reguli/MQTT: evenimentele pleaca la nvr-web
(/api/internal/emit), care le trece prin hooks.emit ca pe orice eveniment; in acest
proces hooks.emit e REDIRECTAT acolo (vezi _shim_output_plane). Un singur proprietar
al output-plane-ului. Contractul complet: docs/ai-contract.md.

Expune o stare locala (/state, /health, /capabilities) pe :8077 pe care nvr-web o
proxeaza (/api/track etc.) cand ai_service e pornit.
"""
import hashlib
import json
import os
import queue
import re
import sys
import threading
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Fondurile de fire, INAINTE de importul lui torch / OpenCV / numpy: fiecare biblioteca (OpenMP-ul
# lui torch, MKL, OpenBLAS) isi face altfel cate un fond egal cu numarul de nuclee, iar decodorul
# FFmpeg din OpenCV 16 fire pe camera. Pe statia cu 56 de nuclee procesul ajungea la ~1900 de fire
# care se bat pe aceleasi nuclee; pe un PC cu 6 nuclee ar fi doar contentie. Inferenta grea e pe GPU,
# iar CPU-ul face pre/post-procesare: 4 fire ajung. OPENVIGIL_AI_FIRE suprascrie (ex. 8 pe o statie).
import prioritate  # noqa: E402  (doar os/shutil: sigur inaintea lui torch)
_FIRE = str(prioritate.fire_ai())
for _k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, _FIRE)
# (decodorul video se limiteaza la deschiderea fluxului: CAP_PROP_N_THREADS in ai_track / track)
# Arenele glibc: implicit pana la 8 x nuclee (448 pe statie), cate una pe firul care aloca; cu sute
# de fire care aloca imagini, memoria se fragmenteaza si RSS-ul tot creste (masurat: 4 GB dupa
# pornire, 17 GB dupa 9 ore). Limita se pune inainte sa existe fire; OPENVIGIL_AI_ARENE suprascrie.
try:
    import ctypes
    _libc = ctypes.CDLL("libc.so.6")
    _libc.mallopt(-8, int(os.environ.get("OPENVIGIL_AI_ARENE") or 4))   # M_ARENA_MAX
    # Pragul mmap FIX (128 KB): glibc il ridica singur dupa primele eliberari (pana la 32 MB), iar
    # bufferele de cadre (0,7-1 MB, numpy/OpenCV, mii pe minut) ajung in heap, il fragmenteaza si nu
    # se mai dau inapoi: RSS-ul crestea ~130 MB/min cu obiectele Python stabile (/diag/memorie).
    # Cu pragul fix, fiecare buffer mare are mmap-ul lui si se intoarce sistemului la eliberare.
    _libc.mallopt(-3, 128 * 1024)   # M_MMAP_THRESHOLD
    _libc.mallopt(-1, 128 * 1024)   # M_TRIM_THRESHOLD: si varful heap-ului se elibereaza

    # Numele firului Python (ai-batch, ai-read-cam3, semantic-index...) devine si numele firului in
    # sistem (top -H, /proc/<pid>/task/*/comm): fara el toate apar „python”, iar un fir care tine un
    # nucleu ocupat nu se poate lega de cod fara un profiler atasat la proces.
    _bootstrap = threading.Thread._bootstrap_inner

    def _bootstrap_inner(self):
        try:
            _libc.prctl(15, self.name.encode()[:15], 0, 0, 0)   # PR_SET_NAME
        except Exception:
            pass
        _bootstrap(self)
    threading.Thread._bootstrap_inner = _bootstrap_inner
except (OSError, AttributeError, ValueError):
    pass   # alt libc (ex. musl): nu se aplica


def _cuda_asteptare_blocanta():
    """Implicit, un fir care asteapta GPU-ul (sincronizarea dupa predict) invarte procesorul cat
    asteapta: bucla de urmarire tinea un nucleu intreg ocupat, desi GPU-ul lucra doar o parte din
    tura (masurat: CPU = timpul real al apelului; cu asteptare blocanta, CPU ~jumatate, acelasi
    timp real). Flag-ul se pune pe contextul primar, deci INAINTE ca torch sa-l creeze; fara torch
    importat aici, ordinea de pornire a modelelor ramane cea de pana acum.
    OPENVIGIL_CUDA_ASTEPTARE=spin pastreaza comportamentul vechi."""
    if os.environ.get("OPENVIGIL_CUDA_ASTEPTARE", "blocanta") != "blocanta":
        return
    import glob
    import site
    for baza in site.getsitepackages():
        for lib in sorted(glob.glob(os.path.join(baza, "nvidia", "*", "lib", "libcudart.so*"))):
            try:
                ctypes.CDLL(lib).cudaSetDeviceFlags(4)   # cudaDeviceScheduleBlockingSync
                return
            except OSError:
                continue


try:
    _cuda_asteptare_blocanta()
except Exception:
    pass   # fara CUDA (ai pe CPU) sau alta structura de pachete: comportamentul implicit

import requests
from flask import Flask, jsonify, request

import ai_track
import settings
import track
import logare
import config as C
from i18n import t

CONTRACT = 1        # versiunea contractului web<->ai (docs/ai-contract.md)
START = time.time()
MODELE_GATA = threading.Event()   # incarcarile de la pornire s-au terminat (ordinea bf16, vezi main)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = f"http://127.0.0.1:{C.WEB_PORT}"
TOKEN_FILE = os.path.join(ROOT, "data", "ai_token")
AI_PORT = C.AI_PORT

TOKEN = ""


def _wait_token():
    """Asteapta ca nvr-web sa creeze jetonul partajat (data/ai_token) — oricat: fara jeton
    serviciul nu are voie sa raspunda nimanui, deci nu are rost sa porneasca fara el."""
    n = 0
    while True:
        n += 1
        if n % 30 == 0:
            logare.warning("[ai] astept data/ai_token de la nvr-web (web nu a pornit?)")
        try:
            with open(TOKEN_FILE) as f:
                t = f.read().strip()
                if t:
                    return t
        except FileNotFoundError:
            pass
        time.sleep(2)


SPOOL_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "ai_spool.jsonl")
SPOOL_MAX = 20000
_spool_lock = threading.Lock()
_spool_thread = None


def _trimite(payload, timeout=5):
    """True daca web-ul a acceptat evenimentul (200); 4xx = respins definitiv (tot True,
    nu reincercam un eveniment pe care web-ul il refuza); False = web indisponibil."""
    try:
        r = requests.post(f"{WEB}/api/internal/emit", timeout=timeout, json=payload)
        if r.status_code != 200:
            logare.info(f"[nvr-ai] emit {payload.get('tip')} cam{payload.get('cam')}: HTTP {r.status_code}")
        return r.status_code < 500
    except Exception as e:
        logare.info(f"[nvr-ai] emit {payload.get('tip')} cam{payload.get('cam')}: {str(e)[:60]}")
        return False


def _spool_add(payload):
    """Web-ul e oprit (restart dupa setari, deploy): evenimentul asteapta pe disc si
    pleaca la reluare — altfel detectiile din acel minut dispareau fara urma."""
    with _spool_lock:
        try:
            with open(SPOOL_FILE, "a") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
        except OSError as e:
            logare.info(f"[nvr-ai] spool: {str(e)[:60]}")
            return False
        _porneste_spool()
        return True


def _porneste_spool():
    """Firul care livreaza spool-ul. Pornit la fiecare adaugare SI la pornirea serviciului: un spool
    ramas din viata anterioara (oprire cu web-ul indisponibil) altfel astepta urmatorul esec."""
    global _spool_thread
    if _spool_thread is None or not _spool_thread.is_alive():
        _spool_thread = threading.Thread(target=_spool_flush, daemon=True, name="ai-spool")
        _spool_thread.start()


def _spool_flush():
    """Reincearca la 15 s; cand web-ul revine, evenimentele pleaca in ordine, cu id-ul si
    momentul lor original (`date._eid` / `date._origine`) ca jurnalul sa le dateze corect si
    sa nu le duplice."""
    while True:
        time.sleep(15)
        with _spool_lock:
            try:
                with open(SPOOL_FILE) as f:
                    lines = f.readlines()
            except FileNotFoundError:
                return
            if not lines:
                try:
                    os.remove(SPOOL_FILE)
                except OSError:
                    pass
                return
        trimise = 0
        for ln in lines[:500]:
            try:
                payload = json.loads(ln)
            except ValueError:
                trimise += 1
                continue
            if not _trimite(payload, timeout=8):
                break
            trimise += 1
        with _spool_lock:
            # Re-citim fisierul (NU snapshot-ul vechi `lines`): cat am trimis fara lock, _spool_add
            # a putut adauga evenimente noi la coada. Consumam din FATA primele `trimise` randuri
            # (cele livrate) si pastram restul + tot ce s-a adaugat intre timp — altfel rescrierea
            # din snapshot-ul vechi le pierdea (cursa spool). Inlocuire ATOMICA prin os.replace.
            try:
                with open(SPOOL_FILE) as f:
                    curent = f.readlines()
            except FileNotFoundError:
                curent = []
            rest = curent[trimise:][-SPOOL_MAX:]
            try:
                if rest:
                    tmp = SPOOL_FILE + ".tmp"
                    with open(tmp, "w") as f:
                        f.writelines(rest)
                    os.replace(tmp, SPOOL_FILE)
                else:
                    os.remove(SPOOL_FILE)
            except OSError:
                pass
        if trimise:
            logare.info(f"[nvr-ai] spool: {trimise} evenimente livrate, {len(rest)} in asteptare")
        if not rest:
            return


def emit(tip, cam, date):
    """Trimite evenimentul la nvr-web (proprietarul reguli/MQTT/jurnal); daca web-ul nu
    raspunde, il pune in spool si il livreaza cand revine.

    Fiecare eveniment primeste la SURSA un id stabil (`_eid`) si ora originii (`_origine`, epoch):
    - `_eid` face livrarea idempotenta — un retry din spool (sau un raspuns HTTP pierdut) poarta
      acelasi id, deci web-ul il dedupleaza (jurnal + actiuni) in loc sa-l repete (C1).
    - `_origine` dateaza evenimentul la momentul producerii, nu al receptiei — cele recuperate
      dupa o pana nu mai apar la ora revenirii, iar severitatea zi/noapte e corecta (C2)."""
    date = {**(date or {}), "_origine": time.time()}
    date.setdefault("_eid", uuid.uuid4().hex[:12])
    try:
        import mod
        date.setdefault("_mod", mod.curent())   # regulile judeca dupa modul de ATUNCI, si din spool
    except Exception:
        pass
    payload = {"token": TOKEN, "tip": tip, "cam": cam, "date": date}
    if _oprire.is_set():
        _spool_add(payload)               # serviciul se opreste: direct pe disc
        return
    _porneste_emitatorul()
    try:
        _emit_coada.put_nowait(payload)
    except queue.Full:
        _spool_add(payload)               # pe disc, livrat de firul spool-ului


# emit() e chemat de pe firul ai-batch (urmarirea): un POST sincron catre un web lent (ex. in timpul
# copiei de noapte, timeout 5 s) oprea urmarirea TUTUROR camerelor. Coada decupleaza: bucla pune si
# merge mai departe, firul „ai-emit” livreaza in ordine; plina = spool pe disc (audit P-06).
_emit_coada = queue.Queue(maxsize=5000)
_emit_fir = None
_emit_fir_lock = threading.Lock()
_oprire = threading.Event()        # SIGTERM primit: evenimentele noi merg direct in spool
_in_zbor = None                    # evenimentul pe care ai-emit il trimite chiar acum
WEB_JOS_S = 30.0                   # dupa un esec, atata timp evenimentele merg direct in spool
_web_jos_pana = 0.0


def _porneste_emitatorul():
    global _emit_fir
    if _emit_fir is not None and _emit_fir.is_alive():
        return
    with _emit_fir_lock:
        if _emit_fir is None or not _emit_fir.is_alive():
            _emit_fir = threading.Thread(target=_emitator, daemon=True, name="ai-emit")
            _emit_fir.start()


def _goleste_coada():
    """La oprire: ce n-a apucat sa plece la web merge in spool (pe disc), nu se pierde odata cu firul."""
    n = 0
    while True:
        try:
            _spool_add(_emit_coada.get_nowait())
            n += 1
        except queue.Empty:
            return n


def _la_oprire(sig, _frame):
    """SIGTERM (docker stop / restart): coada SI evenimentul in curs de trimitere trec in spool,
    apoi procesul iese EXPLICIT. In container procesul e PID 1, iar pentru PID 1 nucleul ignora
    actiunea implicita a semnalului: retrimiterea lui SIGTERM il lasa viu pana la SIGKILL (25 s)
    (revizia R-09). Evenimentul in zbor poate ajunge de doua ori (daca POST-ul tocmai reusea):
    web-ul il deduplica dupa `_eid`."""
    _oprire.set()
    try:
        # intai coada, abia apoi evenimentul in zbor: unul scos din coada chiar acum de ai-emit e
        # fie deja in _in_zbor (il luam aici), fie ai-emit vede _oprire si il pune singur in spool
        # (revizia 3, T-03); un duplicat il elimina `_eid`
        n = _goleste_coada()
        zbor = _in_zbor
        if zbor is not None:
            _spool_add(zbor)
            n += 1
        if n:
            logare.info(f"[nvr-ai] oprire: {n} evenimente trecute in spool")
    finally:
        os._exit(0)


def _emitator():
    global _in_zbor, _web_jos_pana
    while True:
        payload = _emit_coada.get()
        _in_zbor = payload
        try:
            if _oprire.is_set():
                _spool_add(payload)        # oprire in curs: nu mai incepem un POST
                continue
            # web-ul tocmai n-a raspuns: nu mai asteptam cate 5 s pe fiecare eveniment (5000 in
            # coada = ore), le trecem direct pe disc; spool-ul reincearca la 15 s, in ordine.
            # Cat exista spool, si cele noi merg tot acolo: altfel, dupa revenirea web, un eveniment
            # nou ajungea inaintea celor vechi din spool (regulile cu secventa le vedeau inversate, T-10)
            if time.monotonic() < _web_jos_pana or os.path.exists(SPOOL_FILE):
                # spool-ul nu se poate scrie (disc plin): incercam totusi direct, nu pierdem evenimentul (Q-05)
                if _spool_add(payload) is False and not _trimite(payload):
                    logare.info(f"[nvr-ai] emit {payload.get('tip')}: nici spool, nici web — pierdut")
            elif not _trimite(payload):
                _web_jos_pana = time.monotonic() + WEB_JOS_S
                _spool_add(payload)
        except Exception as e:
            logare.info(f"[nvr-ai] emit: {str(e)[:80]}")
            _spool_add(payload)
        finally:
            _in_zbor = None


def _shim_output_plane():
    """Modulele mutate aici (faces/plates/describe/detect) cheama hooks.emit si
    semantic.enqueue ca si cand ar rula in web. In procesul asta le redirectam:
    evenimentele merg la web (singurul proprietar al reguli/jurnal/MQTT/webhook),
    indexarea semantica la fel. Notificarile (notify.face/plate/detection) raman
    locale — dupa mutare, DOAR nvr-ai le mai emite, deci cooldown-urile au un
    singur stapan."""
    import hooks
    hooks.emit = lambda eveniment, cam_id=None, **date: emit(eveniment, cam_id, date)
    # AICI modelele sunt locale: dispatch-urile din detect (face/lpr/describe) nu
    # trebuie sa mai treaca prin HTTP catre... noi insine
    import ai_client
    ai_client.remote = lambda: False
    import detect
    detect.IS_HOST = True     # bucla de detectie traieste in procesul asta (#9 pas 2)
    import semantic
    semantic.IS_HOST = True   # indexul SigLIP traieste tot aici (#9 pas 3)
    semantic.WORKER_READY = False


def _cam_entry(cam_id):
    """Camera standalone din data/cameras.json (FS comun) — pentru cadrul HD."""
    try:
        with open(os.path.join(ROOT, "data", "cameras.json")) as f:
            return next((c for c in json.load(f) if c["id"] == cam_id), None)
    except (OSError, ValueError):
        return None


def _body_img():
    """Corpul cererii (JPEG) -> imagine BGR, sau None daca lipseste/nu se decodeaza."""
    data = request.get_data()
    if not data:
        return None
    import cv2
    import numpy as np
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


def _guard():
    """Localhost + jeton (query pentru corpuri binare, body pentru JSON).
    Intoarce raspunsul de refuz sau None daca cererea e in regula."""
    import hmac as _hmac
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "doar local"}), 403
    if not TOKEN:
        return jsonify({"error": "jeton neconfigurat"}), 503
    tok = request.args.get("token") or (request.get_json(silent=True) or {}).get("token", "")
    if not _hmac.compare_digest(str(tok or ""), TOKEN):
        return jsonify({"error": "jeton greșit"}), 401
    return None


def watch_settings():
    """Re-sincronizeaza la schimbari scrise de UI (web) pe FS-ul comun:
    settings.json (track_cams...), detect.json (detectia per camera) si fisierul
    de model (activate/revert dupa fine-tune -> hot-reload aici, unde ruleaza)."""
    import detect
    last = {}

    def _mtime(p):
        try:
            return os.path.getmtime(p)
        except OSError:
            return None

    while True:
        # sync-urile sunt idempotente si ieftine — le chemam la FIECARE iteratie,
        # nu doar la mtime: asa o bucla moarta (exceptie scapata) reinvie in <=3s
        # in loc sa stea moarta o zi cu /health verde (lectia din 2026-09-09)
        m = _mtime(settings.FILE)
        vie = ai_track._loop is not None and ai_track._loop.is_alive()
        if m != last.get("settings") or not vie:
            last["settings"] = m
            if not vie and ai_track._loop is not None:
                logare.warning("[nvr-ai] bucla de urmarire moarta — o repornesc")
            try:
                ai_track.sync(emit)
            except Exception as e:
                logare.info(f"[nvr-ai] sync: {str(e)[:80]}")
        m = _mtime(detect.CFG_FILE)
        vie = detect._loop is not None and detect._loop.is_alive()
        if m != last.get("detect") or not vie:
            last["detect"] = m
            if not vie and detect._loop is not None:
                logare.warning("[nvr-ai] bucla de detectie moarta — o repornesc")
            try:
                detect.sync()
            except Exception as e:
                logare.info(f"[nvr-ai] detect.sync: {str(e)[:80]}")
        m = _mtime(detect.MODEL_PATH)
        if last.get("model") is not None and m != last.get("model"):
            logare.info("[nvr-ai] model YOLO schimbat pe disc — reincarc")
            detect.reload_model()
            with ai_track._init_lock:      # si modelul partajat de tracking
                ai_track._model = None
        last["model"] = m
        # curba VRAM in jurnal, la ~30 min: cine creste, torch sau "altii" (onnx)?
        if time.time() - last.get("vram_t", 0) > 1800:
            last["vram_t"] = time.time()
            v = _vram()
            if v:
                logare.info(f"[nvr-ai] vram: liber {v['liber_mb']}MB, "
                      f"torch {v['torch_rezervat_mb']}MB (alocat {v['torch_alocat_mb']}), "
                      f"altii {v['folosit_de_altii_mb']}MB")
                # plasa de siguranta pe langa expandable_segments: blocurile din cache
                # fara proprietar (rezervat >> alocat, fragmentarea loturilor variabile)
                # se dau inapoi — DUPA log, ca esantionul sa arate acumularea ferestrei
                if v["torch_rezervat_mb"] - v["torch_alocat_mb"] > 512:
                    import torch
                    torch.cuda.empty_cache()
        time.sleep(3)


app = Flask(__name__)


@app.route("/health")
def health():
    import detect
    import reid
    loop = getattr(ai_track, "_loop", None)
    dloop = getattr(detect, "_loop", None)
    return jsonify({"ok": True, "cams": sorted(track.enabled_cams()),
                    "urmarite": len(loop.cams) if loop else 0,
                    "scene": sorted(loop.scenes) if loop else [],
                    # firele chiar TRAIESC? (/health verde cu bucla moarta = 2026-09-09)
                    "bucla_track": bool(loop and loop.is_alive()),
                    "bucla_detect": bool(dloop and dloop.is_alive()),
                    # cadenta urmaririi: tura medie recenta (s) si candidatii scenei in asteptare
                    "tura_s": round(loop.tura_s, 2) if loop else None,
                    "cadre_s": loop.cadre_s if loop else {},
                    "scena_coada": loop._scena_coada.qsize() if loop else 0,
                    "scena_aruncate": loop._scena_aruncate if loop else 0,
                    **(loop.progres() if loop else {}),
                    **(loop.cititoare() if loop else {}),
                    "emit_coada": _emit_coada.qsize(),
                    "foc": __import__("foc").stare(),
                    "semantic_reconciliere": __import__("semantic").reconcilieri,
                    "reid": reid.snapshot()})


@app.route("/state")
def state():
    return jsonify(ai_track.snapshot())


@app.route("/detect_clip", methods=["POST"])
def detect_clip():
    """Chenare pe un clip (re-detectie pe modelul partajat GPU). Web trimite calea clipului
    (acelasi FS) + jeton; intoarce {fps, frames}. Localhost only."""
    import hmac as _hmac
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "doar local"}), 403
    b = request.get_json(silent=True) or {}
    if not TOKEN:
        return jsonify({"error": "jeton neconfigurat"}), 503
    if not _hmac.compare_digest(str(b.get("token", "")), TOKEN):
        return jsonify({"error": "jeton greșit"}), 401
    path = b.get("path")
    if not path or not os.path.exists(path):
        return jsonify({"error": "clip inexistent"}), 404
    try:
        return jsonify(ai_track.clip_detect(path, int(b.get("fps", 4)),
                                            int(b.get("imgsz", 640))))
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500


# ---- modele on-demand (#9 pas 1): Face ID, LPR, descriere VLM ----
@app.route("/face/process", methods=["POST"])
def face_process():
    """?cam=N, corp=JPEG (fallback; cadrul HD si-l trage singur de pe camera).
    Ruleaza Face ID complet (recunoastere + anti-spoof + crop-uri + notificari);
    evenimentele ajung la web prin shim. Intoarce {gasiti: [nume...]}."""
    err = _guard()
    if err:
        return err
    import faces
    cam_id = request.args.get("cam", type=int)
    try:
        return jsonify({"gasiti": faces.process(cam_id, _body_img(), _cam_entry(cam_id))})
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500


@app.route("/face/known", methods=["POST"])
def face_known():
    """Corp=JPEG -> {nume} (sau null): gating-ul de intrus al camctl."""
    err = _guard()
    if err:
        return err
    import faces
    img = _body_img()
    try:
        return jsonify({"nume": faces.known_face(img) if img is not None else None})
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500


@app.route("/face/enroll", methods=["POST"])
def face_enroll():
    """?name=, corp=JPEG -> inroleaza (modelul + biblioteca stau aici)."""
    err = _guard()
    if err:
        return err
    import faces
    try:
        return jsonify(faces.enroll(request.args.get("name") or "", request.get_data()))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/face/auto_enroll", methods=["POST"])
def face_auto_enroll():
    err = _guard()
    if err:
        return err
    import faces
    try:
        return jsonify({"rezidenti": faces.auto_enroll_residents()})
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500


@app.route("/face/unknown_groups", methods=["POST"])
def face_unknown_groups():
    """Fetele necunoscute grupate pe persoana + sugestia din biblioteca (model + cache aici)."""
    err = _guard()
    if err:
        return err
    import faces
    try:
        return jsonify({"grupuri": faces.unknown_groups()})
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500


@app.route("/face/regrupeaza", methods=["POST"])
def face_regrupeaza():
    """Regrupeaza fetele necunoscute acum (id-uri stabile) si intoarce grupuri.json."""
    err = _guard()
    if err:
        return err
    import faces
    try:
        return jsonify(faces.regrupeaza())
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500


@app.route("/face/uneste", methods=["POST"])
def face_uneste():
    """Body: {token, a, b} — persoana b intra in a (poze mutate, embeddings refacute)."""
    err = _guard()
    if err:
        return err
    import faces
    b = request.get_json(silent=True) or {}
    try:
        return jsonify({"ok": True, **faces.uneste(b.get("a") or "", b.get("b") or "")})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/face/rename", methods=["POST"])
def face_rename():
    """Body: {token, vechi, nou} — redenumeste o persoana din biblioteca."""
    err = _guard()
    if err:
        return err
    import faces
    b = request.get_json(silent=True) or {}
    try:
        return jsonify({"ok": True,
                        "nume": faces.rename_person(b.get("vechi") or "",
                                                    b.get("nou") or "")})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/face/delete", methods=["POST"])
def face_delete():
    """?name=&photo= — stergerea unei poze reconstruieste embedding-ul (model)."""
    err = _guard()
    if err:
        return err
    import faces
    try:
        faces.delete_person(request.args.get("name") or "", request.args.get("photo"))
        return jsonify({"ok": True})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/lpr/process", methods=["POST"])
def lpr_process():
    """?cam=N, corp=JPEG (fallback) -> {numere: [...]} + toate efectele (crop, jurnal,
    notificare, eveniment prin web)."""
    err = _guard()
    if err:
        return err
    import plates
    cam_id = request.args.get("cam", type=int)
    try:
        return jsonify({"numere": plates.process(cam_id, _body_img(), _cam_entry(cam_id))})
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500


@app.route("/describe/<kind>", methods=["POST"])
def describe_job(kind):
    """kind=person|vehicle; ?cam=&boxes=<json>&moment=, corp=JPEG. VLM-ul e lent
    (secunde-zeci de secunde) -> fir separat, raspundem imediat {ok}."""
    err = _guard()
    if err:
        return err
    import describe
    cam_id = request.args.get("cam", type=int)
    img = _body_img()
    if img is None:
        return jsonify({"error": "lipsește cadrul"}), 400
    try:
        boxes = json.loads(request.args.get("boxes") or "[]")
    except ValueError:
        return jsonify({"error": "boxes invalid"}), 400
    if kind == "person":
        threading.Thread(target=describe.process, args=(cam_id, img, boxes),
                         daemon=True).start()
    elif kind == "vehicle":
        threading.Thread(target=describe.process_vehicle,
                         args=(cam_id, img, boxes, request.args.get("moment")),
                         daemon=True).start()
    else:
        return jsonify({"error": "kind necunoscut"}), 404
    return jsonify({"ok": True})


@app.route("/scena/reanalizeaza", methods=["POST"])
def scena_reanalizeaza():
    """Analiza adanca a unui candidat „ceva nou” (butonul 🔍): JSON {cam, candidat, poza}.
    Decupajul HD salvat de bucla scenei (data/scena/<cam>/<poza>) trece prin YOLO la 640,
    tot vocabularul si VLM. Sincron (secunde-zeci de secunde): web-ul o cheama dintr-un job.
    Emite `scena_analiza` si intoarce rezultatul."""
    err = _guard()
    if err:
        return err
    import re
    import cv2
    import ai_track
    import scena_clasa
    b = request.get_json(silent=True) or {}
    cam = b.get("cam")
    poza = str(b.get("poza") or "")
    if not isinstance(cam, int) or not re.fullmatch(r"\d{8}-\d{6}-\d+\.jpg", poza):
        return jsonify({"error": "cerere invalida"}), 400
    img = cv2.imread(os.path.join(ROOT, "data", "scena", str(cam), poza))
    if img is None:
        return jsonify({"error": "decupajul nu mai exista"}), 404
    rez = scena_clasa.analiza_adanca(img, ai_track._get_model(), ai_track._clase, ai_track._fp16(),
                                     lock=ai_track.LacatPlaca("analiza-adanca"))
    date = {"candidat": str(b.get("candidat") or "")[:32], "poza": poza, **rez}
    emit("scena_analiza", cam, date)
    return jsonify({"ok": True, **date})


@app.route("/scena/fundal", methods=["POST"])
def scena_fundal_verdict():
    """JSON {cam, poza, nume|null}: verdictul omului pe un candidat intra in exemplele invatate
    ale camerei (fundal sau obiect, dupa nume) sau iese din ele (nume = null)."""
    err = _guard()
    if err:
        return err
    import re
    import scena_fundal
    b = request.get_json(silent=True) or {}
    cam, poza, nume = b.get("cam"), str(b.get("poza") or ""), b.get("nume")
    if not isinstance(cam, int) or not re.fullmatch(r"\d{8}-\d{6}-\d+\.jpg", poza):
        return jsonify({"error": "cerere invalida"}), 400
    try:
        ok = scena_fundal.adauga(cam, poza, nume) if nume else scena_fundal.scoate(cam, poza)
    except OSError:
        return jsonify({"error": "decupajul nu mai exista"}), 404
    fundal, obiecte = scena_fundal.numar(cam)
    return jsonify({"ok": True, "schimbat": bool(ok), "exemple": fundal + obiecte, "fundal": fundal, "obiecte": obiecte})


@app.route("/describe/text", methods=["POST"])
def describe_text():
    """JSON {token, prompt, max_tokens?} -> {text}: un raspuns scurt doar din text (llm.py)."""
    err = _guard()
    if err:
        return err
    import describe
    b = request.get_json(silent=True) or {}
    prompt = str(b.get("prompt") or "")[:4000]
    if not prompt:
        return jsonify({"error": "prompt lipsa"}), 400
    try:
        txt = describe.text(prompt, max_tokens=max(1, min(400, int(b.get("max_tokens") or 120))))
    except Exception as e:
        return jsonify({"error": str(e)[:160]}), 503
    return jsonify({"ok": True, "text": txt})


@app.route("/sunet/clasifica", methods=["POST"])
def sunet_clasifica():
    """PCM s16le mono 16 kHz in corp (1-10 s) -> {geam, top}."""
    err = _guard()
    if err:
        return err
    if not MODELE_GATA.is_set():
        return jsonify({"error": "modelele se incarca"}), 503
    import sunete_model
    try:
        return jsonify(sunete_model.clasifica(request.get_data()))
    except ValueError as e:
        return jsonify({"error": str(e)[:160]}), 400
    except Exception as e:
        logare.error(f"[sunete] {str(e)[:120]}")
        return jsonify({"error": str(e)[:160]}), 503


# ---- hot-swap formal (faza 6): schimbarea modelului e o tranzactie verificata ----
@app.route("/model/verifica", methods=["POST"])
def model_verifica():
    """Pre-flight pe un CANDIDAT (body: {token, path}, FS comun), inainte de swap:
    se incarca? are clasele contractului (macar person + un vehicul)? infereaza?
    Ruleaza pe CPU — validarea nu are voie sa muste din VRAM-ul productiei."""
    err = _guard()
    if err:
        return err
    import detect
    b = request.get_json(silent=True) or {}
    path = b.get("path")
    if not path or not os.path.exists(path):
        return jsonify({"error": t("candidatul nu există")}), 404
    try:
        import numpy as np
        from ultralytics import YOLO
        m = YOLO(path)
        clase = set(m.names.values()) & detect.INTERESTING
        if "person" not in clase or not (clase & {"car", "truck", "bus"}):
            return jsonify({"error": t("modelul nu acoperă clasele contractului (are doar: {clase})",
                                       clase=sorted(clase))}), 422
        m.to("cpu")
        m.predict(np.zeros((320, 320, 3), "uint8"), imgsz=320,
                  device="cpu", verbose=False)
        del m
        return jsonify({"ok": True, "clase": sorted(clase), "sha256": _sha(path)})
    except Exception as e:
        return jsonify({"error": t("candidatul nu trece verificarea: {e}", e=str(e)[:120])}), 422


@app.route("/model/reincarca", methods=["POST"])
def model_reincarca():
    """Dupa swap-ul fisierului: reincarca AICI (unde ruleaza detectia), FORTAT si
    sincron — intoarce amprenta si clasele modelului care chiar serveste acum.
    Fara asta, "activate" spunea ok iar incarcarea reala ramanea la voia primului
    cadru cu miscare."""
    err = _guard()
    if err:
        return err
    import numpy as np
    import detect
    try:
        detect.reload_model()
        with ai_track._init_lock:
            ai_track._model = None
        with detect._lock:
            detect._get_model().predict(np.zeros((320, 320, 3), "uint8"),
                                        imgsz=320, verbose=False)
        return jsonify({"ok": True, "amprenta": detect.amprenta(),
                        "clase": sorted(detect.CLASSES.values())})
    except Exception as e:
        return jsonify({"error": t("reincarcarea a eșuat: {e}", e=str(e)[:120])}), 500


@app.route("/adnotare/nesigure/start", methods=["POST"])
def nesigure_start():
    """Body: {token, n} -> scaneaza cele mai noi n cadre brute cu modelul activ (fir in fundal)."""
    err = _guard()
    if err:
        return err
    import nesigure
    b = request.get_json(silent=True) or {}
    n = max(10, min(20000, int(b.get("n") or 500)))
    return jsonify({"ok": nesigure.scaneaza(n), **nesigure.stare})


@app.route("/adnotare/nesigure/stare")
def nesigure_stare():
    err = _guard()
    if err:
        return err
    import nesigure
    return jsonify(nesigure.stare)


def _reid_query_emb(b):
    """Embedding-ul de interogare: din poza unui eveniment (data/snapshots/<zi>/<fn>, cel mai
    mare om din cadru, sau box-ul dat) sau dintr-un esantion al arhivei (zi + fn)."""
    import cv2
    import numpy as np
    import reid
    import reid_arhiva
    if b.get("crop_zi") and b.get("crop_fn"):
        e = reid_arhiva.embedding_din(b["crop_zi"], b["crop_fn"])
        if e is None:
            raise ValueError(t("eșantionul nu mai e în arhivă"))
        return e, None
    poza = b.get("poza") or ""
    m = re.match(r"^(\d{4}-\d{2}-\d{2})/(\d{6}_cam\d+_[A-Za-z0-9_.-]+\.jpg)$", poza)
    if not m:
        raise ValueError(t("poza invalidă"))
    cale = os.path.join(ROOT, "data", "snapshots", m[1], m[2])
    img = cv2.imread(cale)
    if img is None:
        raise ValueError(t("poza nu există"))
    h, w = img.shape[:2]
    box = b.get("box")
    try:   # box-ul vine de la client: 4 numere in [0..1], altfel il ignoram (sau 400 daca e gunoi)
        box = [float(v) for v in box] if box and len(box) == 4 else None
        if box and not all(0.0 <= v <= 1.0 for v in box):
            box = None
    except (TypeError, ValueError):
        raise ValueError(t("box invalid"))
    if not box:
        # chenarele de la momentul detectiei (sidecar-ul pozei): cel mai mare om, fara re-detectie
        try:
            import json as _json
            with open(cale + ".json", encoding="utf-8") as f:
                sc = _json.load(f)
            oameni = [bb for bb in sc.get("boxes", []) if bb.get("cls") == "person"]
            if oameni:
                bb = max(oameni, key=lambda q: q["w"] * q["h"])
                box = [bb["x"], bb["y"], bb["w"], bb["h"]]
        except (OSError, ValueError):
            pass
    if box:
        x1, y1, x2, y2 = (int(box[0] * w), int(box[1] * h), int((box[0] + box[2]) * w), int((box[1] + box[3]) * h))
    else:
        import detect
        # poze vechi, fara sidecar: re-detectie la rezolutia nativa (omul poate fi mic pe panorama)
        sz = min(2560, (max(h, w) + 31) // 32 * 32)
        boxes = detect.persoane(img, conf=0.3, imgsz=sz)
        if not boxes:
            raise ValueError(t("niciun om găsit în poză (poză veche, fără chenarele salvate)"))
        x1, y1, x2, y2 = max(boxes, key=lambda bb: (bb[2] - bb[0]) * (bb[3] - bb[1]))
        x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
    crop = img[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
    if crop.size == 0 or crop.shape[0] < 48:
        raise ValueError(t("omul e prea mic în poză"))
    e = reid.embed([crop])[0]
    ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return e, (buf.tobytes() if ok else None)


@app.route("/reid/cauta", methods=["POST"])
def reid_cauta():
    """Body: {token, poza: "<zi>/<fn>", box?: [x,y,w,h] normalizat} sau {crop_zi, crop_fn};
    zile?, limit?, vizibile? -> aparitiile corpului pe toate camerele."""
    err = _guard()
    if err:
        return err
    import base64
    import reid_arhiva
    b = request.get_json(silent=True) or {}
    try:
        emb, crop_jpg = _reid_query_emb(b)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500
    vis = b.get("vizibile")
    hits = reid_arhiva.cauta(emb, zile_max=int(b.get("zile") or 7), limit=int(b.get("limit") or 60),
                             vizibile=None if vis is None else {int(c) for c in vis})
    return jsonify({"aparitii": hits, "interogare": (base64.b64encode(crop_jpg).decode() if crop_jpg else None),
                    "arhiva": reid_arhiva.stare()})


@app.route("/reid/stare")
def reid_stare():
    err = _guard()
    if err:
        return err
    import reid_arhiva
    return jsonify(reid_arhiva.stare())


@app.route("/train/stare")
def train_stare():
    """Jobul de antrenament curent / ultimul (dataset sau antrenare), cu progres si log."""
    err = _guard()
    if err:
        return err
    import antrenare
    return jsonify(antrenare.curent())


@app.route("/train/start", methods=["POST"])
def train_start():
    """Body: {token, tip: dataset|antrenare, epoci?, max?} -> porneste subprocesul (unul odata)."""
    err = _guard()
    if err:
        return err
    import antrenare
    b = request.get_json(silent=True) or {}
    try:
        return jsonify({"ok": True, **antrenare.porneste(b.get("tip") or "", b.get("epoci"),
                                                          b.get("max"), b.get("baza"))})
    except (RuntimeError, ValueError) as e:
        return jsonify({"error": str(e)}), 409


@app.route("/train/stop", methods=["POST"])
def train_stop():
    err = _guard()
    if err:
        return err
    import antrenare
    return jsonify({"ok": antrenare.opreste()})


@app.route("/metrici")
def metrici_snapshot():
    """Metrici per model (faza 6): apeluri, rata pe minut, latenta medie/ultima —
    "GPU la 73%" nu spune CINE munceste; asta spune. + coada indexului semantic."""
    import metrici
    import semantic
    out = metrici.snapshot()
    out["semantic_coada"] = semantic._queue.qsize()
    import detect
    out["detect_cadre"] = dict(detect._detect_stats)   # refolosite din urmarire vs inferate separat
    return jsonify(out)


@app.route("/diag/memorie")
def diag_memorie():
    """Ce tine memoria procesului (diagnostic, cu jeton): numarul obiectelor Python pe tip si
    tablourile numpy (cadre) pe forma, cu octetii lor. Doua citiri la cateva minute distanta arata
    ce se acumuleaza, fara un profiler atasat la proces. Parcurgerea dureaza ~1-2 s."""
    err = _guard()
    if err:
        return err
    import collections
    import ctypes
    import gc

    def _rss():
        try:
            with open("/proc/self/status") as f:
                return next(int(l.split()[1]) for l in f if l.startswith("VmRSS")) // 1024
        except (OSError, StopIteration):
            return 0
    trim = None
    if request.args.get("trim"):
        # cat din RSS e memorie eliberata pe care alocatorul n-a dat-o inapoi
        inainte = _rss()
        try:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except OSError:
            pass
        trim = {"inainte_mb": inainte, "dupa_mb": _rss()}
    try:
        import numpy as np
    except ImportError:
        np = None
    tipuri = collections.Counter()
    forme = collections.Counter()
    octeti = collections.Counter()
    containere = (list, dict, tuple, collections.deque)
    for o in gc.get_objects():
        # unele obiecte (modulele lenese din transformers) arunca la inspectie: le sarim
        try:
            tipuri[type(o).__name__] += 1
            if np is None or type(o) not in containere:
                continue
            for v in (o.values() if type(o) is dict else o):
                if type(v) is np.ndarray and v.nbytes >= 65536:
                    k = f"{v.dtype}{tuple(v.shape)}"
                    forme[k] += 1
                    octeti[k] += v.nbytes
        except Exception:
            continue
    return jsonify({"rss_mb": _rss(), "fire": threading.active_count(), "trim": trim,
                    "tipuri": tipuri.most_common(30),
                    "numpy": [(k, forme[k], octeti[k] // 1048576) for k, _ in octeti.most_common(15)]})


@app.route("/detect/state")
def detect_state():
    """Starea detectiei (badge-uri active + istoricul recent) + rata motion-gate +
    obiectele stationare — web-ul o proxeaza in /api/events, /api/pulse, /api/system."""
    import detect
    import stationar
    return jsonify({"detect": detect.snapshot(), "gate_ratio": detect.gate_ratio(),
                    "stationare": stationar.snapshot()})


@app.route("/detect/confirm", methods=["POST"])
def detect_confirm():
    """?cam=N — confirmarea de intrus la perimetru: YOLO pe cadrul cald + HD, plus
    gating-ul Face ID (persoana cunoscuta nu e intrus) — ambele modele sunt aici.
    Intoarce {gasit, nume, chenare, adnotat(b64)}; decizia si emiterea raman in web (camctl)."""
    err = _guard()
    if err:
        return err
    import base64
    import detect
    cam_id = request.args.get("cam", type=int)
    try:
        gasit, adnotat, img, chenare = detect.confirm_alarm(cam_id)
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500
    nume = None
    if "person" in gasit and img is not None:
        try:
            import faces
            nume = faces.known_face(img, (chenare or {}).get(detect.OAMENI))
        except Exception as e:
            logare.info(f"[nvr-ai] known_face cam{cam_id}: {str(e)[:60]}")
    out = {"gasit": gasit, "nume": nume, "chenare": chenare}
    if adnotat is not None:
        import cv2
        ok, buf = cv2.imencode(".jpg", adnotat, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if ok:
            out["adnotat"] = base64.b64encode(buf.tobytes()).decode()
    return jsonify(out)


# ---- indexul semantic + intrebari (#9 pas 3): SigLIP traieste aici ----
@app.route("/semantic/index", methods=["POST"])
def semantic_index():
    """Body: {token, day, fn} — un snapshot nou (scris de web pe FS-ul comun)
    intra in index. Oglinda lui /api/internal/index de dinainte de pas 3."""
    err = _guard()
    if err:
        return err
    import re
    import semantic
    b = request.get_json(silent=True) or {}
    day, fn = str(b.get("day") or ""), str(b.get("fn") or "")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", day) or not re.match(r"^[\w.-]+\.jpg$", fn):
        return jsonify({"error": "cerere invalida"}), 400
    try:
        with open(os.path.join(ROOT, "data", "snapshots", day, fn), "rb") as f:
            data = f.read()
    except OSError:
        return jsonify({"error": "fișier inexistent"}), 404
    semantic.enqueue(day, fn, data)
    return jsonify({"ok": True})


@app.route("/semantic/scena", methods=["POST"])
def semantic_scena():
    """Body: {token, cam, fn, eticheta} — verdictul omului pe un decupaj al scenei: eticheta
    noua in index, sau randul iese daca verdictul e „nimic” / vreme / fundal."""
    err = _guard()
    if err:
        return err
    import semantic
    b = request.get_json(silent=True) or {}
    try:
        ok = semantic.actualizeaza_scena(int(b.get("cam")), str(b.get("fn") or ""), str(b.get("eticheta") or ""))
    except (TypeError, ValueError):
        return jsonify({"error": "cerere invalida"}), 400
    return jsonify({"ok": True, "schimbat": ok})


@app.route("/semantic/prune", methods=["POST"])
def semantic_prune():
    err = _guard()
    if err:
        return err
    import semantic
    semantic.prune()
    return jsonify({"ok": True})


@app.route("/semantic/search", methods=["POST"])
def semantic_search():
    """Body: {token, q, days, limit, visible} — cautare in index; visible = lista de
    camere permise sesiunii (None = toate), calculata de web (el stie utilizatorul)."""
    err = _guard()
    if err:
        return err
    import semantic
    b = request.get_json(silent=True) or {}
    vis = b.get("visible")
    try:
        rez = semantic.search((b.get("q") or "").strip(),
                              days=int(b.get("days") or 14),
                              limit=int(b.get("limit") or 40),
                              visible=None if vis is None else {int(c) for c in vis},review=b.get('review') is True)
        return jsonify({"results": rez})
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500


@app.route("/ask", methods=["POST"])
def ask_question():
    """Body: {token, q, visible, cam_names, cam} — intrebare libera peste index +
    jurnalul de evenimente (FS comun, doar citire aici)."""
    err = _guard()
    if err:
        return err
    import ask
    b = request.get_json(silent=True) or {}
    vis = b.get("visible")
    nume = {int(k): v for k, v in (b.get("cam_names") or {}).items()}
    try:
        return jsonify(ask.answer((b.get("q") or "").strip(),
                                  visible=None if vis is None else {int(c) for c in vis},
                                  cam_names=nume, cam=b.get("cam"), days=min(90, max(1, int(b.get('days') or 30)))))
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500


@app.route("/semantic/status")
def semantic_status():
    import semantic
    return jsonify(semantic.status())


@app.route("/semantic/backfill", methods=["POST"])
def semantic_backfill():
    err = _guard()
    if err:
        return err
    import semantic
    started = semantic.start_backfill()
    return jsonify({"ok": True, "started": started, **semantic.backfill_state})


@app.route("/warmup", methods=["POST"])
def warmup():
    """Body: {face?, lpr?, describe?, semantic?} — preincarca modelele cerute (async)."""
    err = _guard()
    if err:
        return err
    b = request.get_json(silent=True) or {}
    if b.get("face"):
        import faces
        faces.warmup_async()
    if b.get("lpr"):
        import plates
        plates.warmup_async()
    if b.get("describe"):
        import describe
        describe.warmup_async()
    if b.get("semantic"):
        import semantic
        semantic.warmup_async()
    if b.get("scena_lume"):
        import scena_lume
        scena_lume.warmup_async()
    return jsonify({"ok": True})


def _vram():
    """Defalcarea VRAM din perspectiva procesului: ce tine torch (modelele PyTorch:
    YOLO/SigLIP/Qwen) vs restul (arenele onnxruntime: InsightFace/spoof/ALPR +
    contextele CUDA). Diferenta 'folosit_de_altii' care CRESTE in timp = arenele
    onnx care nu dau memoria inapoi — exact clasa de scurgere care a lasat Qwen
    fara loc la reincarcare (2026-09-02, 21:01)."""
    try:
        import torch
        if not torch.cuda.is_available():
            return None
        free, total = torch.cuda.mem_get_info()
        aloc = torch.cuda.memory_allocated()
        rez = torch.cuda.memory_reserved()
        return {"liber_mb": free // 2**20, "total_mb": total // 2**20,
                "torch_alocat_mb": aloc // 2**20, "torch_rezervat_mb": rez // 2**20,
                "folosit_de_altii_mb": (total - free - rez) // 2**20,
                "modele_mb": _vram_modele(), **_vram_fragmentare()}
    except Exception:
        return None


def _vram_fragmentare():
    """Cat din rezervarea torch e cache inutilizabil: `inactive_split` = bucati libere din
    segmente partial ocupate (nu pot fi date inapoi driverului fara expandable_segments)."""
    try:
        import torch
        st = torch.cuda.memory_stats()
        return {"fragmente_inactive_mb": int(st.get("inactive_split_bytes.all.current", 0)) // 2**20,
                "alocator": os.environ.get("PYTORCH_CUDA_ALLOC_CONF") or "implicit"}
    except Exception:
        return {}


def _vram_modele():
    """Cat tin parametrii fiecarui model PyTorch incarcat (MB), ca sa se vada cine ocupa
    VRAM-ul: YOLO al detectiei, YOLO al urmaririi (copie separata), YOLO stoc (a doua
    opinie), SigLIP, Qwen. Restul pana la torch_alocat = activari/cache de inferenta."""
    import sys
    out = {}
    surse = {"yolo_detect": ("detect", "_model"), "yolo_track": ("ai_track", "_model"),
             "yolo_verify": ("verify", "_model"), "siglip": ("semantic", "_model"),
             "qwen": ("describe", "_model"), "sunete": ("sunete_model", "_model"),
             "foc": ("foc", "_model")}
    for nume, (mod, attr) in surse.items():
        m = getattr(sys.modules.get(mod), attr, None) if mod in sys.modules else None
        if m is None:
            continue
        net = getattr(m, "model", m)          # ultralytics YOLO tine nn.Module-ul in .model
        try:
            octeti = sum(p.numel() * p.element_size() for p in net.parameters() if p.is_cuda)
            octeti += sum(b.numel() * b.element_size() for b in net.buffers() if b.is_cuda)
        except Exception:
            continue
        out[nume] = octeti // 2**20
    return out


_sha_cache = {}


def _sha(path):
    """SHA-256 al unui fisier de model, cache-uit pe (mtime, marime) — fingerprinting:
    ce versiune de model a produs o detectie (probe mai solide, hot-swap verificabil)."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (st.st_mtime, st.st_size)
    if _sha_cache.get(path, (None,))[0] != key:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        _sha_cache[path] = (key, h.hexdigest())
    return _sha_cache[path][1]


@app.route("/vram/curata", methods=["POST"])
def vram_curata():
    """Diagnostic: gc + empty_cache, cu VRAM-ul inainte/dupa — arata daca rezervarea torch
    e cache eliberabil sau fragmentare care nu se mai da inapoi."""
    err = _guard()
    if err:
        return err
    import gc
    inainte = _vram()
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception as e:
        return jsonify({"error": str(e)[:120]}), 500
    return jsonify({"ok": True, "inainte": inainte, "dupa": _vram()})


@app.route("/capabilities")
def capabilities():
    """Contractul viu: ce stie serviciul, ce modele are (incarcate sau lazy) si
    amprenta lor. docs/ai-contract.md descrie schema; CONTRACT creste la schimbari
    incompatibile."""
    import describe
    import detect
    import faces
    import plates
    import semantic
    import verify
    s = settings.load()
    return jsonify({
        "serviciu": "nvr-ai", "contract": CONTRACT,
        "pornit_de_s": int(time.time() - START),
        "vram": _vram(),
        "scena_lume": __import__("scena_lume").stare(),
        "permisiuni": ["cadre:go2rtc+isapi", "evenimente:web:/api/internal/emit",
                       "index:web:/api/internal/index",
                       "fs:data/snapshots,data/faces,data/plates,data/tmp"],
        "modele": {
            "yolo": {"activ": True, "incarcat": ai_track._model is not None,
                     "cale": detect.MODEL_PATH, "sha256": _sha(detect.MODEL_PATH)},
            "verify": {"activ": True, "incarcat": verify._model is not None,
                       "cale": verify.STOCK_PATH, "sha256": _sha(verify.STOCK_PATH)},
            "face": {"activ": bool(s["face_enabled"]), "incarcat": faces._app is not None,
                     "antispoof": bool(s["face_antispoof"]),
                     "spoof_incarcat": faces._spoof_models is not None},
            "lpr": {"activ": bool(s["lpr_enabled"]), "incarcat": plates._alpr is not None},
            "describe": {"activ": bool(s["person_describe"]),
                         "incarcat": describe._model is not None,
                         "nota": t("la cerere; se descarcă după inactivitate")},
            "semantic": {"activ": bool(s["semantic_enabled"]),
                         "incarcat": semantic._model is not None,
                         "backfill": dict(semantic.backfill_state)},
        },
    })


def main():
    global TOKEN
    import llm
    llm.IN_AI = True                          # modelul de limbaj local e in acest proces
    TOKEN = _wait_token()
    logare.info(f"[nvr-ai] pornit pe :{AI_PORT}, jeton={'OK' if TOKEN else 'LIPSA'}")
    _shim_output_plane()                      # evenimentele/indexarea -> web, nu local
    import signal
    signal.signal(signal.SIGTERM, _la_oprire)  # docker stop / restart: coada de evenimente -> spool
    if os.path.exists(SPOOL_FILE):
        _porneste_spool()                      # spool ramas din viata anterioara: livrat de la pornire
    # preincarcari fara capcane de ordine (onnxruntime, lock propriu)
    if settings.get("face_enabled"):
        import faces
        faces.warmup_async()
    if settings.get("lpr_enabled"):
        import plates
        plates.warmup_async()

    def _modelele_apoi_buclele():
        # Ordinea stricta invatata in web: from_pretrained(bf16) tine dtype-ul global
        # pe bfloat16 cat incarca Qwen; un SigLIP incarcat in fereastra iese cu greutati
        # bf16 (cautarile pica), iar un predict YOLO prins in ea da "Got unsupported
        # ScalarType BFloat16". Deci: SigLIP -> Qwen -> buclele. Costul e ~un minut de
        # detectie amanata la restartul (rar al) lui nvr-ai.
        import semantic
        # numele transformers sunt deja rezolvate eager in firul principal, inainte de `serve`
        # (vezi main), ca worker-ul de indexare pornit de un enqueue HTTP sa nu prinda importul
        # la mijloc. Aici doar incarcam modelele, in ordinea bf16 stricta de mai jos.
        if semantic.enabled():
            try:
                semantic._get_model()
            except Exception as e:
                logare.info(f"[nvr-ai] warmup semantic: {str(e)[:80]}")
        if settings.get("person_describe"):
            import describe
            try:
                describe._get_model()
            except Exception as e:
                logare.info(f"[nvr-ai] warmup describe: {str(e)[:80]}")
        if settings.get("scena_cams"):
            import scena_lume                 # YOLO-World + CLIP (fp32), tot in afara ferestrei bf16
            scena_lume.pregateste()
            if semantic.enabled():
                import scena_fundal           # exemplele invatate din verdicte, aliniate la feedback.jsonl
                threading.Thread(target=scena_fundal.reconstruieste, daemon=True, name="scena-fundal").start()
        MODELE_GATA.set()
        semantic.WORKER_READY = True
        if semantic.enabled():
            semantic._ensure_worker()        # reia si lease-urile persistente dupa restart
        ai_track.sync(emit)                   # urmaritorii dupa track_cams
        import detect
        detect.sync()                         # bucla de detectie (#9 pas 2) — AICI
        if settings.get("sunete_activ"):      # dupa bucle: prima pornire descarca ~350 MB
            import sunete_model
            threading.Thread(target=sunete_model.preincarca, daemon=True, name="sunete-model").start()
        import foc
        foc.porneste(emit)                    # sta degeaba cat e oprit din Setari
        # watch-ul porneste ABIA acum: prima lui iteratie ar chema sync inainte de vreme
        threading.Thread(target=watch_settings, daemon=True).start()

    # Rezolvam EAGER numele lazy din transformers in firul PRINCIPAL, INAINTE de serverul HTTP si de
    # firul de modele: primul enqueue HTTP de la web (imediat ce ai-ul urca) porneste worker-ul de
    # indexare, care face `from transformers import AutoModel` concurent cu incarcarea modelelor si
    # vede modulul pe jumatate („cannot import name AutoModel"). Facut aici, intr-un singur fir inainte
    # de `serve`, niciun alt fir nu mai poate prinde importul la mijloc. Doar clase, fara greutati ->
    # nu atinge ordinea bf16 (care ramane in _modelele_apoi_buclele).
    import semantic as _sem
    if _sem.enabled() or settings.get("person_describe") or settings.get("scena_cams"):
        import transformers  # noqa: F401
        if _sem.enabled():
            from transformers import AutoModel, AutoProcessor  # noqa: F401
        if settings.get("person_describe"):
            from transformers import AutoModelForImageTextToText  # noqa: F401
        if settings.get("scena_cams"):
            from transformers import CLIPTextModelWithProjection, CLIPTokenizer  # noqa: F401
    if settings.get("sunete_activ"):
        from transformers import ASTForAudioClassification  # noqa: F401

    threading.Thread(target=_modelele_apoi_buclele, daemon=True).start()
    from waitress import serve
    serve(app, host="127.0.0.1", port=AI_PORT, threads=8)


if __name__ == "__main__":
    main()
