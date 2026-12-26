#!/usr/bin/env python3
"""Recunoasterea sunetelor (in proba): geam spart, dupa model, si alarma de fum, dupa ritmul bipurilor.

Alarma de fum NU se lasa pe seama modelului: pe bipuri curate de 3,1 kHz, modelul trecea de 0,2 la
jumatate din incercari si de 0,5 la niciuna. Semnalul insa e standard (ISO 8201, „T3”): trei bipuri de
o jumatate de secunda pe o singura frecventa, pauza de o secunda si jumatate, de la capat. Se
recunoaste din calcul simplu, ruleaza in nvr-web si merge si cand nvr-ai e oprit.

Geamul spart cere model (AST pe AudioSet, vezi sunete_model.py, in nvr-ai): nu are un tipar fix. La
model ajung doar bucatile de 5 s cu ceva peste fondul locului (audio_level il masoara deja).

In proba (`sunete_proba`), o recunoastere intra in jurnal ca info si in lista din Setari, cu sunetul
ei, ca omul sa spuna daca a fost adevarata. Alarma se da abia cand proba e oprita din interfata.
"""
import collections
import io
import os
import threading
import time
import uuid
import wave

import numpy as np

import logare
import lucratori
import settings
import store

RATA = 16000
FEREASTRA = 512
PAS = 256                       # 16 ms intre cadre
TON_HZ = (2700.0, 3700.0)       # detectoarele de fum obisnuite: 2,9-3,5 kHz
BANDA_HZ = (300.0, 3900.0)      # microfoanele G.711 nu trec de 4 kHz
CONCENTRARE = 0.55              # cat din energia benzii sta in varf ca sa fie „un ton”
PESTE_LINISTE = 8.0             # de cate ori peste pauzele dintre bipuri

_win = np.hanning(FEREASTRA).astype(np.float32)
_hz = np.fft.rfftfreq(FEREASTRA, 1 / RATA)
_ton = np.where((_hz >= TON_HZ[0]) & (_hz <= TON_HZ[1]))[0]
_banda = np.where((_hz >= BANDA_HZ[0]) & (_hz <= BANDA_HZ[1]))[0]


def _bipuri(a):
    """Bipurile pe aceeasi frecventa dintr-o bucata de sunet: ([(inceput_s, durata_s)], frecventa)."""
    if len(a) < FEREASTRA * 4:
        return [], 0.0
    f = np.lib.stride_tricks.sliding_window_view(np.asarray(a, np.float32), FEREASTRA)[::PAS]
    p = np.abs(np.fft.rfft((f - f.mean(1, keepdims=True)) * _win, axis=1)) ** 2
    varf = _ton[p[:, _ton].argmax(1)]
    r = np.arange(len(p))
    e = sum(p[r, np.clip(varf + k, 0, p.shape[1] - 1)] for k in (-2, -1, 0, 1, 2))
    ton = e > CONCENTRARE * (p[:, _banda].sum(1) + 1e-12)
    if ton.sum() < 20:
        return [], 0.0
    f0 = int(np.bincount(varf[ton]).argmax())
    # energia pe frecventa alarmei, masurata si in pauze: bipul trebuie sa iasa clar din ele
    e0 = p[:, f0 - 2:f0 + 3].sum(1)
    on = ton & (np.abs(varf - f0) <= 1) & (e0 > PESTE_LINISTE * (np.percentile(e0, 20) + 1e-9))
    s = np.flatnonzero(np.diff(np.concatenate([[0], on.astype(np.int8), [0]])))
    runs = []
    for i, j in zip(s[::2], s[1::2]):
        if runs and i - runs[-1][1] <= 3:       # o intrerupere sub 50 ms e in acelasi bip
            runs[-1][1] = int(j)
        else:
            runs.append([int(i), int(j)])
    dt = PAS / RATA
    return [(i * dt, (j - i) * dt) for i, j in runs if j - i >= 4], float(_hz[f0])


