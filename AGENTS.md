# AGENTS.md

## Project overview

KYBELE UI is a dependency-free static web application for exploring curated literature on European Collembola through the SIBiLS QA API. It runs directly in the browser; there is no package manager, bundler, framework, or backend in this repository.

Three services are consumed but not contained here: the SIBiLS QA API, an Open WebUI instance embedded in the chat view, and the model backend Open WebUI talks to. `deploy/` holds the configuration for the last two; it is never served as part of the site.

## Repository map

- `index.html` — application structure and all five views: About KYBELE (project description and funding, first in the menu), literature search, chat, system overview, and training, plus the partner-logo footer shown on every view.
- `app.js` — API client, hash routing, UI state, rendering, the Open WebUI embed, training loader, and conditional Darwin Core Archive generation.
- `markdown.js` — escape-first Markdown renderer for training lessons. Loaded before `app.js` and reuses its `esc()` and `slug()` helpers.
- `styles.css` — core layout and component styling.
- `brand.css` — KYBELE logo treatment and palette overrides. It intentionally loads after `styles.css`.
- `kybele-logo.png` — original logo; preserve it unchanged.
- `kybele-logo-transparent.png` — transparent derivative used by the UI.
- `logos/` — partner logos for the footer (funder ELIXIR Europe; partners HCMR, SIB, UNINA, CNR; supported by LifeWatch ERIC), as published by each organisation. UNINA only publishes a white logo, so `logos/unina.png` is that file recoloured dark (same shape and alpha).
- `README.md` — user-facing project summary and local run instructions.
- `training/` — authored lesson Markdown (the KYBELE usage guidelines), `materials/` (presentations, PDFs and other files offered for download, with optional `materials.json` titles), and the generated `index.json` manifest.
- `tools/build_training_index.py` — regenerates that manifest (`{"lessons": [...], "materials": [...]}`). Standard library only.
- `deploy/` — Docker Compose, nginx, and setup notes for the embedded Open WebUI service. Not part of the static site.
  - `docker-compose.yml` / `nginx/kybele.conf` — production topology.
  - `docker-compose.local.yml` / `nginx/local.conf` — the same topology on one machine.
  - `docker-compose.lan.yml` / `nginx/lan.conf.template` — single-VM deployment by IP on a private network (no TLS), with the model backend on a separate GPU VM. It is published as `kybele-ai.eu` (UI) and `chat.kybele-ai.eu` (Open WebUI) through a Cloudflare named tunnel that terminates TLS and forwards to nginx; see `deploy/README.md`.
  - `openwebui/kybele_sibils_pipe.py` — Open WebUI pipe: SIBiLS `/qa` (extractive) plus web search (Wikipedia API, internal SearXNG) in parallel, shown with sources, then a local cross-check whose labels and unsupported terms are verified in code; `openwebui/install_pipe.py` installs it. It follows the same retrieval-query and error rules as the built-in chatbot, and keeps SIBiLS as the curated, primary source.
  - `searxng/settings.yml` — internal SearXNG for that pipe (no published port).
  - `.env` holds secrets and is git-ignored; `.env.example` is the template. Never commit `.env`.

## Running and validation

Serve the repository with a static HTTP server:

```bash
python3 -m http.server 8000
```

Open `http://localhost:8000`. Do not test the application by opening `index.html` as a `file://` URL.

That is enough for everything except the embedded chat. To work on the chat view, run the local stack instead — nginx serving the site alongside Open WebUI, mirroring production:

```bash
docker compose -f deploy/docker-compose.local.yml --env-file deploy/.env up -d
```

`http://localhost:8080` serves the UI and `http://localhost:8081` serves Open WebUI. Both are `localhost`, which keeps the iframe same-site. First boot returns 502 for a minute or two while Open WebUI downloads its embedding model. Stop with `down`, or `down -v` to discard guest accounts and chat history.

Minimum validation after changes:

```bash
node --check app.js markdown.js
python3 - <<'PY'
from html.parser import HTMLParser
from pathlib import Path
p = HTMLParser()
p.feed(Path("index.html").read_text())
p.close()
print("HTML parsed successfully")
PY
```

After adding, renaming, or removing a lesson or a file in `training/materials/`, regenerate the manifest:

```bash
python3 tools/build_training_index.py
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
- `GET /fetch` — source-document proxy.

Do not restore the retired LAN endpoint or make the production endpoint silently configurable. Preserve the API's `collection_results[].answers[].docs[]` response structure when updating renderers.

Search effort is set with `depth`: `fast` (the default) or `deep`, which adds searches written by the language model. The old `retrieval` parameter (`dense`/`sparse`) is accepted and ignored by the API, so do not send it or offer it as a control. Each collection result reports `depth_used` and `mode_used`, which can be lower than asked; `notes[].message` then says why and must be shown as given. A response whose `collection_results` is empty and whose `error` is set is a failed request, not an empty result, and must be shown as an error. `/health` and `/retrieval-info` describe the service itself; render what they return rather than hard-coding a pipeline description. When the UI and the API disagree, the live OpenAPI document at `https://qa.dev.sibils.org/api/openapi.json` is the reference.

