"""install.sh, rulat intr-un director gol cu docker/sudo inlocuite: limba mesajelor, discul inregistrarilor.

Nimic nu se instaleaza si nu se porneste: comenzile de sistem sunt scripturi goale puse primele in PATH."""
import os
import pty
import re
import select
import shutil
import subprocess
import time

import pytest

RAD = os.path.join(os.path.dirname(__file__), "..")
SCRIPT = os.path.join(RAD, "install.sh")
pytestmark = pytest.mark.skipif(not os.path.exists(SCRIPT) or not os.path.exists(os.path.join(RAD, ".env.example")),
                                reason="install.sh nu e livrat in imagine")

FALSE = {
    "docker": 'case "$*" in "compose version"*) echo "Docker Compose version v2";; *"ps --services"*) echo web;; esac; exit 0',
    "id": 'case "$*" in -nG*) echo docker;; -u|-g) echo 0;; *) echo 1000;; esac',
    "nvidia-smi": "exit 1", "curl": "exit 0", "sleep": "exit 0", "chown": 'echo "$*" >> "$URME"', "usermod": "exit 0",
    "systemctl": "exit 0", "apt-get": "exit 1", "timedatectl": "echo Europe/Bucharest", "hostname": "echo 192.168.1.2",
    "mountpoint": '[ "$2" = "$DISC_FALS" ]',
}


@pytest.fixture
def gazda(tmp_path):
    bin_, dir_ = tmp_path / "bin", tmp_path / "ov"
    bin_.mkdir()
    dir_.mkdir()
    for nume, corp in FALSE.items():
        f = bin_ / nume
        f.write_text("#!/bin/sh\n" + corp + "\n")
        f.chmod(0o755)
    for f in ("install.sh", ".env.example"):
        shutil.copy(os.path.join(RAD, f), dir_ / f)
    (tmp_path / "disc").mkdir()
    env = {"PATH": f"{bin_}:/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8", "SUDO_USER": "om", "HOME": str(tmp_path),
           "URME": str(tmp_path / "chown.log"), "DISC_FALS": str(tmp_path / "disc")}
    return dir_, env, tmp_path


def _ruleaza(gazda, *arg, **env):
    d, e, _ = gazda
    return subprocess.run(["bash", str(d / "install.sh"), *arg], env={**e, **env}, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=60)


def _env(gazda):
    return dict(r.split("=", 1) for r in (gazda[0] / ".env").read_text().splitlines() if re.match(r"^[A-Z_]+=", r))


def test_engleza_implicit_si_fara_intrebari_intr_un_script(gazda):
    r = _ruleaza(gazda)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Graphics card" in r.stdout and "the interface answers" in r.stdout
    assert "Placa video" not in r.stdout and "Where should the recordings" not in r.stdout
    e = _env(gazda)
    assert e["NVR_LANG"] == "en" and "RECORDINGS_DIR" not in e and e["PG_PASS"] not in ("", "changeme")


@pytest.mark.parametrize("arg,env", [((), {"LANG": "ro_RO.UTF-8"}), (("--lang", "ro"), {})])
def test_romana_dupa_sistem_sau_la_cerere(gazda, arg, env):
    r = _ruleaza(gazda, *arg, **env)
    assert r.returncode == 0 and "Placa video" in r.stdout and "Graphics card" not in r.stdout
    assert _env(gazda)["NVR_LANG"] == "ro"


def test_discul_dat_ca_argument(gazda):
    disc = gazda[2] / "disc"
    r = _ruleaza(gazda, "--recordings", str(disc))
    assert r.returncode == 0, r.stdout + r.stderr
    # radacina unui disc montat e a lui root: se lucreaza intr-un subdirector
    tinta = disc / "openvigil" / "recordings"
    assert _env(gazda)["RECORDINGS_DIR"] == str(tinta) and tinta.is_dir()
    assert f"1000:1000 {tinta}" in (gazda[2] / "chown.log").read_text()


@pytest.mark.parametrize("cale", ["disc", "/", "/mnt/a b", "/mnt/../etc", "/mnt/x;y", "/mnt/a:b"])
def test_caile_periculoase_sunt_refuzate(gazda, cale):
    r = _ruleaza(gazda, "--recordings", cale)
    assert r.returncode == 2 and not (gazda[0] / ".env").exists()


def test_o_instalare_existenta_nu_e_mutata(gazda):
    assert _ruleaza(gazda).returncode == 0
    inainte = (gazda[0] / ".env").read_text()
    r = _ruleaza(gazda, "--recordings", str(gazda[2] / "disc"))
    assert r.returncode == 0 and "is ignored" in r.stdout
    assert (gazda[0] / ".env").read_text() == inainte


def test_intrebarea_la_terminal(gazda):
    d, env, tmp = gazda
    pid, fd = pty.fork()
    if pid == 0:
        os.execvpe("bash", ["bash", str(d / "install.sh")], env)
    out, raspunsuri, sfarsit = "", ["disc-fara-cale\n", f"{tmp / 'disc'}\n"], time.time() + 60
    while time.time() < sfarsit:
        if not select.select([fd], [], [], 1)[0]:
            continue
        try:
            buc = os.read(fd, 4096).decode("utf-8", "replace")
        except OSError:
            break
        if not buc:
            break
        out += buc
        if raspunsuri and out.count("Directory (Enter") > 2 - len(raspunsuri):
            os.write(fd, raspunsuri.pop(0).encode())
    assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 0, out
    assert "Type a full path" in out
    assert _env(gazda)["RECORDINGS_DIR"] == str(tmp / "disc" / "openvigil" / "recordings")
