#!/usr/bin/env python3
"""Raportul SMART al discurilor gazdei, pentru Centrul de sanatate si alertele OpenVigil (app/gazda.py).

Ruleaza PE GAZDA, ca root (smartctl cere acces la dispozitive), dintr-un timer systemd (o data pe ora),
si scrie un rezumat JSON in directorul de date al instalarii; containerul `web` il citeste de acolo.

  sudo python3 scripts/gazda_smart.py /cale/catre/DATA_DIR/gazda_smart.json [--uid 1000]

Cere `smartctl` (pachetul smartmontools). Fara el, scrie un raport cu `eroare`, ca interfata sa spuna
de ce nu are date. Doar biblioteca standard.
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time


def _json(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def _ata(d, id_):
    for a in (d.get("ata_smart_attributes") or {}).get("table") or []:
        if a.get("id") == id_:
            return (a.get("raw") or {}).get("value")
    return None


def rezumat(d, nume):
    """Pur: iesirea `smartctl -j -H -A -i` -> {disc, model, ok, realocate, in_asteptare, necorectabile, temp}."""
    nvme = d.get("nvme_smart_health_information_log") or {}
    out = {"disc": nume,
           "model": d.get("model_name") or " ".join(x for x in (d.get("scsi_vendor") or d.get("vendor"),
                                                              d.get("scsi_product") or d.get("product")) if x) or None,
           "ok": (d.get("smart_status") or {}).get("passed"),
           "temp": (d.get("temperature") or {}).get("current")}
    if nvme:
        out.update(realocate=None, in_asteptare=None, necorectabile=nvme.get("media_errors"),
                   uzura_pct=nvme.get("percentage_used"))
    elif d.get("ata_smart_attributes"):
        out.update(realocate=_ata(d, 5), in_asteptare=_ata(d, 197), necorectabile=_ata(d, 198))
    else:                                     # SCSI / SAS
        out.update(realocate=d.get("scsi_grown_defect_list"), in_asteptare=None,
                   necorectabile=((d.get("scsi_error_counter_log") or {}).get("read") or {})
                   .get("total_uncorrected_errors"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("iesire")
    ap.add_argument("--uid", type=int, default=1000, help="proprietarul fisierului (utilizatorul containerelor)")
    a = ap.parse_args()
    raport = {"la": time.time(), "discuri": []}
    if not shutil.which("smartctl"):
        raport["eroare"] = "smartctl lipseste (apt install smartmontools)"
    else:
        vazute = set()
        # discurile obisnuite, apoi dispozitivele SCSI generice: in spatele unui controler RAID
        # (ex. LSI SAS2308 in mod IR) discurile fizice apar doar ca /dev/sgN, nu in --scan-open
        candidati = [(d.get("name"), d.get("type")) for d in
                     _json(["smartctl", "--scan-open", "-j"]).get("devices") or []]
        candidati += [(g, "scsi") for g in sorted(glob.glob("/dev/sg[0-9]*"))]
        for nume, tip in candidati:
            if not nume:
                continue
            d = _json(["smartctl", "-j", "-H", "-A", "-i", "-d", tip or "auto", nume])
            serie = d.get("serial_number")
            if (d.get("product") or "").strip().lower() == "logical volume" or (serie and serie in vazute):
                continue                          # volum logic RAID (fara SMART propriu) sau deja vazut
            if d.get("smart_status") is None and not d.get("nvme_smart_health_information_log") \
                    and not d.get("ata_smart_attributes"):
                continue
            if serie:
                vazute.add(serie)
            raport["discuri"].append(rezumat(d, nume))
    tmp = a.iesire + ".tmp"
    with open(tmp, "w") as f:
        json.dump(raport, f, indent=1)
    os.chmod(tmp, 0o644)
    try:
        os.chown(tmp, a.uid, a.uid)
    except OSError:
        pass
    os.replace(tmp, a.iesire)
    print(f"{len(raport['discuri'])} discuri" + (f"; {raport['eroare']}" if raport.get("eroare") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
