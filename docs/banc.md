# Bancul de probă al urmăririi

Orice schimbare de urmărire (prag, marjă, punctul urmărit, liniile de numărare) se măsoară pe clipuri
reale înainte să ajungă pe camere: „din 40 de treceri le numără corect pe 40, față de 33 înainte”.

Bancul trece clipurile prin **exact codul din producție**: modelul activ al detecției, ByteTrack,
`CamTrack` (linii, zone, viteză), confirmarea obiectelor, episoadele, la cadența buclei
(`track.FRAME_INTERVAL`, sau mai des la o cameră cu mai multe „Cadre pe secundă la urmărire”, împreună cu chenarele lărgite) și la lățimea fluxului mic al camerei. Diferențe voite față de producție:
rulează pe procesor (placa video e a serviciului `ai`; `--gpu` doar cu memorie liberă), fără
re-ID, fără căderi și fără „Învață scena”, iar parcările se doar numără (fără verificarea pe camera vie).

**Izolare.** Bancul nu produce efecte: evenimentele lui se adună în memorie (nimic în jurnal, MQTT,
webhook-uri sau reguli), registrul de parcări nu se scrie, episoadele nu cer descriere LLM.

## Folosire

Clipurile și așteptările stau în `DATA_DIR/banc/` (imagini de la camere reale: nu intră în git și nici
în copia de siguranță). Comenzile rulează în containerul `web`:

```bash
docker compose exec web venv/bin/python scripts/banc.py taie --cam 14 --de "2026-12-08 14:05:00" --durata 60 --nume poarta-zi-1
docker compose exec web venv/bin/python scripts/banc.py lista
docker compose exec web venv/bin/python scripts/banc.py ruleaza --salveaza inainte
# ... schimbarea ...
docker compose exec web venv/bin/python scripts/banc.py ruleaza --salveaza dupa --compara inainte
```

**Din interfață:** AI → „Banc de probă” (doar administratorul): clipul cu liniile camerei desenate
peste el și săgeata sensului „intră”, câmpurile pentru ce s-a întâmplat de fapt (Enter salvează și
trece la următorul necompletat), diferențele față de ultima rulare și butonul „Rulează bancul”, care
pornește rularea ca job, într-un proces separat (modelul nu se încarcă în procesul web).

`taie` scrie `<nume>.mp4` (recodat la lățimea fluxului mic, tăiat exact) și `<nume>.json` cu liniile și
zonele camerei de acum. Ce trebuie să iasă se completează de om, după ce vede clipul:

```json
"asteptat": {
  "obiecte": {"person": 2, "car": 1},
  "treceri": {"poarta": {"intra": 1, "iese": 1}},
  "episoade": 1
}
```

`obiecte` = obiectele care au **ieșit** din cadru în timpul clipului. Ce mai era în cadru la final
(o mașină parcată, cineva care încă stă) apare separat, la `la_final`, și nu se punctează: clipul i-a
tăiat povestea, iar producția (care o urmărește de ore) o știe parcată.

Se punctează doar ce e completat (`null` sau lipsă = nepunctat; se mai pot cere `persoane_max`,
`parcari`, `zone`). `ruleaza` dă tabelul pe clipuri, scorul (verificări exacte, eroarea absolută,
clipuri fără nicio diferență) și, cu `--compara`, doar ce s-a schimbat față de o rulare anterioară,
cu „mai bine / mai rău”. Rulările se păstrează în `DATA_DIR/banc/rezultate/`.

Un set bun are puține clipuri, dar grele: zi și noapte, ploaie, doi oameni care se încrucișează, o
mașină care oprește, cineva care stă pe linie. Pe procesor, un clip de un minut durează cam un minut.
