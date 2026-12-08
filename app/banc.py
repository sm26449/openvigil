#!/usr/bin/env python3
"""Bancul de proba al urmaririi: clipuri reale taiate din inregistrari, cu ce ar trebui sa iasa
(obiecte, treceri de linie, episoade), rulate prin EXACT codul din productie (modelul, ByteTrack,
CamTrack, episoade) la cadenta buclei si la rezolutia fluxului mic; un scor, comparabil intre rulari.

De ce: o schimbare de urmarire, de prag sau de traversare se verifica azi „la ochi”, pe instalatia
vie. Cu bancul: „din 40 de treceri reale le numara corect pe 40, fata de 33 inainte”.

Izolare: bancul ruleaza intr-un proces separat si NU are voie sa produca efecte reale. `Izolare`
inlocuieste `hooks` (evenimentele doar se aduna: nimic in jurnal, MQTT, webhook-uri, reguli),
registrul de parcari (fara fisierul de stare, fara verificari pe camera vie) si descrierea LLM a
episoadelor. Citirile raman reale (memoria verdictelor pe camera, numele din Face ID).
Clipurile si asteptarile stau in DATA_DIR/banc (nu in git: sunt imagini de la camere reale).

CLI: scripts/banc.py (taie / ruleaza / lista).
"""
import collections
import json
import os
import shutil
import subprocess
import sys
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANC_DIR = os.environ.get("OPENVIGIL_BANC") or os.path.join(ROOT, "data", "banc")
LATIME_IMPLICITA = 640


# ---------------------------------------------------------------- taiere
def segmente_intre(fisiere, de, pana, segment):
    """Pur: [(epoch, cale, nume)] sortate -> cele care acopera [de, pana)."""
    return [f for f in fisiere if f[0] < pana and f[0] + segment > de]


def latime_flux(cam):
    """Latimea fluxului mic (cel pe care il citeste urmarirea), din go2rtc; None daca nu raspunde."""
    import config as C
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-rtsp_transport", "tcp", "-select_streams", "v:0",
                            "-show_entries", "stream=width", "-of", "csv=p=0", f"{C.GO2RTC_RTSP}/cam{cam}"],
                           capture_output=True, text=True, timeout=15)
        return int(r.stdout.strip().split()[0])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


