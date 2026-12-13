"""
history_store - HDR-4a, the history store core, and HDR-4b, its factors, bundle and app index: offline, on synthetic fixtures only.

  archive.py        the L1 reader of the raw provider-response archive (read only; every body verified against its manifest line)
  store.py          the L2 canonical store: one SQLite file at a path passed in, append-only by triggers
  ingest.py         incremental ingest: every record an observation; content-addressed revision rows by natural key
  validate.py       the validation record: typed gaps (never filled) and the contract's BLOCK and WARN codes
  builds.py         pinned builds "as known at T" over the observations, published only without a BLOCK; bound_selection for the writers
  calendar_port.py  the calendar as an injected, fail-closed port
  contract_form.py  the contract's canonical form, the injected contract identity and the field mapping of a series
  factors.py        the factor engine: split and total-return factors, cumulative backwards from adjustment_as_of
  actions.py        the corporate-action findings (each a finding, never a repair)
  bundle.py         the L3a bundle writer and its reader
  app_index.py      the L3b app-index writer (one read-only SQLite file per build) and its current.json pointer
  boundary.py       HDR-4c-A: the pinned fetch boundary, checked at every layer, and the one quarantine writer
  vendors/          HDR-4c-A: the L2 vendor interface (alpaca_basic_daily_v1: Alpaca Basic daily bars to history_store_body_v1)

Nothing here fetches, opens a network connection, reads a clock or touches the app database: every path and every time is a parameter.
"""

VERSION = "history_store_v2"      # the builder version recorded in every build manifest
