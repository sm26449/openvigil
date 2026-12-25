"""Coada marginita de lucrari lente (app/lucratori.py)."""
import threading
import time

import lucratori


def test_fire_putine_coada_marginita_si_golire():
    poarta, facute, varf, active = threading.Event(), [], [0], [0]
    lock = threading.Lock()

    def lucru(i):
        with lock:
            active[0] += 1
            varf[0] = max(varf[0], active[0])
        poarta.wait(5)
        with lock:
            active[0] -= 1
            facute.append(i)
        if i == 0:
            raise RuntimeError("o lucrare picata nu opreste coada")

    c = lucratori.Coada("test", fire=2, maxim=5)
    primite = [c.pune(lucru, 0), c.pune(lucru, 1)]
    t0 = time.time()
    while c.restante() and time.time() - t0 < 5:
        time.sleep(0.01)
    primite += [c.pune(lucru, i) for i in range(2, 9)]
    assert primite == [True] * 7 + [False] * 2 and c.restante() == 5
    poarta.set()
    t0 = time.time()
    while len(facute) < 7 and time.time() - t0 < 5:
        time.sleep(0.01)
    assert sorted(facute) == list(range(7)) and varf[0] == 2
