#!/usr/bin/env python3
"""Foc si fum in imagine (in proba): detector propriu, confirmare in timp si a doua parere de la VLM.

Ruleaza in nvr-ai, pe cadrul deja decodat al urmaririi, la cateva secunde pe camera. Un singur cadru nu
inseamna nimic (faruri, apus, ceata): acelasi lucru trebuie vazut in acelasi loc de mai multe ori, apoi
VLM-ul, daca e disponibil, raspunde la „se vede foc sau fum?”. Raspunsul lui insoteste evenimentul, dar nu
il opreste: masurat (2026-12-26), un „nu” scotea o treime din greseli, dar si ~40% din focurile si jumatate
din fumul puse pe cadre de noapte.

Modelul (`data/modele/`) e un YOLO11m antrenat doar pe imagini publice (scripts/foc_antreneaza.py). Un
clasificator pe imaginea intreaga (SigLIP + strat liniar) trecea de 95% pe pozele publice, dar pe flacari
puse in cadre de camera gasea sub un sfert: obiectul mic se pierde. De aceea detector, nu clasificator.

Verdictele „fals” ale omului (foc_verdicte.py) ridica pragul in acelasi loc, pe aceeasi camera.
"""
import os
import re
import threading
import time
import uuid

import logare
import settings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(ROOT, "data", "modele", "foc-fum-v1.pt")
DIR = os.path.join(ROOT, "data", "foc")
FELURI = {0: "foc", 1: "fum"}
PAS_S = 5                  # la cate secunde se verifica o camera
VAZUT_ORI = 3              # de cate ori trebuie vazut in FEREASTRA_S...
FEREASTRA_S = 40
MIN_S = 10                 # ...intinse pe cel putin atat
UITA_S = 60                # nevazut atata timp = s-a terminat
TACUT_S = 24 * 3600        # un loc anuntat ramane tacut cat se tot vede si inca o zi (becul din fiecare noapte)...
SALT = 0.15                # ...in afara de cazul in care increderea creste cu atat peste cea obisnuita acolo
MARIMI = 8                 # de cate ori pot diferi ariile a doua chenare ale aceluiasi loc
CEATA = 0.5                # „fum” cat jumatate din cadru, pe infrarosu = ceata, ploaie sau lentila murdara
INTRE_S = 60               # intre doua anuntari pe aceeasi camera, oricate locuri
PENALIZARE = 0.25          # cu cat creste pragul intr-un loc unde omul a spus „fals”
PROMPT = ("Imagine de la o cameră de supraveghere. Se vede în ea foc deschis (flăcări) sau fum de la un "
          "incendiu? Farurile, becurile, apusul, ceața, norii și aburul NU sunt foc sau fum. "
          "Răspunde doar cu: da sau nu.")

_model = None
_lock = threading.Lock()
_fir = None
_stare = {"verificari": 0, "eroare": None, "ultima": None}


def activ():
    return bool(settings.get("foc_activ"))


def instalat():
    return os.path.isfile(MODEL)


def cale_poza(sid):
    return os.path.join(DIR, sid + ".jpg")


def curata(zile):
    """Pozele mai vechi decat retentia pozelor."""
    for n in os.listdir(DIR) if os.path.isdir(DIR) else []:
        p = os.path.join(DIR, n)
        if time.time() - os.path.getmtime(p) > zile * 86400:
            os.remove(p)


def prag():
    try:
        return min(0.95, max(0.1, float(settings.get("foc_prag"))))
    except (TypeError, ValueError):
        return 0.5


def apropiate(a, b):
    """Acelasi loc? Chenarele [x, y, w, h] (0-1) au centrele mai aproape decat marimea lor si marimi
    comparabile: flacara isi schimba forma de la un cadru la altul, deci nu se cere suprapunere mare, dar
    un „fum” cat tot cadrul nu are voie sa acopere orice loc mic din el."""
    ax, ay, bx, by = a[0] + a[2] / 2, a[1] + a[3] / 2, b[0] + b[2] / 2, b[1] + b[3] / 2
    ma, mb = a[2] * a[3], b[2] * b[3]
    return (abs(ax - bx) <= (a[2] + b[2]) / 2 and abs(ay - by) <= (a[3] + b[3]) / 2
            and max(ma, mb) <= MARIMI * max(min(ma, mb), 1e-6))


