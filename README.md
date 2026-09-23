# KYBELE UI

A browser-based research workspace for querying curated Collembola literature through the SIBiLS QA API.

## Features

- Multi-collection literature search across MEDLINE, PMC, and Plazi
- Conversational Collembola research assistant
- Dense and sparse retrieval controls
- Batch question processing
- Source-document links and live service metadata
- On-request Darwin Core Archive export for suitable taxonomic results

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