Any chat front end to SIBiLS (today the Open WebUI pipe in `deploy/openwebui/`) must send the user's taxonomic question as the retrieval query. Do not prepend behavioral instructions, role labels, or full conversation transcripts: these contaminate retrieval. A displayed translation into English is allowed. The pipe makes one fast-depth request per question; there is no retry with a different retrieval mode.

## Views and routing

Views are addressed by hash: `#about`, `#ask`, `#chat`, `#system`, `#training`, `#training/<slug>` for one lesson, and `#training/materials` for the presentations and files page (so `materials` is a reserved lesson slug; the build script refuses it). An unrecognised hash is left alone rather than forced back to `#ask`, so in-page heading anchors inside a lesson keep working. Every entry in `titles` must have a matching `data-view` button and `data-view-panel` section.

## Training content

Lessons are Markdown files in `training/`, named `NN-slug.md`; the numeric prefix orders the folder and is stripped from the slug. Optional front matter carries `title`, `summary`, `order`, `tags`, and `updated`.

`training/index.json` is generated — never hand-edit it. Static hosting has no directory listing, so the manifest is what the app actually fetches.

`markdown.js` escapes the whole source before applying any rule, so a lesson can never inject markup. Keep it that way: no raw-HTML passthrough, and keep the `mdURL()` scheme allowlist (`http:`, `https:`, `mailto:`, relative paths, base64 image data URLs). Extend the renderer rather than adding a Markdown library.

Files in `training/materials/` are served publicly and listed by the manifest; the app escapes their titles and descriptions and links them by encoded file name. Only extensions in the build script's `MATERIAL_TYPES` are listed.

Training pages are authored by people and are labelled as such in the interface. They are not pipeline output, and the Collembola curation boundary still applies to their claims.

## Embedded chat assistant

The chat view is the Open WebUI workspace only; the former built-in **KYBELE QA** chatbot was removed at the user's request (SIBiLS answers in chat now come from the **KYBELE · SIBiLS literature** pipe model, and Darwin Core export remains in the literature search view). The view is an `<iframe>` pointing at `CHAT_EMBED_URL` in `app.js`; the frame is mounted on first activation so the service is not hit by every page view. `CHAT_EMBED_URL` is looked up by page hostname in `CHAT_EMBED_HOSTS` (localhost, the LAN deployment's IP, and `kybele-ai.eu`/`www.kybele-ai.eu` → `https://chat.kybele-ai.eu/`) and is otherwise empty: the view then shows a button that opens `CHAT_PUBLIC_URL` (`https://chat.kybele-ai.eu/`) in a new tab, because the chat's Content-Security-Policy only lets the listed hosts frame it. Add a host to `CHAT_EMBED_HOSTS` (and to `UI_ORIGIN`) to embed the chat there.

Open WebUI is deployed separately, on a subdomain of the main site — it does not serve reliably under a subpath, and a cross-site host loses its session cookie inside the iframe. Identity arrives from the reverse proxy as a trusted header: a per-browser pseudonymous address today, an authenticated KYBELE user later.

Configuration lives in `deploy/`, and these are the parts that fail quietly if changed carelessly:

- **`ENABLE_PERSISTENT_CONFIG=false` must stay set.** Open WebUI otherwise writes settings to its database on first launch and silently ignores the environment from then on, so an edited backend URL simply does nothing. The compose files are the source of truth.
- **`WEBUI_AUTH=False` is not an anonymous mode.** It is single-user mode: every visitor shares one account and sees everyone else's conversations. Never use it on a shared deployment.
- **Trusted-header mode replaces password login entirely.** Signin rejects any request without the header, so admin access means presenting the admin address in the header from inside the trust boundary (`docker exec`, or an SSH tunnel to the loopback port in production). Do not set `ENABLE_PASSWORD_AUTH=false` on top of it — signin checks that first and locks everyone out, guests included.
- **`BYPASS_MODEL_ACCESS_CONTROL=true` is required while every visitor is a guest.** Discovered models are admin-only until granted, and with no real users to grant them to the model picker comes up empty.
- **Never expose the Open WebUI port directly.** The trusted header is the whole of the authentication; anything that reaches the container can claim any identity.

The model backend is the separate `kybele-middle` stack, reached container-to-container as `http://llm:8000/v1` over its Docker network. That network is declared `external`, so kybele-middle must be running before this stack starts. The LAN deployment instead reaches vLLM on the GPU VM over the network at `OPENAI_API_BASE_URL`. Host Ollama is a documented fallback. See `deploy/README.md` for the full procedure.

## Scientific scope and safety

Only literature data for European species of the taxonomic group Collembola have curated terminology and annotations. Whenever the interface, lessons or chat refer to Collembola or springtails as the curated scope, say **European** Collembola. The interface must not imply equivalent reliability for other taxa, for Collembola from other regions, or for general biomedical questions.

- Keep the curation boundary (European Collembola) visible.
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
