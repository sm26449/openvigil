#!/usr/bin/env python3
"""Citire numere de inmatriculare (LPR) — ce masina a trecut prin fata camerei.

Motor: fast-alpr (detector YOLOv9 de placute + OCR CCT, ONNX local, GPU cu fallback CPU).
Acelasi tipar ca Face ID: ruleaza DOAR cand YOLO tocmai a confirmat un vehicul,
pe un cadru la rezolutie mare cerut camerei (pe substreamul de 640px placutele
sunt ilizibile de la orice distanta utila).

Fiecare citire peste prag intra intr-un jurnal (data/plates/log.jsonl) cu crop-ul
placutei — istoricul "cine a trecut" din Setari → Detectie. Placutele pot primi
nume (data/plates/known.json): la o masina cunoscuta notificarea poarta numele ei,
iar webhook-ul "numar" duce evenimentul in Node-RED (ex. deschide poarta).
"""
import json
import os
import re
import threading
import time

import numpy as np
import requests  # noqa: F401  (pastrat pentru simetrie cu faces; hd_frame vine de acolo)

import settings
import logare
from i18n import t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLATES_DIR = os.path.join(ROOT, "data", "plates")
CROPS_DIR = os.path.join(PLATES_DIR, "crops")
LOG_FILE = os.path.join(PLATES_DIR, "log.jsonl")
FB_FILE = os.path.join(PLATES_DIR, "feedback.jsonl")   # verdictele omului pe citiri (Telegram)
KNOWN_FILE = os.path.join(PLATES_DIR, "known.json")

CROP_MARGIN = 0.25
READ_COOLDOWN = 120    # secunde: aceeasi placuta nu se jurnalizeaza de doua ori in fereastra
CONFIRM_WINDOW = 30    # secunde: o citire nesigura e acceptata doar daca acelasi numar a mai
                       # fost citit pe aceeasi camera in fereastra asta (doua citiri consecutive)
CADRE = 4              # cate cadre HD incercam la o trecere, pana la o citire sigura
CADRE_PAUZA = 0.6      # secunde intre ele
VEHICUL_MIN_PX = 60    # sub atat, placuta are cativa pixeli: nu merita cautata
VEHICUL_MARGINE = 0.08 # cat largim decupajul masinii (placuta e des la marginea chenarului)
VEHICULE_MAX = 4       # masini pe cadru, cele mai mari intai
_in_lucru = set()      # camerele cu o trecere in curs de citire
_lucru_lock = threading.Lock()
_pending = {}          # (cam, placuta) -> momentul primei citiri nesigure
LOG_MAX = 20000        # peste atat, jurnalul se taie la jumatate (cele mai vechi zboara)
CROPS_MAX = 2000       # plafonul de crop-uri pe disc

_alpr = None
_init_lock = threading.Lock()  # incarcarea modelului: un singur thread o face
_lock = threading.Lock()
_read_last = {}        # placuta -> ultimul moment jurnalizat


def enabled():
    return bool(settings.get("lpr_enabled"))


def _get_alpr():
    import ai_client
    ai_client.local_permis("LPR")
    global _alpr
    with _init_lock:
        if _alpr is None:
            import faces
            from fast_alpr import ALPR
            prov, ctx = faces.gpu_providers()
            _alpr = ALPR(detector_model="yolo-v9-t-384-license-plate-end2end",
                         ocr_model="cct-xs-v1-global-model",
                         detector_providers=list(prov), ocr_providers=list(prov))
            logare.info(f"[plates] model LPR incarcat "
                  f"({'GPU' if ctx >= 0 else 'CPU'})")
    return _alpr


def warmup_async():
    if not enabled():
        return
    threading.Thread(target=lambda: _get_alpr(), daemon=True).start()


def normalize(text):
    """'b 123-xyz' -> 'B123XYZ' (doar litere si cifre, majuscule)."""
    s = re.sub(r"[^A-Z0-9]", "", str(text or "").upper())
    if not 4 <= len(s) <= 10:
        raise ValueError(t("număr invalid (4–10 litere/cifre)"))
    return s


# ---- placute cunoscute ----
def known():
    try:
        with open(KNOWN_FILE) as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {}


def set_known(plate, name):
    plate = normalize(plate)
    name = str(name or "").strip()[:40]
    if not name:
        raise ValueError(t("scrie un nume pentru mașină"))
    data = known()
    data[plate] = name
    import store
    store.atomic_write_json(KNOWN_FILE, data, mode=0o600, indent=2)
    return plate


def del_known(plate):
    data = known()
    if normalize(plate) not in data:
        raise ValueError(t("numărul nu e în lista"))
    data.pop(normalize(plate))
    import store
    store.atomic_write_json(KNOWN_FILE, data, mode=0o600, indent=2)


