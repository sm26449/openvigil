#!/usr/bin/env python3
"""Sanatatea gazdei vazuta din container: erorile de memorie ECC si memoria scoasa din uz, temperaturile
(procesor, discuri NVMe, placa video), starea SMART a discurilor (din raportul scris pe gazda de
scripts/gazda_smart.sh) si varsta ultimei copii de siguranta reusite; alertele de sistem pentru ele.

De ce: un modul de memorie defect a strans ~3 miliarde de erori corectate inainte sa-l observe cineva,
din intamplare (nov 2026). Hardware-ul care cedeaza da semne cu zile sau saptamani inainte — doar ca
nimeni nu se uita. /sys si /proc/meminfo sunt ale gazdei si se vad din container (doar citire);
SMART cere drepturi de root pe dispozitive, deci il citeste gazda si il lasa intr-un fisier in data/.

Totul e pur si testabil cu radacini false (`sys_root`, `proc_root`); `verifica` decide ce se anunta,
`verifica_si_anunta` o leaga de starea pe disc si de escaladare.
"""
import glob
import json
import os
import shutil
import subprocess
import time

import logare
from i18n import t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
STARE_FILE = os.path.join(DATA, "gazda_stare.json")
SMART_FILE = os.path.join(DATA, "gazda_smart.json")

# praguri implicite cand senzorul nu-si spune pragul critic (°C)
PRAG_TEMP = {"cpu": 90, "nvme": 70, "gpu": 87, "disc": 55}
PRAG_TEMP_MARJA = 5            # sub pragul critic al senzorului: avertizam inainte, nu la oprire
VERIFICARI_LA_RAND = 3         # temperatura peste prag 3 verificari la rand (una la 5 min) = episod
INTERVAL_MIN = 5               # cat de des cheama notify verificarea
MEMORIE_PAS_KB = 1024          # memoria scoasa din uz: anuntam cresterea de la 1 MB in sus...
MEMORIE_INTERVAL_S = 24 * 3600  # ...cel mult o data pe zi cat continua sa creasca
CE_PE_ZI = 100_000             # erori corectate pe 24 h peste care anuntam (cateva izolate sunt normale)
SMART_VECHI_S = 6 * 3600       # raportul SMART mai vechi = gazda nu-l mai scrie
BACKUP_VECHI_S = 36 * 3600     # ultima copie buna mai veche = copia de noapte nu mai merge


def _citeste(cale, implicit=None):
    try:
        with open(cale) as f:
            return f.read().strip()
    except OSError:
        return implicit


def ecc(sys_root="/sys"):
    """{ce, ue, module:[{eticheta, ce, ue}]} din EDAC, sau None (fara ECC / fara driver EDAC)."""
    mcs = sorted(glob.glob(os.path.join(sys_root, "devices/system/edac/mc/mc[0-9]*")))
    if not mcs:
        return None
    out = {"ce": 0, "ue": 0, "module": []}
    for mc in mcs:
        out["ce"] += int(_citeste(os.path.join(mc, "ce_count"), "0") or 0)
        out["ue"] += int(_citeste(os.path.join(mc, "ue_count"), "0") or 0)
        for d in sorted(glob.glob(os.path.join(mc, "dimm*")) + glob.glob(os.path.join(mc, "rank*"))):
            ce = int(_citeste(os.path.join(d, "dimm_ce_count"), "0") or 0)
            ue = int(_citeste(os.path.join(d, "dimm_ue_count"), "0") or 0)
            if ce or ue:
                out["module"].append({"eticheta": _citeste(os.path.join(d, "dimm_label"), os.path.basename(d)),
                                      "ce": ce, "ue": ue})
    return out


