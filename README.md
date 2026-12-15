# KYBELE UI

A browser-based research workspace for querying curated Collembola literature through the SIBiLS QA API.

## Features

- Multi-collection literature search across MEDLINE, PMC, and Plazi
- Conversational Collembola research assistant, alongside an embedded Open WebUI chat workspace
- Fast and deep search controls, with the service's own notes when it does less than asked
- Batch question processing
- Source-document links and live service metadata
- On-request Darwin Core Archive export for suitable taxonomic results
- Built-in training material written in Markdown

## Run locally

Serve the directory with any static web server, for example:

```bash
python3 -m http.server 8000
```

Then open `http://localhost:8000`.

The frontend connects to `https://qa.dev.sibils.org/api`.

## Data scope

Terminology and annotations are curated for the Collembola taxonomic group. Results concerning other groups should not be treated as having the same curation guarantees.

## Training

The **Training** tab renders authored lessons written in Markdown. To add one:

1. Create `training/NN-slug.md`. The numeric prefix sets the reading order and is stripped from the URL, so `03-retrieval.md` is reachable at `#training/retrieval`.
2. Give it front matter (every field optional):

   ```markdown
   ---
   title: Reading a retrieval report
   summary: One sentence shown in the lesson list.
   order: 3
   tags: retrieval, reference
   updated: 2026-09-23
   ---
   ```

3. Regenerate the manifest:

   ```bash
   python3 tools/build_training_index.py
   ```

   Static hosting cannot list a directory, so `training/index.json` is what the
   app fetches. It is generated — do not edit it by hand.

Headings, lists, tables, blockquotes, fenced code, links, and images render.
Raw HTML does not: the renderer escapes the whole source first, so anything
resembling a tag appears as literal text. The app stays dependency-free — extend
`markdown.js` rather than adding a Markdown library.

## Embedded chat assistant

The Chat assistant tab has two sub-tabs: the built-in SIBiLS assistant, and an
embedded [Open WebUI](https://github.com/open-webui/open-webui) workspace.

Open WebUI is a separate server application, deployed alongside this site rather
than bundled with it. Point the frontend at your instance by setting
`CHAT_EMBED_URL` in `app.js`; until then the sub-tab shows an unconfigured
notice. Deployment — Docker Compose, the reverse proxy, and how anonymous
visitors get private chats without a login screen — is documented in
[`deploy/README.md`](deploy/README.md).
