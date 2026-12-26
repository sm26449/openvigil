#!/usr/bin/env python3
"""Urmarire cu model PARTAJAT + inferenta in LOT — nucleul nvr-ai.

Masurat: decodarea substream-ului (640x480) costa ~1ms, iar inferenta ~18ms — deci
bottleneck-ul NU e decodarea, ci (a) golirea buffer-ului RTSP prin grab() si (b)
serializarea a 5 model.track() pe un lock. De aceea:

  - cate un fir USOR de citire per camera (FrameReader): citeste stream-ul continuu
    si tine DOAR ultimul cadru (decupleaza cei 25 fps ai camerei de rata de procesare);
  - O SINGURA bucla (BatchLoop): ia ultimul cadru al fiecarei camere, face O inferenta
    in LOT (model.predict pe toate), apoi baga rezultatul in ByteTracker-ul fiecarei
    camere (stare usoara, postprocesare pe CPU, in afara lock-ului GPU).

Asa cei ~475ms/ciclu (2.1 fps) devin ~batch-predict (63ms/5) -> tinta de 4 fps atinsa
curat. Bookkeeping-ul (numarare, directie) e din track.py; peste el, analitica (linii,
zone, viteza). Evenimentele pleaca prin callback la nvr-web.
"""
import itertools
import os
import queue
import threading
import time

import ai_analytics
import ai_scene
import detect
import locuri_fixe
import metrici
import scena
import scena_clasa
import scena_fundal
import settings
import track
import logare

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONF = track.CONF
FRAME_INTERVAL = track.FRAME_INTERVAL
RITM_CAM_S = 20.0                   # fereastra pe care se masoara cadrele/s reale ale fiecarei camere
TAMPON_RAPID = 0.5                  # masurat pe banc, 13 si 26 dec 2026: 78/87 fata de 52/87
RTSP = track.RTSP

_model = None
_init_lock = threading.Lock()
SCENA_COADA = 24        # candidati „Invata scena” care asteapta clasificarea (peste: reluati mai tarziu)
SCENA_HD_PROASPAT_S = 2.0   # un job mai vechi de atat se decupeaza din cadrul predat, nu din HD
_predict_lock = threading.Lock()   # serializeaza predict-ul (bucla batch + detectia de clip)
# cine a tinut ultima data placa si cat: o tura lunga a urmaririi isi spune singura daca a asteptat
# dupa scena, dupa chenarele unui clip sau dupa analiza adanca (revizia 6, W-01)
_lacat_ultimul = {"cine": "", "la": 0.0, "tinut_s": 0.0}


class LacatPlaca:
    """`_predict_lock` cu nume: se foloseste ca `with LacatPlaca("scena"):`, reutilizabil."""

    def __init__(self, nume):
        self.nume = nume

    def __enter__(self):
        _predict_lock.acquire()
        self.t = time.monotonic()
        return self

    def __exit__(self, *exc):
        _lacat_ultimul.update(cine=self.nume, la=time.monotonic(), tinut_s=round(time.monotonic() - self.t, 2))
        _predict_lock.release()
        return False
_cam_trackers = {}                 # cam_id -> BYTETracker (starea camerei)
_clase = {}
# Rezultatul ultimei inferente pe fiecare camera: cam -> (moment monotonic, cadru, rezultat YOLO,
# generatia modelului). Detectia il refoloseste in loc sa ruleze ACELASI model (acelasi fisier,
# aceleasi clase, acelasi prag, aceeasi marime, FP16) pe acelasi cadru a doua oara.
_rezultate = {}
_model_gen = 0                     # creste la fiecare incarcare: rezultatele modelului vechi expira
_bt_args = None


def clip_detect(path, sample_fps=4, imgsz=640, conf=None):
    """Ruleaza modelul PARTAJAT (GPU) pe cadre esantionate dintr-un clip MP4 si intoarce
    chenare normalizate (0..1) per moment: {fps, frames:[{t, boxes:[{x,y,w,h,lbl,conf}]}]}.
    Extragem cadrele cu ffmpeg direct la sample_fps + scale 640 (decodare eficienta, doar
    cadrele necesare) — nu decodam tot clipul in Python. Serializat cu bucla de tracking
    prin _predict_lock (un scurt hopa in tracking la deschiderea unui clip)."""
    import glob
    import shutil
    import subprocess
    import tempfile

    import cv2
    import detect
    if conf is None:
        conf = detect.CONF          # acelasi prag ca detectia de incidente (0.50) — chenarele
    model = _get_model()            # de pe clip trebuie sa fie la fel de sigure ca incidentele,
    tmp = tempfile.mkdtemp(prefix="clipdet_")   # altfel arata ghiceli slabe (caine "person" 0.4)
    try:
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path,
                        "-vf", f"fps={sample_fps},scale=640:-2", "-q:v", "3",
                        f"{tmp}/f_%04d.jpg"], capture_output=True, timeout=90)
        files = sorted(glob.glob(f"{tmp}/f_*.jpg"))
        frames, classes = [], list(_clase) or None
        for i in range(0, len(files), 16):
            imgs = [im for im in (cv2.imread(f) for f in files[i:i + 16]) if im is not None]
            if not imgs:
                continue
            with LacatPlaca("chenare-clip"):
                results = model.predict(imgs, imgsz=imgsz, conf=conf,
                                        classes=classes, verbose=False)
            for j, res in enumerate(results):
                h, w = res.orig_shape
                boxes = []
                for b in res.boxes:
                    x1, y1, x2, y2 = b.xyxy[0].tolist()
                    boxes.append({"x": round(x1 / w, 4), "y": round(y1 / h, 4),
                                  "w": round((x2 - x1) / w, 4), "h": round((y2 - y1) / h, 4),
                                  "lbl": model.names.get(int(b.cls[0]), "?"),
                                  "conf": round(float(b.conf[0]), 2)})
                if any(bx["lbl"] == "person" for bx in boxes):   # a doua opinie pe person incert
                    try:
                        import verify
                        verify.refine(imgs[j], boxes)
                    except Exception as e:
                        logare.info(f"[verify] {str(e)[:70]}")
                frames.append({"t": round((i + j) / sample_fps, 2), "boxes": boxes})
        return {"fps": sample_fps, "frames": frames}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if imgsz > 640:
            # loturile mari (imgsz peste cel de productie) umfla cache-ul torch cu
            # activari de gigabytes care raman REZERVATE pana la trim-ul de 30 min —
            # intre timp NVDEC/NVENC raman fara memorie (traiit 2026-09-10: 183MB
            # liberi, clipurile picau cu "Cannot allocate memory"). Job unic -> trim.
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass


