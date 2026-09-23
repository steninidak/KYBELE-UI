#!/usr/bin/env python3
"""Regenerate training/index.json from the Markdown files in training/.

Static hosting gives no directory listing, so the Training view needs a
manifest. Run this after adding, renaming, or removing a lesson:

    python3 tools/build_training_index.py

Standard library only: the project stays dependency-free.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRAINING = ROOT / "training"
INDEX = TRAINING / "index.json"
FRONT_MATTER = re.compile(r"^---\n(.*?)\n---\n?", re.DOTALL)
FIELD = re.compile(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$")


def read_lesson(path):
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    meta = {}
    match = FRONT_MATTER.match(text)
    body = text[match.end():] if match else text
    if match:
        for line in match.group(1).split("\n"):
            field = FIELD.match(line)
            if field:
                meta[field.group(1)] = field.group(2).strip().strip("\"'")

    heading = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
    paragraph = re.search(r"^(?!#|>|[-*+]\s|\d+\.\s)(\S.*)$", body, re.MULTILINE)

    entry = {
        "slug": re.sub(r"^\d+[-_]", "", path.stem),
        "file": path.name,
        "title": meta.get("title") or (heading.group(1).strip() if heading else path.stem),
        "summary": meta.get("summary") or (paragraph.group(1).strip() if paragraph else ""),
    }
    if meta.get("tags"):
        entry["tags"] = [tag.strip() for tag in meta["tags"].split(",") if tag.strip()]
    if meta.get("updated"):
        entry["updated"] = meta["updated"]
    entry["order"] = int(meta["order"]) if str(meta.get("order", "")).isdigit() else 999
    return entry


def main():
    lessons = sorted(
        (read_lesson(path) for path in TRAINING.glob("*.md")),
        key=lambda entry: (entry["order"], entry["file"]),
    )
    slugs = [entry["slug"] for entry in lessons]
    duplicates = {slug for slug in slugs if slugs.count(slug) > 1}
    if duplicates:
        raise SystemExit(f"Duplicate lesson slugs: {', '.join(sorted(duplicates))}")

    INDEX.write_text(json.dumps(lessons, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {INDEX.relative_to(ROOT)} with {len(lessons)} lesson(s).")
    for entry in lessons:
        print(f"  {entry['order']:>3}  {entry['slug']:<28} {entry['title']}")


if __name__ == "__main__":
    main()
