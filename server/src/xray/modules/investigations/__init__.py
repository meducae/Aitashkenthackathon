"""Investigation workspace (directive 01 F6, directive 04 area 8, module G prioritisation): cases opened from stored
signals or by hand, members with one lead, status transitions with recorded decisions, append-only notes with a
supersedes chain, frozen evidence with its data class and content hash, the event history and HTML reports.

  api.py       the stable service API for other modules (the hypothesis engine): they never write inv.* themselves
  service.py   cases, access, transitions, members, notes, linked signals, events (inv.*; signal states through
               screening's set_case_state)
  evidence.py  freezing analysis results, observations, signals and attachments; canonical content hashes
  priority.py  the transparent case priority rule (tier and reasons from linked signals, never a probability)
  report.py    the HTML report of a case at a snapshot
  jobs.py, router.py

A statistical signal is a lead for analysts, not a finding of wrongdoing; every report says so."""
