#!/usr/bin/env python3
"""Setul de proba al detectiei: cadre luate la intamplare din inregistrari, marcate de om, pe care modelul e masurat.

data/dataset aduna doar cadre in care modelul a vazut ceva, deci nu poate arata ce ii scapa. Aici momentele
se trag la sorti: o parte uniform in timp, o parte din alarmele de miscare ale CAMEREI (independente de model,
ca sa prindem si oameni, care apar rar). Din fiecare camera intra cadre cu ceva posibil in ele si cadre in care
niciun model n-a vazut nimic nou. Chenarele propuse sunt doar un ajutor: adevarul il pune omul, in AI -> Adnotare.
Setul sta in data/finetune/{images,labels}/proba si NU intra in antrenare.

  python scripts/set_proba.py construieste [--zile 7] [--pe-camera 18]
  python scripts/set_proba.py masoara [--model cale.pt] [--imgsz 640] [--conf 0.5]
"""
import argparse
import collections
import concurrent.futures
import json
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "app")]

LATIME = 1280                 # destul cat sa se vada un om departe, cat sa incapa in editor
UNIFORM, MISCARE = 60, 90     # cate momente se incearca pe camera
REPETAT = 0.3                 # un chenar prezent in atatea din cadre e decor (masina parcata, brad)
GRUPE = {"person": "om", "car": "vehicul", "truck": "vehicul", "bus": "vehicul", "motorcycle": "vehicul",
         "cat": "animal", "dog": "animal", "horse": "animal", "bird": "animal", "chicken": "animal", "pigeon": "animal"}
MIC = 0.0015                  # detect.MIN_AREA: sub atat, detectia obisnuita ignora voit


def iou(a, b):
    """Pur: chenare (cx, cy, w, h)."""
    x = min(a[0] + a[2] / 2, b[0] + b[2] / 2) - max(a[0] - a[2] / 2, b[0] - b[2] / 2)
    y = min(a[1] + a[3] / 2, b[1] + b[3] / 2) - max(a[1] - a[3] / 2, b[1] - b[3] / 2)
    if x <= 0 or y <= 0:
        return 0.0
    return x * y / (a[2] * a[3] + b[2] * b[3] - x * y)


def uneste(liste):
    """Pur: propunerile mai multor modele -> una pe obiect, cea mai sigura. [(eticheta, conf, chenar)]"""
    out = []
    for p in sorted((p for lst in liste for p in lst), key=lambda p: -p[1]):
        if all(iou(p[2], q[2]) < 0.5 for q in out):
            out.append(p)
    return out


def cu_ceva_nou(propuneri):
    """Pur: {cadru: propuneri} -> cadrele in care apare ceva ce nu e mereu acolo."""
    nou, n = set(), len(propuneri)
    for fn, lst in propuneri.items():
        for p in lst:
            de_cate_ori = sum(any(iou(p[2], q[2]) > 0.6 for q in alta) for alta in propuneri.values())
            if de_cate_ori <= max(2, REPETAT * n):
                nou.add(fn)
                break
    return nou


def potriveste(adevar, gasit):
    """Pur: ([(grupa, chenar)], [(grupa, chenar)]) -> (gasite, ratate, gresite), liste de (grupa, chenar)."""
    liber, bune, ratate = list(gasit), [], []
    for g, b in adevar:
        cand = [(iou(b, q[1]), i) for i, q in enumerate(liber) if q[0] == g]
        s, i = max(cand, default=(0, -1))
        if s >= 0.4:
            liber.pop(i)
            bune.append((g, b))
        else:
            ratate.append((g, b))
    return bune, ratate, liber


def _prezice(model, img, imgsz, conf):
    r = model.predict(img, imgsz=imgsz, conf=conf, device=0, verbose=False)[0]
    return [(model.names[int(b.cls)], float(b.conf), tuple(b.xywhn[0].tolist())) for b in r.boxes
            if model.names[int(b.cls)] in GRUPE]


def _momente(cam, zile, rnd):
    import jurnal
    import record
    acum = time.time()
    de_la = acum - zile * 86400
    fis = [t for t, _, _ in record._files(cam) if t >= de_la]
    uniform = [rnd.choice(fis) + rnd.uniform(2, record.SEGMENT - 5) for _ in range(UNIFORM)] if fis else []
    al = [e["ts"] for e in jurnal.query(limit=20000, cam=cam, since=de_la, tip="alarma_camera")]
    miscare = [t + rnd.uniform(0, 3) for t in rnd.sample(al, min(MISCARE, len(al)))]
    return [(t, "uniform") for t in uniform if t < acum - 400] + [(t, "miscare") for t in miscare if t < acum - 400]


