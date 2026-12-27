#!/usr/bin/env python3
"""Explicatia unei alerte: de ce a pornit sau a fost oprita, pe ce canale a plecat, ce a facut verdictul.

Pasii se consemneaza cand se petrec (tabelul `alerta_pasi`), pentru ca nu se pot reface mai tarziu:
regulile, modul si pauzele se schimba. Trei feluri de pasi: „regula” (a pornit / oprita si de ce),
„ai” (confirmarea unei alarme de perimetru) si „canal” (push, telegram, email, serviciu, webhook).
Motivul se tine ca un COD, tradus la citire. Textul erorilor nu se pastreaza: adresele din el contin
jetoane (Telegram). Scrierea e pe un fir separat si nu opreste niciodata alerta; un pas neconsemnat
lipseste din explicatie, iar interfata spune cand nu are nimic consemnat.
"""
import json
import os
import time

import db
import logare
import lucratori
from i18n import t

KEEP_DAYS = 30
CURATARE = 3600
SCHEMA = """
CREATE TABLE IF NOT EXISTS alerta_pasi (
    seq    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    eid    TEXT   NOT NULL,
    ts     DOUBLE PRECISION NOT NULL,
    fel    TEXT   NOT NULL,
    nume   TEXT   NOT NULL DEFAULT '',
    stare  TEXT   NOT NULL,
    cod    TEXT   NOT NULL DEFAULT '',
    date   TEXT   NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ap_eid ON alerta_pasi(eid);
CREATE INDEX IF NOT EXISTS ap_ts  ON alerta_pasi(ts);
"""
MIGRARI = {}
_gata = False
_curatat = 0.0
_coada = lucratori.Coada("explicatie", fire=1, maxim=2000)


def _init():
    global _gata
    if not _gata:
        db.aplica("explicatie", SCHEMA, MIGRARI)
        _gata = True


def reset():
    """Pentru teste."""
    global _gata, _curatat
    _gata, _curatat = False, 0.0


def noteaza(eid, fel, nume, stare, cod="", **date):
    """Un pas al evenimentului `eid`. Nu blocheaza si nu arunca; fara eid nu face nimic."""
    if eid:
        _coada.pune(_scrie, str(eid), time.time(), fel, str(nume or "")[:60], stare, cod, date)


