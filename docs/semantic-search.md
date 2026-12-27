# Semantic search

Labeling examples and their memory, directly from the interface, are described in
[semantic-feedback.md](semantic-feedback.md).

Questions work from both the global search bar and the alarm gallery, through `/api/search`. Examples:
"when did the garbage truck pass yesterday between 8 and 10 at Gate?", "when did the white car first
appear?", "how many people passed today?". The camera name must match a configured name, and the camera
must be visible to the account. A name that is ambiguous or differs from the selected filter is rejected
with an explicit message.

"Yesterday", "the day before yesterday", calendar weeks and calendar months use the installation's time
zone. You can give an ISO day (`2026-11-12`) and a daily hour range such as `between 8 and 10` or,
overnight, `between 22 and 2`. The end is exclusive. Without an explicit period, the day filter in the
interface is used; the response shows the effective limits. The basic forms work in both Romanian and
English.

The result is an observation in the saved and indexed images. It is not an exhaustive analysis of the
video recording. The coverage shown counts the detection snapshots; it describes neither the entire
recording nor all scene crops, which are an additional source. The label of a snapshot (a whole frame)
does not exclude other objects in the image: a truck with an operator may be labeled "person". Class
filtering applies to the scene's object crops. Groups are per camera, at most 30 minutes long, and do
not establish that it is the same object. Weak matches are marked and can be checked through the
snapshots and the clip. Tracked objects and the episodes in the event log are reported separately: the
sources can overlap, and the lack of observations does not prove that nothing passed.

The default backend stays on disk: NPY/JSON files are still read; an updated day is written as an atomic
NPZ. Old NPY/JSON files remain for going back, but do not receive the new entries. An old image does not
see the new NPZ entries, so after going back to one the missing part of the index must be backfilled. Do
not delete the NPZ files when going back. The reconciliation every five minutes recovers snapshots and
scene candidates whose log entries and files are available. Errors are reported in the backfill state.

## PostgreSQL storage and persistent indexing

The implementation allows migration to PostgreSQL with pgvector. It is opt-in. Installing the code does
not switch the backend automatically: `semantic_persistent` is `false` by default, and
`semantic_control.backend` is initially `files`. Check the actual state with
`semantic_migrate.py status` and `/semantic/status`; the existence of the tables or of this document
does not prove that it is active.

With persistence on, `semantic_vectors` keeps the normalized 768-dimension vectors, the metadata, the
camera, the time, the source and the identity of the model. The key is `(model, source, cam, day, fn)`.
Images and clips stay on disk. The historical collection uses the declared identity
`legacy/google/siglip-base-patch16-256-multilingual`; the historical revision is not known. The revision
observed when the model loads is checked for later inferences. Changing the model needs an explicit
reindexing strategy.

`semantic_tasks` replaces the memory-only queue. Web can record the work in the DB, and the AI service
claims batches of 16, with a 300-second lease, resumption after expiry and a generation check before
confirming. An old worker cannot confirm a job that was replaced. The file fingerprint is
`mtime_ns:size`, not a hash of the content. Transient errors are retried with a delay, up to five
attempts; invalid images get a permanent error. A changed file can be scheduled again. A backfill
request resumes the recoverable errors; permanent ones are not repeated automatically for the same file.

Deletion uses a tombstone, to prevent an old import from reviving an entry. Feedback and renames
invalidate earlier jobs. The periodic reconciliation recovers missed sources and removes references to
sources that disappeared: every 5 minutes for today and yesterday only, in full when the service that
hosts the index (`ai`) starts and once every 6 hours. The time of the last full / recent reconciliation
is in `GET :8077/health` (`semantic_reconciliere`). **Limit:** without `ai_service`, with the index hosted
in `web`, the periodic reconciliation runs only while the persistent worker is on; a snapshot deleted
individually may stay in the index until the next full reconciliation. Retention also cleans the
vectors, jobs and checkpoints of the expired days.

PostgreSQL search uses an exact dot-product score for normalized vectors. The filters for camera,
period, hours and eligible classes are applied before the limit (top-k). There is no active ANN/HNSW
index yet; an approximate optimization requires measuring the loss of results. Choosing PostgreSQL
solves persistence and administration; visual precision still depends on the model and on the saved
images.

### Migration and verification

Run the commands from the application root, with the Python and the configuration of the AI service. Save
the reports in a private, persistent directory outside the public repository. Do not use the production
database for pytest.

