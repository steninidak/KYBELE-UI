# AGENTS.md

## Project overview

KYBELE UI is a dependency-free static web application for exploring curated Collembola literature through the SIBiLS QA API. It runs directly in the browser; there is no package manager, bundler, framework, or backend in this repository.

## Repository map

- `index.html` — application structure and all four views: literature search, chat, batch analysis, and system overview.
- `app.js` — API client, UI state, rendering, conversational follow-up resolution, and conditional Darwin Core Archive generation.
- `styles.css` — core layout and component styling.
- `brand.css` — KYBELE logo treatment and palette overrides. It intentionally loads after `styles.css`.
- `kybele-logo.png` — original logo; preserve it unchanged.
- `kybele-logo-transparent.png` — transparent derivative used by the UI.
- `README.md` — user-facing project summary and local run instructions.

## Running and validation

Serve the repository with a static HTTP server:

```bash
python3 -m http.server 8000
```

Open `http://localhost:8000`. Do not test the application by opening `index.html` as a `file://` URL.

Minimum validation after changes:

```bash
node --check app.js
python3 - <<'PY'
from html.parser import HTMLParser
from pathlib import Path
p = HTMLParser()
p.feed(Path("index.html").read_text())
p.close()
print("HTML parsed successfully")
PY
```

For layout changes, also check desktop and mobile widths in a browser. For API changes, test at least one real Collembola question and confirm that errors remain visible to the user.

## API contract

The fixed API base is:

```text
https://qa.dev.sibils.org/api
```

Used endpoints:

- `GET /health` — availability, models, and inference configuration.
- `GET /retrieval-info` — retrieval-pipeline metadata.
- `POST /qa` — recommended cached multi-collection question answering.
- `POST /qa/multi` — fresh uncached multi-collection question answering.
- `POST /batch` — batch extractive answers.
- `GET /fetch` — source-document proxy.

Do not restore the retired LAN endpoint or make the production endpoint silently configurable. Preserve the API's `collection_results[].answers[].docs[]` response structure when updating renderers.

The chatbot must send the user's taxonomic question as the retrieval query. Do not prepend behavioral instructions, role labels, or full conversation transcripts: these contaminate retrieval. Conversational context is used only to resolve explicit follow-up references such as “it,” “this species,” or “that taxon.” Dense retrieval falls back to sparse retrieval when no collection results are returned.

## Scientific scope and safety

Only literature data for the taxonomic group Collembola have curated terminology and annotations. The interface must not imply equivalent reliability for other taxa or for general biomedical questions.

- Keep the Collembola curation boundary visible.
- Do not invent measurements, traits, habitats, occurrences, coordinates, dates, or specimen facts.
- Preserve source-document links and uncertainty language.
- Treat generated taxonomic structures as candidates requiring expert review.
- Avoid silently correcting scientific names unless the evidence supports the correction.

## Darwin Core Archive behavior

DwC-A export is request-driven. Do not show export controls or “archive unavailable” messages for ordinary questions. Offer export only when the user explicitly requests Darwin Core, DwC, DwC-A, or an archive/export and suitable species-level names are present.

The current exporter creates a Taxon core ZIP containing:

- `taxon.txt`
- `meta.xml`
- `eml.xml`

Do not create Occurrence or Event records from QA prose unless the response supplies the required factual data. Keep candidate records marked for expert review and follow the TDWG Darwin Core Text Guide when changing archive structure.

## UI and accessibility conventions

- Keep the application dependency-free unless a dependency is clearly justified.
- Use semantic controls, associated labels, keyboard access, and `aria-live` for asynchronous results.
- Preserve visible loading, empty, and error states.
- Escape API-provided content before inserting it into HTML.
- Keep the plum/amber palette and ensure sufficient contrast.
- Use `brand.css` for brand-specific overrides rather than duplicating the main stylesheet.
- Preserve the circular white logo badge and never overwrite the original logo asset.
- Maintain responsive behavior at the existing `1000px` and `680px` breakpoints.

## Change discipline

- Keep changes scoped to the request and avoid unrelated redesigns.
- Never commit secrets, API keys, tokens, generated archives, or local editor files.
- Do not commit or push unless the user explicitly asks.
- Update this file and the README when architecture, endpoints, validation commands, or scientific scope materially change.
