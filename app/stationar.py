#!/usr/bin/env python3
"""Registrul obiectelor stationare (episoade E1): parcarea e o STARE, nu un eveniment.

O masina parcata nu trebuie sa alerteze la nesfarsit ("intrus masina" la fiecare
miscare din cadru — 4 alerte pe noapte pentru propria masina, masurat 2026-09-08).
Ce conteaza sunt TRANZITIILE: a sosit (parcare_inceput) si a plecat
(parcare_sfarsit, cu durata). Cat timp obiectul e in registru:
  - detectia (detect.CamState) ii suprima raportarile (filtru "stationar" — vizibil
    in overlay, nu inghitit pe ascuns);
  - confirmarea de intrus il ignora;
  - trackerul nu-l mai numara ca "obiect" la expirare (episodul il acopera).

Cine scrie: procesul care ruleaza trackingul (nvr-ai; local in web doar cu
ai_service oprit). Persistat pe disc (data/stationar.json) ca masina parcata sa nu
re-alerteze dupa un restart. Track-ID-urile ByteTrack se schimba (ocluzii,
re-aparitii) — de aceea intrarea se ADOPTA prin suprapunere, nu prin ID.

Pierdut din vedere != plecat. Cand trackerul nu mai vede un vehicul NEVAZUT_MAX secunde,
intrarea NU se inchide ca plecare:
  - cu VERIFICATOR setat (ai_track.verifica_parcare, in nvr-ai): cadru HD + model stock,
    verdict_loc() -> "prezent" (ramane in registru), "absent" (la ABSENTE_PLECARE verificari
    la rand: parcare_sfarsit confirmat, cu intervalul de plecare), "nesigur" (IR / intuneric:
    trece in _pierdute, consemnat o data, reverificat la REVERIFICA);
  - fara VERIFICATOR: trece direct in _pierdute + consemnat (parcare_sfarsit cu pierdut=True,
    severitate info — rules.severity).
O intrare din _pierdute e readoptata in tacere daca vehiculul reapare pe acelasi loc
(PASTRARE_PIERDUTE). Textele se refac la citire: text_eveniment().
"""
import json
import os
import threading
import time
import uuid
import logare
from i18n import t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ROOT, "data", "stationar.json")

VEHICULE = {"car", "truck", "bus", "motorcycle"}
MOVE_EPS = 0.03        # deplasare normalizata (|dx|+|dy|) sub care obiectul e "pe loc"
STATIONAR_MIN = 120    # secunde pe loc pana devine parcare
NEVAZUT_MAX = 600      # pierdut din vedere atatea secunde -> episodul se inchide (doar consemnat)
PASTRARE_PIERDUTE = 18 * 3600   # cat tinem minte o parcare pierduta din vedere: o noapte de iarna
PE_LOC_IOU = 0.50      # cat acopera din locul parcarii ca sa NU fie o plecare, desi centrul s-a mutat
ADOPT_IOU = 0.30       # suprapunere peste care un track nou E aceeasi parcare
RO = {"car": "masina", "truck": "camion", "bus": "autobuz", "motorcycle": "motocicleta"}
# acordul in texte: (articol+nume, participiu) — primul camion parcat a iesit
# "o camion a parcat" (2026-09-10 19:38, cam14)
FORME = {"car": ("o mașină", "plecată"), "truck": ("un camion", "plecat"),
         "bus": ("un autobuz", "plecat"), "motorcycle": ("o motocicletă", "plecată")}


def _forma(lbl):
    return FORME.get(lbl, (t("un {lbl}", lbl=lbl), "plecat"))


def durata_text(minute):
    """„45 min”, „10 h 20 min” — nu „620.1 min”."""
    m = int(round(float(minute or 0)))
    if m < 60:
        return t("{n} min", n=m)
    h, m = divmod(m, 60)
    return t("{h} h {m} min", h=h, m=m) if m else t("{h} h", h=h)


