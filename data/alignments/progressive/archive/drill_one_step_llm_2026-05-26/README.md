This directory archives the second drill-down attempt.

Reason: although groups were produced by the LLM from raw section text, the
pipeline combined semantic group definition and cross-document group alignment
in one pass. Manual review found over-broad group membership, for example a
curvature group that incorrectly included US NPR 2026 `§__.206:p19`, which is
the delta capital requirement.

Do not use these drill-down files for review or reporting. Keep them as an
audit trail. The corrected pipeline separates:

1. LLM semantic group generation within each source section/member.
2. Deterministic coverage validation of each group partition.
3. LLM alignment between validated semantic groups.
