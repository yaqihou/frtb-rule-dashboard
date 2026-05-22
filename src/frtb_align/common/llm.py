from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from frtb_align.common.hashing import stable_content_hash

JsonObject = dict[str, Any]


class CachedJsonClient:
    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir

    def complete_json(
        self,
        *,
        prompt_name: str,
        prompt_text: str,
        input_payload: Mapping[str, Any],
        model_id: str,
        compute: Callable[[Mapping[str, Any]], JsonObject],
    ) -> tuple[JsonObject, str, bool]:
        cache_hash = stable_content_hash(prompt_name, prompt_text, input_payload, model_id)
        cache_key = cache_hash.removeprefix("sha256:")
        path = self.cache_dir / f"{cache_key}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8")), cache_key, True

        payload = compute(input_payload)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
        )
        return payload, cache_key, False
