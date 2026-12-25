"""Coada de lucrari de retea lente (webhook-uri, actiuni de reguli): fire putine, coada marginita.

Inainte, fiecare livrare isi pornea firul ei: o destinatie care raspunde greu aduna sute de fire si
tinea memoria, iar numarul restantelor nu se vedea nicaieri. Firele pornesc la nevoie si se opresc
cand coada e goala; peste `maxim`, lucrarea noua e refuzata, iar apelantul spune asta.
"""
import collections
import threading

import logare


class Coada:
    def __init__(self, nume, fire=1, maxim=200):
        self.nume, self.fire, self.maxim = nume, fire, maxim
        self._q = collections.deque()
        self._active = 0
        self._lock = threading.Lock()

    def pune(self, fn, *args):
        """True = primita; False = coada plina (lucrarea NU se face)."""
        with self._lock:
            if len(self._q) >= self.maxim:
                return False
            self._q.append((fn, args))
            porneste = self._active < self.fire
            if porneste:
                self._active += 1
        if porneste:
            try:
                threading.Thread(target=self._lucreaza, args=(), daemon=True).start()
            except RuntimeError as e:          # nu se mai pot porni fire: ramane in coada
                with self._lock:
                    self._active -= 1
                logare.error(f"[{self.nume}] firul nu a pornit: {str(e)[:80]}")
        return True

    def restante(self):
        with self._lock:
            return len(self._q)

    def _lucreaza(self):
        while True:
            with self._lock:
                if not self._q:
                    self._active -= 1
                    return
                fn, args = self._q.popleft()
            try:
                fn(*args)
            except Exception as e:
                logare.error(f"[{self.nume}] {str(e)[:120]}")
