#!/usr/bin/env python3
"""Metricile OpenVigil in formatul text Prometheus (`GET /metrics`), pentru un Prometheus/Grafana extern:
camere (online, inregistreaza, varsta ultimului segment), urmarire (tura, cititoare lente / fara cadre),
modele AI (apeluri, latenta), VRAM, gazda (procesor, memorie, disc, ECC, temperaturi, SMART), copia.

De ce: Centrul de sanatate arata ACUM; „de cand e tura de urmarire lenta?”, „cat de repede se umple
discul?” si „de cand a crescut memoria lui ai?” cer istoric. Endpoint-ul e oprit pana se genereaza
jetonul lui (Setari → Integrari), separat de jetonul de comenzi: cine citeste metrici nu poate porni sirena.

`text(d)` e pur (dictionarul colectat -> text); `colecteaza()` aduna datele din procesul web.
"""
import math
import time

PREFIX = "openvigil_"

# (nume, tip, ajutor) — ordinea din iesire; fiecare metrica apare o singura data cu HELP/TYPE
DEFINITII = [
    ("info", "gauge", "Versiunea care ruleaza (valoarea e mereu 1)."),
    ("up_seconds", "gauge", "De cat timp ruleaza gazda (secunde)."),
    ("cpu_percent", "gauge", "Incarcarea procesorului gazdei (%)."),
    ("load1", "gauge", "Incarcarea medie pe 1 minut a gazdei."),
    ("cpu_cores", "gauge", "Nucleele logice ale gazdei."),
    ("memory_used_bytes", "gauge", "Memoria folosita pe gazda."),
    ("memory_total_bytes", "gauge", "Memoria totala a gazdei."),
    ("disk_free_bytes", "gauge", "Spatiul liber pe discul inregistrarilor."),
    ("disk_total_bytes", "gauge", "Marimea discului inregistrarilor."),
    ("recordings_bytes", "gauge", "Cat ocupa inregistrarile."),
    ("recording_blocked", "gauge", "1 daca inregistrarea e blocata (volum, permisiuni, cheie)."),
    ("camera_online", "gauge", "1 = camera raspunde, 0 = nu raspunde (dupa veghea camerelor)."),
    ("camera_recording", "gauge", "1 = camera are un segment proaspat."),
    ("camera_segment_age_seconds", "gauge", "Varsta ultimului segment scris."),
    ("camera_no_frames", "gauge", "1 = cititorul AI al camerei nu primeste cadre."),
    ("camera_reader_slow", "gauge", "1 = cititorul AI al camerei citeste mai incet decat fluxul."),
    ("tracking_turn_seconds", "gauge", "Cat dureaza o tura de urmarire (toate camerele)."),
    ("tracking_tracks", "gauge", "Obiectele urmarite acum."),
    ("ai_emit_queue", "gauge", "Evenimentele AI care asteapta sa ajunga la web."),
    ("journal_pending_events", "gauge", "Evenimentele procesate care asteapta baza de date."),
    ("journal_pending_oldest_seconds", "gauge", "Varsta celui mai vechi eveniment in asteptare."),
    ("ai_up", "gauge", "1 daca serviciul ai raspunde."),
    ("model_calls_total", "counter", "Apelurile unui model de la pornirea lui ai."),
    ("model_calls_per_minute", "gauge", "Apelurile unui model pe minut (ultimele 5 minute)."),
    ("model_latency_seconds", "gauge", "Durata medie a unui apel."),
    ("gpu_memory_used_bytes", "gauge", "Memoria placii video folosita (toata placa, nvidia-smi)."),
    ("gpu_memory_total_bytes", "gauge", "Memoria placii video."),
    ("video_gpu", "gauge", "1 = codarea video foloseste placa, 0 = a cazut pe procesor."),
    ("host_ecc_corrected_total", "counter", "Erorile de memorie corectate (EDAC; se reseteaza la repornire)."),
    ("host_ecc_uncorrected_total", "counter", "Erorile de memorie necorectabile (EDAC)."),
    ("host_memory_retired_bytes", "gauge", "Memoria scoasa din uz de nucleu (HardwareCorrupted)."),
    ("host_temperature_celsius", "gauge", "Cel mai cald punct al unui senzor."),
    ("host_temperature_threshold_celsius", "gauge", "Pragul de alerta al senzorului."),
    ("host_disk_smart_ok", "gauge", "1 = testul de sanatate SMART trece."),
    ("host_disk_reallocated", "gauge", "Sectoarele realocate ale discului (SMART)."),
    ("host_disk_uncorrectable", "gauge", "Erorile necorectabile ale discului (SMART)."),
    ("host_disk_temperature_celsius", "gauge", "Temperatura discului (SMART)."),
    ("host_smart_report_age_seconds", "gauge", "Varsta raportului SMART scris de gazda."),
    ("backup_last_success_timestamp_seconds", "gauge", "Momentul ultimei copii de siguranta reusite."),
    ("backup_last_size_bytes", "gauge", "Marimea ultimei copii de siguranta."),
    ("backup_running", "gauge", "1 cat ruleaza o copie de siguranta."),
    ("backup_state", "gauge", "1 pe starea copiei: ok, veche, fara_copie (dupa termen), prima_neprogramata, director_indisponibil."),
    ("webhook_pending", "gauge", "Livrari webhook care asteapta in coada."),
    ("scrape_duration_seconds", "gauge", "Cat a durat strangerea metricilor."),
]


