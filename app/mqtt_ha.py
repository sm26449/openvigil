#!/usr/bin/env python3
"""Home Assistant prin MQTT: camerele si modul apar singure acolo (MQTT discovery), fara configurare de mana.

Ce vede Home Assistant:
  - un dispozitiv pentru sistem: modul acasa/plecat/noapte (de schimbat sau doar de citit, dupa
    setarea `mqtt_mod_set`) si cate incidente asteapta;
  - un dispozitiv pe camera: om / vehicul / animal (senzori de miscare care se sting singuri dupa
    STINGE secunde) si daca raspunde camera.
Nu trimitem imagini si nici fluxuri: brokerul e citit si de alte aplicatii.

Descrierile (homeassistant/<fel>/<nod>/<id>/config) se trimit retinute; le recalculam la fiecare tura,
deci o camera adaugata, redenumita sau stearsa se vede singura. Ce am publicat e tinut minte in
data/mqtt_ha.json, ca la oprire sau la schimbarea topicului sa stergem tot ce am pus.
Conexiunea e a puntii (mqtt.py); aici doar decidem ce se publica.
"""
import json
import os
import re
import threading
import time

import config as C
import logare
import settings
import stationar
import store
from i18n import t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ROOT, "data", "mqtt_ha.json")
PREFIX = "homeassistant"
NASTERE = f"{PREFIX}/status"          # „online” cand porneste Home Assistant
STINGE = 60
PAS = 60
INCIDENTE_S = 300                     # numaratoarea incidentelor costa ~1 s

ANIMALE = {"dog", "cat", "bird", "chicken", "pigeon", "horse", "sheep", "cow", "bear"}
OM = {"persoana", "persoana_necunoscuta", "episod"}      # evenimente care sunt mereu despre un om
CU_ETICHETA = {"detectie", "obiect", "intrus"}
FELURI = {"om": ("Om", "motion"), "vehicul": ("Vehicul", "motion"), "animal": ("Animal", "motion")}

camere_fn = lambda: []                # pus de server (get_cameras)  # noqa: E731
_trezeste = threading.Event()
_de_la_zero = threading.Event()
_ultim = {}                           # topic -> continutul deja trimis pe conexiunea asta
_aprins = {}                          # topicul senzorului -> cand s-a aprins ultima oara
_incidente = {"la": 0.0, "n": None}
_lock = threading.Lock()


def activ():
    import mqtt
    return bool(mqtt.enabled() and settings.get("mqtt_ha"))


def fel(eveniment, date):
    """„om” / „vehicul” / „animal” sau None pentru un eveniment."""
    if eveniment in OM:
        return "om"
    if eveniment not in CU_ETICHETA:
        return None
    e = (date or {}).get("eticheta")
    return ("om" if e == "person" else "vehicul" if e in stationar.VEHICULE
            else "animal" if e in ANIMALE else None)


def _nod(baza):
    return "openvigil_" + re.sub(r"[^a-zA-Z0-9]+", "_", baza)