def text_eveniment(e):
    """Textul unui eveniment de parcare, compus din campurile lui, in limba curenta.
    Chemat la emitere si la citire (rules.journal), ca interfata engleza sa nu ramana cu
    textul romanesc din momentul emiterii, iar evenimentele vechi sa primeasca forma noua."""
    baza = _text_baza(e)
    if baza and e.get("dublura_de") is not None:
        return t("{text} — aceeași cu cea de pe {cam}", text=baza, cam=_nume_cam(e["dublura_de"]))
    return baza


def _nume_cam(cam):
    try:
        import notify
        return notify._cam_name(cam)
    except Exception:
        return f"cam {cam}"


def _text_baza(e):
    tip, lbl = e.get("tip"), e.get("eticheta") or "car"
    vehicul = t(_forma(lbl)[0])
    if tip == "parcare_inceput":
        return t("{vehicul} a parcat", vehicul=vehicul)
    if tip != "parcare_sfarsit" or e.get("durata_min") is None:
        return e.get("text")
    durata = durata_text(e["durata_min"])
    if e.get("confirmat_la"):
        return t("{vehicul} {plecat} între {de_la} și {pana_la} (verificat pe imagine), după {durata} pe loc",
                 vehicul=vehicul, plecat=t(_forma(lbl)[1]), de_la=str(e.get("vazut_ultima") or "")[:5],
                 pana_la=str(e["confirmat_la"])[:5], durata=durata)
    if e.get("pierdut") or e.get("vazut_ultima") or e.get("nota"):
        ora = str(e.get("vazut_ultima") or "")[:5]
        if ora:
            return t("{vehicul} nu se mai vede din {ora}, după {durata} pe loc (plecare neconfirmată)",
                     vehicul=vehicul, ora=ora, durata=durata)
        return t("{vehicul} nu se mai vede, după {durata} pe loc (plecare neconfirmată)",
                 vehicul=vehicul, durata=durata)
    return t("{vehicul} {plecat} după {durata}", vehicul=vehicul, plecat=t(_forma(lbl)[1]),
             durata=durata)

_reg = {}              # cam -> {sid: {lbl, box(x,y,w,h normalizat), t0, last}}
_pierdute = {}         # cam -> {sid: aceeasi intrare} — nevazute, dar poate inca acolo (noaptea)
_bind = {}             # (cam, track_id) -> sid
_lock = threading.Lock()
_tick_last = 0.0
_loaded = False


def _emit(tip, cam, **date):
    try:
        import hooks
        hooks.emit(tip, cam, **date)
    except Exception as e:
        logare.info(f"[stationar] emit {tip}: {str(e)[:60]}")


# Aceeasi masina din curte o vad mai multe camere: o plecare reala dadea cate un incident pe
# fiecare (19 nov 2026: 5 camere, 10 incidente pentru 2 fapte). O tranzitie de acelasi fel pe ALTA
# camera DIN ACELASI GRUP DE PARCARE (pus de om in panoul camerei: „Aceeasi parcare cu”), la cel
# mult GRUP_CAMERE_SEC de prima, e consemnata ca dublura (dublura_de = prima camera; severitate
# info, rules.severity) — prima ramane incidentul. Fara grup, fiecare camera e a ei: doua plecari
# reale din locuri pe care nu le vede nicio camera comuna nu se mai comaseaza (audit Codex 06).
# Fereastra se socoteste de la prima tranzitie a grupului, deci un lant de dubluri nu se prelungeste.
GRUP_CAMERE_SEC = 300
_tranzitii = []        # [(t, tip, cam, grup)] — doar primele din grup
_tranzitii_lock = threading.Lock()   # bucla de urmarire + firele de verificare a locului


def _dublura(tip, cam, now, grup=None):
    """Pur: prima camera din acelasi grup de parcare pe care s-a vazut aceeasi tranzitie de
    curand, sau None (si o retine). Fara grup: niciodata dublura."""
    _tranzitii[:] = [x for x in _tranzitii if now - x[0] <= GRUP_CAMERE_SEC]
    if not grup:
        return None
    for t0, tip0, cam0, grup0 in _tranzitii:
        if tip0 == tip and grup0 == grup and cam0 != cam:
            return cam0
    _tranzitii.append((now, tip, cam, grup))
    return None


