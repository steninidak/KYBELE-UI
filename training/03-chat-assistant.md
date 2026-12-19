---
title: Using the chat assistant
summary: Which model to choose, how to read the SIBiLS and web sections, and what the warnings mean.
order: 3
tags: guidelines, chat
updated: 2026-12-19
---

The **Chat assistant** is an Open WebUI workspace inside KYBELE. You can also open it on
its own at `chat.kybele-ai.eu`.

## Choose the right model

- **KYBELE · SIBiLS literature** — use this for questions about the literature. It
  searches SIBiLS and the web at the same time, shows both sets of sources, and then
  writes a cross-checked summary.
- The plain language model answers **from its own memory, without sources**. Do not use
  it for facts about species.

## What an answer contains

1. **SIBiLS evidence (curated literature)** — passages from the curated literature, each
   with a confidence score and links to the document (SIBiLS, PubMed, PMC). This is the
   primary evidence.
2. **Web sources (uncurated)** — Wikipedia and web search results for the same question.
   Useful context, but not curated.
3. **Summary** — one point per part of your question, each labelled with where it comes
   from: *SIBiLS*, *web*, *both*, or *conflict* when the sources disagree.

If SIBiLS cannot be reached, the heading says **Summary from web sources only**. Treat
such an answer with extra care.

## Warnings you may see

- **⚠ Not found in any source above** lists names or measurements in the summary that
  do not appear in any of the sources. Do not use them unless you confirm them
  elsewhere.
- **"not stated in the evidence"** replaces a size or measurement the model offered
  without support.

## Asking in other languages

You can ask in any language. The question is translated into English for the search, and
the English query actually used is shown. The answer is given in English first; a machine
translation into your language follows in a collapsed section and is **less accurate**
than the English.

## Tips

- **Name the taxon in every question.** Each question is searched on its own, so
  "it" or "this species" from an earlier turn is not understood by the search.
- Answers take about 20–60 seconds because two searches and a summary run each time.
- Your conversations are **private to this browser** and stored under an anonymous
  identity. Clearing the browser's cookies starts a new, empty workspace.
