"""Check GTFS structure, values, and relationships (T06).

- ``checks``: read a feed and run every check; each check returns pass, fail,
  or not_applicable with a severity, a count, and examples.
- ``report``: write the Markdown quality report and set the exit code
  (non-zero only when a critical check fails).

Validation must not silently repair, coerce, or delete source records.
"""
