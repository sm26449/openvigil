# The migration to PostgreSQL + pgvector (2.0.0)

> **Historical document**: the plan of the migration from 1.x (SQLite) to 2.0.0 (PostgreSQL), delivered
> in 2.0.0. The current state is in the code: the PostgreSQL layer in `app/db.py`, the module map in
> [`docs/module.md`](module.md).

> Status: **code-complete on the `feat/postgres` branch (PR #13).** Phases 0–5 done (SQLite removed from
> the application code); 4c (faces/re-ID/scene in pgvector) remains optional. The live installation stays
> on `1.1.0` (SQLite), untouched, until 2.0.0 is proven. Deployment target: **a new host**, clean, in its
> own stack. The other stacks on the current host stay completely untouched.

## 1. Why

SQLite has served us well, but the point we have reached (the spatial + semantic score of false
detections, body re-ID, faces, scene) needs **first-class vectors** and similarity search. Today the
vectors are scattered across separate files — faces in JSON (`faces.py`), re-ID in `.npy` (`reid.py`),
scene in per-day `.npy` shards (`semantic.py`) — each with its own loading and brute-force search code.
A single Postgres + `pgvector` unifies them: *"show me all the bodies that look like this one, on all
cameras, from the last month"* becomes a query, not code.

Decision: **PostgreSQL mandatory, with no file fallback.** We give up SQLite completely. The reasoning:
one data path, one mental model, unified backup/restore, and room to grow (the infrastructure can hold
much more in the future). The price — one more container — is accepted knowingly.

## 2. The stack architecture

The `db` service goes into the **same** openvigil `docker-compose.yml` (the 5th, next to
go2rtc/web/record/ai):

- image `pgvector/pgvector:pg16` (Postgres 16 with the `vector` extension preinstalled);
- listens **only on `127.0.0.1`** (port from `.env`, default 5433 so that it does not collide with a
  system Postgres on 5432); zero network exposure, zero collision with other databases on the host;
- datadir **under `DATA_DIR`** (`${DATA_DIR}/pg`) → automatically covered by the fscrypt encryption, like
  the rest of the state; the vectors are encrypted at rest;
- `healthcheck: pg_isready`; `web`, `ai`, `record` get `depends_on: db: condition: service_healthy`;
- the password and the connection in `.env` (0600): `PG_HOST`, `PG_PORT`, `PG_DB`, `PG_USER`, `PG_PASS`.

Portability to the new host: move the `${DATA_DIR}/pg` volume + `.env` and run `up -d`. Same stack.

## 3. The data model

One database (`openvigil`), tables with descriptive names. We do not use multiple PG schemas at first
(simplicity); we can introduce them later if we want logical separation.

The migrated tables (from SQLite): `events` (event log), `bookmarks`/`marcaje`, `jobs`, `push`,
`segmente` (segments, the chain of custody), + `schema_versiuni` (schema versions). A new table for
vectors:

```sql
CREATE TABLE vectori (
    id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cam       INTEGER NOT NULL,
    tip       TEXT NOT NULL,          -- 'fp' | 'fata' (face) | 'corp' (body) | 'scena' (scene)
    eticheta  TEXT,                   -- label: person, car, the person's name etc.
    regim     TEXT,                   -- 'zi' (day) | 'noapte' (night) (for the scorer)
    box       JSONB,                  -- [x,y,w,h] normalised
    verdict   TEXT,                   -- 'ok' | 'gresit' (wrong) | NULL
    poza      TEXT,                   -- POINTER to the file on disk, NOT the image
    ts        DOUBLE PRECISION NOT NULL,
    emb       vector(768) NOT NULL
);
CREATE INDEX vectori_hnsw ON vectori USING hnsw (emb vector_cosine_ops);
CREATE INDEX vectori_lookup ON vectori (cam, tip, eticheta, regim);
```

**Postgres holds only the vectors + light metadata** (~3 KB/row). The pictures/crops stay as files on
disk; `poza` is only the path to them.

## 4. The DB class — `app/db.py`

A single module, imported by all 4 services. **Raw parameterised SQL, not an ORM** — the current code is
already clean SQL; an ORM would be a needless rewrite and a source of bugs. Driver: **psycopg 3**
(`psycopg[binary,pool]`) + the `pgvector` adapter.

Proposed API (stable, minimal):

```python
import db

with db.conn() as c:              # connection from the pool, autocommit
    r = c.execute("SELECT ... WHERE cam = %s", (cam,)).fetchall()

with db.tx() as c:                # transaction (commit on exit, rollback on exception)
    c.execute("INSERT ...", (...))
    c.execute("UPDATE ...", (...))

db.aplica("jurnal", SCHEMA_SQL, MIGRARI)   # mirrors schema.aplica, but for PG
```