def _get_model():
    """Modelul partajat, incarcat o data (predict, fara track init). GPU daca e."""
    global _model, _clase, _model_gen
    with _init_lock:
        if _model is None:
            _model_gen += 1
            import numpy as np
            import torch
            from ultralytics import YOLO
            import detect
            m = YOLO(detect.MODEL_PATH)
            _clase = {i: n for i, n in m.names.items() if n in detect.INTERESTING}
            if not (bool(settings.get("track_gpu")) and torch.cuda.is_available()):
                m.to("cpu")
            m.predict(np.zeros((480, 640, 3), "uint8"), imgsz=640, verbose=False)  # warmup
            _model = m
            logare.info("[ai-track] model partajat incarcat")
    return _model


def _tracker_args():
    global _bt_args
    if _bt_args is None:
        import os
        import ultralytics
        import yaml
        from ultralytics.utils import IterableSimpleNamespace
        p = os.path.join(os.path.dirname(ultralytics.__file__),
                         "cfg", "trackers", "bytetrack.yaml")
        _bt_args = IterableSimpleNamespace(**yaml.safe_load(open(p)))
    return _bt_args


def largeste(box, tampon):
    """Pur: chenarul xyxy largit cu `tampon` din latime/inaltime pe fiecare parte (buffered IoU)."""
    x1, y1, x2, y2 = (float(v) for v in box[:4])
    w, h = x2 - x1, y2 - y1
    return [x1 - tampon * w, y1 - tampon * h, x2 + tampon * w, y2 + tampon * h]


_id_urmatoare = itertools.count(1)


def _iduri_monotone():
    """ID-urile de urmarire vin dintr-un singur contor al procesului, care nu se reseteaza niciodata.
    In ultralytics contorul e comun tuturor trackerelor, iar CONSTRUCTORUL unui tracker il pune la
    zero: orice tracker nou (camera adaugata, clip de proba) dadea obiectelor de pe celelalte camere
    ID-uri deja folosite, iar al doilea obiect disparea sub ID-ul primului (2026-12-25)."""
    from ultralytics.trackers.basetrack import BaseTrack
    if getattr(BaseTrack, "_ov_monoton", False):
        return
    BaseTrack.next_id = staticmethod(lambda: next(_id_urmatoare))
    BaseTrack.reset_id = staticmethod(lambda: None)
    BaseTrack._ov_monoton = True


def tracker_cu_tampon(args, tampon=0.0):
    """ByteTracker care potriveste chenarele LARGITE (buffered IoU, ca trackerul C-BIoU). De ce: la
    cadenta buclei (~2,5 cadre/s) o masina care vine spre camera se muta si creste mult intre doua
    cadre; chenarele ei se suprapun 0,1-0,3, iar ByteTrack cere peste 0,3 (prag fix in ultralytics)
    ca sa confirme un obiect nou -> masina nu primea niciodata un id (bancul, 13 dec 2026: 0 din 22).
    tampon=0 = ByteTracker-ul neschimbat."""
    import numpy as np
    from ultralytics.trackers.byte_tracker import BYTETracker
    from ultralytics.trackers.utils import matching
    _iduri_monotone()

    class _BYTETrackerTampon(BYTETracker):
        def get_dists(self, tracks, detections):
            if not tampon:
                return super().get_dists(tracks, detections)
            # ndarray: iou_distance recunoaste chenarele brute doar asa (altfel le ia drept STrack)
            a = [np.asarray(largeste(t.xyxy, tampon), dtype=np.float32) for t in tracks]
            b = [np.asarray(largeste(d.xyxy, tampon), dtype=np.float32) for d in detections]
            dists = matching.iou_distance(a, b)
            if self.args.fuse_score:
                dists = matching.fuse_score(dists, detections)
            return dists

    return _BYTETrackerTampon(args)


def ori_pe_tura(cam_id, cfg=None):
    """De cate ori intra camera intr-o tura (1 = obisnuit), dupa cadrele/s cerute in fisa ei."""
    c = detect.cam_cfg(cam_id) if cfg is None else cfg.get(str(cam_id), {})
    return round(detect.cadre_cerute(c) / detect.CADRE_S[0])


def pas_cam(cam_id):
    """Secunde intre doua cadre date trackerului camerei (bucla si bancul de proba)."""
    return FRAME_INTERVAL / ori_pe_tura(cam_id)


def _tampon_cam(cam_id):
    t = float(settings.get("track_tampon") or 0)
    return max(t, TAMPON_RAPID) if cam_id is not None and ori_pe_tura(cam_id) > 1 else t


def _fresh_tracker(cam_id=None):
    bt = tracker_cu_tampon(_tracker_args(), _tampon_cam(cam_id))
    bt.ov_tampon = _tampon_cam(cam_id)
    return bt


