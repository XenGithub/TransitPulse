# C05 — Security & Licensing Review

**Reviewer role:** Independent Kiro Crew review agent (read-only).
**Task:** C05 — Security and licensing review (`docs/CREW_TASKS.md`).
**Dependencies:** T03 (complete); repeat before T14.
**Date:** 2026-12-28 (Asia/Jakarta).
**Repository state:** documentation + T03 skeleton. 2 commits (`f33e95e`, `e1eba37`), branch `main`.

> This review did not modify source code, documentation, `.gitignore`, or Git
> state. No packages were installed. All commands were read-only. Paths below
> are repository-relative.

---

## 1. Executive summary

No committed secrets, credentials, or personal data were found **by filename
and extension pattern**. File *contents* were not scanned for personal data;
only tracked file names/extensions and the Git history pattern scan were run.
No sensitive file is tracked, and `.gitignore` already blocks the main leak
paths (`.env`, databases, archives, caches, virtual environments). The
repository is clean for its current skeleton stage.

Open items are low risk and expected at this stage:

- **Minor (confirmed):** `.gitignore` does not yet exclude private-key files.
- **Potential / supply-chain:** `streamlit-folium 0.29.0` ships no license
  metadata in its installed files; license was confirmed from the project's
  official v0.29.0 `LICENSE` source instead.
- **Pending T02:** The publisher statement identifies GTFS as CC BY 4.0.
  The direct archive URL and final attribution remain pending.

---

## 2. Audit scope and methodology

Read-only checks performed in the repository root:

| Area | Method |
| --- | --- |
| Current tracked files | `git ls-files` + extension/`.env` pattern grep |
| Git history secret scan | Python scanner over every `(commit, blob, path)` occurrence, byte-based, prints only commit/blob/filename/category (script + output in §3) |
| `.gitignore` checks | `git ls-files -ci --exclude-standard`; `git check-ignore -v --no-index`; manual read of `.gitignore` |
| Dependency metadata | Read installed `*.dist-info/METADATA` + `LICENSE/COPYING/NOTICE` under `.venv` (offline); declarations in `pyproject.toml` |
| Git blob size | `git rev-list --all --objects` + `git cat-file --batch-check` (result in §4b) |

**Not checked:** file-content personal-data scan, transitive dependency
licenses, PyPI signature/provenance, any runtime secret handling (no app code
exists yet).

---

## 3. Secret scan results

**Exact script run** (inline Python heredoc; no file written to the repo):

```python
import re, subprocess
PATTERNS = {
    "AWS_ACCESS_KEY_ID":  re.compile(rb"AKIA[0-9A-Z]{16}"),
    "AWS_SECRET_REF":     re.compile(rb"aws_secret_access_key", re.IGNORECASE),
    "GITHUB_TOKEN":       re.compile(rb"ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,}"),
    "PRIVATE_KEY":        re.compile(rb"-----BEGIN (?:RSA |OPENSSH |EC |DSA |PGP )?PRIVATE KEY-----"),
    "SLACK_TOKEN":        re.compile(rb"xox[baprs]-[A-Za-z0-9-]{10,}"),
    "OPENAI_KEY":         re.compile(rb"sk-[A-Za-z0-9]{20,}"),
    "GENERIC_ASSIGNMENT": re.compile(rb"(?i)(password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S"),
}
def run(a): return subprocess.run(a, capture_output=True, check=True).stdout
commits = run(["git","rev-list","--all"]).split()
occ=[]; cache={}
for c in commits:
    cm=c.decode()
    for e in run(["git","ls-tree","-r","-z","--long",cm]).split(b"\x00"):
        if not e: continue
        meta,_,path=e.partition(b"\t"); blob=meta.split()[2].decode()
        occ.append((cm,blob,path.decode("utf-8","surrogateescape")))
        if blob not in cache:
            cache[blob]=[n for n,rx in PATTERNS.items() if rx.search(run(["git","cat-file","-p",blob]))]
find=[(a,b,c,cache[b]) for (a,b,c) in occ if cache[b]]
print(f"COMMITS_SCANNED={len(commits)} OCCURRENCES={len(occ)} UNIQUE_BLOBS={len(cache)}")
print("NO_PATTERN_MATCH" if not find else "\n".join(f"COMMIT={a} BLOB={b} FILE={c} CATEGORIES={','.join(d)}" for a,b,c,d in find))
```

**Exact output (rerun 2026-12-28):**

```
COMMITS_SCANNED=2 OCCURRENCES=37 UNIQUE_BLOBS=27
NO_PATTERN_MATCH
```

So: 2 commits, 37 `(commit, blob, path)` occurrences, 27 unique blobs, no
pattern match. The script prints only commit/blob/filename/category and never
secret values or source lines; it reads blob bytes, so binary files are safe;
`ls-tree -z` makes filenames with spaces safe.