def taie(cam, de, durata, nume, director=BANC_DIR):
    """Taie [de, de+durata) din inregistrarile camerei in <director>/<nume>.mp4 si scrie scheletul
    <nume>.json (asteptarile se completeaza de om, dupa ce vede clipul). Intoarce caile."""
    import ai_analytics
    import record
    seg = segmente_intre(record._files(cam), de, de + durata, record.SEGMENT)
    if not seg:
        raise ValueError(f"nicio inregistrare pentru cam{cam} in intervalul cerut")
    os.makedirs(director, exist_ok=True)
    mp4, meta = os.path.join(director, f"{nume}.mp4"), os.path.join(director, f"{nume}.json")
    lista = os.path.join(director, f".{nume}.concat")
    with open(lista, "w") as f:
        for s in seg:
            f.write(f"file '{s[1]}'\n")
    latime = latime_flux(cam) or LATIME_IMPLICITA
    # recodat la latimea fluxului mic: taietura exacta (o copie fara recodare incepe la cadrul-cheie
    # dinainte, pana la ~14 s pe H.265+), fisier mic, decodare ieftina la fiecare rulare
    # decodarea pe placa (NVDEC) e de ~5x mai rapida pe H.265 4K; refuzata (fara placa, memorie plina) -> procesor
    try:
        for hw in ((["-hwaccel", "cuda"],) if shutil.which("nvidia-smi") else ()) + ([],):
            r = subprocess.run(["nice", "-n", "10", "ffmpeg", "-v", "error", "-y", *hw, "-ss", f"{de - seg[0][0]:.2f}",
                                "-f", "concat", "-safe", "0", "-i", lista, "-t", f"{durata:.2f}", "-an",
                                "-vf", f"scale={latime}:-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                                "-threads", "4", mp4], capture_output=True, text=True, timeout=900)
            if r.returncode == 0:
                break
    finally:
        os.unlink(lista)
    if r.returncode:
        raise RuntimeError(f"ffmpeg: {r.stderr.strip()[-200:]}")
    if not os.path.exists(meta):
        d = {"cam": cam, "inceput": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(de)), "inceput_epoch": de,
             "durata": durata, "latime": latime,
             "linii": ai_analytics.lines(cam), "zone": ai_analytics.zones(cam),
             "asteptat": {"obiecte": {}, "treceri": {}, "episoade": None},
             "nota": "completeaza `asteptat` dupa ce vezi clipul; cheile lasate goale/None nu se puncteaza"}
        with open(meta, "w") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    return mp4, meta


def lista(director=BANC_DIR):
    """[(nume, meta)] — clipurile care au si .mp4 si .json."""
    out = []
    for fn in sorted(os.listdir(director)) if os.path.isdir(director) else []:
        if fn.endswith(".json") and os.path.exists(os.path.join(director, fn[:-5] + ".mp4")):
            with open(os.path.join(director, fn)) as f:
                out.append((fn[:-5], json.load(f)))
    return out


# ---------------------------------------------------------------- izolare
class Izolare:
    """Context: tot ce ar iesi din proces in productie e prins aici. `evenimente` = [(tip, cam, date)]."""

    def __init__(self, linii=None, zone=None):
        self.evenimente = []
        self._linii, self._zone = linii or {}, zone or {}
        self._vechi = []

    def _pune(self, obiect, nume, valoare):
        self._vechi.append((obiect, nume, getattr(obiect, nume, None), hasattr(obiect, nume)))
        setattr(obiect, nume, valoare)

    def __enter__(self):
        ev = self.evenimente
        hooks = types.ModuleType("hooks")
        hooks.emit = lambda tip, cam_id=None, **date: ev.append((tip, cam_id, date))
        hooks.EVENIMENTE = {}
        self._hooks_vechi = sys.modules.get("hooks")
        sys.modules["hooks"] = hooks
        import ai_analytics
        import episoade
        import stationar
        self._pune(ai_analytics, "lines", lambda cam: self._linii.get(int(cam), []))
        self._pune(ai_analytics, "zones", lambda cam: self._zone.get(int(cam), []))
        self._pune(episoade, "_llm_pornit", lambda: False)
        self._pune(stationar, "sosire", lambda cam, tid, lbl, nbox, now, since=None:
                   ev.append(("parcare_inceput", cam, {"eticheta": lbl})))
        self._pune(stationar, "plecare", lambda cam, tid, now: ev.append(("parcare_sfarsit", cam, {})))
        self._pune(stationar, "vazut", lambda *a, **k: None)
        self._pune(stationar, "tick", lambda *a, **k: None)
        return self

    def __exit__(self, *exc):
        for obiect, nume, valoare, avea in reversed(self._vechi):
            if avea:
                setattr(obiect, nume, valoare)
            else:
                delattr(obiect, nume)
        if self._hooks_vechi is None:
            sys.modules.pop("hooks", None)
        else:
            sys.modules["hooks"] = self._hooks_vechi
        return False


# ---------------------------------------------------------------- rulare
def rezultat(evenimente):
    """Pur: evenimentele prinse -> {obiecte:{eticheta:n}, treceri:{linie:{intra,iese}}, episoade, ...}."""
    ob = collections.Counter(d.get("eticheta") for tip, _, d in evenimente if tip == "obiect")
    tr = {}
    for tip, _, d in evenimente:
        if tip == "trecere":
            c = tr.setdefault(d["linie"], {"intra": 0, "iese": 0})
            c[d["sens"]] += 1
    ep = [d for tip, _, d in evenimente if tip == "episod"]
    return {"obiecte": dict(ob), "treceri": tr, "episoade": len(ep),
            "persoane_max": max((d.get("persoane_max") or 0 for d in ep), default=0),
            "parcari": sum(1 for tip, _, _ in evenimente if tip == "parcare_inceput"),
            "zone": sum(1 for tip, _, _ in evenimente if tip == "intrare_zona")}


def cadre(cale, latime, pas):
    """Cadrele clipului la cadenta buclei (unul la `pas` secunde), redimensionate la latimea fluxului
    mic: [(secunda_din_clip, imagine BGR)] ca generator (ffmpeg pe teava, fara tot clipul in memorie)."""
    import numpy as np
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "csv=p=0", cale], capture_output=True, text=True, timeout=30)
    w0, h0 = (int(x) for x in r.stdout.strip().split(",")[:2])
    w = int(latime)
    h = int(round(h0 * w / w0 / 2) * 2)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", cale, "-vf", f"fps=1/{pas},scale={w}:{h}",
                          "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    n, marime = 0, w * h * 3
    try:
        while True:
            buf = p.stdout.read(marime)
            if len(buf) < marime:
                break
            yield n * pas, np.frombuffer(buf, np.uint8).reshape(h, w, 3).copy()
            n += 1
    finally:
        p.stdout.close()
        p.wait()


def incarca_model(gpu=False):
    """Modelul activ al detectiei (acelasi fisier ca urmarirea), pe procesor implicit: placa e a
    serviciului ai. Intoarce (model, clase {id: eticheta}, device)."""
    import detect
    from ultralytics import YOLO
    m = YOLO(detect.MODEL_PATH)
    clase = {i: n for i, n in m.names.items() if n in detect.INTERESTING}
    return m, clase, ("cuda:0" if gpu else "cpu")