def memorie_scoasa_kb(proc_root="/proc"):
    """`HardwareCorrupted` din /proc/meminfo: memoria pe care nucleul a scos-o din uz din cauza
    erorilor hardware (kB), sau None."""
    try:
        with open(os.path.join(proc_root, "meminfo")) as f:
            for ln in f:
                if ln.startswith("HardwareCorrupted:"):
                    return int(ln.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def _fel(nume):
    return {"coretemp": "cpu", "k10temp": "cpu", "zenpower": "cpu", "nvme": "nvme",
            "drivetemp": "disc"}.get(nume)


def temperaturi(sys_root="/sys"):
    """[{senzor, fel, c, prag}] — cel mai cald punct al fiecarui senzor hwmon cunoscut (°C)."""
    out = []
    for h in sorted(glob.glob(os.path.join(sys_root, "class/hwmon/hwmon*"))):
        nume = _citeste(os.path.join(h, "name"), "")
        fel = _fel(nume)
        if not fel:
            continue
        valori, praguri = [], []
        for f in glob.glob(os.path.join(h, "temp*_input")):
            v = _citeste(f)
            if v and v.lstrip("-").isdigit():
                valori.append(int(v) / 1000)
            c = _citeste(f.replace("_input", "_crit"))
            if c and c.isdigit() and int(c) > 0:
                praguri.append(int(c) / 1000)
        if not valori:
            continue
        prag = (min(praguri) - PRAG_TEMP_MARJA) if praguri else PRAG_TEMP[fel]
        out.append({"senzor": f"{nume}-{os.path.basename(h)}", "fel": fel,
                    "c": round(max(valori), 1), "prag": round(prag, 1)})
    return out


def temperatura_gpu():
    """[{senzor, fel, c, prag, mem_mb, mem_total_mb}] pentru placile NVIDIA (nvidia-smi), sau [].
    Memoria vine tot de aici: `torch` in procesul web ar deschide un context CUDA doar ca s-o citeasca."""
    if not shutil.which("nvidia-smi"):
        return []
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=index,temperature.gpu,memory.used,memory.total",
                            "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = []
    for ln in r.stdout.splitlines():
        try:
            idx, c, mem, tot = (x.strip() for x in ln.split(","))
            out.append({"senzor": f"gpu{idx}", "fel": "gpu", "c": float(c), "prag": PRAG_TEMP["gpu"],
                        "mem_mb": int(mem), "mem_total_mb": int(tot)})
        except ValueError:
            continue
    return out


def smart(cale=SMART_FILE, acum=None):
    """Raportul SMART scris de gazda ({la, discuri:[{disc, ok, realocate, in_asteptare,
    necorectabile, temp}]}), cu `vechi` daca nu s-a mai scris de SMART_VECHI_S; None daca lipseste."""
    try:
        with open(cale) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    acum = time.time() if acum is None else acum
    d["vechi"] = acum - float(d.get("la") or 0) > SMART_VECHI_S
    return d


def stare(sys_root="/sys", proc_root="/proc", smart_cale=SMART_FILE, cu_gpu=True):
    """Instantaneul sanatatii gazdei (pentru Centrul de sanatate si pentru `verifica`)."""
    return {"ecc": ecc(sys_root), "memorie_scoasa_kb": memorie_scoasa_kb(proc_root),
            "temperaturi": temperaturi(sys_root) + (temperatura_gpu() if cu_gpu else []),
            "smart": smart(smart_cale), "la": time.time()}


def stare_copie(acum, ok_la, dir_ok, fara_de_la):
    """Pur: ok | veche | fara_copie | prima_neprogramata | director_indisponibil. `fara_de_la` = de
    cand stim ca nu exista nicio copie (o instalare noua are timp pana la prima ei noapte)."""
    if not dir_ok:
        return "director_indisponibil"
    if ok_la:
        return "veche" if acum - ok_la > BACKUP_VECHI_S else "ok"
    return "fara_copie" if fara_de_la and acum - fara_de_la > BACKUP_VECHI_S else "prima_neprogramata"


def verifica(s, ant, acum, backup_ok_la=None, dir_ok=None):
    """Pur: din instantaneul `s` si starea anterioara `ant` (dict, se modifica) -> lista de alerte
    [{cheie, text, critic, episod?, rezolvat?}]. Hardware-ul nu se „repara singur”: memoria si SMART
    se anunta la fiecare inrautatire (cel mult o data pe zi cat continua), temperaturile au episod."""
    alerte = []
    # --- memorie ---
    e = s.get("ecc") or {}
    if e:
        if e.get("ue", 0) > ant.get("ue", 0):
            alerte.append({"cheie": "ecc-ue", "critic": True, "text": t(
                "🛑 Erori de memorie NECORECTABILE pe gazdă ({n}). Datele din memorie pot fi stricate: oprește mașina și înlocuiește modulul {modul}.",
                n=e["ue"], modul=_modul_rau(e))})
        ant["ue"] = e.get("ue", 0)
        mostre = [m for m in ant.get("ce_mostre", []) if acum - m[0] <= MEMORIE_INTERVAL_S]
        if mostre and e["ce"] < mostre[-1][1]:
            mostre = []                      # contorul s-a resetat (repornire, driver): o luam de la capat
        mostre.append([acum, e["ce"]])
        ant["ce_mostre"] = mostre[-48:]
        delta = e["ce"] - mostre[0][1]
        if delta >= CE_PE_ZI and acum - ant.get("ce_anuntat", 0) >= MEMORIE_INTERVAL_S:
            ant["ce_anuntat"] = acum
            alerte.append({"cheie": "ecc-ce", "critic": False, "text": t(
                "⚠️ Memoria gazdei a corectat {n} erori în ultimele {durata} pe modulul {modul}: modulul se strică. Copiile de siguranță să fie în afara mașinii; planifică înlocuirea.",
                n=f"{delta:,}".replace(",", "."), modul=_modul_rau(e), durata=_durata(acum - mostre[0][0]))})
    kb = s.get("memorie_scoasa_kb")
    if kb is not None:
        anuntat = ant.get("mem_anuntat_kb", 0)
        if kb >= anuntat + MEMORIE_PAS_KB and acum - ant.get("mem_anuntat_la", 0) >= MEMORIE_INTERVAL_S:
            alerte.append({"cheie": "memorie-scoasa", "critic": False, "text": t(
                "⚠️ Nucleul a scos din uz {mb} MB de memorie defectă (era {ant} MB la anunțul anterior). Modulul se strică tot mai repede.",
                mb=round(kb / 1024), ant=round(anuntat / 1024))})
            ant["mem_anuntat_kb"], ant["mem_anuntat_la"] = kb, acum
    # --- temperaturi: episod pe senzor, cu verificari la rand ---
    peste = ant.setdefault("temp", {})
    for tmp in s.get("temperaturi") or []:
        st = peste.setdefault(tmp["senzor"], {"peste": 0, "sub": 0, "deschis": False})
        if tmp["c"] >= tmp["prag"]:
            st["peste"], st["sub"] = st["peste"] + 1, 0
            if not st["deschis"] and st["peste"] >= VERIFICARI_LA_RAND:
                st["deschis"] = True
                alerte.append({"cheie": f"temp-{tmp['senzor']}", "episod": f"temp-{tmp['senzor']}", "critic": False,
                               "text": t("🌡️ {senzor} e la {c} °C (prag {prag} °C) de {n} minute: verifică ventilația și praful.",
                                         senzor=_nume_senzor(tmp), c=round(tmp["c"]), prag=round(tmp["prag"]), n=VERIFICARI_LA_RAND * INTERVAL_MIN)})
        elif tmp["c"] < tmp["prag"] - PRAG_TEMP_MARJA:
            st["sub"], st["peste"] = st["sub"] + 1, 0
            if st["deschis"] and st["sub"] >= VERIFICARI_LA_RAND:
                st["deschis"] = False
                alerte.append({"cheie": f"temp-{tmp['senzor']}", "episod": f"temp-{tmp['senzor']}", "rezolvat": True,
                               "critic": False, "text": t("✅ {senzor} a revenit la {c} °C.", senzor=_nume_senzor(tmp), c=round(tmp["c"]))})
    # --- SMART: fiecare inrautatire a unui disc ---
    sm = s.get("smart") or {}
    vazut = ant.setdefault("smart", {})
    for d in sm.get("discuri") or []:
        disc = d.get("disc", "?")
        v = vazut.get(disc, {})
        rau = []
        if d.get("ok") is False and v.get("ok") is not False:
            rau.append(t("testul de sănătate SMART a EȘUAT"))
        for camp, nume in (("realocate", t("sectoare realocate")), ("in_asteptare", t("sectoare în așteptare")),
                           ("necorectabile", t("sectoare necorectabile"))):
            n = d.get(camp)
            if isinstance(n, int) and n > (v.get(camp) or 0):
                rau.append(f"{nume}: {v.get(camp) or 0} → {n}")
        if rau:
            alerte.append({"cheie": f"smart-{disc}", "critic": d.get("ok") is False, "text": t(
                "💽 Discul {disc} dă semne de defecțiune: {ce}. Verifică copiile de siguranță și pregătește înlocuirea.",
                disc=disc + (f" ({d['model']})" if d.get("model") else ""), ce="; ".join(rau))})
        vazut[disc] = {k: d.get(k) for k in ("ok", "realocate", "in_asteptare", "necorectabile")}
    # --- copia de noapte --- (dir_ok None = apelantul nu a verificat directorul)
    if backup_ok_la or dir_ok is not None:
        if backup_ok_la:
            ant.pop("fara_copie_de_la", None)
        elif dir_ok:
            ant.setdefault("fara_copie_de_la", acum)
        # un disc care se monteaza greu dupa pornire nu e inca o problema: a doua verificare la rand
        ant["dir_copii_lipsa"] = 0 if dir_ok is not False else ant.get("dir_copii_lipsa", 0) + 1
        stare = stare_copie(acum, backup_ok_la, dir_ok is not False, ant.get("fara_copie_de_la"))
        if stare == "director_indisponibil" and ant["dir_copii_lipsa"] < VERIFICARI_LA_RAND:
            return alerte
        vechi = stare in ("veche", "fara_copie", "director_indisponibil")
        if vechi and not ant.get("backup_vechi"):
            alerte.append({"cheie": "backup-vechi", "episod": "backup-vechi", "critic": False, "text":
                t("⚠️ Ultima copie de siguranță reușită e de acum {h} ore: copia de noapte nu mai merge. Vezi Setări → Unelte.",
                  h=round((acum - backup_ok_la) / 3600)) if stare == "veche" else
                t("⚠️ Directorul copiilor de siguranță nu e disponibil: copia de noapte nu are unde scrie. Verifică discul și Setări → Unelte.")
                if stare == "director_indisponibil" else
                t("⚠️ Nu există nicio copie de siguranță, deși termenul primei copii a trecut. Vezi Setări → Unelte.")})
        elif not vechi and ant.get("backup_vechi"):
            alerte.append({"cheie": "backup-vechi", "episod": "backup-vechi", "rezolvat": True, "critic": False,
                           "text": t("✅ Copia de siguranță merge din nou.")})
        ant["backup_vechi"] = vechi
    return alerte


def _durata(s):
    s = max(60, int(s))
    return t("{h} ore", h=round(s / 3600)) if s >= 2 * 3600 else t("{m} minute", m=round(s / 60))


def _modul_rau(e):
    m = max(e.get("module") or [{}], key=lambda x: (x.get("ue", 0), x.get("ce", 0)))
    return m.get("eticheta") or "?"


def _nume_senzor(tmp):
    return {"cpu": t("Procesorul"), "nvme": t("Discul NVMe"), "gpu": t("Placa video"),
            "disc": t("Discul")}.get(tmp["fel"], tmp["senzor"])


_ultima = {"la": 0.0, "v": None}


def stare_memorata(ttl=60):
    """`stare()` refolosita un minut (Centrul de sanatate o cere la cateva secunde; nvidia-smi costa)."""
    if time.time() - _ultima["la"] > ttl or _ultima["v"] is None:
        _ultima.update(la=time.time(), v=stare())
    return _ultima["v"]


def ultima_copie_la():
    """Momentul celei mai noi copii locale (din lista de pe disc, ca interfata: starea copiei isi
    pierde `ultima` dupa un esec, iar o alerta „copia e veche” tocmai atunci trebuie sa mearga)."""
    try:
        import backup_nocturn
        copii = backup_nocturn.lista()
        return time.mktime(time.strptime(copii[0]["creat"], "%Y%m%d-%H%M%S")) if copii else None
    except Exception:
        return None


def director_copii_ok():
    """Directorul configurat al copiilor exista si se poate scrie? Cel implicit (gol in setari) se
    creeaza la prima copie, deci lipsa lui nu e o problema."""
    import backup_nocturn
    import settings
    d = backup_nocturn.backup_dir()
    if not os.path.isdir(d):
        return not (settings.get("backup_dir") or "").strip()
    return os.access(d, os.W_OK)


def stare_copie_acum():
    """Starea copiei pentru /metrics, cu acelasi termen ca alertele."""
    import store
    ant = store.load_json(STARE_FILE, {}) or {}
    return stare_copie(time.time(), ultima_copie_la(), director_copii_ok(), ant.get("fara_copie_de_la"))


def verifica_si_anunta():
    """Din veghea `notify`: instantaneul, comparat cu starea de pe disc, apoi alertele."""
    import store
    s = stare_memorata(ttl=0)
    ant = store.load_json(STARE_FILE, {}) or {}
    ok_la = ultima_copie_la()
    alerte = verifica(s, ant, time.time(), ok_la, dir_ok=director_copii_ok())
    store.atomic_write_json(STARE_FILE, ant)
    if not alerte:
        return alerte
    import escaladare
    for a in alerte:
        logare.info(f"[gazda] {a['cheie']}: {a['text'][:100]}")
        tip = "nvr_backup_esuat" if a["cheie"] == "backup-vechi" else "nvr_gazda"
        escaladare.alerta(tip, a["text"], episod=a.get("episod"), rezolvat=a.get("rezolvat", False),
                          revenire=("nvr_backup_esuat" if tip == "nvr_backup_esuat" else "nvr_gazda_ok")
                          if a.get("episod") else None, key=f"gazda-{a['cheie']}")
    return alerte
