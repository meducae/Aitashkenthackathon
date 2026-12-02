"""Fiscal receipt connector and receipt integrity (directive 01 `fiscal_receipt_intelligence`, `data_integrity_engine`).

Two input paths, never mixed (one dataset and one data class each):
  authorized export   soliq_fiscal          observed_authorized  versioned CSV / JSONL import (fiscal_export v1); no
                                                                 access exists yet, so the source awaits authorization
  public receipt check soliq_receipt_check  observed_public      an analyst submits the QR link of a receipt they hold and
                                                                 transcribes its lines from the official page; the link
                                                                 (and an optional saved PDF or image) is the evidence.
                                                                 An analyst-submitted sample, not a census.

The server never reads ofd.soliq.uz receipt pages: the page loads its data from an undocumented endpoint whose requests
carry a signature computed in the browser, and reproducing it would circumvent an access control
(docs/data/FISCAL_RECEIPTS.md, "Public receipt check: terms and robots").
"""