# ---- jurnalul de citiri ----
def _append_log(entry):
    os.makedirs(PLATES_DIR, exist_ok=True)
    with open(LOG_FILE, "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    try:
        if sum(1 for _ in open(LOG_FILE)) > LOG_MAX:
            import store
            store.atomic_write_text(LOG_FILE, "".join(open(LOG_FILE).readlines()[-LOG_MAX // 2:]))
    except OSError:
        pass


def reads(limit=100):
    """Cele mai noi citiri, [{t, cam, numar, incredere, nume?, crop?}]."""
    try:
        with open(LOG_FILE) as f:
            lines = f.readlines()
    except FileNotFoundError:
        return []
    out = []
    for ln in reversed(lines[-limit * 2:]):
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
        if len(out) >= limit:
            break
    return out


def cam_pentru_crop(crop_rel):
    """Camera careia ii apartine un crop (cautat in log.jsonl dupa campul `crop`), sau None daca
    nu e gasit. Folosit pentru a scopa servirea imaginilor LPR pe camerele permise (SEC-03)."""
    try:
        with open(LOG_FILE) as f:
            for ln in f:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if r.get("crop") == crop_rel:
                    return int(r.get("cam", -1))
    except FileNotFoundError:
        return None
    return None


def clear_log():
    import shutil
    for p in (LOG_FILE, FB_FILE):
        if os.path.isfile(p):
            os.remove(p)
    if os.path.isdir(CROPS_DIR):
        shutil.rmtree(CROPS_DIR)


# ---- verdictul omului pe o citire (butoanele ✓/✕ de pe Telegram) ----
def _append_feedback(entry):
    try:
        os.makedirs(PLATES_DIR, exist_ok=True)
        with open(FB_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        if sum(1 for _ in open(FB_FILE)) > LOG_MAX:
            import store
            store.atomic_write_text(FB_FILE, "".join(open(FB_FILE).readlines()[-LOG_MAX // 2:]))
    except OSError:
        pass


def drop_reading(cam_id, numar, crop):
    """Scoate din jurnalul de citiri (log.jsonl) randul cu acest crop (cheia unica cam+timp+placa);
    sterge si crop-ul de pe disc. Intoarce True daca a scos ceva. Rescriere atomica — rar si scurt,
    ciocnirea cu o citire noua a aceleiasi camere e practic imposibila (citirile sunt la secunde)."""
    try:
        with open(LOG_FILE, encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return False
    pastrate, scos = [], False
    for ln in lines:
        try:
            r = json.loads(ln)
        except ValueError:
            pastrate.append(ln)
            continue
        if (not scos and r.get("crop") == crop and r.get("numar") == numar
                and int(r.get("cam", -1)) == int(cam_id)):
            scos = True          # doar primul rand potrivit (crop-ul e cheie unica)
            continue
        pastrate.append(ln)
    if scos:
        import store
        store.atomic_write_text(LOG_FILE, "".join(pastrate))
        p = safe_path(crop)
        if p and os.path.isfile(p):
            try:
                os.remove(p)
            except OSError:
                pass
    return scos


def feedback(cam_id, numar, verdict, crop=None, cine=None):
    """Verdictul omului pe o citire LPR. verdict in ('ok','gresit'). „gresit" scoate citirea
    din jurnal (drop_reading) ca sa nu mai conteze ca o trecere reala; „ok" = semnal de incredere.
    Intoarce {verdict, scos}."""
    if verdict not in ("ok", "gresit"):
        raise ValueError("verdict")
    scos = drop_reading(cam_id, numar, crop) if verdict == "gresit" and crop else False
    _append_feedback({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "cam": int(cam_id),
                      "numar": numar, "verdict": verdict,
                      **({"crop": crop} if crop else {}),
                      **({"cine": cine} if cine else {})})
    return {"verdict": verdict, "scos": scos}


def safe_path(rel):
    p = os.path.normpath(os.path.join(PLATES_DIR, rel))
    return p if p.startswith(PLATES_DIR + os.sep) else None


def _prune_crops():
    files = []
    for day in (os.listdir(CROPS_DIR) if os.path.isdir(CROPS_DIR) else []):
        dd = os.path.join(CROPS_DIR, day)
        if os.path.isdir(dd):
            files += [os.path.join(dd, f) for f in os.listdir(dd)]
    files.sort(key=os.path.getmtime)
    for p in files[:-CROPS_MAX] if len(files) > CROPS_MAX else []:
        os.remove(p)


def _save_crop(img, bbox, plate):
    import cv2
    h, w = img.shape[:2]
    x1, y1, x2, y2 = bbox
    mx, my = (x2 - x1) * CROP_MARGIN, (y2 - y1) * CROP_MARGIN
    x1, y1 = max(0, int(x1 - mx)), max(0, int(y1 - my))
    x2, y2 = min(w, int(x2 + mx)), min(h, int(y2 + my))
    day = time.strftime("%Y-%m-%d")
    d = os.path.join(CROPS_DIR, day)
    os.makedirs(d, exist_ok=True)
    fn = f"{time.strftime('%H%M%S')}_{plate}.jpg"
    ok, buf = cv2.imencode(".jpg", img[y1:y2, x1:x2], [cv2.IMWRITE_JPEG_QUALITY, 92])
    if ok:
        with open(os.path.join(d, fn), "wb") as fh:
            fh.write(buf.tobytes())
        _prune_crops()
        return f"crops/{day}/{fn}"
    return None


# ---- fluxul per detectie de vehicul ----
def confirmata(cam_id, plate, now=None):
    """Citire cu incredere intre praguri: True doar daca acelasi numar a mai fost citit pe
    aceeasi camera in ultimele CONFIRM_WINDOW secunde (altfel o retine ca prima citire).
    Pragul coborat prinde mai multe placute reale; cerinta de doua citiri taie OCR-ul
    aiurea de pe o singura trecere."""
    now = now or time.time()
    k = (cam_id, plate)
    t0 = _pending.get(k)
    if t0 is not None and now - t0 <= CONFIRM_WINDOW:
        _pending.pop(k, None)
        return True
    _pending[k] = now
    for kk in [kk for kk, t in _pending.items() if now - t > CONFIRM_WINDOW]:
        _pending.pop(kk, None)
    return False


def stats(zile=7):
    """Cate citiri pe zi in ultimele `zile` zile (azi inclusiv), din jurnal:
    {"zile": [{"zi", "citiri", "necunoscute"}], "azi", "total7", "necunoscute7"}."""
    kn = known()
    azi = time.strftime("%Y-%m-%d")
    prag = time.strftime("%Y-%m-%d", time.localtime(time.time() - (zile - 1) * 86400))
    pe_zi = {}
    for r in reads(limit=5000):
        zi = (r.get("t") or "")[:10]
        if zi < prag:
            continue
        d = pe_zi.setdefault(zi, {"zi": zi, "citiri": 0, "necunoscute": 0})
        d["citiri"] += 1
        if not r.get("nume") and r.get("numar") not in kn:
            d["necunoscute"] += 1
    lst = sorted(pe_zi.values(), key=lambda d: d["zi"])
    return {"zile": lst, "azi": pe_zi.get(azi, {}).get("citiri", 0),
            "total7": sum(d["citiri"] for d in lst),
            "necunoscute7": sum(d["necunoscute"] for d in lst)}


def _vehicule(img):
    """Chenarele (x1, y1, x2, y2, px) vehiculelor din cadrul HD, cele mai mari intai. Detectorul de
    placute primeste orice imagine micsorata la 384 px: pe tot cadrul de 2688-3840 px placuta
    ramanea de 5-10 px si nu se vedea. Pe decupajul masinii se vede (masurat 2026-12-26 pe 44 de
    treceri: gasita la 42, fata de 4 pe cadrul intreg). [] = fara vehicule sau fara model aici."""
    try:
        import detect
        with detect._lock:
            model = detect._get_model()
            cls = [i for i, n in detect.CLASSES.items() if n in detect.VEHICLES]
            res = model.predict(img, imgsz=960, conf=0.35, classes=cls, device=detect._device, verbose=False)[0]
        out = [b.xyxy[0].tolist() for b in res.boxes]
    except Exception as e:
        logare.info(f"[plates] vehiculele din cadrul HD: {str(e)[:80]}")
        return []
    return sorted(out, key=lambda b: (b[0] - b[2]) * (b[3] - b[1]))


def _decupaje(cam_id, img):
    """[(decupaj, dx, dy)] unde cautam placute: fiecare vehicul care nu e parcat; fara vehicule
    vazute, cadrul intreg (ca inainte). None = sunt doar masini parcate: nimic de citit."""
    import stationar
    H, W = img.shape[:2]
    toate = _vehicule(img)
    if not toate:
        return [(img, 0, 0)]
    out = []
    for x1, y1, x2, y2 in toate:
        w, h = x2 - x1, y2 - y1
        if w < VEHICUL_MIN_PX or stationar.suprapune(cam_id, (x1 / W, y1 / H, w / W, h / H)):
            continue
        dx, dy = max(0, int(x1 - w * VEHICUL_MARGINE)), max(0, int(y1 - h * VEHICUL_MARGINE))
        out.append((img[dy:int(y2 + h * VEHICUL_MARGINE), dx:int(x2 + w * VEHICUL_MARGINE)], dx, dy))
    return out[:VEHICULE_MAX] or None


def _aproape(a, b):
    """Acelasi numar, cu cel mult un caracter citit altfel?"""
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) <= 1


def _citeste_cadru(cam_id, img, min_conf):
    """[(numar, incredere, (x1, y1, x2, y2) in cadrul intreg)] din cadrul dat."""
    import metrici
    out = []
    for crop, dx, dy in _decupaje(cam_id, img) or []:
        with metrici.cronometru("lpr"), _lock:
            results = _get_alpr().predict(crop)
        for r in results:
            if not r.ocr or not r.ocr.text:
                continue
            conf = float(np.mean(r.ocr.confidence)) if r.ocr.confidence else 0.0
            try:
                plate = normalize(r.ocr.text)
            except ValueError:
                continue
            if conf >= min_conf:
                bb = r.detection.bounding_box
                out.append((plate, conf, (bb.x1 + dx, bb.y1 + dy, bb.x2 + dx, bb.y2 + dy)))
    return out


def process(cam_id, sub_img, cam_entry):
    """Citeste placutele dintr-o trecere: pana la CADRE cadre HD, pana cand un numar e sigur;
    intoarce numerele citite (normalizate)."""
    if not enabled():
        return []
    with _lucru_lock:
        if cam_id in _in_lucru:
            return []                    # trecerea asta e deja urmarita de alt fir
        _in_lucru.add(cam_id)
    try:
        return _process(cam_id, sub_img, cam_entry)
    finally:
        with _lucru_lock:
            _in_lucru.discard(cam_id)


def _process(cam_id, sub_img, cam_entry):
    import faces  # refolosim cadrul HD de acolo — acelasi mecanism, aceeasi camera
    min_conf = float(settings.get("lpr_min_conf"))
    sure = float(settings.get("lpr_sure_conf") or 0.9)
    are_hd = bool(cam_entry and cam_entry.get("user") and cam_entry.get("pass"))
    gasite = {}                          # numar -> (incredere, chenar, cadrul lui)
    for i in range(CADRE if are_hd else 1):
        if i:
            time.sleep(CADRE_PAUZA)
        img = faces.hd_frame(cam_entry) if are_hd else None
        if img is None:
            if i:
                break
            img = sub_img
        if img is None:
            return []
        try:
            citiri = _citeste_cadru(cam_id, img, min_conf)
        except Exception as e:
            logare.error(f"[plates] cam{cam_id}: inferenta esuata: {str(e)[:80]}")
            break
        for plate, conf, bb in citiri:
            # sub pragul sigur: abia a doua citire identica (alt cadru) conteaza
            if (conf >= sure or confirmata(cam_id, plate)) and conf > gasite.get(plate, (0,))[0]:
                gasite[plate] = (conf, bb, img)
        if gasite:
            break
    if not gasite:
        return []
    kn = known()
    out = []
    now = time.time()
    img = max(gasite.values(), key=lambda v: v[0])[2]
    for plate, (conf, bb, cadru) in sorted(gasite.items(), key=lambda kv: -kv[1][0]):
        # aceeasi masina citita iar in fereastra, eventual cu un caracter gresit (un numar cunoscut
        # e credut asa cum e: doua masini ale casei pot avea numere vecine)
        if any(now - t0 < READ_COOLDOWN and (p == plate or (plate not in kn and _aproape(plate, p)))
               for p, t0 in _read_last.items()):
            continue
        _read_last[plate] = now
        crop = _save_crop(cadru, bb, plate)
        nume = kn.get(plate)
        _append_log({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "cam": cam_id,
                     "numar": plate, "incredere": round(conf, 3),
                     **({"nume": nume} if nume else {}),
                     **({"crop": crop} if crop else {})})
        out.append((plate, conf, nume, tuple(int(v) for v in bb), crop))
    if out:
        import cv2
        import snaps
        import notify
        for plate, conf, nume, (x1, y1, x2, y2), _ in out:
            cv2.rectangle(img, (x1, y1), (x2, y2), (60, 160, 255), 2)
            cv2.putText(img, plate + (f" ({nume})" if nume else ""),
                        (x1, max(20, y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (60, 160, 255), 2)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        jpeg = buf.tobytes() if ok else None
        for plate, conf, nume, _, crop in out:
            snaps.save_frame(cam_id, plate, img)
            notify.plate(cam_id, plate, nume, jpeg, crop=crop)
            try:
                import hooks
                hooks.emit("numar", cam_id, numar=plate, nume=nume,
                           incredere=round(conf, 3))
            except Exception:
                pass
        logare.info(f"[plates] cam{cam_id}: "
              + ", ".join(f"{p} ({c:.2f}{', ' + n if n else ''})"
                          for p, c, n, _, _ in out))
    return [p for p, _, _, _, _ in out]
