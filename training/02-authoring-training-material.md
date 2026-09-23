---
title: Authoring training material
summary: How to add a lesson, which Markdown features render, and how the manifest is generated.
order: 2
tags: authoring, reference
updated: 2026-09-23
---

# Authoring training material

Lessons are plain Markdown files in `training/`. Add a file, regenerate the manifest,
reload the page — that is the whole workflow.

## 1. Create the file

Name it `NN-slug.md` so the numeric prefix keeps the folder in reading order. The
prefix is stripped from the URL slug, so `02-authoring-training-material.md` is
reachable at `#training/authoring-training-material`.

## 2. Add front matter

```markdown
---
title: Authoring training material
summary: One sentence shown in the lesson list.
order: 2
tags: authoring, reference
updated: 2026-09-23
---
```

Every field is optional. Without `title` the first `#` heading is used; without
`order` the lesson sorts last. `tags` is a comma-separated list.

## 3. Regenerate the manifest

```bash
python3 tools/build_training_index.py
```

Static hosting cannot list a directory, so `training/index.json` is what the app
actually fetches. **Do not edit it by hand** — it is overwritten on every run. The
script fails loudly if two lessons resolve to the same slug.

## What renders

- Headings `#` through `####`, which also build the contents rail on the right
- **Bold**, *italic*, `inline code`, and fenced code blocks with a language hint
- Bulleted and numbered lists, with one level of nesting
- Tables, blockquotes, horizontal rules
- Links and images

| Syntax | Result |
| --- | --- |
| `[SIBiLS](https://sibils.org)` | A link, opened in a new tab |
| `![Logo](./kybele-logo-transparent.png)` | An image, lazily loaded |
| `` `taxonID` `` | Inline code |

## What does not render

Raw HTML is **escaped, not executed**. Writing `<script>` or `<iframe>` in a lesson
shows the literal text — the renderer escapes the entire source before applying any
Markdown rule, so a lesson can never inject markup into the page. Link targets are
restricted to `http:`, `https:`, `mailto:` and relative paths; anything else renders
as plain text.

There is no footnote, definition-list, or math support. If you need one, extend
`markdown.js` rather than adding a library — the app is deliberately dependency-free.

## Keep the scientific framing

Training pages are authored by people and are labelled as such in the interface, to
distinguish them from retrieved evidence. The same rules still apply: keep the
Collembola curation boundary visible, preserve uncertainty language, and do not state
measurements, habitats, or occurrence facts that a source does not support.
