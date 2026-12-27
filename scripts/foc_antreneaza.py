#!/usr/bin/env python3
"""Antreneaza detectorul de foc si fum (app/foc.py) din imagini publice, local.

Nimic din instalatie nu intra in antrenare. Pe langa pozele cu incendii, flacari si fum decupate din ele
se pun la dimensiuni mici pe cadre fara foc, iar o parte din imagini devin alb-negru cu zgomot, ca noaptea
pe infrarosu: pe pozele publice focul umple cadrul, la o camera de supraveghere are cateva zeci de pixeli.

  python scripts/foc_antreneaza.py --dfire D-Fire/train --val D-Fire/test --interior ISFire4/train \\
         --baza data/yolo11m_stock.pt --lucru /tmp/foc --iesire data/modele/foc-fum-v1.pt

Fiecare director are images/ si labels/ (format YOLO). Clasele: D-Fire 0 = fum, 1 = foc; ISFire-4
0 si 2 = fum, 1 si 3 = foc. Seturile au licenta CC-BY-4.0 (NOTICE.md).
"""
import argparse
import glob
import os
import random
import shutil
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

FOC, FUM = 0, 1
DFIRE = {0: FUM, 1: FOC}
ISFIRE = {0: FUM, 1: FOC, 2: FUM, 3: FOC}


def etichete(img):
    f = os.path.splitext(img.replace("/images/", "/labels/"))[0] + ".txt"
    if not os.path.exists(f):
        return []
    return [(int(float(p[0])), *map(float, p[1:5])) for p in map(str.split, open(f)) if len(p) >= 5]


def imagini(d):
    return [x for x in sorted(glob.glob(os.path.join(d, "images", "*.jpg"))) if not os.path.basename(x).startswith("._")]


def micsoreaza(im, m=640):
    h, w = im.shape[:2]
    k = m / max(h, w)
    return cv2.resize(im, (max(32, int(w * k)), max(32, int(h * k))), interpolation=cv2.INTER_AREA) if k < 1 else im