- one pool per process (`psycopg_pool.ConnectionPool`, min 1 / max 4) — each of the 4 services has its
  own small pool;
- `db.aplica(nume, schema, migrari)` keeps **exactly** the pattern of the SQLite migrator of that time
  (`app/schema.py`, since deleted) (per-module versions in `schema_versiuni`, numbered migrations, each
  in a transaction);
- we register the `vector` type once, when the pool is opened.

## 5. Translating SQLite → PostgreSQL (checklist)

| SQLite | PostgreSQL |
|---|---|
| `?` (placeholder) | `%s` |
| `INTEGER PRIMARY KEY AUTOINCREMENT` | `BIGINT GENERATED ALWAYS AS IDENTITY` |
| `INSERT OR REPLACE` / `OR IGNORE` | `INSERT ... ON CONFLICT ... DO UPDATE / DO NOTHING` |
| `rowid` | explicit primary key |
| `executescript(...)` | separate statements (psycopg accepts them one at a time) |
| `isolation_level=None` (autocommit) | pool `autocommit=True` or explicit `db.tx()` |
| `json_extract`/json1 | `jsonb` operators (`->`, `->>`, `@>`) |
| the `?text=` search in the event log (substring) | `ILIKE '%...%'` (later `tsvector` if we want) |

**The time types stay identical at first** (`strftime` strings + `float` epoch), so that we do NOT move
the semantics during the migration. The upgrade to `timestamptz` comes only at the end, as a separate,
tested step.

## 6. Phases (each: green in CI, with parity tests)

- **Phase 0 — the foundation.** The `db` service in compose; dependencies (`psycopg`, `pgvector`); CI
  gets a Postgres service; `app/db.py` + `db.aplica` for PG; a smoke test on the connection. **No table
  moved yet** — zero change in behaviour.
- **Phase 1 — the easy ones. ✅ DONE.** `push`, `jobs`, `marcaje` → PG through `app/db.py` (they no
  longer share `events.db` with the event log); `scripts/migrare_pg.py` (one-shot data migration,
  idempotent) + tests on Postgres. `jobs` got the `seq` column (IDENTITY) instead of `rowid` for
  ordering; in `push` the `user` column appears quoted, `"user"` (a reserved word in PostgreSQL).
- **Phase 2 — `jurnal`/events. ✅ DONE.** The `events` table on PG; the `query()`/`insert()` contract
  unchanged for the ~9 consumers (`rules`, `analiza`, `ask`, `mcp`, `recomandari`, `episoade`,
  `scena_web`, `routes_cameras`, `server`). Text search → `ILIKE` (PG `LIKE` is case-sensitive); the
  order within the same second → `seq` (IDENTITY) instead of `rowid`; `stats()` uses
  `pg_total_relation_size`; the `events.jsonl` migration removed (the history is moved with
  `migrare_pg.py`). `conftest.py` skips the whole suite if PG is not available (the application does not
  run without a database anyway).
- **Phase 3 — `segmente`/chain of custody. ✅ DONE.** `app/lant.py` on PG (written by nvr-record, read
  by nvr-web — the same database, no WAL between processes). `INSERT OR REPLACE`→`ON CONFLICT
  (cam,nume) DO UPDATE`, `instr`→`strpos`, `SELECT *`→explicit columns, epoch/bytes as `BIGINT`.
  `migrare_pg.py` moves `segmente` and **verifies** that every SHA-256 arrived unchanged after the
  migration (a dedicated test re-hashes a real file and confirms the match). Re-hashing the files
  remains available at any time through `verifica()`/the evidence sheet.
- **Phase 4 — the vectors.** Three pieces:
  - **4a ✅ DONE — the FP scorer** (`app/scorer_fp.py`, the `vectori_fp` table, 768-dim SigLIP in
    `pgvector`): positional + semantic score, the `ok==0` safety net, `incarca_din_feedback()`,
    synthetic tests. Vectors are sent as `'[...]'::vector` (they do not depend on the type being
    registered on the connection); `K=0.5` aligns MIN_FALS with PRAG.
  - **4b — the wiring into `detect.py`** (changes live behaviour: `filtru="invatat"` (learned filter)
    next to the zone, with the SigLIP step on the crop) — to be done with verification on the real
    stack.
  - **4c — the migration of `faces`/`reid`/`scena`** to `pgvector` (separate tables: face/body
    512-dim, scene 768-dim).