def alarma_ton(a):
    """Alarma de detector in bucata data (~12 s la 16 kHz)? -> {"ritm": "T3"|"regulat", "hz", "bipuri"} sau None.

    „T3” = ritmul standard de incendiu. „regulat” = bipuri egale, la distante egale, fara pauza de
    grup (unele detectoare europene); se confirma de apelant, pe mai multe bucati la rand."""
    b, hz = _bipuri(a)
    if len(b) < 5:
        return None
    dur = np.array([d for _, d in b])
    pauze = np.array([b[i + 1][0] - b[i][0] - b[i][1] for i in range(len(b) - 1)])
    # bipurile de la capete pot fi taiate de marginea bucatii
    mij = dur[1:-1]
    if mij.min() >= 0.3 and mij.max() <= 0.95 and dur.max() <= 0.95:
        scurt = (pauze >= 0.1) & (pauze <= 0.8)
        lung = (pauze >= 0.95) & (pauze <= 2.3)
        if (scurt | lung).all() and lung.any():
            grupuri = np.diff(np.concatenate([[-1], np.flatnonzero(lung), [len(b) - 1]]))
            if (grupuri[1:-1] == 3).all() and grupuri.max() == 3:
                return {"ritm": "T3", "hz": round(hz), "bipuri": len(b)}
    if len(b) >= 8 and mij.min() >= 0.1:
        per = np.diff([t for t, _ in b])
        if (np.std(per) < 0.12 * np.mean(per) and np.std(mij) < 0.2 * np.mean(mij)
                and 0.15 * np.mean(per) <= np.mean(mij) and np.mean(per) <= 1.6):
            return {"ritm": "regulat", "hz": round(hz), "bipuri": len(b)}
    return None


# ---- ascultarea camerelor (in nvr-web, hranita de audio_level cu cate o secunda) ----
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "data", "sunete")
FELURI = ("geam", "alarma_fum")
TINE_S = 12                     # cat sunet se tine in memorie si se salveaza la o recunoastere
GEAM_S = 5                      # fereastra data modelului
PESTE_FOND_DB = 12              # o lovitura iese clar din fond; sub atat nu intrebam modelul
RACIRE_S = {"geam": 30, "alarma_fum": 120}
MAX_INTRARI = 200
MUT_ORE, MUT_DB = 12, 4.0       # atatea ore fara variatie = la intrare nu e niciun microfon

_lock = threading.RLock()
_coada = lucratori.Coada("sunete", fire=1, maxim=20)
_ultim = {}                     # (cam, fel) -> cand s-a recunoscut ultima oara
_stare = {"intrebari": 0, "esecuri": 0, "ultima": None}


def activ():
    return bool(settings.get("sunete_activ"))


def prag_geam():
    try:
        return min(0.9, max(0.03, float(settings.get("sunete_prag_geam"))))
    except (TypeError, ValueError):
        return 0.07


class Ascultator:
    """Ultimele secunde ale unei camere si deciziile „intreaba modelul” / „suna o alarma”."""

    def __init__(self, cam_id):
        self.cam_id = cam_id
        self.bucati = collections.deque(maxlen=TINE_S)
        self.n = 0
        self._geam_la = None        # momentul la care fereastra are si urmarea loviturii
        self._regulat_de = None     # (prima, ultima) potrivire a ritmului regulat

    def adauga(self, raw, fond, now=None):
        now = now or time.time()
        a = np.frombuffer(raw, np.int16)
        self.bucati.append(a)
        self.n += 1
        if len(self.bucati) == TINE_S and self.n % 3 == 0:
            self._fum(now)
        if fond is not None and self._geam_la is None and _varf_db(a) >= fond + PESTE_FOND_DB:
            self._geam_la = now + 2
        if self._geam_la is not None and now >= self._geam_la and len(self.bucati) >= GEAM_S:
            self._geam_la = None
            tot = self.sunet()
            _coada.pune(_intreaba, self.cam_id, tot[-GEAM_S * RATA:], tot, now)

    def sunet(self):
        return np.concatenate(list(self.bucati))

    def _fum(self, now):
        tot = self.sunet()
        r = alarma_ton(tot.astype(np.float32) / 32768.0)
        if not r:
            return
        if r["ritm"] != "T3":
            # bipuri egale au si alte aparate: se cere sa tina cel putin doua ferestre intregi
            de, ult = self._regulat_de or (now, now)
            self._regulat_de = (de if now - ult <= 10 else now, now)
            if now - self._regulat_de[0] < TINE_S:
                return
        self._regulat_de = None
        recunoscut(self.cam_id, "alarma_fum", tot, now, ritm=r["ritm"], hz=r["hz"])