def construieste(zile, pe_camera):
    import cv2
    import numpy as np
    import adnotare
    import record
    import store
    from ultralytics import YOLO
    if os.path.isfile(adnotare.PROBA):
        sys.exit("setul exista deja (data/finetune/proba.json); sterge-l intai daca vrei altul")
    rnd = random.Random(20261226)
    clase = adnotare.clase()
    activ, stock = YOLO(os.path.join(ROOT, "data", "yolo11n.pt")), YOLO(os.path.join(ROOT, "data", "yolo11m_stock.pt"))
    di, dl = (os.path.join(adnotare.FINETUNE, x, "proba") for x in ("images", "labels"))
    os.makedirs(di, exist_ok=True)
    os.makedirs(dl, exist_ok=True)
    alese = {}
    for cam in sorted(int(d[3:]) for d in os.listdir(record.REC_DIR) if d.startswith("cam")):
        mom = _momente(cam, zile, rnd)
        with concurrent.futures.ThreadPoolExecutor(5) as ex:
            jpg = list(ex.map(lambda m: record.cadru_jpeg(cam, m[0], timeout=40), mom))
        imagini, prop, sursa = {}, {}, {}
        for (ts, s), j in zip(mom, jpg):
            im = cv2.imdecode(np.frombuffer(j, np.uint8), cv2.IMREAD_COLOR) if j else None
            if im is None:
                continue
            if im.shape[1] > LATIME:
                im = cv2.resize(im, (LATIME, round(im.shape[0] * LATIME / im.shape[1])), interpolation=cv2.INTER_AREA)
            fn = f"cam{cam}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(ts))}.jpg"
            imagini[fn], sursa[fn] = im, s
            prop[fn] = uneste([_prezice(activ, im, 640, 0.35), _prezice(activ, im, 1280, 0.35), _prezice(stock, im, 1280, 0.35)])
        nou = cu_ceva_nou(prop)
        a, b = sorted(nou), sorted(set(prop) - nou)
        na = min(len(a), pe_camera * 2 // 3)
        nb = min(len(b), pe_camera - na)
        for grup, n, strat in ((a, na, "ceva"), (b, nb, "nimic")):
            for fn in rnd.sample(grup, n):
                cv2.imwrite(os.path.join(di, fn), imagini[fn], [cv2.IMWRITE_JPEG_QUALITY, 92])
                store.atomic_write_text(os.path.join(dl, fn[:-4] + ".txt"), "".join(
                    f"{clase.index(e)} {' '.join(f'{v:.6f}' for v in bx)}\n" for e, _, bx in prop[fn] if e in clase), mode=0o644)
                alese[fn] = {"strat": strat, "sursa": sursa[fn], "pondere": round(len(grup) / n, 2)}
        print(f"[proba] cam{cam}: {len(prop)} cadre citite din {len(mom)}, {len(a)} cu ceva, {len(b)} fara; alese {na} + {nb}", flush=True)
    ordine = sorted(alese)
    rnd.shuffle(ordine)           # oricat apuca omul sa marcheze, partea facuta ramane un esantion la intamplare
    store.atomic_write_json(adnotare.PROBA, {fn: {**alese[fn], "nr": i} for i, fn in enumerate(ordine)}, mode=0o644)
    print(f"[proba] gata: {len(ordine)} cadre", flush=True)


def masoara(model, imgsz, conf):
    import cv2
    import adnotare
    from ultralytics import YOLO
    m, clase, ver = YOLO(model), adnotare.clase(), adnotare.verificate()
    tot, cams, n = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter), 0
    for fn in adnotare.proba():
        if fn not in ver:
            continue
        img, lbl = adnotare._cai("proba", fn)
        im = cv2.imread(img)
        if im is None:
            continue
        n += 1
        if imgsz <= 640:          # ca in productie: modelul primeste fluxul mic
            im = cv2.resize(im, (640, round(im.shape[0] * 640 / im.shape[1])), interpolation=cv2.INTER_AREA)
        adevar = [(GRUPE[clase[b["cls"]]], (b["cx"], b["cy"], b["w"], b["h"])) for b in adnotare.citeste_boxes(lbl) if clase[b["cls"]] in GRUPE]
        gasit = [(GRUPE[e], bx) for e, _, bx in _prezice(m, im, imgsz, conf)]
        for fel, lst in zip(("gasite", "ratate", "gresite"), potriveste(adevar, gasit)):
            for g, bx in lst:
                tot[g + (" (mic)" if bx[2] * bx[3] < MIC else "")][fel] += 1
                cams[fn.split("-")[0]][fel] += 1
    rez = {"model": os.path.relpath(model, ROOT), "imgsz": imgsz, "conf": conf, "cadre": n,
           "grupe": {k: dict(v) for k, v in sorted(tot.items())}, "camere": {k: dict(v) for k, v in sorted(cams.items())}}
    print(json.dumps(rez, ensure_ascii=False, indent=1))
    return rez


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="ce", required=True)
    c = sub.add_parser("construieste")
    c.add_argument("--zile", type=int, default=7)
    c.add_argument("--pe-camera", type=int, default=18)
    m = sub.add_parser("masoara")
    m.add_argument("--model", default=os.path.join(ROOT, "data", "yolo11n.pt"))
    m.add_argument("--imgsz", type=int, default=640)
    m.add_argument("--conf", type=float, default=0.5)
    a = ap.parse_args()
    if a.ce == "construieste":
        construieste(a.zile, a.pe_camera)
    else:
        masoara(a.model, a.imgsz, a.conf)


if __name__ == "__main__":
    main()
