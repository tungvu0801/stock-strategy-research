"""
history_store - HDR-4a, the history store core: offline, on synthetic fixtures only.

  archive.py        the L1 reader of the raw provider-response archive (read only; every body verified against its manifest line)
  store.py          the L2 canonical store: one SQLite file at a path passed in, append-only by triggers
  ingest.py         incremental ingest by natural key: absent -> revision 0, same content -> a duplicate, different -> a revision
  validate.py       the validation record: typed gaps (never filled) and the contract's BLOCK and WARN codes
  builds.py         pinned builds "as known at T", published only without a BLOCK
  calendar_port.py  the calendar as an injected, fail-closed port

Nothing here fetches, opens a network connection, reads a clock or touches the app database: every path and every time is a parameter.
"""

VERSION = "history_store_v1"      # the builder version recorded in every build manifest