def _varf_db(a):
    """Cel mai tare interval de 50 ms din secunda, in dBFS: un geam se sparge in 0,2 s si s-ar
    pierde in media pe o secunda."""
    n = len(a) // 800
    if not n:
        return -90.0
    f = a[:n * 800].astype(np.float32).reshape(n, 800) / 32768.0
    return float(10 * np.log10(max(float((f * f).mean(1).max()), 1e-9)))


def _intreaba(cam_id, fereastra, tot, now):
    if not activ() or now - _ultim.get((cam_id, "geam"), 0) < RACIRE_S["geam"]:
        return
    import ai_client
    r = ai_client.sunet(fereastra.astype("<i2").tobytes())
    with _lock:
        _stare["intrebari"] += 1
        if not r or "geam" not in r:
            _stare["esecuri"] += 1
            return
        _stare["ultima"] = time.time()
    if r["geam"] >= prag_geam():
        recunoscut(cam_id, "geam", tot, now, scor=r["geam"], auzit=r.get("top"))


def recunoscut(cam_id, fel, tot, now, **detalii):
    """Salveaza sunetul si intrarea, apoi emite evenimentul „sunet”. False = inca in racire."""
    with _lock:
        if now - _ultim.get((cam_id, fel), 0) < RACIRE_S[fel]:
            return False
        _ultim[(cam_id, fel)] = now
    proba = bool(settings.get("sunete_proba"))
    x = {"id": uuid.uuid4().hex[:12], "ts": int(now), "cam": cam_id, "fel": fel, "proba": proba, **detalii}
    try:
        _scrie_wav(x["id"], tot)
        with _lock:
            lst = [x] + _citeste()
            for vechi in lst[MAX_INTRARI:]:
                _sterge_wav(vechi["id"])
            _salveaza(lst[:MAX_INTRARI])
    except OSError as e:
        logare.error(f"[sunete] nu pot salva: {str(e)[:100]}")
    logare.info(f"[sunete] cam{cam_id}: {fel} {detalii.get('scor') or detalii.get('ritm')}{' (proba)' if proba else ''}")
    import hooks
    from i18n import t
    text = {"geam": t("Geam spart"), "alarma_fum": t("Alarmă de fum")}[fel]
    hooks.emit("sunet", cam_id, eticheta=fel, text=text, proba=proba, sunet_id=x["id"],
               **{k: v for k, v in detalii.items() if k in ("scor", "ritm")})
    return True


# ---- lista probei: data/sunete/lista.json + <id>.wav ----
def _lista_json():
    return os.path.join(DIR, "lista.json")


def cale_wav(sid):
    return os.path.join(DIR, f"{sid}.wav")


def _citeste():
    d = store.load_json(_lista_json(), [])
    return d if isinstance(d, list) else []


def _salveaza(lst):
    os.makedirs(DIR, exist_ok=True)
    store.atomic_write_json(_lista_json(), lst)


def _scrie_wav(sid, a):
    os.makedirs(DIR, exist_ok=True)
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATA)
        w.writeframes(a.astype("<i2").tobytes())
    with open(cale_wav(sid), "wb") as f:
        f.write(b.getvalue())


def _sterge_wav(sid):
    try:
        os.remove(cale_wav(sid))
    except OSError:
        pass


def lista(vizibile=None):
    """Recunoasterile, cele noi intai, doar de pe camerele permise (None = toate)."""
    with _lock:
        return [x for x in _citeste() if vizibile is None or x.get("cam") in vizibile]


def verdict(sid, corect):
    """Omul spune daca recunoasterea a fost adevarata (True/False; None = retrage raspunsul)."""
    with _lock:
        lst = _citeste()
        x = next((x for x in lst if x.get("id") == sid), None)
        if x is None:
            return None
        if corect is None:
            x.pop("corect", None)
        else:
            x["corect"] = bool(corect)
        _salveaza(lst)
        return x


def e_mut(ore):
    """Pur, din noise_stats.hourly: microfonul nu aude nimic? Camerele raporteaza microfon si cand
    intrarea audio e goala; atunci nivelul sta pe loc zi si noapte. None = prea putine ore."""
    ore = [o for o in ore if o.get("n", 0) >= 600]
    if len(ore) < MUT_ORE:
        return None
    return max(o["max"] for o in ore) - min(o["l90"] for o in ore) < MUT_DB


def stare():
    with _lock:
        return dict(_stare)
