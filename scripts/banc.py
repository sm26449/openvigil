#!/usr/bin/env python3
"""Bancul de proba al urmaririi (logica in app/banc.py). Ruleaza in containerul `web` (prioritate mica
pe procesor; placa video ramane a serviciului ai):

  taie     --cam 14 --de "2026-12-08 14:05:00" --durata 60 --nume poarta-zi-1
           -> DATA_DIR/banc/poarta-zi-1.mp4 + .json (completezi `asteptat` dupa ce vezi clipul)
  lista    clipurile si ce asteapta fiecare
  ruleaza  [--doar NUME ...] [--pas 0.4] [--gpu] [--fire 4] [--salveaza NUME] [--compara NUME]
           -> tabelul pe clipuri + scorul; rularea se pastreaza in DATA_DIR/banc/rezultate/

Exemplu: docker compose exec web venv/bin/python scripts/banc.py ruleaza --compara inainte
"""
import argparse
import json
import os
import sys
import time

AICI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(AICI, "..", "app"), os.path.join(AICI, "..")]
os.environ.setdefault("YOLO_VERBOSE", "False")

import banc  # noqa: E402


def _rezultate_dir():
    d = os.path.join(banc.BANC_DIR, "rezultate")
    os.makedirs(d, exist_ok=True)
    return d


def cmd_taie(a):
    de = time.mktime(time.strptime(a.de, "%Y-%m-%d %H:%M:%S"))
    mp4, meta = banc.taie(a.cam, de, a.durata, a.nume)
    print(f"{mp4}\n{meta}  <- completeaza `asteptat`")


def cmd_lista(a):
    for nume, m in banc.lista():
        print(f"{nume:28} cam{m['cam']:<4} {m.get('inceput', '?')}  {m.get('durata', '?')} s  "
              f"asteptat: {json.dumps(m.get('asteptat'), ensure_ascii=False)}")


def cmd_ruleaza(a):
    try:
        os.nice(10)
    except OSError:
        pass
    import torch
    torch.set_num_threads(a.fire)
    clipuri = [(n, m) for n, m in banc.lista() if not a.doar or n in a.doar]
    if not clipuri:
        sys.exit(f"niciun clip in {banc.BANC_DIR} (vezi `taie`)")
    model, clase, device = banc.incarca_model(a.gpu)
    bt = {}
    for kv in a.bt or []:
        k, _, v = kv.partition("=")
        bt[k] = float(v) if v.replace(".", "", 1).isdigit() else v
    rez = {}
    for nume, meta in clipuri:
        r = banc.ruleaza_clip(os.path.join(banc.BANC_DIR, nume + ".mp4"), meta, model, clase, device, a.pas,
                              a.conf, bt, a.tampon)
        r["verificari"] = banc.verificari(meta.get("asteptat"), r)
        rez[nume] = r
        rele = [f"{k} {o}≠{x}" for k, x, o in r["verificari"] if x != o]
        print(f"{nume:28} {r['cadre']:4} cadre {r['secunde']:6.1f} s  obiecte {r['obiecte']}  la final {r.get('la_final') or {}}  treceri {r['treceri']}  "
              f"episoade {r['episoade']}  " + ("OK" if not rele else "DIFERA: " + "; ".join(rele)), flush=True)
    s = banc.scor(rez)
    print(f"\nscor: {s['exacte']}/{s['verificari']} verificari exacte, eroare absoluta {s['eroare_abs']}, "
          f"{s['clipuri_exacte']}/{s['clipuri']} clipuri fara nicio diferenta")
    import detect
    rulare = {"la": time.strftime("%Y-%m-%d %H:%M:%S"), "model": detect.amprenta(), "pas": a.pas,
              "varianta": {"conf": a.conf, "bytetrack": bt, "tampon": a.tampon}
              if a.conf or bt or a.tampon is not None else None,
              "device": device, "scor": s, "clipuri": rez}
    nume = a.salveaza or time.strftime("%Y%m%d-%H%M%S")
    with open(os.path.join(_rezultate_dir(), nume + ".json"), "w") as f:
        json.dump(rulare, f, ensure_ascii=False, indent=1)
    print(f"rularea: rezultate/{nume}.json")
    if a.compara:
        with open(os.path.join(_rezultate_dir(), a.compara + ".json")) as f:
            vechi = banc.repuncteaza(json.load(f), {n: m.get("asteptat") for n, m in clipuri})
        dif = banc.compara(vechi, rulare)
        print(f"\nfata de {a.compara} (scor {vechi['scor']['exacte']}/{vechi['scor']['verificari']}): "
              + ("nimic schimbat" if not dif else f"{len(dif)} schimbari"))
        for clip, k, x, o_vechi, o_nou in dif:
            semn = "mai bine" if abs(x - o_nou) < abs(x - (o_vechi or 0)) else "mai rau" if abs(x - o_nou) > abs(x - (o_vechi or 0)) else "altfel"
            print(f"  {clip:28} {k:24} asteptat {x}: {o_vechi} -> {o_nou}  ({semn})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("taie")
    t.add_argument("--cam", type=int, required=True)
    t.add_argument("--de", required=True, help='ora locala, "YYYY-MM-DD HH:MM:SS"')
    t.add_argument("--durata", type=float, default=60)
    t.add_argument("--nume", required=True)
    t.set_defaults(f=cmd_taie)
    sub.add_parser("lista").set_defaults(f=cmd_lista)
    r = sub.add_parser("ruleaza")
    r.add_argument("--doar", nargs="*")
    r.add_argument("--pas", type=float, default=None, help="secunde intre cadre (implicit cadenta buclei)")
    r.add_argument("--gpu", action="store_true", help="pe placa (doar daca are memorie libera)")
    r.add_argument("--conf", type=float, help="varianta: pragul detectorului (productia: track.CONF)")
    r.add_argument("--tampon", type=float, help="varianta: chenare largite la potrivire (productia: setarea track_tampon)")
    r.add_argument("--bt", nargs="*", metavar="CHEIE=VALOARE", help="varianta: parametri ByteTrack (ex. match_thresh=0.9)")
    r.add_argument("--fire", type=int, default=4, help="fire de procesor pentru model")
    r.add_argument("--salveaza")
    r.add_argument("--compara")
    r.set_defaults(f=cmd_ruleaza)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