def _eticheta(v):
    return str(v).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _numar(v):
    if isinstance(v, bool):
        return "1" if v else "0"
    f = float(v)
    if math.isnan(f):
        return "NaN"
    if math.isinf(f):
        return "+Inf" if f > 0 else "-Inf"
    return repr(int(f)) if f.is_integer() and abs(f) < 2**53 else repr(f)


def text(probe):
    """Pur: {nume: [(etichete dict, valoare), ...]} -> textul Prometheus (format 0.0.4).
    Valorile None se sar (necunoscut != 0); metricile fara probe nu apar deloc."""
    out = []
    for nume, tip, ajutor in DEFINITII:
        randuri = [(e, v) for e, v in probe.get(nume, []) if v is not None]
        if not randuri:
            continue
        out.append(f"# HELP {PREFIX}{nume} {ajutor}")
        out.append(f"# TYPE {PREFIX}{nume} {tip}")
        for e, v in randuri:
            et = ",".join(f'{k}="{_eticheta(x)}"' for k, x in sorted(e.items()))
            out.append(f"{PREFIX}{nume}{{{et}}} {_numar(v)}" if et else f"{PREFIX}{nume} {_numar(v)}")
    return "\n".join(out) + "\n"


def din_stare(sistem, camere, urmarire, metrici_ai, video_gpu, gazda, backup, versiune, acum):
    """Pur: datele deja adunate (formele din /api/system, /api/pulse, gazda.stare; backup = {in_curs,
    ultima_la, octeti})
    -> probele pentru `text`. Separat de colectare ca sa fie testabil fara servicii."""
    p = {}

    def pune(nume, v, **e):
        p.setdefault(nume, []).append((e, v))

    GB = 2**30
    pune("info", 1, version=versiune)
    s = sistem or {}
    if s.get("uptime_h") is not None:
        pune("up_seconds", round(s["uptime_h"] * 3600))
    pune("cpu_percent", s.get("cpu"))
    pune("load1", (s.get("load") or [None])[0])
    pune("cpu_cores", s.get("cores"))
    for k, n in (("ram_used_gb", "memory_used_bytes"), ("ram_total_gb", "memory_total_bytes"),
                 ("disk_free_gb", "disk_free_bytes"), ("disk_total_gb", "disk_total_bytes"),
                 ("rec_gb", "recordings_bytes")):
        if s.get(k) is not None:
            pune(n, round(s[k] * GB))
    if "inregistrari_blocate" in s:
        pune("recording_blocked", bool(s["inregistrari_blocate"]))
    u = urmarire or {}
    fara, lente = {str(c) for c in u.get("fara_cadre") or []}, {str(c) for c in u.get("cititoare_lente") or []}
    for c in camere or []:
        et = {"cam": c["id"], "name": c.get("name") or c["id"]}
        if c.get("online") is not None:
            pune("camera_online", bool(c["online"]), **et)
        pune("camera_recording", bool(c.get("rec")), **et)
        pune("camera_segment_age_seconds", c.get("age"), **et)
        if urmarire:
            pune("camera_no_frames", str(c["id"]) in fara, **et)
            pune("camera_reader_slow", str(c["id"]) in lente, **et)
    if s.get("jurnal_restante"):
        r = s["jurnal_restante"]
        pune("journal_pending_events", r.get("n"))
        if r.get("cel_mai_vechi"):
            pune("journal_pending_oldest_seconds", max(0, round(acum - r["cel_mai_vechi"])))
    pune("ai_up", urmarire is not None)
    if urmarire:
        pune("tracking_turn_seconds", u.get("tura_s"))
        pune("tracking_tracks", u.get("urmarite"))
        pune("ai_emit_queue", u.get("emit_coada"))
    for model, m in sorted((metrici_ai or {}).items()):
        if not isinstance(m, dict) or "apeluri" not in m:
            continue
        pune("model_calls_total", m["apeluri"], model=model)
        pune("model_calls_per_minute", m.get("pe_min"), model=model)
        if m.get("ms_mediu") is not None:
            pune("model_latency_seconds", m["ms_mediu"] / 1000, model=model)
    if video_gpu is not None:
        pune("video_gpu", bool(video_gpu))
    g = gazda or {}
    if g.get("ecc"):
        pune("host_ecc_corrected_total", g["ecc"].get("ce"))
        pune("host_ecc_uncorrected_total", g["ecc"].get("ue"))
    if g.get("memorie_scoasa_kb") is not None:
        pune("host_memory_retired_bytes", g["memorie_scoasa_kb"] * 1024)
    for tmp in g.get("temperaturi") or []:
        if tmp.get("mem_total_mb"):
            pune("gpu_memory_used_bytes", tmp["mem_mb"] * 2**20, gpu=tmp["senzor"])
            pune("gpu_memory_total_bytes", tmp["mem_total_mb"] * 2**20, gpu=tmp["senzor"])
        pune("host_temperature_celsius", tmp["c"], sensor=tmp["senzor"], kind=tmp["fel"])
        pune("host_temperature_threshold_celsius", tmp["prag"], sensor=tmp["senzor"], kind=tmp["fel"])
    sm = g.get("smart") or {}
    for d in sm.get("discuri") or []:
        et = {"disk": d.get("disc"), "model": d.get("model") or ""}
        if d.get("ok") is not None:
            pune("host_disk_smart_ok", bool(d["ok"]), **et)
        pune("host_disk_reallocated", d.get("realocate"), **et)
        pune("host_disk_uncorrectable", d.get("necorectabile"), **et)
        pune("host_disk_temperature_celsius", d.get("temp"), **et)
    if sm.get("la"):
        pune("host_smart_report_age_seconds", round(acum - float(sm["la"])))
    b = backup or {}
    if b.get("ultima_la"):
        pune("backup_last_success_timestamp_seconds", int(b["ultima_la"]))
    pune("backup_last_size_bytes", b.get("octeti"))
    if b:
        pune("backup_running", bool(b.get("in_curs")))
    if b.get("stare"):          # fara copie, momentul de mai sus lipseste: starea spune de ce
        pune("backup_state", 1, stare=b["stare"])
    pune("webhook_pending", b.get("webhook_restante"))
    return p


