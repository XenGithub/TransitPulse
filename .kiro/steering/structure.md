# Structure steering

This file points to the authoritative documents rather than duplicating them.
The full repository layout and module boundaries live in
`docs/ARCHITECTURE.md`.

## Where things go
- `src/transitpulse/` — core logic (no Streamlit imports). Subpackages:
  `ingest`, `validate`, `routing`.
- `app/` — Streamlit user interface (`Home.py`; pages added in T12).
- `tests/` — offline tests; fixtures under `tests/fixtures/`.
- `data/raw/`, `data/processed/` — local only, ignored by Git.
- `data/reference/`, `data/sample/` — small committed files.
- `docs/` — source-of-truth documents and reviews.

## Module boundaries
See the module responsibility table in `docs/ARCHITECTURE.md`. In short:
`routing` must not import `app`, `ranking`, or `explain`; `db` must not contain
Streamlit code.
