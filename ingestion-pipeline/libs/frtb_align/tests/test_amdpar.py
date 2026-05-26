from __future__ import annotations

from frtb_align.parse.adapters._amdpar import AmdparVerb, require_supported_amdpar


def test_amdpar_accepts_revision_typo_as_revise() -> None:
    verbs = require_supported_amdpar(
        'b. Revision the definition of "Supplementary leverage ratio";'
    )

    assert verbs == {AmdparVerb.REVISE}
