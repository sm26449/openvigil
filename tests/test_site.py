"""Pagina proiectului (site/): verificarea din scripts/site_check.py trece si chiar prinde greselile."""
import importlib.util
import os
import shutil

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
pytestmark = pytest.mark.skipif(not os.path.isdir(SITE), reason="site/ nu intra in imaginea Docker")


@pytest.fixture(scope="module")
def sc():
    spec = importlib.util.spec_from_file_location("site_check", os.path.join(ROOT, "scripts", "site_check.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_site_ul_e_in_regula(sc):
    assert sc.verifica() == []


@pytest.mark.parametrize("vechi, nou, semn", [
    ('href="/features/"', 'href="/nu-exista/"', "legatura rupta"),
    ('href="#instalare"', 'href="#altceva"', "ancora lipsa"),
    ('src="/img/casa.webp"', 'src="/img/alta.webp"', "fisier lipsa"),
    ("<dt>", "<dt></dt><dt>", "in engleza"),
    ("Report a problem", "Report", "subsolul difera"),
])
def test_prinde_greselile(sc, tmp_path, vechi, nou, semn):
    copie = tmp_path / "site"
    shutil.copytree(SITE, copie)
    p = copie / "index.html"
    text = p.read_text(encoding="utf-8")
    assert vechi in text
    p.write_text(text.replace(vechi, nou, 1), encoding="utf-8")
    assert any(semn in x for x in sc.verifica(str(copie)))


def test_prinde_o_pagina_uitata_din_sitemap(sc, tmp_path):
    copie = tmp_path / "site"
    shutil.copytree(SITE, copie)
    s = copie / "sitemap.xml"
    s.write_text(s.read_text().replace("<loc>https://openvigil.dev/search/</loc>", ""))
    assert "/search/: lipseste din sitemap.xml" in sc.verifica(str(copie))