### Scanner limitations (explicit)

A clean result is **not** proof the repository is secret-free. It will miss:

- secrets with no distinctive shape (e.g. a random password with no keyword);
- secrets hidden inside encoded/compressed or binary blobs (base64, archives);
- secrets already rewritten out of history (only 2 commits exist, so low risk);
- provider patterns not in the category list.

`GENERIC_ASSIGNMENT` is a **potential** signal needing human review; the other
categories are high-confidence credential shapes.

---

## 4. Sensitive file audit

### 4a. Tracked / local file checks

| Check | Command | Result | Verdict |
| --- | --- | --- | --- |
| Tracked sensitive extensions | `git ls-files \| grep -Ei '[.](env\|db\|sqlite\|sqlite3\|zip\|csv\|key\|pem\|pfx\|p12\|crt\|json\|ipynb)$\|(^\|/)[.]env'` | `(none matched)` | **PASS** |
| Local `.env` files | `find . \( -path './.venv' -o -path './.git' \) -prune -o -name '.env*' -type f -print` | empty | **PASS** |
| `data/raw`, `data/processed` tracked content | `git ls-files data/raw data/processed` | only `.gitkeep` | **PASS** |
| Tracked-but-ignored files | `git ls-files -ci --exclude-standard` | empty | **PASS** |

No raw GTFS archive, generated database, or interview/personal data is tracked.
(Content of tracked files was not opened to search for personal data.)

### 4b. Git blob size inspection

Command: `git rev-list --all --objects | git cat-file --batch-check=... | sort -rn | head -10`.
Output (bytes, path) — all are Markdown docs, no archive or database in history:

```
10819  docs/PRD.md
10705  docs/ALGORITHM_DESIGN.md
 9742  docs/DEVELOPMENT_ROADMAP.md
 7570  docs/ARCHITECTURE.md
 7079  docs/KIRO_TASKS.md
 6897  docs/DATA_DICTIONARY.md
 6673  docs/DATA_SOURCES.md
 5207  AGENTS.md
 4320  docs/CREW_TASKS.md
 4254  README.md
```

Largest blob is 10,819 bytes (`docs/PRD.md`). No large binary or data file ever
entered history. **PASS.**

---

## 5. Dependency licensing

**Correct count: 6 direct dependencies — 4 runtime, 2 development.**

Source: `pyproject.toml` (runtime lines 16–19; dev lines 25–26).

| Package | Declared range | Installed | License | Evidence |
| --- | --- | --- | --- | --- |
| pandas | `>=2.2,<3.0` | 2.3.3 | BSD 3-Clause | `.venv` dist-info METADATA |
| streamlit | `>=1.40,<2.0` | 1.69.0 | Apache-2.0 | `.venv` dist-info METADATA |
| folium | `>=0.17,<1.0` | 0.20.0 | MIT | `.venv` dist-info METADATA |
| streamlit-folium | `>=0.22,<1.0` | 0.29.0 | MIT (see note) | official v0.29.0 `LICENSE` |
| pytest (dev) | `>=8.0,<9.0` | 8.4.2 | MIT | `.venv` dist-info METADATA |
| ruff (dev) | `>=0.6,<1.0` | 0.17.8 | MIT | `.venv` dist-info METADATA |

All six are permissive (BSD / Apache-2.0 / MIT).

### streamlit-folium 0.29.0 — license evidence

The installed package does **not** record a license. Its dist-info under
`.venv/lib/python3.12/site-packages/streamlit_folium-0.29.0.dist-info` contains
only `INSTALLER`, `METADATA`, `RECORD`, `WHEEL`; its `METADATA` has no
`License`, `License-Expression`, or `Classifier: License` line, and there is no
`LICENSE`/`COPYING`/`NOTICE` file.

License was instead confirmed from the project's official v0.29.0 `LICENSE`
file, which is the MIT License text (copyright "2020-2022 Randy Zwitch"):
<https://github.com/randyzwitch/streamlit-folium/blob/v0.29.0/LICENSE>
(accessed 2026-12-28).

### Supply-chain observations

- **Missing license metadata (confirmed):** the installed `streamlit-folium`
  wheel carries no license field or license file. License is therefore not
  self-evident from what was installed; it was established from the upstream
  tagged source.
- **Transitive dependencies not audited:** only the 6 direct dependencies were
  reviewed. Indirect dependencies were not license-checked.
- **PyPI provenance not verified:** this review did not confirm the installed
  artifacts match signed/attested PyPI releases. Separate supply-chain item,
  not a confirmed vulnerability.

---

## 6. `.gitignore` findings

Source: `.gitignore`.