def impart_tura(ids, ori, parte):
    """Pur: camerele unei parti a turei. `ori` = {cam: de cate ori pe tura}; tura are max(ori) parti.
    O camera obisnuita intra intr-o singura parte, una ceruta mai des in mai multe, la distante egale.
    Asa primeste cadre mai des, iar restul isi pastreaza aproape ritmul (o tura intreaga pe 18 camere
    tine ~0,4 s, deci nu se putea pur si simplu scurta pauza). Toate obisnuite = tura intreaga."""
    n = max([ori.get(c, 1) for c in ids], default=1)
    des = [c for c in ids if ori.get(c, 1) > 1 and (parte * ori[c]) // n != ((parte - 1) * ori[c]) // n]
    return sorted(des + [c for c in ids if ori.get(c, 1) == 1][parte::n])


def _tracker_cam(cam_id):
    """Trackerul camerei, construit o singura data (setdefault il construia la FIECARE cadru)."""
    bt = _cam_trackers.get(cam_id)
    if bt is None or getattr(bt, "ov_tampon", None) not in (None, _tampon_cam(cam_id)):
        bt = _cam_trackers[cam_id] = _fresh_tracker(cam_id)      # camera noua sau setare schimbata
    return bt


class CamTrack(track.Tracker):
    """Bookkeeping-ul unei camere (NU un fir — bucla batch il conduce). Peste baza:
    linii de numarare, zone de intrare, viteza, zabovire."""
    def __init__(self, cam_id, emit_fn):
        super().__init__(cam_id)
        self._emit_fn = emit_fn
        self._wh = None
        self.line_counts = {}

    def update(self, detections, now):
        if self._wh and (ai_analytics.lines(self.cam_id) or ai_analytics.zones(self.cam_id)):
            # det poate avea si box normalizat pe pozitia 5 (stationare) — ignorat aici
            for det in detections:
                tid, lbl, cx, cy = det[:4]
                t = self.tracks.get(tid)
                if not t:
                    continue
                old, new = (t["x"], t["y"]), (cx, cy)
                for nume, sens in ai_analytics.crossings(self.cam_id, old, new, self._wh):
                    self._on_crossing(lbl, nume, sens)
                for zona in ai_analytics.zone_entries(self.cam_id, old, new, self._wh):
                    self._emit_fn("intrare_zona", self.cam_id, {
                        "zona": zona, "eticheta": lbl,
                        "eticheta_ro": track.RO.get(lbl, lbl)})
        super().update(detections, now)

    def expire(self, now):
        # scheletul comun (LOST_TTL, MIN_FRAMES, stationare) vine din Tracker._expirate —
        # aici doar rezumatul bogat (viteza, zabovire); dublarea lui a ascuns odata
        # skip-ul de parcare (2026-09-09)
        gata = []
        for t in self._expirate(now):
            px_s = ai_analytics.speed_px_s(t)
            box_h = (t["nbox"][3] * self._wh[1]) if t.get("nbox") and self._wh else None
            gata.append({
                "eticheta": t["lbl"], "durata": round(t["last"] - t["t0"], 1),
                "inaltimi_s": ai_analytics.inaltimi_pe_s(px_s, box_h),
                "directie": track.directie(t["x"] - t["x0"], t["y"] - t["y0"]),
                "cadre": t["n"], "viteza": px_s, "cine": t.get("cine"),
                "kmh": ai_analytics.kmh(self.cam_id, px_s),
                "zabovire": (t["last"] - t["t0"]) >= ai_analytics.DWELL_SEC and px_s < 15})
        return gata

    def _on_crossing(self, lbl, nume, sens):
        c = self.line_counts.setdefault(nume, {"intra": 0, "iese": 0})
        c[sens] += 1
        self._emit_fn("trecere", self.cam_id, {
            "linie": nume, "sens": sens, "eticheta": lbl,
            "eticheta_ro": track.RO.get(lbl, lbl)})

    def _emit(self, obj):
        azi = time.strftime("%Y-%m-%d")
        if azi != self.count_day:
            self.counts, self.count_day = {}, azi
        self.counts[obj["eticheta"]] = self.counts.get(obj["eticheta"], 0) + 1
        date = {"eticheta": obj["eticheta"],
                "eticheta_ro": track.RO.get(obj["eticheta"], obj["eticheta"]),
                "durata": obj["durata"], "directie": obj["directie"],
                "cadre": obj["cadre"], "model": detect.amprenta()}
        if obj.get("viteza") is not None:
            date["viteza_px"] = obj["viteza"]
        if obj.get("kmh") is not None:
            date["kmh"] = obj["kmh"]
        if obj.get("inaltimi_s") is not None:
            date["inaltimi_s"] = obj["inaltimi_s"]
            if ai_analytics.este_biciclist(obj["eticheta"], obj["inaltimi_s"], obj["durata"]):
                date["biciclist"] = True
                date["eticheta_ro"] = "biciclist"
        if obj.get("zabovire"):
            date["zabovire"] = True
        if obj.get("cine"):
            date["cine"] = obj["cine"]
        try:
            self._emit_fn("obiect", self.cam_id, date)
        except Exception as e:
            logare.info(f"[ai-track] cam{self.cam_id} emit: {str(e)[:60]}")


CADRU_MIN_S = 0.1     # cel mult 10 cadre/s convertite (bucla foloseste ~2/s); restul doar decodate
CADRU_VECHI_S = 3.0   # un cadru mai vechi = fluxul s-a oprit (cap.read() blocat), nu imagine noua
RITM_FEREASTRA_S = 60.0   # fereastra pe care se masoara ritmul decodarii (FrameReader.ritm)
RITM_MIN = 0.9            # sub atat, cititorul ramane in urma fluxului
FARA_CADRE_S = 30.0       # camera urmarita fara niciun cadru nou de atata timp
TURA_LUNGA_S = 1.0       # o tura peste atat se scrie in jurnal, cu timpii pe etape


def detectii(tracked, forma_cadru, clase):
    """Randurile ByteTracker-ului (x1,y1,x2,y2,id,conf,cls,idx) -> [(id, eticheta, cx, cy, box_normalizat)]
    pentru CamTrack.update. Folosita de bucla si de bancul de proba (banc.py): acelasi cod."""
    dets = []
    fw, fh = float(forma_cadru[1]), float(forma_cadru[0])
    for row in tracked:
        if len(row) < 7:
            continue
        lbl = clase.get(int(row[6]))
        if not lbl:
            continue
        # float() -> Python (numpy float32 nu e serializabil in JSON la emit)
        # + box normalizat pentru registrul de stationare (episoade E1)
        nbox = (float(row[0]) / fw, float(row[1]) / fh,
                float(row[2] - row[0]) / fw, float(row[3] - row[1]) / fh)
        dets.append((int(row[4]), lbl, float(row[0] + row[2]) / 2, float(row[1] + row[3]) / 2, nbox))
    return dets


class FrameReader(threading.Thread):
    """Citeste continuu stream-ul RTSP al unei camere si tine DOAR ultimul cadru.
    Decode ~1ms; decupleaza rata camerei (25 fps) de rata de procesare (4 fps)."""
    def __init__(self, cam_id):
        super().__init__(daemon=True, name=f"ai-read-cam{cam_id}")
        self.cam_id = cam_id
        self.stop_flag = False
        self._frame = None
        self._t = 0.0                  # cand a sosit ultimul cadru (time.monotonic)
        self._seq = 0                  # numarul capturii: acelasi cadru nu se numara de doua ori
        self._lock = threading.Lock()
        # ritmul decodarii fata de timpul real, pe ferestre de RITM_FEREASTRA_S: media fluxului
        # (PTS) avansata / ceasul avansat. Sub 1 cititorul ramane in urma (procesor sufocat) si
        # cadrul „proaspat” e de fapt tot mai vechi — prospetimea dupa ora sosirii nu vede asta.
        # Pe ferestre, nu de la conectare: derivele de ceas ale camerei nu se aduna.
        self.ritm = None
        self._fereastra = None         # (pts_s, monotonic) la inceputul ferestrei
        self._creat = time.monotonic()  # „fara cadre” se masoara de aici pana la primul cadru

    def latest(self, now=None):
        """Ultimul cadru, sau None daca e mai vechi de CADRU_VECHI_S: cand cap.read() se blocheaza,
        acelasi cadru dat la fiecare tura facea din O observatie un om „confirmat” (audit Codex 17)."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if self._frame is None or now - self._t > CADRU_VECHI_S:
                return None
            return self._frame

    def ultimul(self, now=None):
        """(cadru, numar_captura) atomic; cadrul None ca la latest(). Bucla nu da acelasi numar de
        doua ori trackerului: sase ture pe aceeasi captura confirmau un om (audit Codex N03)."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if self._frame is None or now - self._t > CADRU_VECHI_S:
                return None, self._seq
            return self._frame, self._seq

    def run(self):
        import cv2
        cv2.setNumThreads(2)   # fondul propriu al OpenCV (resize, conversii; global pe proces): nu cate un fir pe nucleu
        url = RTSP.format(cam_id=self.cam_id)
        while not self.stop_flag:
            # decodorul pe 2 fire: implicit OpenCV/FFmpeg pornea ~71 de fire PE FLUX (masurat; 18 camere =
            # ~1200 de fire care se bat pe nuclee). Un substream se decodeaza lejer pe 2.
            cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 2])
            if not cap.isOpened():
                cap.release()
                time.sleep(10)
                continue
            while not self.stop_flag:
                # grab() decodeaza (H.264 are nevoie de fiecare cadru), dar conversia in imagine BGR
                # (retrieve) se face doar daca cadrul pastrat e mai vechi de CADRU_MIN_S: camera da
                # 15-25 cadre/s, bucla de urmarire foloseste ~2/s, deci 80-90% din conversii erau
                # aruncate (18 camere x 25/s = 450 conversii pe secunda)
                if not cap.grab():
                    break
                if time.monotonic() - self._t < CADRU_MIN_S:
                    continue
                ok, f = cap.retrieve()
                if not ok:
                    break
                acum = time.monotonic()
                with self._lock:
                    self._frame = f
                    self._t = acum
                    self._seq += 1
                self._masoara_ritm(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0, acum)
            cap.release()
            if not self.stop_flag:
                # fluxul s-a intrerupt: inlocuieste avertismentul go2rtc (taiat, avea parola camerei
                # in adresa) — intreruperile multe deodata se vad aici, pe camere (revizia 7, X-09)
                logare.info(f"[ai-read] cam{self.cam_id}: fluxul s-a intrerupt, reconectez")
            with self._lock:
                self._frame = None
            self._fereastra = None
            self.ritm = None
            time.sleep(3)

    def _masoara_ritm(self, pts, acum):
        """Pur fata de flux: actualizeaza `ritm` la fiecare fereastra incheiata. Un salt al marcajelor
        (reconectare, PTS resetat sau sarit inainte) incepe o fereastra noua, fara masuratoare."""
        if pts <= 0:
            return
        f = self._fereastra
        if f is None or pts < f[0] or pts - f[0] > 10 * RITM_FEREASTRA_S:
            self._fereastra = (pts, acum)
            return
        dt = acum - f[1]
        if dt >= RITM_FEREASTRA_S:
            self.ritm = round((pts - f[0]) / dt, 3)
            self._fereastra = (pts, acum)