class Confirmare:
    """Memoria unei camere: ce s-a vazut, unde si de cate ori. Pura, fara model."""

    def __init__(self):
        self.loc = []               # [{"box", "vazut", "ori": [t], "fel": {fel: scor}, "anuntat", "obisnuit"}]
        self.anuntat = 0

    def pas(self, gasite, now):
        """gasite = [(fel, scor, box)]. Intoarce locul confirmat acum sau None."""
        self.loc = [x for x in self.loc if now - x["vazut"]
                    <= (TACUT_S if x.get("anuntat") else UITA_S)]
        for fel, scor, box in gasite:
            x = next((x for x in self.loc if apropiate(x["box"], box)), None)
            if x is None:
                x = {"ori": [], "fel": {}}
                self.loc.append(x)
            x["box"], x["vazut"] = box, now
            if x.get("anuntat") and scor < x["obisnuit"] + SALT:
                continue            # ce se vede acolo de obicei; un foc adevarat iese mult peste
            if not x["ori"] or x["ori"][-1] != now:
                x["ori"].append(now)
            x["fel"][fel] = max(scor, x["fel"].get(fel, 0))
        for x in self.loc:
            x["ori"] = [o for o in x["ori"] if now - o <= FEREASTRA_S]
            if not x["ori"]:
                x["fel"] = {}
            elif (x["ori"][-1] == now and len(x["ori"]) >= VAZUT_ORI and now - x["ori"][0] >= MIN_S
                    and now - self.anuntat > INTRE_S):
                self.anuntat = x["anuntat"] = now
                x["obisnuit"], x["ori"] = max(x["fel"].values()), []
                return x
        return None


def filtreaza(gasite, false_, p, ir=False):
    """Scoate ce e sub prag si ceata de pe infrarosu; intr-un loc respins de om pragul e mai sus."""
    return [g for g in gasite if g[1] >= p + (PENALIZARE if any(apropiate(g[2], f) for f in false_) else 0)
            and not (ir and g[0] == "fum" and g[2][2] * g[2][3] >= CEATA)]


def _get_model():
    global _model
    if _model is None:
        import torch
        from ultralytics import YOLO
        m = YOLO(MODEL)
        m.to("cuda" if torch.cuda.is_available() else "cpu")
        _model = m
        logare.info("[foc] model incarcat")
    return _model


def detecteaza(img, conf=0.1):
    """[(fel, scor, [x, y, w, h])] pe un cadru BGR, cu chenare normalizate."""
    with _lock:
        r = _get_model().predict(img, imgsz=640, conf=conf, verbose=False, rect=False)[0]
    H, W = img.shape[:2]
    out = []
    for b in r.boxes:
        x1, y1, x2, y2 = b.xyxy[0].tolist()
        out.append((FELURI[int(b.cls)], float(b.conf),
                    [round(x1 / W, 4), round(y1 / H, 4), round((x2 - x1) / W, 4), round((y2 - y1) / H, 4)]))
    return out


def raspuns_da(txt):
    """Pur: raspunsul VLM-ului -> True / False / None (neconcludent)."""
    m = re.match(r"\W*(da|nu|yes|no)\b", (txt or "").strip().lower())
    return None if not m else m.group(1) in ("da", "yes")


def _decupaj(img, box, margine=1.0):
    """Locul cu context in jur: VLM-ul judeca o flacara dupa ce e langa ea."""
    H, W = img.shape[:2]
    x, y, w, h = box[0] * W, box[1] * H, box[2] * W, box[3] * H
    m = max(w, h, 80) * margine
    return img[max(0, int(y - m)):min(H, int(y + h + m)), max(0, int(x - m)):min(W, int(x + w + m))]


