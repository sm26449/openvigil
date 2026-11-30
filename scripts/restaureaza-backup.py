#!/usr/bin/env python3
"""Reface o instalare dintr-o copie criptata (backup_nocturn.py): fisierele SI baza PostgreSQL.

  docker compose stop web ai record go2rtc           # baza ramane pornita; go2rtc isi regenereaza
                                                     # configuratia (camerele) la pornire
  docker compose run --rm --no-deps web venv/bin/python scripts/restaureaza-backup.py \\
      data/backup/<fisier.tar.gz.enc> data [--cheie CHEIE]
  docker compose up -d

Pasii (backup_nocturn.refa): copia se verifica integral si se despacheteaza intr-un director nou
`data/.refacere-<ora>`; schema bazei se creeaza (o baza goala o primeste ca la prima pornire);
tabelele se incarca intr-o singura tranzactie, iar randurile se compara cu manifestul inainte de
commit; abia apoi fisierele se muta la locul lor. La o eroare inainte de mutare, data/ si baza raman
cum erau. Cu --fara-baza se pun la loc doar fisierele (ex. o proba intr-un director gol).

Cheia: din data/backup_key daca exista, altfel --cheie (cea notata din Setari -> Unelte). Copiile in
formatul vechi (dinainte de 2.2.1) cer ~2,5 x marimea lor in memorie: daca nu incap sub plafonul lui
web, scriptul spune si se ruleaza cu `WEB_MEM=0 docker compose run ...`.
"""
import argparse
import json
import os
import sys

# radacina (config.py) si app/: rulat ca script, Python pune in cale doar scripts/ — fara radacina,
# importul pica pe `config` (comanda din manual nu mergea deloc; gasit la proba cap-coada, 29 nov)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "app")]
import backup_nocturn as bn  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("fisier")
ap.add_argument("destinatie", help="directorul de date al instalarii (data/)")
ap.add_argument("--cheie", default=None)
ap.add_argument("--fara-baza", action="store_true", help="doar fisierele, fara PostgreSQL")
ap.add_argument("--inlocuieste-cheia", action="store_true",
                help="cheia copiei inlocuieste data/backup_key existenta (cea veche se pastreaza alaturi)")
a = ap.parse_args()
k = a.cheie or bn.cheie(genereaza=False)
if not k:
    sys.exit("lipseste cheia: da --cheie (data/backup_key nu exista aici)")
manifest = None
mp = a.fisier[:-len(".tar.gz.enc")] + ".json"
if os.path.exists(mp):
    try:
        with open(mp) as f:
            manifest = json.load(f)
    except ValueError:
        # un manifest taiat nu blocheaza refacerea: copia v2 se autentifica singura, bucata cu bucata
        print(f"manifest ilizibil ({mp}): continui fara el, copia se verifica singura")
try:
    rez = bn.refa(a.fisier, k, a.destinatie, manifest, baza=not a.fara_baza, spune=print,
                  inlocuieste_cheia=a.inlocuieste_cheia)
except ValueError as e:
    sys.exit(f"refacerea a esuat: {e}")
print(f"gata: {rez['fisiere']} fisiere, {len(rez['randuri'])} tabele")
for tb, n in sorted(rez["randuri"].items()):
    print(f"   {tb}: {n}")