def cadre_noi(cadre, folosite):
    """Pur: din {cam: (cadru, numar)} -> ([(cam, cadru)] doar capturile inca nefolosite,
    {cam: numar} de marcat dupa o inferenta reusita). O camera fara captura noua sare tura."""
    valid, seq = [], {}
    for c, (f, n) in cadre.items():
        if f is not None and folosite.get(c) != n:
            valid.append((c, f))
            seq[c] = n
    return valid, seq


class BatchLoop(threading.Thread):
    """O bucla: ia ultimul cadru al fiecarei camere, o inferenta in LOT, apoi fiecare
    camera prin ByteTracker-ul ei. Porneste/opreste cititori + trackere dupa track_cams."""
    def __init__(self, emit_fn):
        super().__init__(daemon=True, name="ai-batch")
        self.emit_fn = emit_fn
        self.stop_flag = False
        self.readers = {}              # cam_id -> FrameReader
        self.cams = {}                 # cam_id -> CamTrack
        self.scenes = {}               # cam_id -> SceneWatcher (obiect nou/disparut)
        self.schimbare = {}            # cam_id -> scena.Scena (detectie pe schimbare)
        self._hd = {}                  # cam_id -> (t, cadru HD) pentru decupajele scenei
        self._scena_scris = {}         # cam_id -> cand am scris ultima data harta pe disc
        self._zona_citita = {}         # cam_id -> cand am recitit zona de detectie (detect.json)
        self._nec_tacut = {}           # cam_id -> cati „necunoscut" am tacut (vreme rea + noapte)
        self._seq_folosit = {}         # cam_id -> numarul ultimei capturi date trackerului
        # candidatii „Invata scena” maturi -> firul ai-scena (HD + clasificare in afara buclei)
        self._scena_coada = queue.Queue(maxsize=SCENA_COADA)
        self._scena_aruncate = 0
        self._parti = 1                # in cate parti se face tura (1 = toate camerele deodata)
        self._parte = 0                # partea in lucru
        self._tura_dt = 0.0            # cat au tinut partile de pana acum ale turei
        self.cadre_s = {}              # cam_id -> cadre/s date trackerului, masurate (fisa camerei)
        self._cadre_de_la = None       # (moment, {cam: ct.frames}) la inceputul ferestrei
        self.tura_s = 0.0              # durata medie recenta a unei ture (EMA) -> /health
        # progresul real (time.monotonic): o bucla blocata in predict sau fara cadre pastra
        # tura_s de dinainte si parea sanatoasa (audit Codex 04); la fel firul ai-scena (18)
        self.tura_la = time.monotonic()
        self.scena_la = time.monotonic()   # ultima clasificare REUSITA sau momentul cand a sosit
                                           # lucru intr-o coada goala (repausul nu e blocaj)
        self._scena_job_la = None          # de cand lucreaza firul la jobul curent (None = liber)
        self.scena_erori = 0               # clasificari esuate la rand
        self.pornita = False               # modelul incarcat, bucla in lucru (nu „blocata” la pornire)

    def cititoare(self, now=None):
        """{cititoare_lente: {cam: ritm}, fara_cadre: [cam], ritm_necunoscut: [cam]} pentru /health:
        cititoarele care decodeaza mai incet decat curge fluxul, camerele urmarite fara niciun cadru
        de FARA_CADRE_S (cititor blocat sau flux oprit) si cele care dau cadre, dar al caror ritm nu
        se poate masura (flux fara marcaje de timp): pentru ele alerta de ritm nu stie nimic — nu
        inseamna „bine” (revizia R-11)."""
        now = time.monotonic() if now is None else now
        lente, fara, necunoscut = {}, [], []
        for c, r in list(self.readers.items()):
            if r.ritm is not None and r.ritm < RITM_MIN:
                lente[c] = r.ritm
            if now - max(r._t, r._creat) > FARA_CADRE_S:
                fara.append(c)
            elif r.ritm is None and now - r._creat > 3 * RITM_FEREASTRA_S:
                necunoscut.append(c)
        return {"cititoare_lente": lente, "fara_cadre": sorted(fara), "ritm_necunoscut": sorted(necunoscut)}

    def progres(self, now=None):
        """{tura_varsta_s, scena_blocata_s, scena_erori, pornire}: de cand n-a mai terminat bucla
        o tura (0 cat se incarca modelul), si de cand are firul scenei lucru fara sa termine reusit
        ceva: jobul in lucru (si cu coada goala), sau coada care asteapta (audit Codex N06)."""
        now = time.monotonic() if now is None else now
        job = self._scena_job_la
        if job is not None:
            blocata = now - min(job, self.scena_la if self._scena_coada.qsize() else job)
        elif self._scena_coada.qsize():
            blocata = now - self.scena_la
        else:
            blocata = 0.0
        return {"tura_varsta_s": round(now - self.tura_la, 1) if self.pornita else 0.0,
                "scena_blocata_s": round(blocata, 1), "scena_erori": self.scena_erori,
                "pornire": not self.pornita}

    def _sync(self, want):
        for c in list(self.readers):
            if c not in want:
                self.readers.pop(c).stop_flag = True
                self.cams.pop(c, None)
                _cam_trackers.pop(c, None)
        for c in want:
            if c not in self.readers or not self.readers[c].is_alive():
                r = FrameReader(c)
                self.readers[c] = r
                r.start()
            if c not in self.cams:
                self.cams[c] = CamTrack(c, self.emit_fn)

    def run(self):
        # orice iesire (oprire voita SAU exceptie scapata) opreste tot ce a pornit bucla: altfel
        # sync() porneste alta bucla, iar cititoarele RTSP si firul ai-scena ale celei moarte
        # raman in viata si se inmultesc la fiecare repornire (audit Codex 10)
        try:
            model = _get_model()
            self.tura_la = self.scena_la = time.monotonic()   # incarcarea modelului nu e blocaj
            self.pornita = True
            threading.Thread(target=self._scena_lucrator, args=(model,), daemon=True,
                             name="ai-scena").start()
            logare.info("[ai-track] bucla batch pornita")
            self._bucla(model)
        except Exception as e:
            logare.error(f"[ai-track] bucla batch a cazut: {type(e).__name__}: {str(e)[:120]}")
        finally:
            self.stop_flag = True
            for r in list(self.readers.values()):
                r.stop_flag = True
            logare.info("[ai-track] bucla batch oprita")

    def _masoara_cadre(self, now):
        """Cadrele/s chiar date fiecarei camere: placa sau fluxul pot da mai putin decat s-a cerut."""
        de_la = self._cadre_de_la
        if de_la and now - de_la[0] < RITM_CAM_S:
            return
        n = {c: ct.frames for c, ct in list(self.cams.items())}
        if de_la:
            self.cadre_s = {c: round((x - de_la[1][c]) / (now - de_la[0]), 1)
                            for c, x in n.items() if x >= de_la[1].get(c, x + 1)}
        else:
            self.cadre_s = {}
        self._cadre_de_la = (now, n)

    def _bucla(self, model):
        while not self.stop_flag:
            t0 = time.time()
            ids = sorted(track.enabled_cams())
            self._sync(set(ids))
            # camere vegheate pt. obiect nou/disparut (subset al celor urmarite — de acolo cadrele)
            scene_cams = set(settings.get("scene_cams") or []) & set(ids)
            scene_persist = max(60, int(settings.get("scene_persist_min") or 30) * 60)
            scene_roi = float(settings.get("scene_roi_top") or 0.35)
            for c in list(self.scenes):
                if c not in scene_cams:
                    del self.scenes[c]
            schimbare_cams = {int(x) for x in (settings.get("scena_cams") or [])} & set(ids)
            for c in list(self.schimbare):
                if c not in schimbare_cams:
                    del self.schimbare[c]
            if not ids:
                self.tura_la = time.monotonic()   # nimic de urmarit e o stare voita, nu blocaj
                time.sleep(1)
                continue
            cfg = detect.load_cfg()
            ori = {c: ori_pe_tura(c, cfg) for c in ids}
            parti = max(ori.values())
            if parti != self._parti:           # setare schimbata din mers: tura si masuratoarea de la capat
                self._parti, self._parte, self._tura_dt, self._cadre_de_la = parti, 0, 0.0, None
            parte, self._parte = self._parte, (self._parte + 1) % parti
            ids = impart_tura(ids, ori, parte)
            pas = FRAME_INTERVAL / parti
            cadre = {c: self.readers[c].ultimul() for c in ids}
            now = time.time()
            valid, seq_noi = cadre_noi(cadre, self._seq_folosit)
            for c in ids:                    # camerele fara cadru: inchide track-urile
                if cadre[c][0] is None:
                    for obj in self.cams[c].expire(now):
                        self.cams[c]._emit(obj)
            if not valid:
                time.sleep(0.05 if parti > 1 else 0.2)
                continue
            t_cadre = time.time()
            t_cadre_m = time.monotonic()      # acelasi ceas ca _lacat_ultimul
            try:
                with metrici.cronometru("tracking"), _predict_lock:
                    t_lacat = time.time()
                    # lock partajat cu clip_detect (nu doua predict simultan)
                    # half: FP16 pe GPU (pe placile Ada ~1,7x mai rapid, aceeasi precizie la
                    # detectie); ultralytics cade singur pe FP32 cand nu e CUDA
                    results = detect.predict_pe_forme(model, [f for _, f in valid], imgsz=640, conf=CONF,
                                                      classes=list(_clase), verbose=False, quantize=_fp16())
            except Exception as e:
                logare.info(f"[ai-track] predict: {str(e)[:80]}")
                time.sleep(0.3)
                continue
            t_pred = time.time()
            self._seq_folosit.update(seq_noi)
            acum = time.monotonic()
            for (c, frame), res in zip(valid, results):
                _rezultate[c] = (acum, frame, res, _model_gen)
                ct = self.cams[c]
                ct._wh = (frame.shape[1], frame.shape[0])
                bt = _tracker_cam(c)
                try:
                    tracked = bt.update(res.boxes.cpu(), frame)   # ByteTracker pe CPU
                except Exception as e:
                    logare.info(f"[ai-track] cam{c} track: {str(e)[:70]}")
                    continue
                # un lucru fix (brad, stalp) nu deschide episoade; caderea de mai jos vede totul
                dets = [d for d in detectii(tracked, frame.shape, _clase) if not locuri_fixe.ignorat(c, d[4])]
                # o eroare pe o camera nu are voie sa omoare urmarirea TUTUROR:
                # exact asta s-a intamplat pe 2026-09-09 (un unpack gresit a ucis
                # tacut firul ai-batch pentru o zi intreaga, cu /health verde)
                try:
                    ct.update(dets, now)
                    ct.reid_sample(frame, now)
                    ct.frames += 1
                    for obj in ct.expire(now):
                        ct._emit(obj)
                except Exception as e:
                    logare.info(f"[ai-track] cam{c} update: {str(e)[:100]}")
                    continue
                # caderile si scena isi numara cadrele la cadenta obisnuita: pe o camera rapida le
                # hranim o data pe tura, altfel confirmarile lor s-ar scurta la jumatate
                if ori[c] > 1 and parte:
                    continue
                # regula de cadere: pe persoanele urmarite, doar pe camerele cu `cadere` pornit
                # (bloc propriu — o eroare aici NU are voie sa opreasca urmarirea)
                if detect.cam_cfg(c).get("cadere"):
                    try:
                        import cadere
                        persoane = [(int(row[4]), (float(row[0]), float(row[1]), float(row[2]), float(row[3])))
                                    for row in tracked if len(row) >= 7 and _clase.get(int(row[6])) == "person"]
                        if persoane:
                            cadere.pas_pe_cadru(c, frame, persoane, now, self.emit_fn)
                    except Exception as e:
                        logare.info(f"[cadere] cam{c}: {str(e)[:80]}")
                # obiect nou/disparut: hranim watcher-ul cu cadrul + boxurile in miscare
                if c in scene_cams:
                    sw = self.scenes.get(c)
                    if sw is None or sw.persist_sec != scene_persist or sw.ignore_top != scene_roi:
                        sw = ai_scene.SceneWatcher(c, scene_persist, scene_roi)
                        self.scenes[c] = sw
                    try:
                        mv = res.boxes.xyxy.cpu().numpy() if len(res.boxes) else []
                        for ev in sw.feed(frame, mv, now):
                            self.emit_fn(ev["tip"], c, ev["date"])
                    except Exception as e:
                        logare.info(f"[ai-scene] cam{c}: {str(e)[:70]}")
                # detectie pe schimbare: fundal + regiuni noi, clasificate pe decupaj
                if c in schimbare_cams:
                    try:
                        self._schimbare(c, frame, now, model)
                    except Exception as e:
                        logare.info(f"[scena] cam{c}: {str(e)[:80]}")
            dt = time.time() - t0
            if dt > TURA_LUNGA_S:
                # o tura lunga isi spune singura unde s-a dus timpul: cadrele, asteptarea placii (si cine
                # o tinea), inferenta sau partea de dupa (urmarire, scena) — revizia 6, W-01
                # cine a tinut placa IN tura asta (altfel „ultimul” ramanea minute intregi langa o asteptare
                # de 0); cutiile si incarcarea gazdei: o tura lunga din cauza altor lucrari de pe masina
                # se vede direct (revizia 7, X-01/X-08 — asa s-au explicat episoadele din 29–30 nov)
                u = _lacat_ultimul
                tinut = f"{u['cine']} {u['tinut_s']} s" if u["cine"] and u["la"] >= t_cadre_m else "-"
                try:
                    cutii = sum(len(r.boxes) for r in results)
                except Exception:
                    cutii = -1
                logare.info(f"[ai-track] tura {dt:.1f} s: cadre {t_cadre - t0:.2f}, asteptare placa "
                            f"{t_lacat - t_cadre:.2f} (a tinut-o: {tinut}), predict {t_pred - t_lacat:.2f}, "
                            f"dupa {time.time() - t_pred:.2f}; {len(valid)} camere, {cutii} cutii, "
                            f"incarcarea gazdei {os.getloadavg()[0]:.0f}/{os.cpu_count()}")
            # cadenta reala a buclei (/metrici -> Stare): „tracking” masoara doar inferenta;
            # tura intreaga arata daca ceva din bucla o franeaza (vezi _scena_schimbare)
            # tura = toate partile ei (fiecare camera vazuta macar o data)
            self.tura_la = time.monotonic()
            self._tura_dt += dt
            if parte == parti - 1:
                tura, self._tura_dt = self._tura_dt, 0.0
                self._masoara_cadre(self.tura_la)
                metrici.record("tracking_tura", tura)
                self.tura_s = tura if not self.tura_s else 0.95 * self.tura_s + 0.05 * tura
            if dt < pas:
                time.sleep(pas - dt)


