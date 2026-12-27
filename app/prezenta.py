#!/usr/bin/env python3
"""Prezenta dupa telefoane: cand toate telefoanele inscrise lipsesc din Wi-Fi, modul trece pe „plecat”.

Fiecare isi inscrie telefonul din „Contul meu”, deschizand aplicatia de pe el, pe Wi-Fi-ul casei
(adresa cererii = telefonul). Nu cere aplicatie, drepturi speciale sau parola routerului.

Cum aflam daca e acasa: un pachet UDP gol spre telefon. Raspunsul retelei spune totul, si peste
routere: „port inchis” = prezent; „gazda nu exista” (ARP fara raspuns) = plecat; tacere = e in
retea, dar doarme (telefoanele adormite raspund la ARP, nu si la pachete). Masurat 2026-12-26.

Plecarea cere ca TOATE sa lipseasca `prezenta_minute`; intoarcerea, cateva citiri la rand ale unuia.
Comutam doar la TRANZITIE (cineva -> nimeni -> cineva): o schimbare facuta de om intre ele ramane.
Fara gateway (reteaua serverului cazuta) nu tragem nicio concluzie. Limita stiuta: daca pica doar
punctul de acces Wi-Fi, telefoanele par plecate, deci anuntam mereu trecerea pe Telegram.

VPN-ul nu e acasa: se inscriu doar adrese din `prezenta_retele` (gol = reteaua serverului).
"""
import errno
import ipaddress
import os
import select
import socket
import struct
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import logare
import settings
import store
from i18n import t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ROOT, "data", "prezenta.json")

PAS = 20                 # secunde intre ture
SONDA_S = 6.0            # cat asteptam raspunsul retelei (ARP-ul renunta dupa ~3 s)
PORT = 33434             # port inchis pe orice telefon
IP_RECVERR = 11          # linux: erorile ICMP „gazda nu exista” ajung la socket
MINUTE_MIN, MINUTE_MAX = 5, 240
INTOARCERE = {"prezent": 2, "tace": 3}   # citiri la rand ca sa credem ca s-a intors cineva
MAX_PE_CONT = 5
PAUZA_SCURTA = 3600      # o lipsa mai scurta de atat e „telefonul a adormit”, nu o plecare

_lock = threading.RLock()
_viu = {}                # id -> {stare, vazut, lipsa_de, aici_n, pauza_max}


# ---- sonda ----
def _verdict(cod):
    if cod == errno.ECONNREFUSED:
        return "prezent"
    if cod in (errno.EHOSTUNREACH, errno.EHOSTDOWN):
        return "absent"
    return "necunoscut"


