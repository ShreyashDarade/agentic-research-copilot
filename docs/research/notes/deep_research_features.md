# Deep research feature survey (checked 2026-12-23)

Legend: Y = confirmed in a fetched page or search result; (s) = search snippet or third-party only; ? = unconfirmed (not found, or from background knowledge); — = not offered in that doc.
"Not found" does not mean absent. The pages read do not cover everything.

## 1. Feature table

| Feature | ChatGPT DR / OpenAI DR API | Gemini DR (app / API) | Claude Research | Perplexity (DR / API) | GPT Researcher |
|---|---|---|---|---|---|
| Plan review/edit | Y / ? (none built in) | Y / Y `collaborative_planning` (s) | ? | ? | Y `include_human_feedback` (s) |
| Clarifying questions | Y / ? (caller must do it) | ? (plan step stands in) | ? | ? | ? |
| Depth/effort | model picker / `reasoning.effort`, `max_tool_calls` | model tier / standard and Max agents (s) | ? | ? / `effort` fast,low,medium,high,xhigh | breadth 3, depth 2, concurrency 4 |
| Domain allow/block | Y (restrict or prioritise sites) / Y 100+100 | ? / ? | ? | ? / Y 200, `-` prefix excludes (Agent API) | ? (`query_domains`) |
| Recency/date | ? / — on `web_search` | ? / Y on grounding tool only | ? | ? / Y | ? |
| Location | ? / Y | ? / lat-long (Vertex, s) | ? | ? / Y | ? |
| File uploads | Y / Y vector stores | Y / Y documents (s) | ? (chat attachments) | Y (s) / ? | Y local and hybrid |
| Follow-up on report | ? / Y `previous_response_id` (?) | ? / Y `previous_interaction_id` (s) | ? (same chat) | Y (s) / ? | ? |
| Revise from feedback | interrupt mid-run Y; post-report ? | plan revise Y; report edit in Canvas ? | ? | ? | Y review loop (s) |
| Cancel | Y pause/adjust / Y `responses.cancel` | ? / ? | ? | ? | ? |
| Token/cost display | usage allowance / `usage` | request caps / usage (?) | plan limits | — ? / usage (?) | Y live cost (s) |
| Export | Md, Word, PDF | Export to Docs, copy | ? | PDF, doc, Page (s) | PDF, Word, Md (s) |
| Clickable citations | Y / Y annotations | Y / Y (s) | Y (s) | Y / Y | Y (?) |
| Academic/news mode | site restriction only | ? | connector (s) | `search_mode: academic` (Sonar Chat Completions only, s) | academic retrievers (?) |
| Connectors | Y apps / MCP, file search | Gmail, Drive / MCP (s) | Y Google Workspace, others | ? | MCP |
| Scheduled runs | ? (ChatGPT Tasks) | scheduled actions (s, not DR specific) / — | ? | Tasks exist (s) | — ? |
| Sharing | ? (shared links) | Share Canvas | ? | Pages, link (s) | — ? |

Perplexity: Sonar Chat Completions was slated for support until 2026-09-27; the Agent API replaces it (s).

## 2. Gaps in the app, ranked

"Cited report" is assumed to exist; check that citations are inline and clickable. If "AI plan of questions" is not editable before the run, gap S1 applies.

Standard (most products):
1. Plan edit before research (ChatGPT, Gemini, GPTR).
2. Follow-up questions on a finished report.
3. File uploads as sources.
4. Cancel a running job (the app has retry and delete only).
5. Export to PDF and Word.
6. Connectors / MCP.
7. Sharing a report (link). Partly unconfirmed.

Common:
8. Domain allow/block lists (cheap: native in OpenAI and Anthropic).
9. Depth/effort levels.
10. Revise the report from reviewer feedback (natural fit with reject).
11. Clarifying questions.
12. Recency filter (standard in search APIs, rare in apps).
13. Token/cost display (rare as money in consumer apps; common in APIs and dev tools).
14. Location.

Rare:
15. Scheduled runs.
16. Academic/news modes.

## 3. Built-in search parameters

### OpenAI Responses (official docs)
```json
{"type": "web_search",
 "filters": {"allowed_domains": ["..."], "blocked_domains": ["..."]},
 "user_location": {"type": "approximate", "country": "GB", "city": "London", "region": "London", "timezone": "Europe/London"},
 "search_context_size": "low|medium|high",
 "external_web_access": true,
 "return_token_budget": "default|unlimited",
 "search_content_types": ["text", "image"],
 "image_settings": {"max_results": 3, "caption": true}}
```
Request level: `include: ["web_search_call.action.sources"]` (also `"web_search_call.results"` for raw image results), `max_tool_calls`, `tool_choice`.
- Up to 100 allowed and 100 blocked domains, no scheme, subdomains included. Responses `web_search` only; `web_search_preview` lacks filters.
- `blocked_domains` is missing from published SDK types; a forum post says it was sometimes ignored.
- `search_context_size` default is medium. `return_token_budget` needs GPT-5+ reasoning models. Search context is capped at 128k.
- No recency/date parameter documented.
- Source: https://developers.openai.com/api/docs/guides/tools-web-search.md