def infrarosu(im, r):
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
    g = np.clip((g - 128) * r.uniform(.8, 1.3) + r.uniform(70, 130), 0, 255)
    g += np.random.default_rng(r.randint(0, 1 << 30)).normal(0, r.uniform(1, 7), g.shape)
    return cv2.cvtColor(np.clip(g, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def petic(cls, box):
    """Decupajul unei flacari / unui fum si transparenta lui, sau None daca nu se poate folosi."""
    f, x, y, w, h = box
    im = cv2.imread(f)
    if im is None:
        return None
    H, W = im.shape[:2]
    c = im[max(0, int((y - h / 2) * H)):int((y + h / 2) * H), max(0, int((x - w / 2) * W)):int((x + w / 2) * W)]
    if min(c.shape[:2]) < 16:
        return None
    h, w = c.shape[:2]
    yy, xx = np.mgrid[-1:1:h * 1j, -1:1:w * 1j]
    a = np.clip((1.05 - np.sqrt(xx ** 2 + yy ** 2)) / .45, 0, 1)
    if cls == FOC:                         # doar ce arde: luminos si cald
        v = c[..., 2].astype(np.float32) / 255
        cald = np.clip((c[..., 2].astype(np.float32) - c[..., 0]) / 80, 0, 1)
        a = a * np.clip((v - .45) / .3, 0, 1) * np.clip(cald + (v > .92), 0, 1)
        if a.mean() < .08:
            return None
    return c, cv2.GaussianBlur(a.astype(np.float32), (0, 0), max(1, min(h, w) / 60))


def compune(im, cls, surse, r):
    """Pune un petic pe cadru. Intoarce (imagine, [x, y, w, h] normalizat) sau None."""
    p = next((p for p in (petic(cls, r.choice(surse)) for _ in range(20)) if p), None)
    if p is None:
        return None
    c, a = p
    H, W = im.shape[:2]
    s = np.sqrt(r.choice((.0015, .003, .006, .012, .03, .07)) * H * W / (c.shape[0] * c.shape[1]))
    w, h = max(8, min(W, int(c.shape[1] * s))), max(8, min(H, int(c.shape[0] * s)))
    c, a = cv2.resize(c, (w, h), interpolation=cv2.INTER_AREA), cv2.resize(a, (w, h))[..., None]
    x, y = r.randint(0, W - w), r.randint(min(int(H * .15), H - h), H - h)
    if (im.max(2).astype(int) - im.min(2)).mean() < 6:
        c = cv2.cvtColor(cv2.cvtColor(c, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    if cls == FUM:
        a = a * r.uniform(.55, .9)
        c = np.clip(c * (.5 * im.mean() / max(1, c.mean()) + .5), 0, 255)
    im = im.copy()
    im[y:y + h, x:x + w] = (im[y:y + h, x:x + w] * (1 - a) + c * a).astype(np.uint8)
    return im, [(x + w / 2) / W, (y + h / 2) / H, w / W, h / H]


def _scrie(dest, nume, im, et):
    cv2.imwrite(f"{dest}/images/{nume}.jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 90])
    with open(f"{dest}/labels/{nume}.txt", "w") as f:
        f.write("\n".join(f"{c} " + " ".join(f"{v:.6f}" for v in b) for c, *b in et))


def _una(a):
    f, dest, clase, i = a
    r, im = random.Random(i), cv2.imread(f)
    if im is None:
        return 0
    im = micsoreaza(im)
    _scrie(dest, f"{i}_{os.path.splitext(os.path.basename(f))[0]}", infrarosu(im, r) if r.random() < .25 else im,
           [(clase[c], *b) for c, *b in etichete(f)])
    return 1


_surse = {}


def _init(surse):
    _surse.update(surse)
    cv2.setNumThreads(1)


def _compusa(a):
    f, dest, i = a
    r, im = random.Random(i), cv2.imread(f)
    if im is None:
        return 0
    im = micsoreaza(im)
    cls = FUM if i % 5 > 2 else FOC
    x = compune(infrarosu(im, r) if r.random() < .35 else im, cls, _surse[cls], r)
    if x is None:
        return 0
    _scrie(dest, f"cmp{i}", x[0], [(cls, *x[1])])
    return 1


def pregateste(a):
    ds, r = os.path.join(a.lucru, "ds"), random.Random(5)
    for s in ("train", "val"):
        for x in ("images", "labels"):
            os.makedirs(f"{ds}/{s}/{x}", exist_ok=True)
    tr, val, inte = imagini(a.dfire), imagini(a.val), imagini(a.interior) if a.interior else []
    et = {f: etichete(f) for f in tr}
    surse = {k: [(f, *b) for f in tr for c, *b in et[f] if DFIRE[c] == k and b[2] * b[3] > m] for k, m in ((FOC, .01), (FUM, .03))}
    goale = [f for f in tr if not et[f]]
    treb = [(f, f"{ds}/train", DFIRE) for f in tr] + [(f, f"{ds}/train", ISFIRE) for f in r.sample(inte, min(2200, len(inte)))] \
        + [(f, f"{ds}/val", DFIRE) for f in r.sample(val, min(700, len(val)))]
    with ProcessPoolExecutor(initializer=_init, initargs=(surse,)) as ex:
        n = sum(ex.map(_una, [(*x, i) for i, x in enumerate(treb)], chunksize=50))
        c = sum(ex.map(_compusa, [(r.choice(goale), f"{ds}/train", i) for i in range(a.compuse)], chunksize=50)) if goale else 0
    with open(f"{ds}/date.yaml", "w") as f:
        f.write(f"path: {os.path.abspath(ds)}\ntrain: train/images\nval: val/images\nnames: {{0: foc, 1: fum}}\n")
    print(f"imagini: {n}, compuse: {c}", flush=True)
    return f"{ds}/date.yaml"


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--dfire", required=True)
    p.add_argument("--val", required=True)
    p.add_argument("--interior", default="")
    p.add_argument("--baza", required=True)
    p.add_argument("--lucru", required=True)
    p.add_argument("--iesire", required=True)
    p.add_argument("--epoci", type=int, default=8)
    p.add_argument("--compuse", type=int, default=6500)
    p.add_argument("--doar-date", action="store_true", help="construieste setul, fara antrenare")
    a = p.parse_args()
    date = pregateste(a)
    if a.doar_date:
        return
    from ultralytics import YOLO
    m = YOLO(a.baza)
    m.train(data=date, epochs=a.epoci, imgsz=640, batch=10, workers=8, project=os.path.abspath(a.lucru), name="foc", exist_ok=True,
            cos_lr=True, close_mosaic=2, scale=.6, hsv_s=.7, hsv_v=.5, patience=0, freeze=4, seed=1, plots=False, verbose=False)
    shutil.copy(m.trainer.best, a.iesire)
    print("gata:", a.iesire)


if __name__ == "__main__":
    main()
