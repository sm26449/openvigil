#!/usr/bin/env python3
"""Punct de pornire pentru nvr-web.

server.py e importat ca MODUL ('server'), nu rulat ca __main__ — asa blueprint-urile
(routes_*.py) pot face `from server import <helper>` fara sa reimporte dublu modulul.
Entrypoint-ul containerului (nvr-web, din Docker Compose) ruleaza acest fisier; el importa
server (care isi inregistreaza blueprint-urile la import) si porneste bucla web."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import server


def _la_oprire(sig, _frame):
    """SIGTERM: iesire explicita. Ca PID 1 in container, actiunea implicita a semnalului e ignorata de
    nucleu, deci web-ul astepta SIGKILL-ul de dupa 25 s (revizia 5, V-03). Scrierile de stare sunt
    atomice; o copie de siguranta intrerupta se reia la pornire."""
    os._exit(0)


if __name__ == "__main__":
    import signal
    signal.signal(signal.SIGTERM, _la_oprire)
    server.main()