def _scrie(eid, ts, fel, nume, stare, cod, date):
    global _curatat
    _init()
    with db.conn() as c:
        c.execute("INSERT INTO alerta_pasi (eid, ts, fel, nume, stare, cod, date) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                  (eid, ts, fel, nume, stare, cod, json.dumps(date, ensure_ascii=False)))
        if time.time() - _curatat >= CURATARE:
            _curatat = time.time()
            c.execute("DELETE FROM alerta_pasi WHERE ts < %s", (time.time() - KEEP_DAYS * 86400,))


def motiv_eroare(e):
    """Eroarea unui canal, fara textul ei (contine adresa, deci si jetonul)."""
    cod = getattr(getattr(e, "response", None), "status_code", None)
    return f"HTTP {cod}" if cod else type(e).__name__


def pasi(eid):
    _init()
    with db.conn() as c:
        r = c.execute("SELECT ts, fel, nume, stare, cod, date FROM alerta_pasi WHERE eid = %s ORDER BY seq",
                      (str(eid),)).fetchall()
    return [{"ts": ts, "fel": fel, "nume": nume, "stare": stare, "cod": cod, **json.loads(date)}
            for ts, fel, nume, stare, cod, date in r]


# ---- textele ----
def _mod(m):
    return {"acasa": t("Acasă"), "plecat": t("Plecat"), "noapte": t("Noapte")}.get(m, m or "?")


def _motiv(p):
    """Codul unui pas -> propozitie in limba cererii ("" = fara motiv)."""
    cod = p.get("cod")
    if cod == "pauza":
        return t("în pauza dintre două alerte ({n} s)", n=p.get("n"))
    if cod == "mod":
        return t("regula nu e activă în modul {mod}", mod=_mod(p.get("mod")))
    if cod == "eroare":
        return p.get("eroare") or t("eroare")
    if cod == "serviciu":
        return t("oprită de serviciul de alerte: {motiv}", motiv=p.get("motiv") or "?")
    if cod == "cunoscut":
        return t("persoană cunoscută: {nume}", nume=p.get("cine"))
    return {
        "zi": t("în afara zilelor regulii"),
        "ora": t("în afara orelor regulii"),
        "coada": t("prea multe acțiuni în așteptare"),
        "neconfigurat": t("niciun canal Telegram sau email configurat"),
        "fara_abonati": t("niciun dispozitiv abonat la acest nivel și la această cameră"),
        "episod_deschis": t("aceeași problemă era deja anunțată"),
        "in_curs": t("livrare în curs la serviciu"),
        "partial": t("a ajuns doar pe o parte din canalele serviciului"),
        "oprit_camera": t("confirmarea de intruși e oprită pe această cameră"),
        "doar_noaptea": t("camera confirmă intruși doar noaptea"),
        "ai_eroare": t("verificarea AI nu a răspuns"),
        "nimic": t("AI nu a văzut om sau vehicul"),
        "doar_vehicul": t("AI a văzut doar un vehicul, iar camera anunță doar oameni"),
    }.get(cod, "")


CANALE = {"push": "Notificare push", "telegram": "Telegram", "email": "Email",
          "serviciu": "Serviciul de alerte", "webhook": "Webhook"}


def _canal(nume):
    return {"push": t("Notificare push"), "serviciu": t("Serviciul de alerte")}.get(nume, CANALE.get(nume, nume))


def _rand(p):
    """Un pas consemnat -> {fel, ce, text, stare}; stare: ok / oprit / eroare."""
    stare = {"plecat": "ok", "pornita": "ok", "confirmat": "ok", "esuat": "eroare"}.get(p["stare"], "oprit")
    motiv = _motiv(p)
    if p["fel"] == "canal":
        text = {"ok": t("trimis"), "eroare": t("nu a ajuns"), "oprit": t("nu s-a trimis")}[stare]
        if p["nume"] == "push" and p.get("din"):
            text = t("trimis pe {n} din {din} dispozitive", n=p.get("n"), din=p["din"])
        ce = _canal(p["nume"])
    elif p["fel"] == "regula":
        text, ce = (t("a pornit") if stare == "ok" else t("nu a pornit")), t("Regula „{nume}”", nume=p["nume"])
        if stare == "ok" and p.get("actiuni"):
            motiv = ", ".join(str(a) for a in p["actiuni"])
    else:
        text, ce = (t("confirmată") if stare == "ok" else t("alarmă oprită")), t("Verificarea AI")
    return {"fel": p["fel"], "ce": ce, "text": f"{text}: {motiv}" if motiv else text, "stare": stare}


def _conditie(e):
    if e.get("tip") == "regula":
        return t("Regula „{nume}” a pornit: {context}", nume=e.get("regula"), context=e.get("context") or "")
    if e.get("tip") == "intrus":
        pct = f" ({round(float(e['incredere']) * 100)}%)" if isinstance(e.get("incredere"), (int, float)) else ""
        return t("Camera a semnalat trecerea la perimetru, iar AI a confirmat pe cadru: {ce}",
                 ce=t(e.get("eticheta_ro") or e.get("eticheta") or "?")) + pct
    return ""


def _gravitate(e):
    import rules
    sev = rules.event_severity(e)
    nume = {"info": t("informativ"), "atentie": t("atenție"), "critic": t("critic")}
    fara = rules.event_severity(e, fara_mod=True)
    if fara != sev:
        return sev, t("{sev}; ar fi fost {fara} dacă nu era modul Acasă", sev=nume[sev], fara=nume[fara])
    return sev, nume[sev]


def _in_filtru(eid):
    """Cate locuri din verdictul acestui incident sunt acum in memoria filtrului."""
    import scena_web
    import scorer_fp
    prefix, ultim = f"tr-{eid}-", {}
    try:
        with open(os.path.join(scena_web.SCENA_DIR, scorer_fp.TRIAJ_FISIER), encoding="utf-8") as f:
            for ln in f:
                if prefix in ln:
                    try:
                        r = json.loads(ln)
                    except ValueError:
                        continue
                    if str(r.get("id", "")).startswith(prefix):
                        ultim[r["id"]] = r
    except FileNotFoundError:
        pass
    return sum(1 for r in ultim.values() if r.get("verdict") in ("ok", "gresit") and r.get("regiune"))


def _verdict(e):
    """[randuri] despre verdict si efectul lui asupra filtrului invatat."""
    import incidents
    st = incidents.stare_bruta(e["id"])
    if not st:
        return []
    fals = st.get("stare") == "fals"
    cine = st.get("cine") or ""
    if cine == "auto":
        return [{"fel": "verdict", "ce": t("Verdict"), "text": t("închis automat"), "stare": "ok"}]
    din_telegram = cine.startswith(incidents._DIN_VERDICT)
    if din_telegram:
        cine = cine[len(incidents._DIN_VERDICT):]
    text = (t("alarmă falsă, de {cine}", cine=cine or "?") if fals else t("confirmat, de {cine}", cine=cine or "?"))
    out = [{"fel": "verdict", "ce": t("Verdict"), "text": text, "stare": "ok"}]
    if e.get("tip") not in incidents.INVATA_TIPURI:
        return out
    if st.get("propunere"):
        efect, stare = t("verdictul așteaptă aprobarea administratorului; filtrul nu s-a schimbat"), "oprit"
    elif st.get("respins_de"):
        efect, stare = t("respins de administrator; filtrul nu s-a schimbat"), "oprit"
    elif din_telegram:
        efect, stare = t("verdict dat pe Telegram, pe poza detecției"), "ok"
    elif incidents.in_coada(e["id"]):
        efect, stare = t("se aplică acum"), "oprit"
    else:
        n = _in_filtru(e["id"])
        efect, stare = ((t("locuri reținute de filtru: {n}", n=n), "ok") if n else
                        (t("locul din cadru nu e cunoscut; filtrul nu s-a schimbat"), "oprit"))
    return out + [{"fel": "filtru", "ce": t("Filtrul învățat"), "text": efect, "stare": stare}]


def explica(e):
    """Istoricul scurt al evenimentului `e` (din jurnal): {randuri: [{fel, ce, text, stare}], nota}."""
    sev, grav = _gravitate(e)
    r = []
    cond = _conditie(e)
    if cond:
        r.append({"fel": "conditie", "ce": t("De ce"), "text": cond, "stare": ""})
    r.append({"fel": "mod", "ce": t("Modul atunci"), "text": _mod(e["mod"]) if e.get("mod") else t("necunoscut"), "stare": ""})
    r.append({"fel": "gravitate", "ce": t("Gravitate"), "text": grav, "stare": ""})
    if e.get("tip") == "cadere" and e.get("confirmare"):
        r.append({"fel": "ai", "ce": t("Verificarea AI"), "stare": "ok" if e["confirmare"] == "confirmata" else "oprit",
                  "text": {"confirmata": t("confirmată"), "indisponibila": t("nu a fost disponibilă"),
                           "dezactivata": t("era dezactivată")}.get(e["confirmare"], str(e["confirmare"]))})
    # o regula declansata e alt eveniment decat cel care a pornit-o: canalele stau la acela
    consemnate = pasi(e["id"]) + (pasi(e["declansat_de"]) if e.get("tip") == "regula" and e.get("declansat_de") else [])
    r += [_rand(p) for p in sorted(consemnate, key=lambda p: ("ai", "regula", "canal").index(p["fel"]))]
    nota = ""
    if not any(p["fel"] == "canal" for p in consemnate):
        nota = (t("Evenimentele informative nu trimit singure notificări.") if sev == "info" else
                t("Nu e consemnată nicio încercare de trimitere. Istoricul canalelor se ține {n} de zile.", n=KEEP_DAYS))
    if e.get("tip") in ("detectie", "persoana", "persoana_necunoscuta", "numar", "intrus", "episod"):
        nota = (nota + " " + t("Mesajele cu poză ale detecției (Telegram, email) nu sunt urmărite aici.")).strip()
    try:
        r += _verdict(e)
    except Exception as ex:
        logare.info(f"[explicatie] verdict: {type(ex).__name__}")
    return {"randuri": r, "nota": nota}