- **Phase 5 — final. ✅ DONE.** Zero `sqlite3` in the application code: `rules` catches generic event
  log errors; `backup_nocturn` writes the database as `pg/<tabel>.csv` (logical dump through `COPY`,
  without the IDENTITY columns — **without `pg_dump`/external binaries**, so testable in CI) and
  restores it with `incarca_pg()`; `app/schema.py` (the SQLite migrator, unused) deleted. `sqlite3`
  remains only in `scripts/migrare_pg.py` (reads the old database at cutover) and in the test fixtures.
- **Phase 5 (original plan) — replaced.** Backup → `pg_dump`; remove `sqlite3` from all the code; delete
  the handling of `.db` files; docs; bump **2.0.0**.

## 7. The false-detection scorer (the feature that started it all)

The problem: one camera reports a false "person" on an IR strip of fence, always in the same grid cells
(col 24–26, rows 13–16 on the 32×24 grid — 72% of the false detections, with `ok=0`). It is not solved
by retraining YOLO (the crop is too small). It is solved by remembering **where** the false detection is
and **what it looks like**.

A two-term score, over the `vectori` table (`tip='fp'`):

```
false_score(detection) = w_pos · false_rate_cell
                       + w_emb · (sim_to_false − sim_to_real)

suppress the alarm if false_score ≥ threshold  AND  ok_local = 0   (the safety net)
```

- `false_rate_cell` = false/(false+ok+k) in the cell+label+regime (day/night) (query on metadata);
- `sim_to_false/real` = cosine (`1 - (emb <=> $q)`) between the SigLIP embedding of the crop and the
  nearest neighbours `verdict='gresit'` (wrong) vs `='ok'` (`pgvector` query, HNSW index);
- **self-correction:** every new verdict (∅/ok) strengthens or lifts the mute; if a real "ok" appears
  exactly there, the `ok_local=0` safety net stops the suppression — the mute dissolves by itself;
- applied in `detect.py`, next to the zone filter (line ~441), as `filtru="invatat"`, **before** the
  alarm and Telegram; it stays in the event log (auditable, reversible).

The advantage over a manual zone / `conf_noapte` (night confidence): it is **targeted per cell + label +
regime**, builds itself from the verdicts already given, corrects itself, and works on **all** cameras.

## 8. Backup / restore (implemented)

`backup_nocturn.py` writes the PostgreSQL database into the Fernet tar as `pg/<tabel>.csv` — **a logical
dump through `COPY ... TO STDOUT (FORMAT csv, HEADER)`**, without the IDENTITY columns (they are
regenerated on restore). We chose `COPY` instead of `pg_dump` so as NOT to depend on an external binary
in the image (client version equal to the server's etc.) and so that the round-trip test runs in CI. The
restore: `incarca_pg(dir)` — `TRUNCATE` + `COPY ... FROM STDIN`, on the columns from each file's header.
"Rebuildable" embeddings (scene, re-ID) stay in files anyway; faces (`faces/`) go into the backup as
files. `restaureaza()` extracts the archive (including `pg/`); `incarca_pg()` loads the CSVs back.

## 9. Deployment on the new host

1. bring the stack (the repo at tag 2.0.0) + `.env` + the `${DATA_DIR}/pg` volume;
2. `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d`;
3. when migrating from the old installation (SQLite → PG), run the migration scripts once, with a check
   on row counts + hashes (the chain of custody re-validated);
4. the postponed items also go in here: data-root on a large disk, admin password rotated, new
   api_token, debug account deleted.

## 10. Risks and controls (so that we do not create bugs)

- **Live untouched:** the current installation stays on `1.1.0` (SQLite) until 2.0.0 is fully proven.
- **Everything on a branch** (`feat/postgres`); main stays stable.
- **Green CI mandatory** with the new Postgres service at every phase.
- **Parity tests:** the same query, old (SQLite) vs new (PG), on a seeded set.
- **Data migration** = one-shot scripts, verified on row counts + checksums; the chain of custody
  re-validated after import.
- **Other stacks on the host completely untouched** — our Postgres is internal, on `127.0.0.1`, on a
  separate port.

## 11. Decisions (taken; open to objections)

- **PostgreSQL mandatory**, no fallback — *taken*.
- **psycopg 3 + raw SQL**, not an ORM — *recommended*.
- **A single database**, no multiple schemas at first — *recommended*.
- **Time types kept** (string + epoch) in the migration; `timestamptz` later — *recommended*.
- Default port **5433** (local), so that it does not collide with a system Postgres — *recommended*.