def a_doua_parere(cam_id, img, box):
    """„confirmata” / „infirmata” / „indisponibila”. Pe cadrul HD cand se poate."""
    import describe
    if not (settings.get("foc_vlm") and describe.enabled()):    # altfel l-ar descarca doar pentru asta
        return "dezactivata"
    try:
        import cv2
        import detect
        from PIL import Image
        hd = detect._fetch_frame(cam_id, "_main")
        c = _decupaj(img if hd is None else hd, box)
        r = raspuns_da(describe.describe_crop(Image.fromarray(cv2.cvtColor(c, cv2.COLOR_BGR2RGB)), PROMPT))
        return "indisponibila" if r is None else "confirmata" if r else "infirmata"
    except Exception as e:
        logare.info(f"[foc] cam{cam_id}: a doua parere nu a mers: {str(e)[:80]}")
        return "indisponibila"


def _salveaza(sid, img, box):
    import cv2
    os.makedirs(DIR, exist_ok=True)
    im = img.copy()
    H, W = im.shape[:2]
    x, y, w, h = box
    cv2.rectangle(im, (int(x * W), int(y * H)), (int((x + w) * W), int((y + h) * H)), (0, 80, 255), 2)
    cv2.imwrite(cale_poza(sid), im, [cv2.IMWRITE_JPEG_QUALITY, 88])


def anunta(cam_id, img, loc, emit_fn):
    """A doua parere, poza, evenimentul."""
    fel = "foc" if "foc" in loc["fel"] else "fum"
    scor = round(max(loc["fel"].values()), 2)
    box = list(loc["box"])            # bucla merge mai departe cat raspunde VLM-ul
    parere = a_doua_parere(cam_id, img, box)
    logare.info(f"[foc] cam{cam_id}: {fel} {scor}, a doua parere: {parere}")
    sid = uuid.uuid4().hex[:12]
    try:
        _salveaza(sid, img, box)
    except Exception as e:
        logare.info(f"[foc] poza: {str(e)[:80]}")
    from i18n import t
    emit_fn("foc", cam_id, {"eticheta": fel, "text": {"foc": t("Foc"), "fum": t("Fum")}[fel], "scor": scor,
                            "box": box, "confirmare": parere, "foc_id": sid,
                            "proba": bool(settings.get("foc_proba"))})


def camere():
    """Camerele verificate: cele urmarite (de acolo vine cadrul deja decodat)."""
    return [int(c) for c in settings.get("track_cams") or []]


def _tura(memorie, emit_fn, now):
    import ai_track
    import foc_verdicte
    respinse = foc_verdicte.respinse()
    for c in camere():
        img = ai_track.cadru_curent(c)
        if img is None:
            continue
        gasite = filtreaza(detecteaza(img), respinse.get(c, ()), prag(), ai_track.e_ir(img))
        _stare["verificari"] += 1
        loc = memorie.setdefault(c, Confirmare()).pas(gasite, now)
        if loc:
            # VLM-ul poate dura zeci de secunde (se incarca la nevoie): nu tine camerele pe loc
            threading.Thread(target=anunta, args=(c, img, loc, emit_fn), daemon=True, name=f"foc-cam{c}").start()
        time.sleep(0.02)            # urmarirea are prioritate pe aceeasi placa
    _stare["ultima"] = time.time()


def _bucla(emit_fn):
    memorie = {}
    while True:
        t0 = time.time()
        if activ() and instalat():
            try:
                _tura(memorie, emit_fn, t0)
                _stare["eroare"] = None
            except Exception as e:
                _stare["eroare"] = str(e)[:120]
                logare.error(f"[foc] {str(e)[:120]}")
                time.sleep(30)
        time.sleep(max(0.5, PAS_S - (time.time() - t0)))


def porneste(emit_fn):
    global _fir
    if _fir is None or not _fir.is_alive():
        _fir = threading.Thread(target=_bucla, args=(emit_fn,), daemon=True, name="foc")
        _fir.start()


def stare():
    return {**_stare, "instalat": instalat(), "camere": camere() if activ() else []}