Already excluded (PASS), with line numbers: `.env` (line 14), `.env.*`
(line 15), `__pycache__/` (line 19), `*.py[cod]` (line 20), `*.egg-info/`
(line 21), `build/` (line 22), `dist/` (line 23), `.pytest_cache/` (line 24),
`.ruff_cache/` (line 25), `.venv/` (line 28), `venv/` (line 29),
`.ipynb_checkpoints/` (line 32), `.DS_Store` (line 35). Data/db/archive rules:
`/data/raw/*` (line 4), `/data/processed/*` (line 6), `*.db` (line 9),
`*.sqlite` (line 10), `*.sqlite3` (line 11), `*.zip` (line 12). The four
`.gitkeep` files stay trackable via `!` negation (lines 5, 7).

**Verification of `.env` ignore** — `git check-ignore -v --no-index .env .env.local .env.production`:

```
.gitignore:14:.env       .env
.gitignore:15:.env.*     .env.local
.gitignore:15:.env.*     .env.production
```

All three `.env` variants are correctly ignored. **PASS.**

**Finding M-1 (confirmed, minor):** no rule excludes private-key material.
Evidence: `.gitignore` has no `*.pem`/`*.key`/`*.pfx`/`*.p12`/`id_rsa` pattern
(the file's secret section is only lines 14–15, `.env` and `.env.*`).

**Recommended addition** (do not apply during this review):

```gitignore
# --- Private keys (secret; must never be committed) ---
*.pem
*.key
*.pfx
*.p12
id_rsa
id_rsa.*
id_ed25519
id_ed25519.*
*.keystore
*.jks
```

### Private keys vs. public certificates

Private keys (`*.pem` holding a private key, `*.key`, `*.pfx`, `*.p12`,
`id_rsa`, keystores) are secret and must be ignored. Public certificate files
(`*.crt`, `*.cer`, `*.der`, and a `*.pem` that holds only a public cert) are
normally **not** secret and are sometimes committed on purpose. The
recommendation ignores private-key formats and does **not** blanket-ignore
`*.crt`/`*.cer`/`*.der`. A `*.pem` can hold either; treat any `.pem` as
sensitive until its content is confirmed to be a public cert only.

---

## 7. Documentation consistency

**Re-verified against the actual files. No conflict found; previous finding
D-1 removed.**

`.kiro/steering/structure.md` lines 12–13 enumerate all four data
subdirectories and their Git status:

- line 12: `` `data/raw/`, `data/processed/` — local only, ignored by Git. ``
- line 13: `` `data/reference/`, `data/sample/` — small committed files. ``

This is consistent with `.gitignore` (ignores `data/raw`, `data/processed` at
lines 4 and 6; `data/reference` and `data/sample` are not ignored) and with the
repository layout in `docs/ARCHITECTURE.md` section 3. No documentation mismatch
exists.

---

## 8. Outstanding dependencies (T02)

`docs/DATA_SOURCES.md` records the publisher's CC BY 4.0 statement for
Transjakarta GTFS. The direct archive URL remains unverified and
`ATTRIBUTION.md` is still a placeholder. Exact dataset provenance, the official
download URL and release-ready attribution remain pending T02. The project has
not inspected the feed.

`docs/DATA_SOURCES.md` records the OpenStreetMap copyright and tile policy
links. Final attribution text and the choice of a compliant tile provider
remain pending.

## 9. Findings by severity

| ID | Severity | Type | Summary | Location |
| --- | --- | --- | --- | --- |
| — | blocker | — | none | — |
| — | major | — | none | — |
| M-1 | minor | confirmed | `.gitignore` lacks private-key exclusions | `.gitignore` lines 14–15 (secret section) |
| P-1 | informational | potential/supply-chain | `streamlit-folium` installed wheel has no license metadata; MIT confirmed upstream | `.venv/.../streamlit_folium-0.29.0.dist-info` |
| P-2 | informational | potential/supply-chain | transitive deps not license-audited; PyPI provenance not verified | `pyproject.toml` lines 16–26 |
| T02-1 | informational | blocked | GTFS archive URL and final attribution pending (T02) | `ATTRIBUTION.md` lines 3–6; `docs/DATA_SOURCES.md` §2 |
| T02-2 | informational | blocked | OSM attribution/tile policy unverified (T02) | `docs/DATA_SOURCES.md` §4 |

---

## 10. Recommended remediation

1. **M-1:** add the private-key block (§6) to `.gitignore` before T14; keep
   public certificate formats out of the blanket ignore.
2. **P-1:** record the streamlit-folium MIT license (official v0.29.0
   `LICENSE`) in `ATTRIBUTION.md` at release (T14).
3. **P-2:** at T14, run a transitive-license pass and confirm artifact
   provenance before any public deployment.
4. **T02-1 / T02-2:** complete T02 before marking any data license verified; do
   not ship data without GTFS + OSM attribution.

---

*End of C05 review. C06 not started.*
