# KYBELE UI

A browser-based research workspace for querying curated literature on European Collembola (springtails) through the SIBiLS QA API.

## Features

- Multi-collection literature search across MEDLINE, PMC, and Plazi
- Embedded Open WebUI chat workspace, with a SIBiLS model that answers from the curated literature and cross-checks the web
- Fast and deep search controls, with the service's own notes when it does less than asked
- Source-document links and live service metadata
- On-request Darwin Core Archive export for suitable taxonomic results
- Built-in training material written in Markdown
- An About KYBELE page (project, capabilities, funding) and a footer with the funder (ELIXIR Europe), partners (HCMR, SIB, UNINA, CNR) and supporter (LifeWatch ERIC)

## Run locally

Serve the directory with any static web server, for example:

```bash
python3 -m http.server 8000
```

Then open `http://localhost:8000`.

The frontend connects to `https://qa.dev.sibils.org/api`.

## Data scope

Terminology and annotations are curated for European species of the Collembola taxonomic group. Results concerning other groups, or Collembola from other regions, should not be treated as having the same curation guarantees.

## Training

The **Training** tab renders the usage guidelines, written as Markdown lessons, and a page of downloadable presentations and files. To add a lesson:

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

### Presentations and files

The Training tab also has a **Presentations & files** page (`#training/materials`)
for slides, PDFs and other documents. To publish one:

1. Copy the file into `training/materials/` (PDF, PowerPoint, Keynote, ODP, Word,
   Excel, CSV, ZIP, images and MP4/WebM video are listed; other types are ignored).
2. Optionally give it a title, description, date and order in
   `training/materials/materials.json`, keyed by file name:

   ```json
   {
     "01-kybele-introduction.pdf": {
       "title": "Introduction to KYBELE",
       "description": "Slides from the project kick-off.",
       "date": "2026-12-19",
       "order": 1
     }
   }
   ```

   Without an entry, the title is made from the file name (`01-kybele-introduction.pdf`
   becomes "Kybele introduction").
3. Run `python3 tools/build_training_index.py` again.

PDFs, images and videos get an **Open** button (new tab) as well as **Download**.
Everything in `training/materials/` is public on the website, so publish only files
meant to be shared.

Headings, lists, tables, blockquotes, fenced code, links, and images render.
Raw HTML does not: the renderer escapes the whole source first, so anything
resembling a tag appears as literal text. The app stays dependency-free — extend
`markdown.js` rather than adding a Markdown library.

## Embedded chat assistant

The Chat assistant tab embeds an [Open WebUI](https://github.com/open-webui/open-webui)
workspace. Its **KYBELE · SIBiLS literature** model answers from SIBiLS with sources
and cross-checks web sources; see `deploy/README.md`.

Open WebUI is a separate server application, deployed alongside this site rather
than bundled with it. Each site address that may embed it is mapped to its
chat address in `CHAT_EMBED_HOSTS` in `app.js`; at any other address the tab shows
a button that opens the public chat (`chat.kybele-ai.eu`) in a new tab. Deployment — Docker Compose, the reverse proxy, and how anonymous
visitors get private chats without a login screen — is documented in
[`deploy/README.md`](deploy/README.md).