### Anthropic (official docs)
```json
{"type": "web_search_20250305", "name": "web_search", "max_uses": 5,
 "allowed_domains": ["example.com"],
 "blocked_domains": ["bad.example"],
 "user_location": {"type": "approximate", "city": "...", "region": "...", "country": "US", "timezone": "America/Los_Angeles"}}
```
- `allowed_domains` or `blocked_domains`, never both (400). Bare domain with optional path, subdomains included.
- `user_location` needs at least one of city, region, country, timezone.
- `max_uses` is per turn, including `pause_turn` continuations; failed searches count. Errors arrive inside a 200 response (`max_uses_exceeded`). Handle `stop_reason: "pause_turn"`.
- Also `allowed_callers`. Newer versions: `web_search_20260209` (dynamic filtering; set `allowed_callers: ["direct"]` for models without programmatic tool calling) and `web_search_20260318` (`response_inclusion`).
- $10 per 1,000 searches plus tokens. No recency parameter (results carry `page_age`). Org admins can restrict domains in the Console.
- Source: https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool

### Gemini `google_search`
REST fields on `googleSearch`: `timeRangeFilter: {startTime, endTime}`, `searchTypes: {webSearch, imageSearch}`, `excludeDomains: []`.
Python SDK names (?): `time_range_filter`, `search_types`, `exclude_domains`.
- `timeRangeFilter`: Gemini API; start and end must both be set; start inclusive, end exclusive. JS SDK says not supported on Vertex.
- `excludeDomains`: Vertex only, up to 2,000 domains; .NET SDK says not supported in the Gemini API.
- No allow list and no max-uses parameter found. No location field on the tool (Vertex uses a separate lat-long retrieval config, s).
- Gemini 3+ can combine it with function calling; it can be combined with `url_context`.
- Gemini 3+ billing: 5,000 free search requests per month, then $14 per 1,000.
- Sources: https://aistudio.google.com/api-reference/caching , https://aistudio.google.com/docs/google-search , https://googleapis.github.io/js-genai/release_docs/interfaces/types.GoogleSearch.html , https://googleapis.github.io/dotnet-genai/api/Google.GenAI.Types.GoogleSearch.html

Design implication: a provider-neutral domain policy needs a post-filter on returned sources and on page fetches, because Gemini API has no domain control, Anthropic cannot mix allow and block, and only the parameters above are enforced by the provider.

## 4. Quality practices

From Anthropic's multi-agent research post (https://www.anthropic.com/engineering/multi-agent-research-system):
- Source ranking: prefer primary and authoritative sources; counter the bias toward SEO content farms with explicit heuristics.
- Effort scaling: simple fact 1 agent and 3-10 tool calls; comparison 2-4 subagents and 10-15 calls each; complex 10+ subagents.
- Search broad first, then narrow. 3-5 parallel subagents, each with objective, output format, tool guidance and boundaries.
- Stop when results are sufficient; guard against endless searching for sources that do not exist.
- Separate citation pass attributing each claim.
- Evaluate with an LLM judge (factual accuracy, citation accuracy, completeness, source quality, tool efficiency) on about 20 queries, plus human review.

Recommendations (not confirmed against a vendor source):
- Contradictions: keep both claims with source and date, mark the claim "disputed", prefer primary and newer, show it in the report.
- Domain diversity: cap claims per domain; require 2+ independent domains for key claims; dedupe syndicated copies.
- Stop criteria: hard caps on searches, fetches, tokens and wall time, plus a "no new sources" rule.
- Prompt injection: treat page text as data; researchers get no secrets and no write tools; block private-network and non-HTTP fetches (including redirects); do not auto-load images from report Markdown; only link URLs that the search or fetch actually returned; keep private files or connectors out of the same agent turn as open-web access.
- Known real case: the ShadowLeak zero-click exfiltration from ChatGPT Deep Research with Gmail and browsing, since patched (https://www.malwarebytes.com/nl/blog/news/2025/09/chatgpt-deep-research-zero-click-vulnerability-fixed-by-openai).

## Other sources
- https://help.openai.com/en/articles/10500283-deep-research-in-chatgpt
- https://developers.openai.com/api/docs/guides/deep-research
- https://support.google.com/gemini/answer/15719111
- https://ai.google.dev/gemini-api/docs/deep-research
- https://support.claude.com/en/articles/11088861-use-research-on-claude.md
- https://docs.perplexity.ai/docs/agent-api/filters.md
- https://docs.gptr.dev/docs/gpt-researcher/gptr/config
- https://docs.gptr.dev/docs/gpt-researcher/multi_agents/langgraph
 