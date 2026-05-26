from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "root", nargs="?", default="ingestion-pipeline/libs/frtb_align/reference", type=Path
    )
    args = parser.parse_args()
    manifest = build_manifest(args.root)
    output = args.root / "MANIFEST.json"
    output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build_manifest(root: Path) -> dict[str, object]:
    generated_at = datetime.now(UTC).isoformat()
    files = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name == "MANIFEST.json" or _is_hidden(path, root):
            continue
        files.append(
            {
                "path": str(path),
                "sha256": file_sha256(path),
                "retrieved_at": generated_at,
                "source_url": None,
            }
        )
    return {"generated_at": generated_at, "files": files}


def _is_hidden(path: Path, root: Path) -> bool:
    return any(part.startswith(".") for part in path.relative_to(root).parts)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


if __name__ == "__main__":
    main()