def ruleaza_clip(cale, meta, model, clase, device, pas=None):
    """Un clip prin bucla de productie (fara fire): model -> ByteTrack -> CamTrack -> episoade."""
    import ai_track
    import episoade
    import track
    pas = pas or track.FRAME_INTERVAL
    cam = int(meta["cam"])
    t0 = float(meta.get("inceput_epoch") or time.time())
    with Izolare({cam: meta.get("linii") or []}, {cam: meta.get("zone") or []}) as iz:
        bt = ai_track._fresh_tracker()
        ct = ai_track.CamTrack(cam, lambda tip, c, date: iz.evenimente.append((tip, c, date)))
        now, n, t_start = t0, 0, time.time()
        for sec, frame in cadre(cale, meta.get("latime") or LATIME_IMPLICITA, pas):
            now = t0 + sec
            res = model.predict([frame], imgsz=640, conf=ai_track.CONF, classes=list(clase), verbose=False,
                                device=device, quantize=ai_track._fp16() if device != "cpu" else None)[0]
            ct._wh = (frame.shape[1], frame.shape[0])
            tracked = bt.update(res.boxes.cpu(), frame)
            ct.update(ai_track.detectii(tracked, frame.shape, clase), now)
            ct.frames += 1
            for obj in ct.expire(now):
                ct._emit(obj)
            n += 1
        la_final = inchide_clip(ct, iz.evenimente, now)
        out = rezultat(iz.evenimente)
        out["la_final"] = la_final
        out.update(cadre=n, secunde=round(time.time() - t_start, 1))
        return out


def inchide_clip(ct, evenimente, now):
    """Sfarsitul clipului: ce inca era in cadru se inchide fortat (episodul, dupa GAP). Obiectele
    astea NU se puncteaza: clipul le-a taiat povestea — o masina parcata de ore, pe care productia o
    stie parcata, aici ar parea un obiect nou in fiecare clip. Le scoate din `evenimente` si intoarce
    {eticheta: n} pentru ele."""
    import episoade
    import track
    inainte = len(evenimente)
    for dt in (track.LOST_TTL + 0.1, track.LOST_TTL + episoade.GAP + 1):
        for obj in ct.expire(now + dt):
            ct._emit(obj)
    la_final = [e for e in evenimente[inainte:] if e[0] == "obiect"]
    evenimente[inainte:] = [e for e in evenimente[inainte:] if e[0] != "obiect"]
    return dict(collections.Counter(d.get("eticheta") for _, _, d in la_final))


# ---------------------------------------------------------------- scor
def verificari(asteptat, obtinut):
    """Pur: [(cheie, asteptat, obtinut)] pentru tot ce a completat omul (None / lipsa = nepunctat)."""
    out = []
    a = asteptat or {}
    for lbl, n in sorted((a.get("obiecte") or {}).items()):
        if n is not None:
            out.append((f"obiecte.{lbl}", int(n), obtinut.get("obiecte", {}).get(lbl, 0)))
    for linie, sensuri in sorted((a.get("treceri") or {}).items()):
        for sens, n in sorted((sensuri or {}).items()):
            if n is not None:
                out.append((f"treceri.{linie}.{sens}", int(n),
                            obtinut.get("treceri", {}).get(linie, {}).get(sens, 0)))
    for k in ("episoade", "persoane_max", "parcari", "zone"):
        if a.get(k) is not None:
            out.append((k, int(a[k]), obtinut.get(k, 0)))
    return out


def scor(rezultate):
    """Pur: {clip: {verificari:[(cheie, a, o)]}} -> {verificari, exacte, eroare_abs, clipuri_exacte, clipuri}."""
    v = [x for r in rezultate.values() for x in r["verificari"]]
    return {"verificari": len(v), "exacte": sum(1 for _, a, o in v if a == o),
            "eroare_abs": sum(abs(a - o) for _, a, o in v),
            "clipuri": len(rezultate),
            "clipuri_exacte": sum(1 for r in rezultate.values() if r["verificari"]
                                  and all(a == o for _, a, o in r["verificari"]))}


def compara(vechi, nou):
    """Pur: doua rulari salvate -> [(clip, cheie, asteptat, obtinut_vechi, obtinut_nou)] doar ce s-a schimbat."""
    out = []
    for clip, r in sorted(nou.get("clipuri", {}).items()):
        inainte = {k: o for k, _, o in (vechi.get("clipuri", {}).get(clip) or {}).get("verificari", [])}
        for k, a, o in r["verificari"]:
            if inainte.get(k) != o:
                out.append((clip, k, a, inainte.get(k), o))
    return out