def _fp16():
    """'fp16' pe GPU (ultralytics 8.4: `quantize`), None pe CPU."""
    try:
        import torch
        return "fp16" if torch.cuda.is_available() else None
    except Exception:
        return None


def _dir_scena(cam_id):
    d = os.path.join(ROOT, "data", "scena", str(int(cam_id)))
    os.makedirs(d, exist_ok=True)
    return d


def _taci_necunoscut(eticheta, vreme_rea, e_noapte):
    """Vreme rea + noapte: un candidat „necunoscut" e mai ales artefact (ploaie/reflexe) — nu-l
    jurnalizam si nu-l notificam (doar il numaram). Clasificarea ramane, deci orice iese real
    (person/car/...) trece normal, iar YOLO prinde oamenii independent de scena-change."""
    return eticheta == "necunoscut" and bool(vreme_rea) and bool(e_noapte)


def _scena_schimbare(self, c, frame, now, model):
    """Pasul de detectie pe schimbare al unei camere: hraneste motorul, clasifica
    candidatii maturi pe decupaj, emite `scena_candidat`, scrie harta pe disc la un minut."""
    import cv2
    sc = self.schimbare.get(c)
    if sc is None:
        sc = scena.Scena(c)
        self.schimbare[c] = sc
    if now - self._zona_citita.get(c, 0) >= 5:
        # aceeasi zona de detectie ca la YOLO (desenata in fisa camerei): ce e in afara ei nu
        # devine candidat, deci nu consuma clasificari
        self._zona_citita[c] = now
        sc.set_zona(detect.zona_activa(c, detect.cam_cfg(c)))
        try:
            import vreme
            sc.set_vreme_rea(vreme.citeste().get("rea"))   # pe ploaie: mai multe cadre pana la clasificare
        except Exception as e:
            logare.info(f"[scena] vreme: {str(e)[:60]}")
    maturi = sc.feed(frame, now)
    # Clasificarea NU se face aici: cere cadrul HD de la go2rtc (sute de ms, pana la secunde cand
    # fluxul principal trebuie deschis) si modelul, iar bucla asta urmareste TOATE camerele. Asa a
    # fost pana pe 21 nov 2026: bucla ajunsese la ~0,7 ture/s in loc de ~2,5 si oamenii care
    # traversau cadrul nu mai deveneau track-uri. Candidatul matur pleaca la firul „ai-scena”;
    # cat e acolo (in_lucru), feed() nu-l mai da inca o data.
    for cand in maturi:
        cand.in_lucru = True
        if self._scena_coada.empty() and self._scena_job_la is None:
            self.scena_la = time.monotonic()   # lucru dupa repaus: ceasul porneste de acum
        try:
            self._scena_coada.put_nowait((c, sc, cand, cand.nbox(sc.w, sc.h), frame, now))
        except queue.Full:
            cand.in_lucru = False          # coada plina: il reia la o tura viitoare
            self._scena_aruncate += 1
    if now - self._scena_scris.get(c, 0) >= 60:
        self._scena_scris[c] = now
        d = _dir_scena(c)
        bg = sc.fundal()
        if bg is not None:
            cv2.imwrite(os.path.join(d, "fundal.jpg"), bg, [cv2.IMWRITE_JPEG_QUALITY, 80])
        inst = sc.instabil()
        if inst is not None:
            cv2.imwrite(os.path.join(d, "instabil.png"), inst)
        try:
            import json
            with open(os.path.join(d, "stare.json"), "w") as f:
                json.dump({**sc.stare(), "necunoscut_tacut": self._nec_tacut.get(c, 0), "t": now}, f)
        except OSError:
            pass


