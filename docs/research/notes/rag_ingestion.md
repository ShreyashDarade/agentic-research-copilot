# RAG and source-ingestion stack (state as of 2026-12-23)

"[local run]" below means executed on 2026-12-23 on Windows 11, CPython 3.12.12, in a throwaway venv outside the project (scratchpad). No test suite was run and no project file other than this one was changed.

## Recommended stack at a glance

### Takeaway
FastEmbed (bge-small + BM25) + langchain-qdrant hybrid + langchain-text-splitters + trafilatura + pypdf + httpx-secure + ddgs (optional SearXNG/Tavily) + LLM structured-output judge. The one blocker: langchain-qdrant 1.2.0 cannot be installed next to qdrant-client 1.16 or newer.

### Cited Findings
| Package | Version (upload date) | requires_python | License | Source |
|---|---|---|---|---|
| fastembed | 0.10.0 (2026-12-14) | >=3.11 | Apache-2.0 | [PyPI](https://pypi.org/project/fastembed/) |
| langchain-qdrant | 1.2.0 (2026-11-23) | >=3.11,<4 | MIT | [PyPI](https://pypi.org/project/langchain-qdrant/) |
| qdrant-client | 1.21.0 (2026-12-21) | >=3.11 | Apache-2.0 | [PyPI](https://pypi.org/project/qdrant-client/) |
| langchain-text-splitters | 1.2.0 (2026-11-23) | >=3.11,<4 | MIT | [PyPI](https://pypi.org/project/langchain-text-splitters/) |
| langchain-core / langchain | 1.9.6 / 1.7.1 (2026-12-21) | >=3.11,<4 | MIT | [PyPI](https://pypi.org/project/langchain-core/) |
| trafilatura | 2.4.0 (2026-11-23) | >=3.10 | Apache-2.0 | [PyPI](https://pypi.org/project/trafilatura/) |
| pypdf | 7.4.2 (2026-12-19) | >=3.10 | BSD-3-Clause | [PyPI](https://pypi.org/project/pypdf/) |
| httpx | 0.29.0 (2026-11-26) | >=3.10 | BSD-3-Clause | [PyPI](https://pypi.org/project/httpx/) |
| httpx-secure | 2.0.5 (2026-12-15) | >=3.11 | 0BSD | [PyPI](https://pypi.org/project/httpx-secure/) |
| ddgs | 9.16.1 (2026-10-23) | >=3.10 | MIT | [PyPI](https://pypi.org/project/ddgs/) |
| tavily-python | 0.8.5 (2026-10-06) | >=3.8 | MIT | [PyPI](https://pypi.org/project/tavily-python/) |
| sentence-transformers | 6.3.0 (2026-11-11) | >=3.10 | Apache-2.0 | [PyPI](https://pypi.org/project/sentence-transformers/) |
| ollama (Python) | 0.6.5 (2026-12-03) | >=3.8 | MIT | [PyPI](https://pypi.org/project/ollama/) |
| onnxruntime | 1.32.0 (2026-11-13) | >=3.11 | MIT | [PyPI](https://pypi.org/project/onnxruntime/) |

### Inferences
- Suggested pins: `fastembed>=0.10,<0.11`, `langchain-qdrant==1.2.0`, `qdrant-client>=1.15.1,<1.16`, `langchain-text-splitters>=1.2,<2`, `trafilatura>=2.4,<3`, `pypdf>=7.4`, `httpx>=0.28.1,<1`, `httpx-secure>=2.0.5,<3`, `ddgs>=9.16`.
- Custom code still needed: a ~25-line FastEmbed `Embeddings` adapter, a ~30-line fetch wrapper (size/type/time limits), deterministic chunk ids, and the judge prompt/schema. Everything else is library.

### Gaps
- The whole set was not resolved against the project's actual dependency file.

## Embeddings with no API key

### Takeaway
Use FastEmbed with `BAAI/bge-small-en-v1.5` (384-dim, ~67 MB, MIT): ONNX, no torch, works on Windows with Python 3.12. sentence-transformers requires torch; Ollama needs a separate running daemon.

### Cited Findings
- fastembed 0.10.0 requires Python >=3.11; it depends on onnxruntime, tokenizers, huggingface-hub, numpy, py-rust-stemmers, with dependency markers up to Python 3.14. — [PyPI](https://pypi.org/project/fastembed/)
- Small dense models (dim / GB / license): bge-small-en-v1.5 384/0.067/MIT; snowflake-arctic-embed-xs 384/0.09/Apache-2.0; all-MiniLM-L6-v2 384/0.09/Apache-2.0; arctic-embed-s 384/0.13/Apache-2.0; nomic-embed-text-v1.5-Q 768/0.13/Apache-2.0; bge-base-en-v1.5 768/0.21/MIT; paraphrase-multilingual-MiniLM-L12-v2 384/0.22/Apache-2.0. — [FastEmbed supported models](https://qdrant.github.io/fastembed/examples/Supported_Models/)
- Windows + 3.12.12 install and inference of bge-small, BM25 and the MiniLM reranker succeeded; weights for bge-small plus reranker took ~151 MB of cache. [local run] ONNX repo actually downloaded is `Qdrant/bge-small-en-v1.5-onnx-Q`. [local run]
- sentence-transformers 6.3.0 has `torch>=2.2` as a core dependency. — [PyPI](https://pypi.org/project/sentence-transformers/). On 3.12 it resolves to 48 packages including torch 2.16.0 and transformers 5.27.1. [local run, `uv pip compile`]
- Ollama: `POST http://localhost:11434/api/embed` with `model` and `input`; Python `ollama.embed(model='embeddinggemma', input=[...])['embeddings']`; vectors are L2-normalized; typical length 384–1024. — [Ollama docs](https://docs.ollama.com/capabilities/embeddings)

Adapter and hybrid store (verified [local run]):
```python
from fastembed import TextEmbedding
from langchain_core.embeddings import Embeddings

class FastEmbedDense(Embeddings):
    def __init__(self, model="BAAI/bge-small-en-v1.5", cache_dir=None):
        self._m = TextEmbedding(model, cache_dir=cache_dir)
    def embed_documents(self, texts):
        return [v.tolist() for v in self._m.passage_embed(texts)]
    def embed_query(self, text):
        return next(iter(self._m.query_embed(text))).tolist()
```

### Inferences
- Set `cache_dir` (or `FASTEMBED_CACHE_PATH`) to a persistent directory and pre-download in the Docker build so the first request does not fetch weights. The env var name is from prior knowledge, unconfirmed here.
- The adapter avoids adding `langchain-community` just for its `FastEmbedEmbeddings`.
- Changing the embedding model changes vector size: put model name/dim in the collection name or recreate the collection. The old token-hash vectors cannot be reused.

### Gaps
- `embeddinggemma` dimension, download size and license terms (Gemma terms are not an OSI license, from prior knowledge) not confirmed.

## langchain-qdrant: hybrid retrieval, local mode, async, ids, filters, indexes, reranking

### Takeaway
`QdrantVectorStore` does dense, sparse and hybrid (server-side RRF) with `FastEmbedSparse("Qdrant/bm25")`. It pins qdrant-client to 1.15.x, so the project's 1.18 must be downgraded, or else the adapter skipped in favour of the native Query API.

### Cited Findings
- **Version conflict:** langchain-qdrant 1.2.0 requires `qdrant-client>=1.15.1,<1.16.0`. — [PyPI](https://pypi.org/project/langchain-qdrant/), [pyproject on master](https://raw.githubusercontent.com/langchain-ai/langchain/master/libs/partners/qdrant/pyproject.toml). Requiring `qdrant-client==1.18.*` with it is unsatisfiable. [local run]
- Its `fastembed` extra applies only when `python_version < "3.13"`; on 3.13+ add `fastembed` as a direct dependency. — [pyproject](https://raw.githubusercontent.com/langchain-ai/langchain/master/libs/partners/qdrant/pyproject.toml)
- qdrant-client 1.21.0's `fastembed` extra wants `fastembed>=0.10,<0.11`. — [PyPI](https://pypi.org/project/qdrant-client/)
- Latest Qdrant server is v1.21.0 (2026-12-21). — [GitHub releases API](https://api.github.com/repos/qdrant/qdrant/releases/latest)
- Exports: `from langchain_qdrant import QdrantVectorStore, RetrievalMode, FastEmbedSparse`. Modes DENSE (default), SPARSE, HYBRID. — [LangChain docs](https://docs.langchain.com/oss/python/integrations/vectorstores/qdrant)
- Payload layout: text in `page_content`, metadata dict in `metadata`; defaults `vector_name=""`, `sparse_vector_name="langchain-sparse"`; `validate_collection_config=True` raises `QdrantVectorStoreError` on a mismatched collection. No native async overrides. — [source](https://raw.githubusercontent.com/langchain-ai/langchain/master/libs/partners/qdrant/langchain_qdrant/qdrant.py). `asimilarity_search` still works through the base class (thread executor). [local run]
- Filter keys are therefore nested: `metadata.run_id`. Verified with both `:memory:` and `path=` modes. [local run]
- Non-UUID string ids are rejected: `ValueError: Point id abc-1 is not a valid UUID`. [local run] This confirms the existing adapter's bug. UUIDs are used in the docs. — [LangChain docs](https://docs.langchain.com/oss/python/integrations/vectorstores/qdrant)
- Local mode ignores payload indexes (`UserWarning: Payload indexes have no effect in the local Qdrant`). [local run]
- Tenant index: keyword payload index with `is_tenant: true` (since 1.11); optional per-tenant HNSW with `m=0, payload_m=16`. — [Qdrant multitenancy](https://qdrant.tech/documentation/manage-data/multitenancy/)
- Sparse models: `Qdrant/bm25` (0.01 GB, Apache-2.0, needs IDF modifier), `prithivida/Splade_PP_en_v1` (0.53 GB, Apache-2.0). Rerankers: `Xenova/ms-marco-MiniLM-L-6-v2` 0.08 GB Apache-2.0; L-12 0.12; jina-reranker-v1-tiny-en 0.13 Apache-2.0; bge-reranker-base 1.04 MIT; **jina-reranker-v2-base-multilingual is CC-BY-NC-4.0 (non-commercial)**. — [FastEmbed supported models](https://qdrant.github.io/fastembed/examples/Supported_Models/)

Store, filter, ids, index (verified [local run]):
```python
import uuid
from langchain_qdrant import FastEmbedSparse, QdrantVectorStore, RetrievalMode
from qdrant_client import models

ids = [str(uuid.uuid5(uuid.NAMESPACE_URL,
        f"{d.metadata['run_id']}|{d.metadata['source']}|{d.metadata['start_index']}")) for d in chunks]

store = QdrantVectorStore.from_documents(
    chunks, FastEmbedDense(), ids=ids,
    sparse_embedding=FastEmbedSparse(model_name="Qdrant/bm25"),
    retrieval_mode=RetrievalMode.HYBRID,
    collection_name="research_chunks",
    location=":memory:",          # or path="./qdrant_data", or url="http://qdrant:6333"
)
flt = models.Filter(must=[models.FieldCondition(
    key="metadata.run_id", match=models.MatchValue(value=run_id))])
hits = store.similarity_search_with_score(query, k=20, filter=flt)

store.client.create_payload_index("research_chunks", "metadata.run_id",
    field_schema=models.KeywordIndexParams(type=models.KeywordIndexType.KEYWORD, is_tenant=True))
```
`from_documents(..., force_recreate=True)` drops the collection; do not use it in production. To attach to an existing one use `QdrantVectorStore.from_existing_collection(...)` with the same embedding, sparse and mode arguments ([source](https://raw.githubusercontent.com/langchain-ai/langchain/master/libs/partners/qdrant/langchain_qdrant/qdrant.py)).

Reranking (verified [local run]; returns raw logits in input order):
```python
from fastembed.rerank.cross_encoder import TextCrossEncoder
rr = TextCrossEncoder("Xenova/ms-marco-MiniLM-L-6-v2")
scores = list(rr.rerank(query, [d.page_content for d, _ in hits]))
top = sorted(zip(scores, hits), key=lambda x: x[0], reverse=True)[:6]
```

Fallback if qdrant-client 1.21 must be kept (native async hybrid, verified [local run]):
```python
c = AsyncQdrantClient(":memory:")
await c.create_collection("c",
    vectors_config={"dense": models.VectorParams(size=384, distance=models.Distance.COSINE)},
    sparse_vectors_config={"bm25": models.SparseVectorParams(modifier=models.Modifier.IDF)})
# upsert: vector={"dense": [...], "bm25": models.SparseVector(indices=..., values=...)}
r = await c.query_points("c", prefetch=[
        models.Prefetch(query=qd, using="dense", limit=20, filter=f),
        models.Prefetch(query=models.SparseVector(indices=qs.indices.tolist(), values=qs.values.tolist()),
                        using="bm25", limit=20, filter=f)],
    query=models.FusionQuery(fusion=models.Fusion.RRF), limit=8, with_payload=True)
```

### Inferences
- Framework-first choice: take langchain-qdrant and downgrade to qdrant-client 1.15.x, running a matching server (1.15.x, or 1.16 at most; the client is expected to warn when minor versions differ by more than one, unconfirmed). Choose the native fallback only if server 1.19+ features are needed.
- Hybrid scores are RRF rank scores (top hit 1.0 in the run), not similarities: do not threshold them as cosine; threshold on reranker scores.
- Do the run/tenant filter in the store query, never after retrieval.
- Sync calls plus ONNX inference are CPU-bound: call from FastAPI through the `a*` methods or `asyncio.to_thread`.

### Gaps
- No release date for a langchain-qdrant version supporting qdrant-client >1.15 was found.
- Behaviour against a live Qdrant server (not local mode) was not run.

## langchain-community status and text splitters

### Takeaway
langchain-community is sunset; do not add it. Splitters live in `langchain-text-splitters` 1.2.0.

### Cited Findings
- README: "`langchain-community` has been sunset." — [README](https://raw.githubusercontent.com/langchain-ai/langchain-community/main/README.md). Last PyPI release 0.4.2, 2026-05-22. — [PyPI](https://pypi.org/project/langchain-community/)
- Search results report the repo archived (read-only) on 2026-06-19 after a 2026-05-22 announcement (announcement date from a third-party source). — [GitHub](https://github.com/langchain-ai/langchain-community), [LangChain forum](https://forum.langchain.com/t/langchain-community-sunset-bug-fixes-via-fork-only/3979)
- langchain-text-splitters 1.2.0, MIT, Python >=3.11. — [PyPI](https://pypi.org/project/langchain-text-splitters/)

```python
from langchain_text_splitters import RecursiveCharacterTextSplitter, MarkdownHeaderTextSplitter
splitter = RecursiveCharacterTextSplitter(chunk_size=1200, chunk_overlap=150, add_start_index=True)
chunks = splitter.split_documents(docs)   # verified [local run]
```

### Inferences
- With markdown output from trafilatura, run `MarkdownHeaderTextSplitter` first (heading metadata for citations), then the recursive splitter. `MarkdownHeaderTextSplitter` was imported but not exercised.
- 1200 characters is roughly 300 English tokens, safely under bge-small's 512-token window (window size from prior knowledge). These sizes are a starting point, not benchmarked.

### Gaps
- None material.

## Web and PDF extraction

### Takeaway
Default: trafilatura for HTML, pypdf for PDF, both light and permissive. Keep docling optional; avoid PyMuPDF (AGPL).

### Cited Findings
- trafilatura 2.4.0 is Apache-2.0 (versions before 1.8.0 were GPLv3+). — [PyPI](https://pypi.org/project/trafilatura/). Resolves to 13 packages. [local run]
- Vendor's own benchmark (2026-10-02, 990 documents) F-score: trafilatura 2.3.0 0.926, justext 0.862, readability-lxml 0.853, newspaper4k 0.803, beautifulsoup4 get_text 0.690. — [trafilatura evaluation](https://trafilatura.readthedocs.io/en/latest/evaluation.html)
- PyMuPDF 2.3 (2026-12-18) is "Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License". — [PyPI](https://pypi.org/project/PyMuPDF/). `pymupdf4llm` 2.3 is now a placeholder; its code moved into pymupdf 2.x. — [README](https://raw.githubusercontent.com/pymupdf/pymupdf4llm/main/README.md)
- docling 2.159.1 (2026-12-16), MIT. — [PyPI](https://pypi.org/project/docling/). Default install resolves to 110 packages including torch 2.16.0 and transformers. [local run]
- crawl4ai 0.9.6 (2026-11-20): labelled Apache-2.0 on [PyPI](https://pypi.org/project/crawl4ai/), but its LICENSE adds a **mandatory attribution requirement** beyond Apache-2.0. — [LICENSE](https://raw.githubusercontent.com/unclecode/crawl4ai/main/LICENSE). It pulls in Playwright and the openai SDK (97 packages). [local run]

Verified [local run] on a live HTML page and a live PDF:
```python
import io, trafilatura, pypdf

def extract(body: bytes, content_type: str, url: str) -> str:
    if content_type == "application/pdf":
        return "\n\n".join((p.extract_text() or "")
                           for p in pypdf.PdfReader(io.BytesIO(body)).pages[:200]).strip()
    if content_type == "text/plain":
        return body.decode("utf-8", "replace")
    return trafilatura.extract(body, url=url, output_format="markdown",
                               include_tables=True, include_comments=False) or ""
# title/date metadata:
doc = trafilatura.bare_extraction(body, url=url, with_metadata=True)  # Document: doc.title, doc.text
```
- `trafilatura.extract` returns `None` for a page with no content. [local run]

### Inferences
- Empty extraction must be an explicit per-source failure (status + reason) shown to the user. Delete the synthetic-text substitution.
- Never use trafilatura's own downloader for user URLs; pass it bytes fetched by the guarded client.
- Run extraction in a thread with a timeout; page cap guards against hostile PDFs.
- Scanned PDFs yield empty text with pypdf; report that, or offer docling as an optional extra. JS-rendered pages are likewise out of scope for the default.

### Gaps
- No independent current PDF extraction benchmark was reviewed.
- The trafilatura benchmark is self-published and predates 2.4.0.

## Free web search for discovery

### Takeaway
Default to `ddgs` (zero setup, but unofficial scraping, "educational purposes only"); offer self-hosted SearXNG for reliability/control and Tavily as an opt-in key. Put them behind one small interface.

### Cited Findings
- ddgs 9.16.1, MIT; description says "This library is for educational purposes only." — [PyPI](https://pypi.org/project/ddgs/). It is a metasearch over Bing, Brave, DuckDuckGo, Google, Mojeek, Yahoo, Wikipedia and others, with a `backend` parameter. — [README](https://raw.githubusercontent.com/deedy5/ddgs/main/README.md)
- One live query returned relevant results with keys `title`, `href`, `body`. [local run]
- SearXNG JSON API: `GET /search?q=...&format=json`; `json` must be enabled under `search: formats:` in `settings.yml`, otherwise 403. — [SearXNG search API](https://docs.searxng.org/dev/search_api.html)
- SearXNG is **AGPL-3.0**. — [LICENSE](https://raw.githubusercontent.com/searxng/searxng/master/LICENSE)
- Tavily free: 1,000 credits/month, no card; basic search 1 credit, advanced 2. — [API credits](https://docs.tavily.com/documentation/api-credits.md). Free plan 100 RPM; 429 on excess. — [Rate limits](https://docs.tavily.com/documentation/rate-limits)
- Tavily terms: internal business purposes only; free trial "as is" and terminable any time; Tavily and its AI providers may retain inputs and outputs for training. — [Terms](https://www.tavily.com/terms)

```python
from ddgs import DDGS
results = DDGS(timeout=10).text("query", max_results=5)   # [{'title','href','body'}]; sync, verified

# SearXNG (not run here)
r = await client.get(f"{SEARXNG_URL}/search", params={"q": q, "format": "json"})
urls = [x["url"] for x in r.json()["results"]]
```

### Inferences
- ddgs can be rate limited or break when engines change; wrap in `asyncio.to_thread`, handle exceptions, and surface "no sources found" instead of inventing content.
- SearXNG run as a separate, unmodified service over HTTP does not by itself put AGPL obligations on the app's code (general reading, not legal advice). It also depends on upstream engines blocking or not.
- The SearXNG client needs a separate unguarded httpx client because it is typically on a private address; its URL must come from config only. Result URLs must go through the guarded client.
- Tavily is a proprietary hosted service, so it sits outside "free/open source"; optional only.

### Gaps
- No measured reliability or rate-limit figures for ddgs.
- Terms of the individual engines ddgs scrapes were not reviewed.

## SSRF protection for user URLs with httpx

### Takeaway
Use `httpx-secure` 2.0.5 (0BSD): it pins the validated IP at connection level and covers every redirect hop. It does not limit response size, content type, port or total time, so add those yourself.

### Cited Findings
- httpx-secure 2.0.5 (2026-12-15), 0BSD, Python >=3.11, depends on httpx>=0.28.1, httpcore>=1.0.9, anyio. `from httpx_secure import httpx_ssrf_protection, SSRFProtectionError`; async client only; create with `trust_env=False`. — [PyPI](https://pypi.org/project/httpx-secure/), [GitHub](https://github.com/Zaczero/httpx-secure)
- Source inspection of the installed 2.0.5 [local run]: it wraps the httpcore network backend; it resolves, validates one selected IP, and opens the data connection to that numeric IP, keeping URL, Host header and TLS name; blocks non-global, multicast, site-local, scoped, IPv4-mapped and NAT64-embedded addresses; rejects proxies, Unix sockets and custom transports (`ValueError`); uses private httpx/httpcore internals; DNS cache 1000 entries / 600 s TTL; hostname selection may open a bare TCP probe even to a denied address (no HTTP data sent).
- Live results [local run]: blocked `127.0.0.1`, `169.254.169.254`, `[::1]`, `[::ffff:127.0.0.1]`, `[64:ff9b::7f00:1]`, `224.0.0.1`; `localhost`/`localtest.me` with nothing listening raised `ConnectError`; `ftp://` raised `UnsupportedProtocol`; HTTPS with certificate verification worked; a `custom_validator` allowing only port 80 blocked the http→https redirect hop of a real site, so hops are re-validated.
- OWASP: checking DNS answers separately does not stop rebinding; connect only to a validated address, keep hostname for Host/SNI, allow only http/https, block metadata/loopback/private/link-local/ULA/multicast, normalize IPv4-mapped and NAT64, and add egress firewall rules. It advises disabling redirect following. — [OWASP cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html)
- Alternatives: `safehttpx` 0.2.3 (2026-12-17, MIT) depends on `httpx2`, not httpx. — [PyPI](https://pypi.org/project/safehttpx/). Smaller projects: [ssrf-guard](https://github.com/brunorbm/ssrf-guard), [ssrfguard](https://github.com/kmoneil/ssrfguard) (not evaluated).
- httpx 0.29.0 (2026-11-26) raised the minimum Python to 3.10 and added `FunctionAuth`. — [CHANGELOG](https://raw.githubusercontent.com/encode/httpx/master/CHANGELOG.md). Pydantic maintains a fork, `httpx2` (2.18.1, 2026-12-07) — [PyPI](https://pypi.org/project/httpx2/); huggingface-hub and langsmith already depend on it. [local run] Web search results claiming no httpx release since 2024 are contradicted by PyPI.

Fetch wrapper (verified [local run]: HTML and PDF fetched; size cap, content type and loopback all rejected):
```python
import asyncio, httpx
from httpx_secure import httpx_ssrf_protection

class FetchError(Exception): pass
ALLOWED = {"text/html", "application/xhtml+xml", "text/plain", "application/pdf"}

def make_client():
    return httpx_ssrf_protection(
        httpx.AsyncClient(trust_env=False, follow_redirects=True, max_redirects=5,
                          timeout=httpx.Timeout(15, connect=5),
                          headers={"Accept-Encoding": "gzip, deflate"}),
        custom_validator=lambda host, ip, port: port in (80, 443))

async def fetch(client, url, max_bytes=10_000_000, total=30):
    if httpx.URL(url).scheme not in ("http", "https"):
        raise FetchError("scheme")
    try:
        async with asyncio.timeout(total):
            async with client.stream("GET", url) as r:
                r.raise_for_status()
                ct = r.headers.get("content-type", "").split(";")[0].strip().lower()
                if ct not in ALLOWED:
                    raise FetchError(f"content-type {ct}")
                buf = bytearray()
                async for chunk in r.aiter_bytes(65536):   # counts decompressed bytes
                    buf += chunk
                    if len(buf) > max_bytes:
                        raise FetchError("too large")
                return bytes(buf), ct, str(r.url)
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError) as e:   # SSRFProtectionError is a RequestError
        raise FetchError(f"{type(e).__name__}: {e}") from e
```

### Inferences
- Automatic redirects are acceptable here despite OWASP's advice, because validation is at the connect layer for every hop.
- Return a generic "URL could not be fetched" to end users (log details) so errors do not act as a port/host oracle.
- Also reject URLs with userinfo (`user@host`), and keep egress firewall rules as defence in depth.
- A single decompressed chunk can overshoot the cap before the check (decompression bomb residual); requesting `Accept-Encoding: identity` removes it at a bandwidth cost.
- Because the library relies on private internals, pin it and `httpx<1`.

### Gaps
- No independent security audit of httpx-secure or the alternatives was found.
- A public-to-private redirect could not be exercised directly (public redirector services returned 403/502); the port-validator hop test is the evidence.

## Claim verification / groundedness

### Takeaway
Default to an LLM judge with structured output (verdict + supporting quote per claim), plus a deterministic check that the quote occurs in the cited chunk. A local NLI/groundedness model is an optional second signal; ragas/deepeval are offline evaluation tools, not runtime gates.

### Cited Findings
- `cross-encoder/nli-deberta-v3-base`: Apache-2.0; labels in order contradiction, entailment, neutral; used via `CrossEncoder(...).predict(pairs)`. — [model card](https://huggingface.co/cross-encoder/nli-deberta-v3-base)
- Vectara HHEM-2.1-Open: Apache-2.0, ~0.1B flan-t5-base, score 0–1 for (premise, hypothesis); **requires `trust_remote_code=True`**. — [model card](https://huggingface.co/vectara/hallucination_evaluation_model)
- MiniCheck-Flan-T5-Large is MIT. — [model card](https://huggingface.co/lytang/MiniCheck-Flan-T5-Large). A benchmark repo notes the MiniCheck 7B variant is CC-BY-NC-4.0. — [rag-hallu-bench](https://github.com/mauroforlin/rag-hallu-bench)
- LettuceDetect 0.2.3 (2026-08-13), MIT, Python >=3.11; span-level detector. — [PyPI](https://pypi.org/project/lettucedetect/), [GitHub](https://github.com/KRLabsOrg/LettuceDetect). One study reports low span-F1 for LettuceDetect-large off its training domain (0.17). — [arXiv 2607.00895](https://arxiv.org/html/2607.00895)
- ragas 0.4.4 (2026-11-14), Apache-2.0; core dependencies include `langchain-community`, `openai`, `langchain_openai`, `datasets`. — [PyPI](https://pypi.org/project/ragas/)
- deepeval 4.3.7 (2026-12-01), Apache-2.0; resolves to 82 packages including openai. — [PyPI](https://pypi.org/project/deepeval/) [local run]

Judge sketch (not executed; uses the standard LangChain structured-output API):
```python
from typing import Literal
from pydantic import BaseModel

class ClaimVerdict(BaseModel):
    verdict: Literal["supported", "contradicted", "not_enough_info"]
    chunk_id: str | None
    quote: str | None   # verbatim from the chunk

judge = llm.with_structured_output(ClaimVerdict)
v = await judge.ainvoke(prompt_with_claim_and_chunks)
if v.verdict == "supported" and not (v.quote and norm(v.quote) in norm(chunks[v.chunk_id])):
    v.verdict = "not_enough_info"
```

### Inferences
| Option | For | Against |
|---|---|---|
| LLM structured judge | no new dependencies, handles multi-sentence reasoning, explainable | needs an LLM (hosted key or local Ollama), cost, non-deterministic, exposed to prompt injection from fetched pages |
| NLI cross-encoder | free, local, deterministic | torch (or own ONNX wiring), weak on long premises and numbers |
| HHEM / MiniCheck / LettuceDetect | purpose-built | torch; HHEM runs remote code (pin a revision); domain sensitivity |
| ragas / deepeval | ready metrics for offline eval | heavy; LLM-judge based anyway; ragas drags in the sunset langchain-community |

- With no LLM configured, report claims as "unverified"; never default to "supported".
- Treat fetched text as data in the judge prompt (delimit it, no tool access).

### Gaps
- No trustworthy head-to-head comparison of these verifiers on research-style claims was found.
- ragas runtime compatibility with current LangChain was not tested.
- The judge snippet was not run (no LLM key used).
 