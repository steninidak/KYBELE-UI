---
title: Asking the literature
summary: How to phrase a question, what the search settings do, and how to read the evidence report.
order: 2
tags: guidelines, search
updated: 2026-12-19
---

**Ask the literature** sends your question to the SIBiLS literature service, which
searches MEDLINE, PMC and Plazi and returns ranked answers with their supporting
documents.

## Phrase the question well

The question you type is used as the search query, word for word. Name exactly what you
are looking for.

- **Name the taxon:** `Entomobrya`, `Isotomidae`, `Folsomia candida`.
- **Name the property:** diagnostic characters, habitat, distribution, body length.
- **Ask one thing at a time.** Two questions joined by "and" retrieve worse than either
  one on its own.
- **Write in English** for the best results.

> Ask `Which diagnostic characters define the genus Entomobrya?`
> rather than `Tell me about Entomobrya and where it lives.`

The chips under the question box (*Diagnostic characters*, *Habitats*, *Distribution*)
fill in a ready-made question you can edit.

## Choose the settings

- **Answer mode**
  - *Generative* writes a short answer from the best passages.
  - *Extractive* returns passages quoted directly from the documents. Use it when you
    need the exact wording of the source.
- **Search depth**
  - *Fast* (default) is right for most questions.
  - *Deep* adds extra searches written by the language model. It is slower; use it when
    *Fast* finds little.
- **Retrieve** — how many documents each search collects before ranking.
- **Keep** — how many of the best-ranked documents the answer is built from.
- **Target documents & advanced options** — limit the search to known publications by
  PMID, PMCID, DOI or title fragment (one per line), include the document text, or show
  diagnostics.

## Read the evidence report

- Results are grouped **by collection** (for example MEDLINE, PMC, Plazi). Each shows the
  mode and depth that actually ran.
- Each answer has a **confidence** percentage. Low confidence means the passage only
  partly answers the question.
- Under each answer, the **supporting documents** open to show the passage, its
  retrieval score and an **Open source ↗** link to the original. Always open it before
  you use the answer.
- A **note** on a collection means the service did less than you asked (for example,
  the deep searches were skipped). Read it: it explains why.
- An **error** card means the request failed. It is not the same as "nothing found";
  try again later or rephrase.

## Darwin Core export

When you explicitly ask for **Darwin Core**, **DwC-A** or an **archive/export**, and the
answer contains species-level names, the report offers a Darwin Core Archive (Taxon core)
download. The records in it are **candidates for expert review**, not finished data.
