"""
title: KYBELE · SIBiLS literature
description: Extractive answers from the SIBiLS QA API (curated literature on European Collembola) and web search results, each shown with sources, plus a local summary that marks every claim as SIBiLS, web, both or conflicting.
version: 0.4.0
license: MIT
"""

# Open WebUI "pipe" function. Install it under Admin → Functions (or with the
# API, see deploy/README.md); it then appears in the model picker.
#
# Each question is sent, unchanged apart from an optional, displayed
# translation into English, both to SIBiLS POST /qa (extractive mode) and to an
# internal SearXNG instance, in parallel. No instructions, role labels or
# conversation history are added to either query. SIBiLS spans and web results
# are shown verbatim with their sources; the local model then summarises both,
# keeping SIBiLS as the curated, primary source and labelling every claim.

import asyncio
import html
import json
import os
import re
from urllib.parse import quote, urlparse
from typing import AsyncGenerator, Awaitable, Callable, Optional

import httpx
from pydantic import BaseModel, Field

SCOPE_NOTE = (
    "> **Scope:** only literature on *European Collembola* (springtails) has "
    "curated terminology and annotations in SIBiLS. Answers about other taxa, "
    "Collembola from other regions, or general biomedical "
    "topics are not equally reliable. Generated trait or taxon lists are "
    "candidates for expert review."
)

SUMMARY_SYSTEM = (
    "You cross-check two kinds of evidence about a question. SIBILS EVIDENCE is "
    "curated scientific literature and is the primary source. WEB SOURCES are "
    "uncurated web pages and are secondary.\n"
    "Rules:\n"
    "- Use ONLY facts stated in the text below. Never infer a trait from an "
    "anatomical term, a family name or general knowledge: a named body part "
    "(e.g. 'large abdomen') is not a body size, and a family or order is not a "
    "trophic guild. Body size means a stated length or size measurement. If a "
    "fact is not stated, write 'not stated in the evidence'.\n"
    "- Split the question into its parts (for example: trophic guild, body "
    "size, habitat) and write one bullet per part, then at most 3 bullets for "
    "other relevant stated facts.\n"
    "- End each bullet with one label and the tags of the sources that state "
    "it: (SIBiLS [plazi 1]), (web [web 2]), (both [medline 1][web 3]) or "
    "(conflict [pmc 1][web 4]). 'both' only if a SIBiLS text AND a web text "
    "state the same fact; 'conflict' if they disagree, giving both statements.\n"
    "- Say when a statement concerns a synonym or a related species rather "
    "than the species asked about.\n"
    "- Copy numbers, units, place names and scientific names exactly. Keep "
    "uncertainty words.\n"
    "- Write in English."
)

TRANSLATE_ANSWER_SYSTEM = (
    "Translate the user's text into {language}. Keep the Markdown bullets, the "
    "source tags in square brackets, the labels SIBiLS/web/both/conflict, "
    "scientific names, place names, numbers and units exactly as written. Do "
    "not add, drop or soften anything. Output only the translation."
)

LANGUAGE_SYSTEM = (
    "Name the language the user's text is written in, in English, as one word "
    "(e.g. Greek). Ignore scientific names and English technical terms. Output "
    "only the word."
)

TRANSLATE_SYSTEM = (
    "Translate the user's text into English. Keep scientific names, author "
    "names and numbers exactly as written. Output only the translation."
)


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text"
        )
    return ""


def _mostly_non_latin(s: str) -> bool:
    letters = [c for c in s if c.isalpha()]
    if not letters:
        return False
    return sum(1 for c in letters if ord(c) > 0x24F) / len(letters) > 0.3


def _doc_links(api: str, source: str, docid: str) -> list[tuple[str, str]]:
    links = []
    if source and docid:
        links.append(("SIBiLS", f"{api}/fetch?col={quote(source)}&format=PAM&ids={quote(docid)}"))
    if source == "medline" and docid.isdigit():
        links.append(("PubMed", f"https://pubmed.ncbi.nlm.nih.gov/{docid}/"))
    if source == "pmc" and docid.upper().startswith("PMC"):
        links.append(("PMC", f"https://pmc.ncbi.nlm.nih.gov/articles/{docid}/"))
    return links


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _html_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return _clean(html.unescape(raw))