def _scena_lucrator(self, model):
    """Firul „ai-scena”: clasifica pe rand candidatii maturi predati de bucla, pe decupajul HD."""
    while not self.stop_flag:
        try:
            job = self._scena_coada.get(timeout=1)
        except queue.Empty:
            continue
        c, sc, cand, nbox, frame, now = job
        self._scena_job_la = time.monotonic()
        try:
            with metrici.cronometru("scena_clasificare"):
                self._scena_clasifica(c, sc, cand, nbox, frame, now, model)
            self.scena_erori = 0
            self.scena_la = time.monotonic()   # doar reusita misca ceasul (N06)
        except Exception as e:
            self.scena_erori += 1
            logare.info(f"[scena] cam{c} clasificare: {str(e)[:80]}")
        finally:
            cand.in_lucru = False
            self._scena_job_la = None


def _scena_valabil(self, c, sc, cand):
    """Jobul inca are sens: camera e tot vegheata de ACEEASI scena si candidatul exista."""
    return self.schimbare.get(c) is sc and cand.id in sc.candidati


def _scena_clasifica(self, c, sc, cand, nbox, frame, now, model):
    """Un candidat matur: decupaj (din HD daca se poate), modele, verdictele omului, emitere."""
    import cv2
    if cand.id not in sc.candidati:
        return                             # a disparut cat a stat in coada: nimic de clasificat
    # decupajul din fluxul principal: un om la 30 m are 15 px pe substream si 100+ pe HD;
    # cadrul HD se cere o data la 2 s per camera (go2rtc il decodeaza din fluxul deja deschis).
    # Doar pentru un job PROASPAT: cu coada plina, cadrul HD de acum arata alt moment decat cel
    # in care s-a vazut candidatul (alt obiect / fundalul, audit Codex 09) -> cadrul predat.
    hd = None
    if time.time() - now <= SCENA_HD_PROASPAT_S:
        t_hd, hd = self._hd.get(c, (0, None))
        if time.time() - t_hd > 2:
            hd = detect._fetch_frame(c, "_main")
            self._hd[c] = (time.time(), hd)
        # cererea HD poate dura pana la 8 s: un cadru sosit prea tarziu arata alt moment (N08)
        if time.time() - now > SCENA_HD_PROASPAT_S + 2:
            hd = None
    if not self._scena_valabil(c, sc, cand):
        return                             # camera oprita / candidatul disparut in timpul cererii
    try:
        import rules
        e_noapte = rules._is_night()
    except Exception:
        e_noapte = False
    crop = scena.decupaj(hd if hd is not None else frame, nbox)
    if crop is None:
        return
    rez = scena_clasa.clasifica(crop, model, _clase, _fp16(), lock=LacatPlaca("scena"))
    emb = rez.pop("_emb", None)
    # exemplele invatate din verdictele omului: aceeasi tufa / umbra / creanga seamana la >0,85
    # cu un decupaj pe care el l-a numit deja „frunze” sau „nimic” -> ia numele lui, nu
    # „necunoscut”; aceeasi gaina / prelata pe care a confirmat-o -> numele ei, in locul
    # vocabularului nesigur (nu si in locul unui detector)
    scena_fundal.aplica(c, emb, rez)
    cand.clasificat = rez
    cand.ultima_clasificare = now
    # vreme rea + noapte: „necunoscut" = mai ales artefacte (ploaie/reflexe). Il clasificam (ca
    # orice iese real — person/car/... — sa treaca normal, iar YOLO prinde oamenii independent),
    # dar nu-l jurnalizam si nu-l notificam — doar il numaram, ca sa nu inecam jurnalul.
    if _taci_necunoscut(rez["eticheta"], sc.vreme_rea, e_noapte):
        self._nec_tacut[c] = self._nec_tacut.get(c, 0) + 1
        return
    # ploaie, umbre, frunze, „nimic”: un exemplu pe loc la cateva ore ajunge; restul doar se numara
    if (rez["eticheta"] or "necunoscut") in scena_clasa.NEUTRE:
        import scena_zgomot
        if not scena_zgomot.de_scris(c, rez["eticheta"] or "necunoscut", nbox, now):
            return
    fn = f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(now))}-{cand.id}.jpg"
    cale = os.path.join(_dir_scena(c), fn)
    ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if ok:
        with open(cale, "wb") as f:
            f.write(buf.tobytes())
        if emb is not None and rez["eticheta"] not in scena_clasa.NEUTRE - {"necunoscut"}:
            # ce a vazut scena se poate cauta apoi ca orice poza („mașină albă”, „om cu umbrelă”);
            # ploaia, umbrele si frunzele nu merita loc in index
            import semantic
            semantic.adauga_scena(c, fn, rez["eticheta"], emb)
    self.emit_fn("scena_candidat", c, {
        "candidat": cand.id, "eticheta": rez["eticheta"], "incredere": rez["incredere"],
        "sursa": rez["sursa"], "yolo": rez["yolo"], "lume": rez.get("lume"), "vocab": rez["vocab"],
        "regiune": list(nbox), "cadre": cand.cadre, "durata": round(now - cand.t0, 1), "hd": hd is not None,
        "poza": fn if ok else None, "model": detect.amprenta()})


