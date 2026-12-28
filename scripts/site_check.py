#!/usr/bin/env python3
"""Verifica site/ (openvigil.dev): legaturi si imagini care exista, perechi ro/en, titluri, harta site-ului.

Paginile sunt HTML scris de mana, fara pas de build, deci antetul si subsolul se repeta in fiecare
fisier. Verificarea asta tine copiile la fel si prinde ce nu se vede cu ochiul:
  - fiecare legatura interna, ancora si imagine duce undeva;
  - fiecare pagina are pereche in cealalta limba, legata in ambele sensuri (hreflang);
  - titlul, descrierea si adresa canonica exista, sunt unice si au lungimea potrivita;
  - subsolul e identic pe toate paginile unei limbi;
  - perechile ro/en au aceeasi structura (o functie adaugata doar intr-o limba se vede aici);
  - sitemap.xml contine exact paginile care exista.

Rulare: python3 scripts/site_check.py (si in CI). Cod de iesire 1 daca e ceva de reparat.
"""
import os
import re
import sys
from collections import Counter
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
BAZA = "https://openvigil.dev"
TITLU_MAX, DESCRIERE = 70, (70, 200)


class Pagina(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.text, self.ids, self.legaturi, self.resurse = text, set(), [], []
        self.taguri, self.meta, self.alternate = Counter(), {}, {}
        self.titlu, self.canonic, self.limba, self.fara_alt = "", None, None, 0
        self._titlu = False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.taguri[tag] += 1
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "html":
            self.limba = a.get("lang")
        elif tag == "title":
            self._titlu = True
        elif tag == "meta" and a.get("name"):
            self.meta[a["name"]] = a.get("content") or ""
        elif tag == "link" and a.get("rel") == "canonical":
            self.canonic = a.get("href")
        elif tag == "link" and a.get("rel") == "alternate":
            self.alternate[a.get("hreflang")] = a.get("href")
        elif tag == "a":
            self.legaturi.append(a.get("href") or "")
        if tag == "img" and "alt" not in a:
            self.fara_alt += 1
        if tag != "a":
            self.resurse += [a[k] for k in ("src", "poster") if a.get(k)]
            self.resurse += [x.split()[0] for x in (a.get("srcset") or "").split(",") if x.strip()]
            if tag == "link" and a.get("rel") in ("icon", "preload", "stylesheet"):
                self.resurse.append(a.get("href"))

    def handle_endtag(self, tag):
        if tag == "title":
            self._titlu = False

    def handle_data(self, data):
        if self._titlu:
            self.titlu += data


def _pagini(site):
    out = {}
    for d, _, fisiere in os.walk(site):
        if "index.html" in fisiere:
            rel = os.path.relpath(d, site).replace(os.sep, "/")
            adresa = "/" if rel == "." else f"/{rel}/"
            with open(os.path.join(d, "index.html"), encoding="utf-8") as f:
                out[adresa] = Pagina(f.read())
    return out


def verifica(site=SITE):
    """Lista problemelor, goala daca totul e in regula."""
    P, rele = _pagini(site), []
    vazute = {"titlu": {}, "descriere": {}}
    subsol = {}
    for adresa, p in sorted(P.items()):
        def rau(ce, adresa=adresa):
            rele.append(f"{adresa}: {ce}")
        limba = "ro" if adresa.startswith("/ro/") else "en"
        if p.limba != limba:
            rau(f"lang={p.limba}, trebuia {limba}")
        if p.canonic != BAZA + adresa:
            rau(f"adresa canonica {p.canonic}")
        if p.alternate.get(limba) != BAZA + adresa:
            rau(f"hreflang {limba} nu duce la ea insasi")
        if not 0 < len(p.titlu) <= TITLU_MAX:
            rau(f"titlu de {len(p.titlu)} caractere (cel mult {TITLU_MAX})")
        descriere = p.meta.get("description", "")
        if not DESCRIERE[0] <= len(descriere) <= DESCRIERE[1]:
            rau(f"descriere de {len(descriere)} caractere ({DESCRIERE[0]}-{DESCRIERE[1]})")
        for fel, val in (("titlu", p.titlu), ("descriere", descriere)):
            if val in vazute[fel]:
                rau(f"acelasi {fel} ca {vazute[fel][val]}")
            vazute[fel][val] = adresa
        if p.taguri["h1"] != 1:
            rau(f"{p.taguri['h1']} titluri h1")
        if p.fara_alt:
            rau(f"{p.fara_alt} imagini fara alt")
        cealalta = p.alternate.get("en" if limba == "ro" else "ro") or ""
        pereche = P.get(cealalta.removeprefix(BAZA))
        if not pereche:
            rau(f"perechea din cealalta limba lipseste ({cealalta or 'nespusa'})")
        else:
            if BAZA + adresa not in pereche.alternate.values():
                rau(f"{cealalta} nu trimite inapoi aici")
            for tag in ("h2", "h3", "dt", "dd", "li", "tr", "img", "article", "section"):
                if limba == "ro" and p.taguri[tag] != pereche.taguri[tag]:
                    rau(f"<{tag}>: {p.taguri[tag]} aici, {pereche.taguri[tag]} in engleza")
        for x in p.legaturi:
            if x.startswith(("https://", "mailto:")):
                continue
            cale, _, ancora = x.partition("#")
            tinta = P.get(cale) if cale else p
            if tinta is None and not os.path.isfile(site + cale):
                rau(f"legatura rupta {x}")
            elif ancora and tinta is not None and ancora not in tinta.ids:
                rau(f"ancora lipsa {x}")
        for x in p.resurse:
            if not os.path.isfile(site + x):
                rau(f"fisier lipsa {x}")
        jos = re.search(r"<footer>.*</footer>", p.text, re.S)
        if subsol.setdefault(limba, jos and jos[0]) != (jos and jos[0]) or not jos:
            rau("subsolul difera de celelalte pagini")
    with open(os.path.join(site, "sitemap.xml"), encoding="utf-8") as f:
        harta = {x.removeprefix(BAZA) for x in re.findall(r"<loc>(.*?)</loc>", f.read())}
    rele += [f"{x}: lipseste din sitemap.xml" for x in sorted(set(P) - harta)]
    rele += [f"{x}: e in sitemap.xml, dar pagina nu exista" for x in sorted(harta - set(P))]
    return rele


def main():
    rele = verifica()
    for x in rele:
        print("  " + x)
    print(f"site: {len(_pagini(SITE))} pagini, {len(rele)} probleme")
    return 1 if rele else 0


if __name__ == "__main__":
    sys.exit(main())