def sonda(ip, asteapta=SONDA_S):
    """„prezent” | „tace” (in retea, adormit) | „absent” | „necunoscut” (reteaua noastra are o problema)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setblocking(False)
        s.setsockopt(socket.IPPROTO_IP, IP_RECVERR, 1)
        s.connect((ip, PORT))
        gata = time.monotonic() + asteapta
        while time.monotonic() < gata:
            s.send(b"")
            select.select([], [], [s], 0.5)
            cod = s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
            if cod:
                return _verdict(cod)
        return "tace"
    except OSError as e:
        return _verdict(e.errno)
    finally:
        s.close()


def _rute():
    """[(interfata, retea, gateway)] din /proc/net/route."""
    out = []
    try:
        with open("/proc/net/route") as f:
            for ln in f.readlines()[1:]:
                c = ln.split()
                ip = lambda h: socket.inet_ntoa(struct.pack("<L", int(h, 16)))   # noqa: E731
                out.append((c[0], ipaddress.ip_network(f"{ip(c[1])}/{ip(c[7])}", strict=False), ip(c[2])))
    except (OSError, ValueError, IndexError):
        pass
    return out


def gateway():
    return next((g for _i, n, g in _rute() if n.prefixlen == 0 and g != "0.0.0.0"), None)


def retele():
    """Retelele „de acasa”: cele din setari, altfel reteaua in care sta serverul."""
    puse = []
    for r in settings.get("prezenta_retele") or []:
        try:
            puse.append(ipaddress.ip_network(str(r).strip(), strict=False))
        except ValueError:
            continue
    if puse:
        return puse
    rute = _rute()
    iface = next((i for i, n, g in rute if n.prefixlen == 0), None)
    return [n for i, n, g in rute if i == iface and n.prefixlen > 0 and g == "0.0.0.0"]


def acasa(ip):
    """Adresa e in reteaua casei (si nu e routerul, prin care ar putea veni oricine)?"""
    try:
        a = ipaddress.ip_address(ip or "")
    except ValueError:
        return False
    return a.version == 4 and not a.is_loopback and ip != gateway() and any(a in r for r in retele())


# ---- telefoanele inscrise ----
def _load():
    d = store.load_json(FILE, None) or {}
    return {"telefoane": [x for x in d.get("telefoane") or [] if isinstance(x, dict) and x.get("id") and x.get("ip")],
            "cineva": d.get("cineva")}


def _save(d):
    store.atomic_write_json(FILE, d, mode=0o600)


def _valabile(d):
    """Telefoanele conturilor care mai exista."""
    import users
    return [x for x in d["telefoane"] if users.get(x.get("user"))]


def inscrie(user, ip, nume=None, tid=None):
    """Telefonul de la adresa `ip` e al contului `user`. Cu `tid` (telefon deja inscris, care a primit
    alta adresa de la router) doar i se improspateaza adresa. Intoarce telefonul."""
    if not acasa(ip):
        raise ValueError(t("adresa ta ({ip}) nu e în rețeaua casei: conectează telefonul la Wi-Fi, fără VPN; dacă ești deja pe Wi-Fi, administratorul adaugă rețeaua în Setări", ip=ip or "?"))
    with _lock:
        d = _load()
        al_meu = next((x for x in d["telefoane"] if x["id"] == tid and x["user"] == user), None)
        la_ip = next((x for x in d["telefoane"] if x["ip"] == ip and x is not al_meu), None)
        if tid and not al_meu:
            raise ValueError(t("telefonul nu mai e înscris"))
        if la_ip and al_meu:
            d["telefoane"].remove(la_ip)              # adresa a trecut de la un telefon la altul
        elif la_ip:
            if la_ip["user"] != user:
                raise ValueError(t("telefonul de la adresa asta e deja înscris de alt cont"))
            al_meu = la_ip
        if al_meu is None:
            if sum(x["user"] == user for x in d["telefoane"]) >= MAX_PE_CONT:
                raise ValueError(t("ai deja {n} telefoane înscrise", n=MAX_PE_CONT))
            al_meu = {"id": uuid.uuid4().hex[:10], "user": user, "adaugat": time.strftime("%Y-%m-%d %H:%M")}
            d["telefoane"].append(al_meu)
        al_meu["ip"] = ip
        if nume or not al_meu.get("nume"):
            al_meu["nume"] = str(nume or t("telefon")).strip()[:40]
        _save(d)
        _viu.pop(al_meu["id"], None)
    return dict(al_meu)


def scoate(tid, user=None):
    """Scoate telefonul; `user` = doar daca e al lui (None = administratorul)."""
    with _lock:
        d = _load()
        x = next((x for x in d["telefoane"] if x["id"] == tid and user in (None, x["user"])), None)
        if not x:
            return None
        d["telefoane"].remove(x)
        _save(d)
        _viu.pop(tid, None)
    return x


def lista(user=None):
    """Telefoanele (ale contului sau toate) cu starea lor de acum."""
    acum = time.time()
    with _lock:
        out = []
        for x in _valabile(_load()):
            if user is not None and x["user"] != user:
                continue
            v = _viu.get(x["id"]) or {}
            out.append({**x, "stare": v.get("stare"), "vazut": v.get("vazut"),
                        "lipsa_min": int((acum - v["lipsa_de"]) / 60) if v.get("lipsa_de") else None,
                        "pauza_max_min": round((v.get("pauza_max") or 0) / 60)})
    return out


def activa():
    return bool(settings.get("prezenta_activ"))


def minute():
    try:
        return max(MINUTE_MIN, min(MINUTE_MAX, int(settings.get("prezenta_minute") or 15)))
    except (TypeError, ValueError):
        return 15


def nimeni_acasa():
    """Functia e pornita si stim sigur ca toti au plecat (programul saptamanal nu dezarmeaza atunci)."""
    return activa() and _load()["cineva"] is False


# ---- decizia ----
def _noteaza(v, stare, now):
    """Citirea noua a unui telefon in starea lui vie."""
    v["stare"] = stare
    if stare in INTOARCERE:
        if v.get("lipsa_de"):
            pauza = now - v["lipsa_de"]
            if pauza < PAUZA_SCURTA:
                v["pauza_max"] = max(v.get("pauza_max") or 0, pauza)
            v["lipsa_de"] = None
        v["vazut"] = now
        v["aici_n"] = v.get("aici_n", 0) + 1
    elif stare == "absent":
        v["aici_n"] = 0
        v["lipsa_de"] = v.get("lipsa_de") or now
    # „necunoscut”: nicio concluzie, dar nici nu lasam lipsa sa se adune din el
    elif v.get("lipsa_de"):
        v["lipsa_de"] = now


def tick(now=None, citeste=None):
    """O tura: citeste telefoanele, apoi comuta modul la tranzitie. Intoarce modul nou sau None."""
    import mod
    now = time.time() if now is None else now
    with _lock:
        telefoane = _valabile(_load())
    if not telefoane:
        return None
    citiri = (citeste or _citeste)([x["ip"] for x in telefoane])
    with _lock:
        for x in telefoane:
            _noteaza(_viu.setdefault(x["id"], {}), citiri.get(x["ip"], "necunoscut"), now)
        vii = [_viu[x["id"]] for x in telefoane]
        d = _load()
        if not activa():
            if d["cineva"] is not None:
                d["cineva"] = None
                _save(d)
            return None
        aici = any(v["stare"] in INTOARCERE and v.get("aici_n", 0) >= INTOARCERE[v["stare"]] for v in vii)
        plecati = all(v.get("lipsa_de") and now - v["lipsa_de"] >= minute() * 60 for v in vii)
        vechi = d["cineva"]
        nou = True if aici else False if plecati and vechi else vechi
        if nou == vechi:
            return None
        d["cineva"] = nou
        _save(d)
    if nou is False and mod.curent() != "plecat":
        mod.set("plecat", cine="telefoane", sursa="prezenta")
        _anunta(t("🔒 Toate telefoanele au plecat din Wi-Fi de {n} min: modul e acum „Plecat”.", n=minute()))
        return "plecat"
    if nou is True and vechi is False and mod.curent() == "plecat":
        m = mod.la_intoarcere(now)
        mod.set(m, cine="telefoane", sursa="prezenta")
        _anunta(t("🏠 S-a întors cineva acasă: modul e acum „{mod}”.", mod=t(mod.MOD_RO[m])))
        return m
    return None


def _anunta(text):
    try:
        import notify
        notify.send(text)
    except Exception as e:
        logare.info(f"[prezenta] anunt: {str(e)[:80]}")


def _citeste(ips):
    """{ip: citire}. Fara gateway, reteaua serverului e cea cazuta: totul „necunoscut”."""
    g = gateway()
    with ThreadPoolExecutor(max_workers=8, thread_name_prefix="prezenta") as ex:
        poarta = ex.submit(sonda, g) if g else None
        rez = dict(zip(ips, ex.map(sonda, ips)))
        if poarta is None or poarta.result() not in INTOARCERE:
            return {ip: "necunoscut" for ip in ips}
    return rez


def start():
    def bucla():
        while True:
            time.sleep(PAS)
            try:
                tick()
            except Exception as e:
                logare.info(f"[prezenta] {str(e)[:100]}")
    threading.Thread(target=bucla, daemon=True, name="prezenta").start()