BatchLoop._schimbare = _scena_schimbare
BatchLoop._scena_lucrator = _scena_lucrator
BatchLoop._scena_clasifica = _scena_clasifica
BatchLoop._scena_valabil = _scena_valabil

_loop = None


def rezultat_proaspat(cam_id, varsta_max):
    """(cadru, rezultat YOLO) din ultima tura de urmarire a camerei, daca e mai nou de
    `varsta_max` secunde si vine de la modelul incarcat acum; altfel None. Cadrul e o copie
    (consumatorul poate desena pe el); rezultatul e doar citit."""
    v = _rezultate.get(int(cam_id))
    if v is None or _model is None or v[3] != _model_gen or time.monotonic() - v[0] > varsta_max:
        return None
    return v[1].copy(), v[2]


def cadru_curent(cam_id):
    """Ultimul cadru (BGR) decodat de cititorul de urmarire al camerei, sau None (camera nu e
    urmarita, fluxul s-a oprit, cadrul e vechi). Detectia il refoloseste in loc sa ceara o
    captura JPEG de la go2rtc: fiecare captura pornea un ffmpeg nou (~12 pe secunda pe 18
    camere), iar cadrul era oricum deja decodat aici. Copie: cititorul inlocuieste cadrul, dar
    consumatorii pot desena pe al lor."""
    loop = _loop
    r = loop.readers.get(int(cam_id)) if loop is not None else None
    if r is None or not r.is_alive():
        return None
    f = r.latest()
    return None if f is None else f.copy()


VERIF_CONF = 0.15        # pragul detectorului pe decupajul locului: cautam ceva anume, intr-un loc anume
VERIF_MARGINE = 0.5      # cat largim locul parcarii la decupaj (din latura lui, pe fiecare parte)
VERIF_MIN_PX = 160       # decupajul cel putin atat (o masina departe are 60 px pe HD)
# „Absent” cere si ca LOCUL sa se fi schimbat fata de cadrul inregistrat cand masina era sigur
# acolo. Masurat pe cam15, 2026-11-17, soare in obiectiv 07:46–08:15 (modelul nu vedea
# masina): asemanarea formei cu referinta 0,58–0,97; 80 de zone martor (alt continut): <= 0,04.
VERIF_ASEMANARE = 0.40


