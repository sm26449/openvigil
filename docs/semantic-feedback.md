# Teaching search from the interface

The administrator can open **Teach search** both from the global search results and from the alarm
gallery. The description is filled in already; for a question, the searched concept is used. The
feature needs the PostgreSQL semantic backend to be active.

## Workflow

1. Choose the description, the camera and the selection. The list of descriptions suggests the
   concepts already labeled.
2. Check the image; clicking it opens an enlarged view.
3. Choose **Correct**, **Wrong** or **Uncertain**. The verdict is saved on the server immediately.
4. Optionally, write a note and press **Save note**. Choosing a verdict also saves the current note.
5. Come back in **Saved examples** to change it, or press **Remove example** to undo it.

The selections have different purposes:

- **Candidates to review**: up to 100 results from the model, in the selected period and camera, before
  human corrections. Examples already rejected can also appear, for re-evaluation.
- **Saved examples**: the examples of this concept, including those older than the candidates' period;
  the camera filter still applies. The copied image stays available.
- **From archive, by day**: indexed images in chronological order, not selected by the concept's score.
  Navigation is in pages of 100. This mode can find examples missed by top-k; it is not an analysis of
  the whole recording or of images that were not indexed.

Changing the description requires reloading the selection before another verdict. Save errors are
displayed, and a failed verdict does not show as saved.

## What the application learns

The memory is per **concept + image + image version + model**:

- **Correct** retrieves the known example when the concept is searched, even if the model's score is
  below the threshold. In image search, confirmed examples come first. In answers about crossings, they
  pass the threshold and get the confirmation mark.
- **Wrong** excludes the example for that concept before the results are limited.
- **Uncertain** keeps the note for review, without promoting or excluding the example.
- **Remove example** deletes the memory for that concept and image.

The period, the camera and the access rights also apply to confirmed examples. An image deleted from
the index is not put back into the current results. If the pixels were replaced, the verdict on the old
version does not apply to the new entry. The camera and the time stay those of the capture; a confirmed
example does not become a new crossing.

Upper case, diacritics, punctuation and spaces are normalized in the concept's key. Different synonyms
or translations are not merged automatically. A truck can be correct for "truck" and wrong for "garbage
truck". The detector's label is not changed by the verdict.

This is explicit memory for known examples. It does not retrain the SigLIP weights and does not
automatically declare other similar images correct. Recognizing new examples, selective VLM
verification and training a model need separate validation. Counting based on classes and the event log
is not turned by these labels into a complete visual count.

## Persistence and operation

`app/semantic_feedback.py` manages the `semantic_feedback` schema, created through the usual migration
mechanism. Each example keeps the concept, the verdict, the note, the author, the metadata, the
fingerprint and the normalized 768-dimension vector. Labeled images are copied atomically to
`data/semantic-feedback/`, with hash identifiers. They stay after the source's retention, for
consultation and for developing a dataset later.

Removing the last reference to an image also removes it from the examples directory. The same image used
by two concepts is kept until both examples are removed. A kept example can still be edited after its
vector has expired from the index. The application backup includes the PostgreSQL table and the
directory of kept images. The images are captured under the same short lock that fixes the relational
snapshot. The long copy of the other tables and of the vectors goes on after the lock is released, so
that edits from the UI can continue without producing references without an image in the backup.

The routes `/api/semantic/review`, `/api/semantic/review/feedback` and the kept images at
`/api/semantic/review/image/<id>` are for the administrator. POST/DELETE use CSRF. The notes and the
author are not published to viewers through the normal search responses.

Corrections are read from PostgreSQL on request, without restarting AI and without GPU reindexing. The
candidate selection uses the model already loaded in the AI service; the archive and the saved examples
can be viewed without new inference.

## Validation

`tests/test_semantic_feedback.py` checks retrieval below the threshold, filtering of negatives before
top-k, isolation by concept/camera/period, withdrawing verdicts, image versions, keeping the data after
retention, the confidentiality of notes, and backup/restore. A concurrent test deletes an example after
the snapshot is fixed and checks both that edits continue and that the image and its verdict are kept in
the backup. `tests/ui-semantic-learning.js` checks the real modules in a browser, including save errors,
reopening, notes, undo, archive navigation, changing the description, XSS, phone and roles.
