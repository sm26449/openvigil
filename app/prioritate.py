#!/usr/bin/env python3
"""Lucrul greu la cerere (export, clipuri, time-lapse, antrenare) cu prioritate scazuta si plafon
de fire, ca sa nu fure procesorul de la urmarire si inregistrare.

Fara asta un export cu filigran decoda HEVC pe toate nucleele (masurat: 6,4 nuclee), un time-lapse
pornea 4 ffmpeg in paralel, iar antrenarea 8 lucratori de date: pe o masina cu 6 nuclee, cititoarele
de flux ale urmaririi ramaneau in urma. `nice` 10 + `ionice` best-effort 7 (nu „idle”: pe un disc
ocupat continuu de inregistrare, clasa idle ar putea astepta la nesfarsit) si `-threads` la ffmpeg.
Plafonul: OPENVIGIL_JOB_FIRE (implicit jumatate din nuclee, cel putin 2, cel mult 4).
Tot aici plafonul firelor de calcul pe CPU din procesul ai (`fire_ai`, OPENVIGIL_AI_FIRE): o
singura formula pentru OpenMP/MKL, sesiunile ONNX si torch cand un model cade pe procesor.
"""
import os
import shutil
import threading

NICE = 10
OOM_ADJ = 500     # copiii grei mor primii la lipsa de memorie, nu serviciul care i-a pornit


def _plafon(var):
    try:
        n = int(os.environ.get(var) or 0)
    except ValueError:
        n = 0
    return n if n > 0 else max(2, min(4, (os.cpu_count() or 4) // 2))


def fire():
    """Firele unei lucrari grele (ffmpeg sau incarcatoare de date)."""
    return _plafon("OPENVIGIL_JOB_FIRE")


def fire_ai():
    """Firele de calcul pe CPU ale procesului ai (inferenta grea e pe GPU)."""
    return _plafon("OPENVIGIL_AI_FIRE")


def prefix():
    """Prefixul de comanda pentru un proces in fundal, cu ce exista in imagine:
    - `choom` +500: la lipsa de memorie (in plafonul serviciului sau global) moare intai lucrarea,
      nu `web` / `ai` care au pornit-o (revizia R-05; cresterea scorului nu cere privilegii);
    - `nice` 10: cedeaza procesorul celorlalte procese din ACELASI container (intre containere
      decid ponderile `cpu_shares` din Compose);
    - `ionice` best-effort 7: are efect doar pe planificatoarele care il respecta (bfq), nu pe
      mq-deadline / none."""
    out = []
    if shutil.which("choom"):
        out += ["choom", "-n", str(OOM_ADJ), "--"]
    if shutil.which("nice"):
        out += ["nice", "-n", str(NICE)]
    if shutil.which("ionice"):
        out += ["ionice", "-c", "2", "-n", "7"]
    return out


_locuri = None
_locuri_lock = threading.Lock()


def loc():
    """Un loc din bugetul comun de procese ffmpeg scurte ale serviciului (ex. extragerile de cadre
    ale time-lapse-ului): cel mult fire() deodata, oricate joburi ar rula (revizia R-04)."""
    global _locuri
    with _locuri_lock:
        if _locuri is None:
            _locuri = threading.BoundedSemaphore(fire())
    return _locuri


def ffmpeg(cmd, fire_cmd=None):
    """Comanda ffmpeg data, cu plafon de fire (decodare, filtre, codare) si prioritate scazuta.
    `cmd` incepe cu "ffmpeg" si se termina cu fisierul de iesire; nu se modifica pe loc.
    `fire_cmd`: alt plafon pentru comanda asta (ex. 1 la extragerea unui singur cadru)."""
    cmd = list(cmd)
    if not cmd or os.path.basename(cmd[0]) != "ffmpeg":
        return cmd
    n = str(fire_cmd or fire())
    out = [cmd[0], "-filter_threads", n]
    for a in cmd[1:-1]:
        if a == "-i":
            out += ["-threads", n]      # optiune de intrare: decodarea sursei urmatoare
        out.append(a)
    out += ["-threads", n, cmd[-1]]     # optiune de iesire: codarea
    return prefix() + out


def proces_in_fundal():
    """Pentru un proces Python pornit ca lucrare (ex. antrenarea): se coboara singur."""
    try:
        os.nice(NICE)
    except OSError:
        pass