def e_ir(img):
    """Cadru pe infrarosu (sau alb-negru): saturatia medie aproape zero."""
    import cv2
    if img is None or img.ndim < 3:
        return True
    return float(cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[..., 1].mean()) < 12


def _vehicule_gasite(model, img, ox, oy, W, H, imgsz, device):
    """Vehiculele gasite pe `img` (cadrul intreg sau un decupaj care incepe la ox, oy), cu
    chenarele normalizate in CADRUL INTREG W x H."""
    import stationar
    ids = [i for i, n in model.names.items() if n in stationar.VEHICULE]
    rez = model.predict(img, imgsz=imgsz, conf=VERIF_CONF, classes=ids, device=device,
                        verbose=False, rect=False)[0]   # forma fixa: vezi detect.FORMA_FIXA
    out = []
    for b in rez.boxes:
        bx1, by1, bx2, by2 = b.xyxy[0].tolist()
        out.append((model.names[int(b.cls)], float(b.conf),
                    ((ox + bx1) / W, (oy + by1) / H, (bx2 - bx1) / W, (by2 - by1) / H)))
    return out


def forma(img):
    """Contururile unei imagini (BGR sau gri), fara luminozitate si contrast: 128x96, trece-sus.
    Soarele sau ceata schimba nivelul si contrastul; contururile raman in aceleasi locuri."""
    import cv2
    import numpy as np
    g = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, (128, 96), interpolation=cv2.INTER_AREA).astype(np.float32)
    return g - cv2.GaussianBlur(g, (0, 0), 3)


def asemanare(a, b):
    """Corelatia normalizata a doua forme (-1..1): ~1 acelasi lucru, ~0 altceva."""
    import numpy as np
    a, b = a - a.mean(), b - b.mean()
    return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-6))


def _loc(img, box):
    """Decupajul strict al locului (fara margine), pe orice rezolutie."""
    H, W = img.shape[:2]
    x, y, w, h = box
    return img[int(y * H):int((y + h) * H), int(x * W):int((x + w) * W)]


def _referinta(cam, ts):
    """Cadrul inregistrat la `ts` (cand masina era sigur pe loc), decodat; None daca lipseste."""
    import cv2
    import numpy as np
    import record
    jpg = record.cadru_jpeg(cam, ts)
    if not jpg:
        return None
    return cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)


def locul_s_a_schimbat(acum, ref, box):
    """Pentru un „absent” al modelului: s-a schimbat locul fata de referinta?
    -> (True, detaliu) da, plecarea e plauzibila; (False, detaliu) nu se poate spune / arata la fel."""
    if ref is None:
        return False, "fara cadru de referinta"
    a, r = _loc(acum, box), _loc(ref, box)
    if a.size == 0 or r.size == 0:
        return False, "decupaj gol"
    if e_ir(a) != e_ir(r):
        return False, "referinta din alt regim de lumina (IR / zi)"
    s = asemanare(forma(a), forma(r))
    if s >= VERIF_ASEMANARE:
        return False, f"locul arata la fel ca atunci ({s:.2f}): modelul nu vede, nu lipseste"
    return True, f"locul s-a schimbat ({s:.2f})"


def verifica_parcare(cam, box, lbl, ref_t=None):
    """Ochii registrului de parcare (stationar.VERIFICATOR): e vehiculul tot pe locul lui?

    Cadrul HD de acum, prin modelul STOCK (COCO, cel din verify.py), pe doua vederi: decupajul
    marit in jurul locului si cadrul intreg. Nu modelul activ: antrenat pe cadre intregi de
    curte, el NU gasea pe decupajele de noapte trei masini evidente (2026-11-16, 20:36), pe
    care modelul stock le gasea cu 0,46–0,89."""
    import stationar
    import verify
    img = detect._fetch_frame(cam, "_main")
    if img is None:
        img = detect._fetch_frame(cam)
    if img is None:
        return "nesigur", "fara cadru"
    H, W = img.shape[:2]
    x, y, w, h = box
    mx, my = max(w * VERIF_MARGINE, VERIF_MIN_PX / W / 2), max(h * VERIF_MARGINE, VERIF_MIN_PX / H / 2)
    px1, py1 = int(max(0.0, x - mx) * W), int(max(0.0, y - my) * H)
    px2, py2 = int(min(1.0, x + w + mx) * W), int(min(1.0, y + h + my) * H)
    crop = img[py1:py2, px1:px2]
    if crop.size == 0:
        return "nesigur", "decupaj gol"
    model = verify._get_model()
    # Mai multe scari, pana la prima care o gaseste: o masina mare in cadru se pierde cand e
    # marita (cam15: 0,91 la 640 pe cadrul intreg, nimic la 1280), una mica si departe cere
    # decupajul marit. Masurat pe trei masini reale, noaptea, pe IR (2026-11-16).
    treceri = ((crop, px1, py1, 320), (crop, px1, py1, 640), (img, 0, 0, 640), (img, 0, 0, 1280))
    gasite = []
    with verify._lock:
        for imagine, ox, oy, sz in treceri:
            gasite += _vehicule_gasite(model, imagine, ox, oy, W, H, sz, verify._device)
            if stationar.verdict_loc(gasite, box) == "prezent":
                break
    ir = e_ir(crop)
    try:
        import rules
        intuneric = bool(rules._e_intuneric())
    except Exception:
        intuneric = False
    verdict = stationar.verdict_loc(gasite, box, ir=ir, intuneric=intuneric)
    detaliu = ", ".join(f"{n} {c:.2f}" for n, c, _ in gasite) or ("IR" if ir else "nimic")
    if verdict == "absent":
        # Modelul nu o vede. Inainte sa spunem „a plecat”: arata locul altfel decat atunci cand
        # era sigur acolo? Soarele in obiectiv orbeste modelul, dar masina ramane in imagine.
        ref = _referinta(cam, ref_t) if ref_t else None
        schimbat, cum = locul_s_a_schimbat(img, ref, box)
        detaliu = f"{detaliu}; {cum}"
        if not schimbat:
            verdict = "nesigur"
    return verdict, detaliu


def sync(emit_fn):
    """Porneste bucla batch daca nu ruleaza; ea urmareste singura track_cams."""
    import stationar
    stationar.VERIFICATOR = verifica_parcare   # registrul de parcare se uita activ la loc
    global _loop
    if _loop is None or not _loop.is_alive():
        _loop = BatchLoop(emit_fn)
        _loop.start()


def snapshot():
    if _loop is None:
        return {}
    return {c: {"activ": _loop.is_alive(), "cadre": ct.frames, "azi": dict(ct.counts),
                "in_cadru": len(ct.tracks),
                "linii": {k: dict(v) for k, v in ct.line_counts.items()}}
            for c, ct in _loop.cams.items()}