def _key_terms(query: str) -> list[str]:
    """Binomial names in the query (e.g. 'Bourletiella viridescens'), else long words."""
    names = re.findall(r"\b([A-Z][a-z]{2,})\s+([a-z]{3,})\b", query)
    if names:
        return sorted({w for pair in names for w in pair}, key=len, reverse=True)
    return sorted({w for w in re.findall(r"[A-Za-z]{6,}", query)}, key=len, reverse=True)[:4]


def _relevant(text: str, terms: list[str], limit: int) -> str:
    """Sentences that mention a key term, in page order, up to `limit` chars."""
    if not terms:
        return text[:limit]
    pattern = re.compile("|".join(re.escape(t) for t in terms), re.I)
    picked, used = [], 0
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if pattern.search(sentence) and 20 < len(sentence) < 800:
            if used + len(sentence) > limit:
                break
            picked.append(sentence)
            used += len(sentence)
    return " ".join(picked)


LABEL_RE = re.compile(r"\((SIBiLS|sibils|SIBILS|web|Web|WEB|both|Both|BOTH|conflict|Conflict|CONFLICT)\s*((?:\[[^\]]+\]\s*)+)\)")
TAG_RE = re.compile(r"\[([^\]]+)\]")
# Words the summary uses for its own structure, never checked against sources.
STRUCTURE_WORDS = {
    "sibils", "web", "both", "conflict", "not", "stated", "evidence", "the", "trophic", "guild",
    "body", "size", "habitat", "habitats", "synonymy", "synonym", "distribution", "common", "name",
    "taxonomy", "other", "facts", "note", "notes", "diet", "feeding", "morphology", "ecology",
    "behaviour", "behavior", "location", "locality", "localities", "occurrence", "it", "this", "species",
}


SENTENCE_STARTERS = {
    "found", "belongs", "additional", "possibly", "also", "likely", "lives", "occurs", "recorded",
    "known", "described", "its", "these", "includes", "including", "associated", "collected",
    "present", "no", "none", "unknown", "according", "based", "however", "there", "some", "many",
    "small", "large", "cold", "damp", "forested", "sandy", "garden", "gardens", "meadows", "forests",
    "litter", "soil", "unclear", "only", "both", "a", "an", "in", "on", "at", "from", "with", "as",
    "is", "are", "was", "were", "has", "have", "may", "can", "prairies", "described", "reported",
}


def _check_summary(text: str, sibils_tags: set, web_tags: set, corpus: str) -> tuple[str, list[str]]:
    """Set each claim's label from the tags it cites, and list terms found in no source."""

    def relabel(m: re.Match) -> str:
        label, tags = m.group(1).lower(), TAG_RE.findall(m.group(2))
        known = [t for t in tags if t in sibils_tags or t in web_tags]
        unknown = [t for t in tags if t not in known]
        has_s = any(t in sibils_tags for t in known)
        has_w = any(t in web_tags for t in known)
        if label == "conflict" and has_s and has_w:
            new = "conflict"
        elif has_s and has_w:
            new = "both"
        elif has_s:
            new = "SIBiLS"
        elif has_w:
            new = "web"
        else:
            new = "⚠ no matching source"
        tag_md = "".join(f"[{t}]" for t in known) + "".join(f"[⚠ {t}?]" for t in unknown)
        return f"({new} {tag_md})"

    text = LABEL_RE.sub(relabel, text)

    # A body size is a measurement. The model keeps offering anatomy instead
    # ("large abdomen"), so a size bullet without a number is not a size.
    def size_without_number(m: re.Match) -> str:
        rest = m.group(2)
        claim = re.sub(r"\[[^\]]*\]", "", LABEL_RE.sub("", rest))  # tags carry digits too
        if re.search(r"\d", claim) or "not stated" in claim.lower():
            return m.group(0)
        return f"{m.group(1)} not stated in the evidence (the model offered “{LABEL_RE.sub('', rest).strip(' .')}”, which is not a measurement)"

    text = re.sub(r"(?im)^(\s*[-*]\s*\*\*[^*]*\bsize\b[^*]*\*\*\s*:?)(.*)$", size_without_number, text)
    low = corpus.lower()
    unverified = []
    body = re.sub(r"\*\*[^*]+\*\*", " ", text)  # bullet headings
    body = LABEL_RE.sub(" ", re.sub(r"\[[^\]]*\]", " ", body))
    pattern = re.compile(r"\b[A-Z][A-Za-zÀ-ÿ'-]{2,}(?:\s+[a-z]{3,}(?=\s|[.,;)]))?|\d+(?:[.,]\d+)?(?:\s*(?:–|-|to)\s*\d+(?:[.,]\d+)?)?\s*(?:mm|µm|cm|m)\b")
    candidates = []
    for m in pattern.finditer(body):
        before = body[: m.start()].rstrip(" *")
        # A capitalised common word after a line start, ':' or sentence end is
        # just grammar; a name in that position (e.g. "Distribution: Italy") is
        # still checked.
        word = m.group(0).split()[0].lower()
        if (not before or before[-1] in "\n:.!?-•") and word in SENTENCE_STARTERS:
            continue
        candidates.append(m.group(0))
    for c in dict.fromkeys(x.strip() for x in candidates):
        if c.split()[0].lower() in STRUCTURE_WORDS:
            continue
        if c[0].isdigit():
            # measurements: every number must appear in a source ("0.8–1.0 mm" vs "0.8 to 1.0 mm")
            if all(re.search(rf"(?<![\d.,]){re.escape(n)}(?![\d])", low) for n in re.findall(r"\d+(?:[.,]\d+)?", c)):
                continue
            unverified.append(c)
        elif c.lower() not in low and c.split()[0].lower() not in low:
            unverified.append(c)
    return text, unverified