```bash
venv/bin/python scripts/semantic_migrate.py status
venv/bin/python scripts/semantic_migrate.py prepare
venv/bin/python scripts/semantic_migrate.py import --output /private/path/import.json
venv/bin/python scripts/semantic_migrate.py verify --output /private/path/verify.json
venv/bin/python scripts/semantic_migrate.py activate --output /private/path/activate.json
venv/bin/python scripts/semantic_migrate.py status
```

`prepare` turns on the persistent queue, keeping search from the files. At this stage, new writes are
also kept in the NPZ cache. `import` reuses the existing vectors, without GPU inference, and saves
per-day checkpoints; it can be resumed while the backend is still `files`. Missing sources, empty ones
and neutral feedback are excluded.

`verify` compares all eligible vectors and metadata in full, including the source fingerprints.
`activate` repeats the verification under an exclusive lock on index changes and switches only if all
days match. Captures can keep entering the queue. After activation, PostgreSQL is the main source and NPZ
mirroring stops; the old cache becomes history. A comparison between that cache and the active database
is no longer a check of the current state.

### Export, going back and backup

```bash
venv/bin/python scripts/semantic_migrate.py export --target /private/path/export-npz
venv/bin/python scripts/semantic_migrate.py rollback --output /private/path/rollback.json
```

`export` writes NPZ and reads each day back for an exact comparison, without changing the backend and
without the GPU. `rollback` does the same export into the active index directory, empties the days that
have no counterpart in the DB, then switches to `files` with mirroring. The queue stays persistent. Going
back to the old backend does not mean installing an old image: that one may not understand NPZ or the
persistent jobs. Plan the code rollback separately.

The application backup includes the vectors through binary COPY (`pg/semantic_vectors.bin` and the list
of columns) and the other tables as CSV, in the same PostgreSQL snapshot. The restore validates the
headers and the columns, then empties and loads the tables in a single transaction, in the order of the
relations between them. A failure undoes the DB changes. Restored jobs in the `running` state become
`pending` again, with a new generation. The JPG files and the configuration must be recovered together
with the database, following the general backup procedure. The binary COPY transport uses a temporary file
and does not expand the vectors into CSV. Since 2.2.1 the full archive is also built and
encrypted as a stream, in chunks, so a large backup no longer has to fit in memory.

### Checks and features still separate

`tests/test_semantic_store.py` checks expired leases, generations, retry, invalid files, feedback, filters
before top-k, resumable import, refusal of an incomplete activation, export/rollback without the GPU and
the atomic binary restore. These tests use the isolated database. A real activation also needs the report
of the full import, the state of the services and HTTP checks.

Labeled visual evaluation, sampling by track, selective VLM verification and saved semantic alerts are
distinct stages. Migrating the storage does not implement them, and each needs a separate evaluation
before it is turned on.

`scripts/semantic_compare.py` compares NumPy and pgvector on a directory of copied shards (a frozen copy
of the index), only in a test database marked `OPENVIGIL_TEST_DB=1`. It requires `--source`,
`--model-id` and `--output`. For historical indexes without a model revision, use a declared identity with
the `legacy/` prefix; the shape of the vector alone does not prove its origin. The prototype is not the
active backend, and the script does not switch the live one. It compares storage, scores and filters,
without GPU inference, not the precision of visual recognition.

For visual evaluation, `tests/fixtures/semantic-evaluation.json` contains 12 starter questions.
`scripts/semantic_evaluate.py --manifest ... --output ...` exports the candidates using the model in the
local AI service. Label the identifiers from the export in `positive_assets` and `negative_assets`, then
set `reviewed=true`. Without these labels, the report keeps precision as unknown; the model's scores are
not used as truth. `known_positive_recall_at_k` covers only the declared positive examples, not the whole
corpus.

The private evaluation gallery can keep Correct / Wrong / Uncertain and the notes separately for each
result. The marks are saved in the browser; the JSON export is the copy to keep and can be imported back
into the same batch. The scores can be hidden until the verdict. Uncertain cases do not become negative
results and are not removed from the denominator to show an artificial precision: the strict precision of
the batch stays unknown until all results are checked. Automatic test labels are not human labels. Top-k
results can measure the quality of the selection; missed crossings need independently checked intervals,
and tuning needs a separate validation batch.