def grup_parcare(cam):
    """Grupul de parcare al camerei (camerele care vad aceleasi locuri), sau None."""
    try:
        import detect
        return (detect.cam_cfg(cam).get("grup_parcare") or "").strip() or None
    except Exception:
        return None


def _emit_tranzitie(tip, cam, **date):
    """Sosire / plecare care ar fi incident: marcata ca dublura cand alta camera a anuntat-o deja."""
    grup = grup_parcare(cam)
    with _tranzitii_lock:
        prima = _dublura(tip, cam, time.time(), grup)
    if prima is not None:
        date["dublura_de"] = prima
        date["text"] = text_eveniment({"tip": tip, **date})
        logare.info(f"[stationar] cam{cam}: {tip} = aceeasi tranzitie ca pe cam{prima} (dublura)")
    _emit(tip, cam, **date)


def _save():
    try:
        import store
        date = {str(c): e for c, e in _reg.items()}
        date["pierdute"] = {str(c): e for c, e in _pierdute.items() if e}
        store.atomic_write_json(FILE, date, indent=2)
    except Exception as e:
        logare.error(f"[stationar] salvare esuata: {str(e)[:60]}")


def _load():
    """La pornire: parcarile dinainte de restart raman parcari (nu re-alerteaza)."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        with open(FILE) as f:
            raw = json.load(f)
    except (FileNotFoundError, ValueError):
        return
    now = time.time()
    for c, entries in (raw.pop("pierdute", None) or {}).items():
        for e in entries.values():
            e.pop("verif_in_curs", None)       # firul de verificare n-a supravietuit repornirii
        _pierdute.setdefault(int(c), {}).update(entries)
    for c, entries in raw.items():
        for sid, e in entries.items():
            e.pop("verif_in_curs", None)
            e["last"] = now        # gratie dupa restart; tick() decide mai tarziu
            _reg.setdefault(int(c), {})[sid] = e
    n = sum(len(v) for v in _reg.values())
    if n:
        logare.info(f"[stationar] {n} obiecte stationare reluate de pe disc")


def _iou(a, b):
    ax2, ay2 = a[0] + a[2], a[1] + a[3]
    bx2, by2 = b[0] + b[2], b[1] + b[3]
    ix = max(0.0, min(ax2, bx2) - max(a[0], b[0]))
    iy = max(0.0, min(ay2, by2) - max(a[1], b[1]))
    inter = ix * iy
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def sosire(cam, track_id, lbl, box, now=None, since=None):
    """Un track a stat pe loc destul: intra in registru. `since` = momentul cand
    s-a OPRIT (ancora) — durata parcarii se masoara de-atunci, nu de la confirmare.
    Suprapunerea cu o intrare existenta = ACEEASI parcare (track-ID nou dupa
    ocluzie/restart) -> adoptie tacuta, fara al doilea eveniment. True daca e noua."""
    now = now or time.time()
    with _lock:
        _load()
        for sid, e in _reg.get(cam, {}).items():
            if _iou(e["box"], box) >= ADOPT_IOU:
                _bind[(cam, track_id)] = sid
                e.update(box=list(box), last=now)
                return False
        # Pierduta din vedere (amurg, IR) si regasita pe acelasi loc = aceeasi parcare:
        # se reia tacut, cu inceputul ei vechi. Altfel fiecare noapte dadea un fals
        # „a plecat” seara si un fals „a parcat” dimineata.
        for sid, e in list(_pierdute.get(cam, {}).items()):
            if e["lbl"] == lbl and _iou(e["box"], box) >= ADOPT_IOU \
                    and now - e["last"] <= PASTRARE_PIERDUTE:
                del _pierdute[cam][sid]
                e.update(box=list(box), last=now)
                _reg.setdefault(cam, {})[sid] = e
                _bind[(cam, track_id)] = sid
                _save()
                logare.info(f"[stationar] cam{cam}: {lbl} regasit pe loc, parcarea continua")
                return False
        sid = uuid.uuid4().hex[:8]
        _reg.setdefault(cam, {})[sid] = {"lbl": lbl, "box": list(box),
                                         "t0": since or now, "last": now}
        _bind[(cam, track_id)] = sid
        _save()
    _emit_tranzitie("parcare_inceput", cam, eticheta=lbl, eticheta_ro=RO.get(lbl, lbl),
          zona=[round(v, 3) for v in box],
          # momentul OPRIRII — clipul din UI tinteste aici, nu confirmarea (+2 min)
          inceput=time.strftime("%H:%M:%S", time.localtime(since or now)),
          text=t("{vehicul} a parcat", vehicul=t(_forma(lbl)[0])))
    return True


def vazut(cam, track_id, box, now=None):
    """Obiectul stationar e inca la locul lui (box-ul se improspateaza usor)."""
    with _lock:
        e = _reg.get(cam, {}).get(_bind.get((cam, track_id), ""))
        if e:
            e["box"] = list(box)
            e["last"] = now or time.time()


def pe_loc(cam, track_id, box, now=None):
    """Centrul s-a mutat peste MOVE_EPS, dar vehiculul acopera inca locul parcarii? Chenarul unei
    masini taiate de marginea cadrului sau pe jumatate acoperita isi schimba inaltimea de la un
    cadru la altul: centrul „sare”, masina nu. Locul NU se muta dupa chenar (altfel o plecare
    lenta l-ar trage dupa ea si n-ar mai fi consemnata niciodata)."""
    with _lock:
        e = _reg.get(cam, {}).get(_bind.get((cam, track_id), ""))
        if not e or _iou(e["box"], box) < PE_LOC_IOU:
            return False
        e["last"] = now or time.time()
        return True


def plecare(cam, track_id, now=None):
    """Obiectul s-a urnit: episodul se inchide cu durata lui."""
    now = now or time.time()
    with _lock:
        sid = _bind.pop((cam, track_id), None)
        e = _reg.get(cam, {}).pop(sid, None) if sid else None
        if e:
            _save()
    if e:
        durata = round((now - e["t0"]) / 60, 1)
        ev = dict(tip="parcare_sfarsit", eticheta=e["lbl"], durata_min=durata)
        _emit_tranzitie("parcare_sfarsit", cam, eticheta=e["lbl"],
                        eticheta_ro=RO.get(e["lbl"], e["lbl"]), durata_min=durata,
              text=text_eveniment(ev))
    return e


def tick(now=None):
    """Curatenie periodica: o parcare nevazuta de NEVAZUT_MAX nu se declara plecata pe
    ghicite. Cu un VERIFICATOR (serviciul AI) ne uitam activ la locul ei pe cadrul de acum;
    fara el (web, teste) sau cand imaginea nu lamureste (intuneric, IR), pierderea e doar
    consemnata, iar locul se reverifica pana se lamureste (de regula la lumina zilei)."""
    global _tick_last
    now = now or time.time()
    if now - _tick_last < 10:
        return
    _tick_last = now
    disparute, de_verificat = [], []
    with _lock:
        _load()
        expirate = False
        for cam, entries in _pierdute.items():
            for sid in list(entries):
                e = entries[sid]
                if now - e["last"] > PASTRARE_PIERDUTE:
                    del entries[sid]
                    expirate = True
                elif VERIFICATOR and _de_verificat(e, now, REVERIFICA):
                    e.update(verif_t=now, verif_in_curs=True)
                    de_verificat.append((cam, sid))
        for cam, entries in _reg.items():
            for sid in list(entries):
                e = entries[sid]
                if now - e["last"] <= NEVAZUT_MAX:
                    continue
                if VERIFICATOR:
                    if _de_verificat(e, now, PAUZA_ABSENT if e.get("absente") else 0):
                        e.update(verif_t=now, verif_in_curs=True)
                        de_verificat.append((cam, sid))
                    continue
                entries.pop(sid)
                _pierdute.setdefault(cam, {})[sid] = e
                disparute.append((cam, e))
        if disparute:
            _bind.clear()      # legaturile spre intrari disparute nu mai au sens
        if disparute or expirate:
            _save()
    for cam, e in disparute:
        _consemneaza(cam, e)
    for cam, sid in de_verificat:
        _porneste(_verifica, cam, sid)


VERIFICATOR = None     # fn(cam, box, lbl) -> ("prezent" | "absent" | "nesigur", detaliu); din ai_track
REVERIFICA = 600       # o parcare nelamurita se reverifica la 10 min (noaptea, pana se lumineaza)
PAUZA_ABSENT = 120     # intre doua verificari „absent”: o singura lipsa nu e o plecare
ABSENTE_PLECARE = 2    # cate verificari „absent” la rand (pe imagine clara) confirma plecarea


def verdict_loc(gasite, box, ir=False, intuneric=False):
    """Decizia verificarii, din ce a gasit detectorul pe decupajul locului (logica pura).

    gasite: [(eticheta, incredere, (x, y, w, h) normalizat in CADRUL INTREG)].
    Un vehicul care acopera locul -> „prezent” (si unul care l-ar ascunde: mai bine taci decat
    sa anunti o plecare falsa). Nimic, pe imagine color de zi -> „absent”. Nimic pe IR sau
    in intuneric -> „nesigur”: noaptea detectorul rateaza masini care sunt acolo."""
    cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
    for lbl, _conf, b in gasite:
        if lbl not in VEHICULE:
            continue
        mx, my = b[2] * 0.2, b[3] * 0.2
        acopera = b[0] - mx <= cx <= b[0] + b[2] + mx and b[1] - my <= cy <= b[1] + b[3] + my
        if acopera or _iou(b, box) >= ADOPT_IOU:
            return "prezent"
    return "nesigur" if (ir or intuneric) else "absent"


def _de_verificat(e, now, pauza):
    """Nu e deja o verificare in curs si a trecut pauza de la ultima."""
    return not e.get("verif_in_curs") and now - e.get("verif_t", 0) >= pauza


def _porneste(fn, *args):
    """Verificarea cere un cadru HD + o inferenta (~1 s): pe un fir separat, ca bucla de
    urmarire sa nu stea. Testele o inlocuiesc cu un apel direct."""
    threading.Thread(target=fn, args=args, daemon=True, name="stationar-verifica").start()


def _consemneaza(cam, e):
    """Pierduta din vedere, nelamurit: doar consemnat (rules.severity -> info), o data."""
    if e.get("consemnat"):
        return
    e["consemnat"] = True
    # durata pana la ULTIMA vedere, nu pana acum: gratia de NEVAZUT_MAX nu e
    # timp parcat (prima inchidere reala raporta 12 min pentru o oprire de ~2)
    durata = round((e["last"] - e["t0"]) / 60, 1)
    ev = dict(tip="parcare_sfarsit", eticheta=e["lbl"], eticheta_ro=RO.get(e["lbl"], e["lbl"]),
              durata_min=durata, pierdut=True, nota=t("pierdut din vedere"),
              # clipul tinteste ULTIMA vedere, nu inchiderea (+10 min de gratie)
              vazut_ultima=time.strftime("%H:%M:%S", time.localtime(e["last"])))
    _emit("parcare_sfarsit", cam, text=text_eveniment(ev),
          **{k: v for k, v in ev.items() if k != "tip"})


def _verifica(cam, sid):
    """Se uita la locul parcarii pe cadrul de acum si aplica raspunsul:
    prezent -> parcarea continua, tacut; absent de ABSENTE_PLECARE ori pe imagine clara ->
    plecare CONFIRMATA (incident); nesigur -> consemnata o data, reverificata mai tarziu."""
    with _lock:
        e = _reg.get(cam, {}).get(sid) or _pierdute.get(cam, {}).get(sid)
        if not e:
            return
        box, lbl, vazuta = list(e["box"]), e["lbl"], e["last"]
    try:
        verdict, detaliu = VERIFICATOR(cam, box, lbl, ref_t=vazuta)
    except Exception as ex:
        verdict, detaliu = "nesigur", str(ex)[:60]
    now = time.time()
    de_consemnat = plecata = None
    with _lock:
        activa = sid in _reg.get(cam, {})
        e = _reg.get(cam, {}).get(sid) or _pierdute.get(cam, {}).get(sid)
        if not e:
            return
        e.pop("verif_in_curs", None)
        if activa and verdict != "prezent" and now - e["last"] <= NEVAZUT_MAX:
            verdict = "ignorat"          # urmarirea a revazut-o intre timp: ea are dreptate
        if verdict == "ignorat":
            pass
        elif verdict == "prezent":
            # "consemnat" ramane: noaptea verdictul oscileaza prezent/nesigur pe aceeasi masina,
            # iar nota "nu se mai vede" se scrie o singura data pe episod (2026-11-17: 4 note/noapte).
            e.update(last=now, absente=0)
            if not activa:
                _reg.setdefault(cam, {})[sid] = _pierdute[cam].pop(sid)
            logare.info(f"[stationar] cam{cam}: {lbl} verificat, e tot pe loc ({detaliu})")
        elif verdict == "absent":
            e["absente"] = e.get("absente", 0) + 1
            if e["absente"] >= ABSENTE_PLECARE:
                (_reg if activa else _pierdute)[cam].pop(sid, None)
                plecata = e
            logare.info(f"[stationar] cam{cam}: {lbl} lipsa la verificare ({e['absente']}/{ABSENTE_PLECARE})")
        else:
            e["absente"] = 0
            if activa:
                _pierdute.setdefault(cam, {})[sid] = _reg[cam].pop(sid)
                _bind.clear()
            de_consemnat = e
        _save()
    if de_consemnat is not None:
        _consemneaza(cam, de_consemnat)
    if plecata is not None:
        durata = round((plecata["last"] - plecata["t0"]) / 60, 1)
        ev = dict(tip="parcare_sfarsit", eticheta=plecata["lbl"], durata_min=durata,
                  vazut_ultima=time.strftime("%H:%M:%S", time.localtime(plecata["last"])),
                  confirmat_la=time.strftime("%H:%M:%S", time.localtime(now)))
        _emit_tranzitie("parcare_sfarsit", cam, eticheta_ro=RO.get(plecata["lbl"], plecata["lbl"]),
                        text=text_eveniment(ev), verificat=True,
              **{k: v for k, v in ev.items() if k != "tip"})


def _taiat(box, decupaj, eps=0.004):
    """Chenarul atinge o margine a decupajului? (obiect vazut doar pe jumatate). Marginile care
    sunt si ale cadrului intreg nu conteaza: acolo nu taie decupajul."""
    x1, y1, x2, y2 = decupaj
    return ((x1 > eps and box[0] - x1 <= eps) or (y1 > eps and box[1] - y1 <= eps)
            or (x2 < 1 - eps and x2 - box[0] - box[2] <= eps)
            or (y2 < 1 - eps and y2 - box[1] - box[3] <= eps))


def parcat_in_decupaj(cam, box, decupaj):
    """Vehiculul gasit pe un decupaj HD (x1, y1, x2, y2 normalizat) e unul PARCAT? -> eticheta sau None.

    Mai strict decat suprapune(): decupajul cauta tocmai obiecte mici, iar o masina care trece
    departe, prin spatele celei parcate, are si ea centrul in chenarul ei. Deci: ori acelasi chenar
    (IoU), ori o bucata TAIATA de marginea decupajului, aflata mai ales in locul parcarii."""
    aria = box[2] * box[3]
    with _lock:
        _load()
        for registru in (_reg, _pierdute):
            for e in registru.get(cam, {}).values():
                if _iou(e["box"], box) >= ADOPT_IOU:
                    if registru is _reg:
                        e["last"] = time.time()      # vazuta intreaga: dovada ca e tot acolo
                    return e["lbl"]
                ix = min(e["box"][0] + e["box"][2], box[0] + box[2]) - max(e["box"][0], box[0])
                iy = min(e["box"][1] + e["box"][3], box[1] + box[3]) - max(e["box"][1], box[1])
                if aria > 0 and ix > 0 and iy > 0 and ix * iy / aria >= 0.5 and _taiat(box, decupaj):
                    return e["lbl"]
    return None


def suprapune(cam, box, refresh=False, pierdute=False):
    """Centrul box-ului cade intr-o parcare cunoscuta (largita 20%)? -> eticheta ei.
    Folosit de detectie/confirmare ca sa nu re-raporteze obiectul parcat.

    pierdute=True: si parcarile pierdute din vedere (amurg, IR), daca e acelasi chenar: masina
    zarita iar pe locul ei e cea de dinainte, nu o aparitie. Confirmarea de intrus NU le cere.

    refresh=True: potrivirea e si DOVADA ca obiectul e tot acolo — ii improspatam
    `last`. Fara asta, prezenta depindea doar de track-ul din urmarire: la prima
    parcare reala (2026-09-10, 11:18) track-ul a murit pe masina nemiscata,
    registrul a expirat "pierdut din vedere" si s-a re-deschis dupa un minut —
    desi detectia O VEDEA continuu (suprimare activa, 0 evenimente)."""
    cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
    with _lock:
        _load()
        for e in _reg.get(cam, {}).values():
            ex, ey, ew, eh = e["box"]
            mx, my = ew * 0.2, eh * 0.2
            if ex - mx <= cx <= ex + ew + mx and ey - my <= cy <= ey + eh + my:
                if refresh:
                    e["last"] = time.time()
                return e["lbl"]
        if pierdute:
            for e in _pierdute.get(cam, {}).values():
                if _iou(e["box"], box) >= ADOPT_IOU:
                    return e["lbl"]
    return None


# Vehiculul parcat pe care urmarirea nu-l tine destul ca sa intre in registru. Noaptea, pe IR sau in
# ceata, detectorul il vede doar din cand in cand: niciun track nu ajunge la STATIONAR_MIN, deci
# fiecare revedere era o „aparitie noua” (27/28 dec 2026: 275 de anunturi pentru o singura masina, la
# ~30 s unul de altul). Aici se tin minte locurile ANUNTATE: acelasi chenar, anuntat de REPET_N ori in
# cel putin STATIONAR_MIN secunde, cu pauze sub REPET_PAUZA, e un lucru care sta pe loc.
# Pragul de suprapunere e mult mai strict decat ADOPT_IOU: pe o strada, masinile care trec nu lasa
# de mai multe ori acelasi chenar (probat pe ~5.700 de detectii: niciuna oprita pe camerele de strada).
# Tace doar anuntul de detectie; confirmarea de intrus si registrul de parcare NU se uita aici.
REPET_IOU = 0.70
REPET_PAUZA = 600
REPET_N = 3
_repetate = {}         # cam -> [{box, t0, last, n}]


def _repetat(cam, box, now):
    """Locul anuntat care se potriveste cel mai bine (sub _lock), dupa ce le uita pe cele vechi."""
    locuri = _repetate.setdefault(cam, [])
    locuri[:] = [q for q in locuri if now - q["last"] <= REPET_PAUZA]
    q = max(locuri, key=lambda q: _iou(q["box"], box), default=None)
    return q if q and _iou(q["box"], box) >= REPET_IOU else None


def loc_repetat(cam, box, now=None):
    """Vehiculul asta a fost deja anuntat de mai multe ori exact aici? Revederea il tine in minte."""
    now = now or time.time()
    with _lock:
        q = _repetat(cam, box, now)
        if not q or q["n"] < REPET_N or now - q["t0"] < STATIONAR_MIN:
            return False
        q["last"] = now          # chenarul NU se muta dupa el: un vehicul care pleaca incet se anunta
        return True


def anuntat(cam, box, now=None):
    """Un vehicul tocmai a fost anuntat aici (detect, la emiterea evenimentului)."""
    if not box:
        return
    now = now or time.time()
    with _lock:
        q = _repetat(cam, box, now)
        if q:
            q.update(n=q["n"] + 1, last=now, box=list(box))
        else:
            _repetate[cam].append({"box": list(box), "t0": now, "last": now, "n": 1})


def snapshot():
    """{cam: [{lbl, box, minute}]} — pentru overlay si /detect/state."""
    now = time.time()
    with _lock:
        _load()
        return {cam: [{"lbl": e["lbl"], "box": e["box"],
                       "minute": round((now - e["t0"]) / 60)}
                      for e in entries.values()]
                for cam, entries in _reg.items() if entries}