def _json(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


def descrieri(baza, camere, schimba_modul):
    """{topic: config} pentru toate entitatile. Fara efecte, ca sa poata fi comparate si testate."""
    import mod
    nod, web = _nod(baza), (settings.get("web_url") or "").strip().rstrip("/")
    comun = {"availability_topic": f"{baza}/stare", "payload_available": "online", "payload_not_available": "offline",
             "origin": {"name": "OpenVigil", "sw_version": str(C.VERSIUNE), "support_url": "https://openvigil.dev"}}
    legatura = {"configuration_url": web} if web.startswith(("http://", "https://")) else {}
    sistem = {"identifiers": [nod], "name": C.NUME, "manufacturer": "OpenVigil", "sw_version": str(C.VERSIUNE), **legatura}
    out = {}

    def pune(tip, oid, cfg, dispozitiv):
        uid = f"{nod}_{oid}"
        out[f"{PREFIX}/{tip}/{nod}/{oid}/config"] = {**comun, **cfg, "unique_id": uid, "device": dispozitiv}

    nume = {k: t(v) for k, v in mod.MOD_RO.items()}
    # sablonul Jinja primeste dictionarele ca JSON: numele traduse nu pot rupe sintaxa
    cfg = {"name": t("Mod"), "icon": "mdi:shield-home", "state_topic": f"{baza}/mod",
           "value_template": "{{ " + json.dumps(nume, ensure_ascii=False) + ".get(value, value) }}"}
    if schimba_modul:
        invers = {v: k for k, v in nume.items()}
        pune("select", "mod", {**cfg, "options": list(nume.values()), "command_topic": f"{baza}/mod/set",
                               "command_template": "{{ " + json.dumps(invers, ensure_ascii=False) + ".get(value, value) }}"}, sistem)
    else:
        pune("sensor", "mod_citire", cfg, sistem)
    pune("sensor", "incidente", {"name": t("Incidente netratate"), "icon": "mdi:bell-alert", "state_class": "measurement",
                                 "state_topic": f"{baza}/ha/incidente"}, sistem)
    for c in camere:
        cid = int(c["id"])
        d = {"identifiers": [f"{nod}_cam{cid}"], "name": c.get("name") or f"cam {cid}", "manufacturer": "OpenVigil",
             "via_device": nod, **({"model": str(c["model"])} if c.get("model") else {}), **legatura}
        for f, (n, clasa) in FELURI.items():
            pune("binary_sensor", f"cam{cid}_{f}", {"name": t(n), "device_class": clasa, "off_delay": STINGE,
                                                    "state_topic": f"{baza}/ha/cam/{cid}/{f}"}, d)
        pune("binary_sensor", f"cam{cid}_conexiune", {"name": t("Conexiune"), "device_class": "connectivity",
                                                      "entity_category": "diagnostic",
                                                      "state_topic": f"{baza}/ha/cam/{cid}/conexiune"}, d)
    return out


def _stari(baza, camere):
    import notify
    cazute = notify._cazute()
    out = {f"{baza}/ha/cam/{c['id']}/conexiune": "OFF" if str(c["id"]) in cazute else "ON" for c in camere}
    if time.time() - _incidente["la"] > INCIDENTE_S:
        import incidents
        _incidente.update(la=time.time(), n=incidents.counts()["noi"])
    out[f"{baza}/ha/incidente"] = str(_incidente["n"])
    return out


def _tine_minte(topicuri):
    store.atomic_write_json(FILE, {"topicuri": sorted(topicuri)}, mode=0o600)


def _publicate():
    return {x for x in (store.load_json(FILE, None) or {}).get("topicuri") or []
            if isinstance(x, str) and x.startswith(PREFIX + "/") and x.endswith("/config")}


def tura():
    """Trimite ce s-a schimbat de la ultima tura. Intoarce cate mesaje au plecat."""
    import mqtt
    if not activ() or not mqtt.state["connected"]:
        return 0
    baza = mqtt._base()
    with _lock:
        if _de_la_zero.is_set():
            _de_la_zero.clear()
            _ultim.clear()
        camere = list(camere_fn() or [])
        cfg = descrieri(baza, camere, bool(settings.get("mqtt_mod_set")))
        vechi = _publicate()
        # intai notam, apoi publicam: o cadere la mijloc nu lasa entitati pe care nu le mai stergem
        if vechi != set(cfg):
            _tine_minte(vechi | set(cfg))
        mesaje = {tp: "" for tp in vechi - set(cfg)}
        noi = {tp for tp in cfg if tp not in _ultim}
        mesaje.update({tp: _json(c) for tp, c in cfg.items()})
        # starea de pornire „nimeni”: ON-ul nu e retinut, deci dupa o repornire HA nu ramane aprins
        # (retrimiterea nu are voie sa stinga un senzor abia aprins)
        recent = time.time() - STINGE
        mesaje.update({c["state_topic"]: "OFF" for tp, c in cfg.items()
                       if tp in noi and "off_delay" in c and _aprins.get(c["state_topic"], 0) < recent})
        mesaje.update(_stari(baza, camere))
        n = 0
        for tp, corp in mesaje.items():
            if _ultim.get(tp) == corp:
                continue
            if not mqtt.publish(tp, corp, retain=True):
                return n
            _ultim[tp] = corp
            n += 1
        for tp in vechi - set(cfg):
            _ultim.pop(tp, None)
        if vechi != set(cfg):
            _tine_minte(cfg)
        return n


def eveniment(tip, cam_id, date):
    """Aprinde senzorul camerei; Home Assistant il stinge singur dupa STINGE secunde."""
    f = fel(tip, date) if cam_id is not None and activ() else None
    # un eveniment livrat tarziu (din spool, dupa o pana) nu inseamna ca e cineva acolo ACUM
    if not f or time.time() - float((date or {}).get("_origine") or time.time()) > STINGE:
        return
    import mqtt
    topic = f"{mqtt._base()}/ha/cam/{cam_id}/{f}"
    _aprins[topic] = time.time()
    mqtt.publish(topic, "ON")


def reia():
    """Conexiune noua sau Home Assistant repornit: trimitem totul din nou. Chemata din firul de retea
    al clientului MQTT, deci fara lacat: tura() poate astepta chiar firul acela."""
    _de_la_zero.set()
    _trezeste.set()


def retrage(publica):
    """Integrarea s-a oprit: stergem descrierile, deci entitatile dispar din Home Assistant.
    `publica(topic, corp, retain=True)` = conexiunea inca deschisa."""
    with _lock:
        topicuri = _publicate()
        info = None
        for tp in topicuri:
            info = publica(tp, "", retain=True)
        _ultim.clear()
        if topicuri:
            _tine_minte([])
    return info


def porneste(camere):
    global camere_fn
    camere_fn = camere

    def bucla():
        while True:
            _trezeste.wait(PAS)
            _trezeste.clear()
            time.sleep(1)                 # abonarile lui HA se fac imediat dupa „online”
            try:
                tura()
            except Exception as e:
                logare.info(f"[mqtt-ha] {str(e)[:100]}")
    threading.Thread(target=bucla, daemon=True, name="mqtt-ha").start()
