This directory quarantines the first drill-down attempt.

Reason: the sub-group boundaries were created by code from paragraph markers
(`1.`, `(a)`, etc.) before LLM review. That violates the progressive-alignment
procedure: after section-level alignment, the zoomed-in section text must be
handed to the LLM so the LLM defines reviewable sub-groups with explicit node
IDs on both sides.

Keep these files only as invalid historical artifacts. Do not use them for
review, reporting, or dashboards.
