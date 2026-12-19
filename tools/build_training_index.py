#!/usr/bin/env python3
"""Regenerate training/index.json from the lessons and files in training/.

Static hosting gives no directory listing, so the Training view needs a
manifest. It lists the Markdown lessons in training/ and the downloadable
files (presentations, PDFs, ...) in training/materials/. Optional titles and
descriptions for those files go in training/materials/materials.json:

    {"01-kybele-intro.pdf": {"title": "...", "description": "...", "date": "2026-12-19"}}

Run this after adding, renaming, or removing a lesson or a file:

    python3 tools/build_training_index.py

Standard library only: the project stays dependency-free.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRAINING = ROOT / "training"
INDEX = TRAINING / "index.json"
MATERIALS = TRAINING / "materials"
MATERIALS_META = MATERIALS / "materials.json"
MATERIAL_TYPES = {
    ".pdf": "PDF", ".ppt": "PowerPoint", ".pptx": "PowerPoint", ".odp": "Presentation",
    ".key": "Keynote", ".doc": "Word", ".docx": "Word", ".odt": "Document",
    ".xls": "Excel", ".xlsx": "Excel", ".ods": "Spreadsheet", ".csv": "CSV",
    ".zip": "ZIP", ".mp4": "Video", ".webm": "Video", ".png": "Image", ".jpg": "Image",
    ".jpeg": "Image",
}
RESERVED_SLUGS = {"materials"}  # #training/materials is the files page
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


def file_title(path):
    name = re.sub(r"^\d+[-_ ]", "", path.stem)
    name = re.sub(r"[-_]+", " ", name).strip()
    return name[:1].upper() + name[1:] if name else path.name


def read_materials():
    meta = {}
    if MATERIALS_META.exists():
        meta = json.loads(MATERIALS_META.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            raise SystemExit(f"{MATERIALS_META.relative_to(ROOT)} must be a JSON object keyed by file name")
    files = []
    if MATERIALS.is_dir():
        for path in sorted(MATERIALS.iterdir()):
            kind = MATERIAL_TYPES.get(path.suffix.lower())
            if not path.is_file() or path.name.startswith(".") or not kind:
                continue
            info = meta.get(path.name) or {}
            entry = {
                "file": path.name,
                "title": info.get("title") or file_title(path),
                "type": kind,
                "ext": path.suffix.lower().lstrip("."),
                "size": path.stat().st_size,
            }
            for key in ("description", "date"):
                if info.get(key):
                    entry[key] = str(info[key])
            entry["order"] = int(info["order"]) if str(info.get("order", "")).isdigit() else 999
            files.append(entry)
    unknown = sorted(set(meta) - {entry["file"] for entry in files})
    if unknown:
        print(f"Warning: materials.json describes missing files: {', '.join(unknown)}")
    return sorted(files, key=lambda entry: (entry["order"], entry["file"]))


def main():
    lessons = sorted(
        (read_lesson(path) for path in TRAINING.glob("*.md")),
        key=lambda entry: (entry["order"], entry["file"]),
    )
    slugs = [entry["slug"] for entry in lessons]
    duplicates = {slug for slug in slugs if slugs.count(slug) > 1}
    if duplicates:
        raise SystemExit(f"Duplicate lesson slugs: {', '.join(sorted(duplicates))}")
    reserved = RESERVED_SLUGS.intersection(slugs)
    if reserved:
        raise SystemExit(f"Reserved lesson slug: {', '.join(sorted(reserved))}")

    materials = read_materials()
    manifest = {"lessons": lessons, "materials": materials}
    INDEX.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {INDEX.relative_to(ROOT)} with {len(lessons)} lesson(s) and {len(materials)} file(s).")
    for entry in lessons:
        print(f"  {entry['order']:>3}  {entry['slug']:<28} {entry['title']}")
    for entry in materials:
        print(f"  file {entry['file']:<32} {entry['type']:<11} {entry['title']}")


if __name__ == "__main__":
    main()