class Pipe:
    class Valves(BaseModel):
        SIBILS_API: str = Field(default="https://qa.dev.sibils.org/api")
        SIBILS_MODE: str = Field(default="extractive", description="extractive, generative or hybrid")
        MIN_SPAN_SCORE: float = Field(
            default=0.02, description="Hide extractive spans whose answer_score is below this"
        )
        SIBILS_TIMEOUT: int = Field(default=240)
        DEPTH: str = Field(default="fast", description="fast or deep")
        RETRIEVAL_N: int = Field(default=20)
        FINAL_N: int = Field(default=5)
        LLM_BASE_URL: str = Field(
            default="", description="OpenAI-compatible base URL; empty uses OPENAI_API_BASE_URL"
        )
        LLM_MODEL: str = Field(default="", description="Served model name; empty uses the first model the backend lists")
        TRANSLATE_QUERY: bool = Field(
            default=True, description="Translate non-Latin-script questions to English before searching"
        )
        SUMMARISE: bool = Field(default=True)
        PASSAGE_CHARS: int = Field(default=2500, description="Passage text per source sent to the summariser")
        EVIDENCE_CHARS: int = Field(
            default=30000,
            description="Cap on all evidence sent to the summariser; keep prompt + SUMMARY_TOKENS under the model's context (16k tokens)",
        )
        SUMMARY_TOKENS: int = Field(default=900)
        WEB_SEARCH: bool = Field(default=True, description="Cross-check against web results")
        SEARXNG_URL: str = Field(default="http://searxng:8080")
        WEB_ENGINES: str = Field(
            default="duckduckgo web,wikipedia,wikispecies,duckduckgo",
            description="SearXNG engines to query (comma-separated). From this network Google, Bing, Qwant, Yahoo and Mwmbl fail or return nothing; Brave links are unusable.",
        )
        WEB_RESULTS: int = Field(default=8, description="Web results shown and sent to the summariser")
        WEB_FETCH: int = Field(default=3, description="Top web results whose pages are fetched for relevant sentences")
        WEB_PAGE_CHARS: int = Field(default=2000)
        WEB_TIMEOUT: int = Field(default=25)
        WEB_SHARE: float = Field(default=0.4, description="Share of EVIDENCE_CHARS for web text")
        WIKIPEDIA_LANGS: str = Field(
            default="en", description="Wikipedia editions queried directly via their API for each scientific name ('' disables)"
        )
        WEB_BLOCKLIST: str = Field(
            default="grokipedia.com", description="Comma-separated domains to skip (e.g. AI-generated sites)"
        )

    def __init__(self):
        self.valves = self.Valves()
        self._model = ""

    def pipes(self):
        return [{"id": "sibils", "name": "KYBELE · SIBiLS literature"}]

    # -- local model -------------------------------------------------------

    def _llm(self) -> tuple[str, dict]:
        base = (self.valves.LLM_BASE_URL or os.environ.get("OPENAI_API_BASE_URL", "")).rstrip("/")
        key = os.environ.get("OPENAI_API_KEY", "")
        return base, ({"Authorization": f"Bearer {key}"} if key else {})

    async def _model_name(self) -> str:
        if self.valves.LLM_MODEL:
            return self.valves.LLM_MODEL
        if not self._model:
            base, headers = self._llm()
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.get(f"{base}/models", headers=headers)
                r.raise_for_status()
                self._model = r.json()["data"][0]["id"]
        return self._model

    async def _payload(self, messages: list, max_tokens: int, stream: bool, temperature: float = 0.7) -> dict:
        return {
            "model": await self._model_name(),
            "messages": messages,
            "max_tokens": max_tokens,
            # Qwen3's recommended non-thinking sampling; low temperatures make the
            # small model loop on one phrase over long Greek output.
            "temperature": temperature,
            "top_p": 0.8,
            "top_k": 20,
            "presence_penalty": 1.0,
            "repetition_penalty": 1.05,
            "stream": stream,
            "chat_template_kwargs": {"enable_thinking": False},
        }

    async def _complete(self, messages: list, max_tokens: int = 300, temperature: float = 0.7) -> str:
        base, headers = self._llm()
        async with httpx.AsyncClient(timeout=120) as client:
            r = await client.post(
                f"{base}/chat/completions", headers=headers, json=await self._payload(messages, max_tokens, False, temperature)
            )
            if r.status_code == 404:
                self._model = ""
            r.raise_for_status()
            return (r.json()["choices"][0]["message"].get("content") or "").strip()

    async def _stream(self, messages: list, max_tokens: int, temperature: float = 0.7) -> AsyncGenerator[str, None]:
        base, headers = self._llm()
        async with httpx.AsyncClient(timeout=300) as client:
            async with client.stream(
                "POST", f"{base}/chat/completions", headers=headers, json=await self._payload(messages, max_tokens, True, temperature)
            ) as r:
                if r.status_code == 404:
                    self._model = ""
                if r.status_code >= 400:
                    body = (await r.aread()).decode(errors="replace")[:300]
                    raise RuntimeError(f"local model returned HTTP {r.status_code}: {body}")
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        delta = json.loads(data)["choices"][0]["delta"].get("content")
                    except (KeyError, IndexError, ValueError):
                        continue
                    if delta:
                        yield delta

    # -- pipe --------------------------------------------------------------

    async def pipe(
        self,
        body: dict,
        __event_emitter__: Optional[Callable[[dict], Awaitable[None]]] = None,
        __task__: Optional[str] = None,
    ):
        messages = body.get("messages", [])

        # Background tasks (chat titles, tags, follow-up suggestions) go
        # straight to the local model; they never touch SIBiLS.
        if __task__:
            try:
                return await self._complete(
                    [{"role": m["role"], "content": _text(m.get("content"))} for m in messages], 200
                )
            except Exception:
                return ""

        return self._answer(messages, __event_emitter__)

    async def _answer(self, messages: list, emit) -> AsyncGenerator[str, None]:
        async def status(description: str, done: bool = False):
            if emit:
                await emit({"type": "status", "data": {"description": description, "done": done}})

        question = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                question = _text(m.get("content")).strip()
                break
        if not question:
            yield "Please type a question."
            return

        query = question
        language = ""
        if _mostly_non_latin(question):
            try:
                language = (
                    await self._complete(
                        [{"role": "system", "content": LANGUAGE_SYSTEM}, {"role": "user", "content": question}], 10
                    )
                ).strip(" .\n")
                if not language.isalpha() or language.lower() == "english":
                    language = ""
            except Exception:
                language = ""
        if self.valves.TRANSLATE_QUERY and _mostly_non_latin(question):
            await status("Translating the question for SIBiLS…")
            try:
                translated = await self._complete(
                    [{"role": "system", "content": TRANSLATE_SYSTEM}, {"role": "user", "content": question}], 200
                )
                if translated:
                    query = translated
            except Exception:
                pass

        api = self.valves.SIBILS_API.rstrip("/")
        await status("Searching SIBiLS" + (" and the web…" if self.valves.WEB_SEARCH else "…"))
        sibils, web = await asyncio.gather(
            self._sibils(api, query),
            self._web(query) if self.valves.WEB_SEARCH else asyncio.sleep(0, result=[]),
            return_exceptions=True,
        )

        out = [SCOPE_NOTE, ""]
        if query != question:
            out.append(f"*Searched for:* {query}\n")

        # ---- SIBiLS: curated, primary ------------------------------------
        sibils_ok = False
        sibils_items = []  # (tag, span or answer, passage)
        out.append("## SIBiLS evidence (curated literature)\n")
        if isinstance(sibils, Exception):
            out.append(f"**The SIBiLS request failed:** {type(sibils).__name__}: {sibils}\n")
        elif not (sibils.get("collection_results") or []):
            out.append(
                f"**SIBiLS reported an error:** {sibils['error']}\n"
                if sibils.get("error")
                else "SIBiLS returned no results for this question.\n"
            )
        else:
            sibils_ok = True
            for c in sibils["collection_results"]:
                name = c.get("collection") or "collection"
                meta = ", ".join(x for x in (c.get("depth_used"), c.get("mode_used")) if x)
                out.append(f"### {name}" + (f" · {meta}" if meta else ""))
                for n in c.get("notes") or []:
                    if n.get("message"):
                        out.append(f"> {n['message']}")
                tag_n, hidden = 0, 0
                for a in c.get("answers") or []:
                    answer = (a.get("answer") or "").strip()
                    score = a.get("answer_score")
                    extractive = (c.get("mode_used") or self.valves.SIBILS_MODE) == "extractive"
                    weak = extractive and isinstance(score, (int, float)) and score < self.valves.MIN_SPAN_SCORE
                    if weak:
                        hidden += 1
                    for d in a.get("docs") or [None]:
                        tag_n += 1
                        tag = f"{name} {tag_n}"
                        source = (d or {}).get("doc_source") or name
                        docid = str((d or {}).get("docid") or "")
                        links = _doc_links(api, source, docid)
                        link_md = " · ".join(f"[{label}]({url})" for label, url in links)
                        passage = _clean((d or {}).get("passage") or (d or {}).get("doc_text") or "")
                        conf = f" · confidence {score:.2f}" if isinstance(score, (int, float)) else ""
                        if weak:
                            out.append(f"- **[{tag}]** retrieved document (no confident span{conf}) — {source} `{docid}`" + (f" · {link_md}" if link_md else ""))
                            answer = ""
                        elif extractive:
                            out.append(f"- **[{tag}]** “{answer}”{conf} — {source} `{docid}`" + (f" · {link_md}" if link_md else ""))
                        else:
                            out.append(f"- **[{tag}]** {answer}\n  — {source} `{docid}`" + (f" · {link_md}" if link_md else ""))
                        sibils_items.append((tag, answer, passage))
                        if emit and (passage or answer):
                            url = links[0][1] if links else ""
                            await emit(
                                {
                                    "type": "citation",
                                    "data": {
                                        "document": [passage[:2000] or answer],
                                        "metadata": [{"source": url or tag, "name": f"[{tag}] {docid}"}],
                                        "source": {"name": f"[{tag}] {source} {docid}", "url": url},
                                    },
                                }
                            )
                if not tag_n:
                    out.append("- No answer returned.")
                if hidden:
                    out.append(f"- *{hidden} span(s) below confidence {self.valves.MIN_SPAN_SCORE} are not shown; their documents are listed and their passages are still used.*")
                out.append("")

        # ---- Web: uncurated, secondary -----------------------------------
        web_items = []  # (tag, title, url, text)
        if self.valves.WEB_SEARCH:
            out.append("## Web sources (uncurated)\n")
            out.append(f"*Web query:* {self._web_query(query)}\n")
            if isinstance(web, Exception):
                out.append(f"*Web search failed:* {type(web).__name__}: {web}\n")
            elif not web:
                out.append("*No usable web results.*\n")
            else:
                for i, w in enumerate(web, 1):
                    tag = f"web {i}"
                    snippet = w["snippet"][:300]
                    out.append(f"- **[{tag}]** [{w['title'] or w['url']}]({w['url']})" + (f" — {snippet}" if snippet else ""))
                    web_items.append((tag, w["title"], w["url"], w["text"] or w["snippet"]))
                    if emit:
                        await emit(
                            {
                                "type": "citation",
                                "data": {
                                    "document": [(w["text"] or w["snippet"] or w["title"])[:2000]],
                                    "metadata": [{"source": w["url"], "name": f"[{tag}] {w['title']}"}],
                                    "source": {"name": f"[{tag}] {w['title'] or w['url']}", "url": w["url"]},
                                },
                            }
                        )
                out.append("")
        yield "\n".join(out) + "\n"

        if not self.valves.SUMMARISE or not (sibils_items or web_items):
            await status("Done", True)
            return

        await status("Cross-checking the evidence…")
        if sibils_ok and sibils_items:
            heading = "\n## Cross-checked summary\n*Written by the local model from the evidence above only. Labels are set from the cited source tags: SIBiLS = curated literature, web = uncurated pages, both = stated by each. Check the sources.*\n\n"
        else:
            heading = "\n## Summary from web sources only\n*No curated SIBiLS evidence was available: everything below is uncurated and unverified.*\n\n"
        yield heading

        total = self.valves.EVIDENCE_CHARS
        web_budget = int(total * self.valves.WEB_SHARE) if sibils_items else total
        sib_budget = total - (web_budget if web_items else 0)

        def take(items: list[str], budget: int) -> list[str]:
            kept, used = [], 0
            for item in items:
                if used + len(item) > budget:
                    break
                kept.append(item)
                used += len(item)
            return kept

        # Spans first so every SIBiLS answer survives the budget, then passages.
        sib_lines = take(
            [f"[{t}] SIBiLS answer: {a}" for t, a, _ in sibils_items if a]
            + [f"[{t}] passage: {p[: self.valves.PASSAGE_CHARS]}" for t, _, p in sibils_items if p],
            sib_budget,
        )
        web_lines = take(
            [f"[{t}] {title} ({url}): {text[: self.valves.WEB_PAGE_CHARS]}" for t, title, url, text in web_items],
            web_budget,
        )
        prompt = (
            f"User question: {question}\n"
            + (f"(English: {query})\n" if query != question else "")
            + "\n=== SIBILS EVIDENCE (curated, primary) ===\n"
            + ("\n\n".join(sib_lines) or "(none)")
            + "\n\n=== WEB SOURCES (uncurated, secondary) ===\n"
            + ("\n\n".join(web_lines) or "(none)")
            + "\n\nCross-check the evidence and answer each part of the question as labelled bullets. /no_think"
        )
        check = [{"role": "system", "content": SUMMARY_SYSTEM}, {"role": "user", "content": prompt}]
        sibils_tags = {t for t, _, _ in sibils_items}
        web_tags = {t for t, _, _, _ in web_items}
        corpus = " ".join(
            [question, query]
            + [f"{a} {p}" for _, a, p in sibils_items]
            + [f"{title} {url} {text}" for _, title, url, text in web_items]
        )
        try:
            english = await self._complete(check, self.valves.SUMMARY_TOKENS, temperature=0.3)
            checked, unverified = _check_summary(english, sibils_tags, web_tags, corpus)
            yield checked.strip() + "\n"
            if unverified:
                yield (
                    "\n> ⚠ **Not found in any source above:** "
                    + ", ".join(unverified)
                    + ". Treat the claims that mention these as unsupported.\n"
                )
            if language:
                await status(f"Translating the summary into {language}…")
                translate = [
                    {"role": "system", "content": TRANSLATE_ANSWER_SYSTEM.format(language=language)},
                    {"role": "user", "content": checked + "\n\n/no_think"},
                ]
                yield f"\n<details>\n<summary>{language} (machine translation, less accurate than the English above)</summary>\n\n"
                async for chunk in self._stream(translate, self.valves.SUMMARY_TOKENS * 2):
                    yield chunk
                yield "\n\n</details>\n"
        except Exception as e:
            yield f"\n\n*The summary could not be generated ({e}). The evidence above is complete.*"
        await status("Done", True)

    # -- sources -----------------------------------------------------------

    async def _sibils(self, api: str, query: str) -> dict:
        # Connection attempts from this network occasionally hang until the OS
        # gives up (~2 min); fail fast and retry once instead.
        timeout = httpx.Timeout(self.valves.SIBILS_TIMEOUT, connect=15)
        body = {
            "question": query,
            "mode": self.valves.SIBILS_MODE,
            "depth": self.valves.DEPTH,
            "retrieval_n": self.valves.RETRIEVAL_N,
            "final_n": self.valves.FINAL_N,
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            try:
                r = await client.post(f"{api}/qa", json=body)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                r = await client.post(f"{api}/qa", json=body)
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code >= 400:
            raise RuntimeError(data.get("detail") or data.get("error") or f"HTTP {r.status_code}")
        return data

    @staticmethod
    def _web_query(query: str) -> str:
        """Search engines match a scientific name far better than a sentence."""
        names = re.findall(r"\b([A-Z][a-z]{2,}\s+[a-z]{3,})\b", query)
        names = [n for n in names if not re.match(r"(?i)(I|The|What|Which|How|Give|Tell)\s", n)]
        return " ".join(dict.fromkeys(f'"{n}"' for n in names)) if names else query

    async def _wikipedia(self, client: httpx.AsyncClient, query: str, terms: list[str]) -> list[dict]:
        """Wikipedia's API, queried directly: reliable where search engines rate-limit."""
        names = list(dict.fromkeys(re.findall(r"\b([A-Z][a-z]{2,}\s+[a-z]{3,})\b", query)))
        out = []
        for lang in [l.strip() for l in self.valves.WIKIPEDIA_LANGS.split(",") if l.strip()]:
            for name in names[:3]:
                try:
                    r = await client.get(
                        f"https://{lang}.wikipedia.org/w/api.php",
                        params={
                            "action": "query", "format": "json", "redirects": 1, "titles": name,
                            "prop": "extracts|info", "explaintext": 1, "inprop": "url",
                        },
                        headers={"User-Agent": "KYBELE-literature-assistant/0.4 (https://kybele-ai.eu/)"},
                        timeout=15,
                    )
                    for page in (r.json().get("query", {}).get("pages") or {}).values():
                        if "missing" in page or not page.get("extract"):
                            continue
                        text = _clean(page["extract"])
                        out.append(
                            {
                                "title": f"Wikipedia ({lang}): {page.get('title')}",
                                "url": page.get("fullurl") or f"https://{lang}.wikipedia.org/wiki/{quote(name)}",
                                "snippet": text[:300],
                                "text": _relevant(text, terms, self.valves.WEB_PAGE_CHARS) or text[: self.valves.WEB_PAGE_CHARS],
                            }
                        )
                except Exception:
                    continue
        return out

    async def _web(self, query: str) -> list[dict]:
        blocked = {d.strip().lower() for d in self.valves.WEB_BLOCKLIST.split(",") if d.strip()}
        timeout = httpx.Timeout(self.valves.WEB_TIMEOUT, connect=10)
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            terms = _key_terms(query)

            async def searx() -> list:
                try:
                    r = await client.get(
                        f"{self.valves.SEARXNG_URL.rstrip('/')}/search",
                        params={"q": self._web_query(query), "format": "json", "engines": self.valves.WEB_ENGINES},
                    )
                    r.raise_for_status()
                    return r.json().get("results", [])
                except Exception:
                    return []

            wiki, searx_results = await asyncio.gather(self._wikipedia(client, query, terms), searx())
            results, seen = list(wiki), {w["url"] for w in wiki}
            for x in searx_results:
                url = x.get("url") or ""
                host = urlparse(url).netloc.lower()
                if urlparse(url).scheme not in ("http", "https") or not host or url in seen:
                    continue
                if any(host == b or host.endswith("." + b) for b in blocked):
                    continue
                seen.add(url)
                results.append(
                    {"title": _clean(x.get("title")), "url": url, "snippet": _clean(x.get("content")), "text": ""}
                )
                if len(results) >= self.valves.WEB_RESULTS:
                    break

            async def fetch(item: dict) -> None:
                try:
                    resp = await client.get(
                        item["url"], timeout=10, headers={"User-Agent": "Mozilla/5.0 (KYBELE literature assistant)"}
                    )
                    if resp.status_code < 400 and "html" in resp.headers.get("content-type", ""):
                        item["text"] = _relevant(_html_text(resp.text[:500000]), terms, self.valves.WEB_PAGE_CHARS)
                except Exception:
                    pass

            await asyncio.gather(*(fetch(it) for it in results[: self.valves.WEB_FETCH] if not it["text"]))
            return results
