---
title: Getting started with KYBELE
summary: What each view does, and how to phrase a question that the curated literature can answer.
order: 1
tags: basics, orientation
updated: 2026-12-15
---

# Getting started with KYBELE

KYBELE is a research workspace over **curated Collembola literature**. It does not
answer from a model's memory: every answer is retrieved from indexed documents, and
each answer carries the sources it came from.

## The five views

| View | Use it when |
| --- | --- |
| Ask the literature | You have one question and want ranked evidence with source documents. |
| Chat assistant | You want to work through a topic in turns, or use the full Open WebUI chat. |
| Batch analysis | You have a list of questions and want extractive answers in one pass. |
| System overview | You want to see which models are live and how each search depth works. |
| Training | You are here. |

## Writing a question that retrieves well

The question you type *is* the retrieval query. Retrieval matches wording against the
literature, so name the things you are looking for.

- Name the taxon: `Entomobrya`, `Isotomidae`, `Folsomia candida`.
- Name the character or property: *diagnostic characters*, *habitat*, *distribution*, *body length*.
- Prefer one question per query. Two questions joined by "and" retrieve worse than either alone.

> Ask `Which diagnostic characters define the genus Entomobrya?`
> rather than `Tell me about Entomobrya and where it lives.`

## Follow-up questions

The chat assistant keeps the last few turns so that `it`, `this species`, and
`that taxon` resolve to the species you were just discussing. Everything else is sent
to retrieval unchanged — conversation history is never prepended to the query, because
that would contaminate the search.

## The curation boundary

Terminology and annotations are curated **only** for Collembola. The pipeline will
happily return documents about other taxa, and those results do not carry the same
reliability. Treat anything outside Collembola as unverified.

Generated taxonomic structures — including Darwin Core Archive exports — are
*candidates for expert review*, never finished records.

## Search controls

- **Search depth: Fast** — the default. Each collection is searched twice: once with
  the SIBiLS query parser's concept-annotated query, once with a plain search of your
  words. The candidates are merged and reranked against your question.
- **Search depth: Deep** — adds searches written by the language model from your
  question. Slower, and the extra searches are kept only when they match the question
  about as well as the plain ones.
- **Retrieve** — how many documents each search pulls before reranking.
- **Keep** — how many of the reranked documents the answer is written from.

Each result shows the depth that actually ran. When the service does less than you
asked — the deep searches were skipped, or the language model was too slow and an
extractive answer was given instead — a note on the result says so. The **System
overview** shows how each depth works and the service's own measurements.

The chat assistant always uses fast search.

## Next

Add your own lessons as Markdown files in `training/`, then run:

```bash
python3 tools/build_training_index.py
```