def colecteaza():
    """Aduna datele din procesul web (aceleasi surse ca /api/system si /api/pulse)."""
    t0 = time.time()
    import ai_client
    import backup_nocturn
    import hooks
    import config as C
    import gazda
    import health
    import notify
    import record
    import server
    from routes_system import urmarire_rezumat

    sistem = health.system_status(record.REC_DIR)
    sistem["inregistrari_blocate"] = record.blocat()
    import jurnal
    sistem["jurnal_restante"] = jurnal.restante()
    camere = []
    for c in server.get_cameras():
        files = record._files(c["id"])
        ultim = files[-1][0] + record.SEGMENT if files else 0
        camere.append({"id": c["id"], "name": c.get("name"),
                       "rec": bool(files) and (t0 - files[-1][0]) < record.SEGMENT * 2,
                       "age": int(t0 - ultim) if ultim else None, "online": notify.stare_cam(c["id"])})
    remote = ai_client.remote()
    h = ai_client.health() if remote else None
    urm = urmarire_rezumat(h)
    if urm is not None:
        urm["urmarite"] = h.get("urmarite")
    copii = backup_nocturn.lista()
    backup = {"in_curs": backup_nocturn.stare().get("in_curs"), "ultima_la": gazda.ultima_copie_la(),
              "octeti": copii[0]["octeti"] if copii else None, "stare": gazda.stare_copie_acum(),
              "webhook_restante": hooks.restante()}
    p = din_stare(sistem, camere, urm, ai_client.metrici() if remote and h else None,
                  server.HW if server.GPU_PREZENT else None, gazda.stare_memorata(), backup, C.VERSIUNE, t0)
    p["scrape_duration_seconds"] = [({}, round(time.time() - t0, 3))]
    return text(p)


def jeton_ok(dat, asteptat):
    """Pur: jetonul primit (antet) corespunde celui din setari? Gol = endpoint oprit."""
    import hmac
    return bool(asteptat) and bool(dat) and hmac.compare_digest(str(dat), str(asteptat))


def jeton_din_cerere(headers):
    auth = headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return headers.get("X-Token") or ""

