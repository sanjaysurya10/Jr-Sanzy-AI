# 0003 -- Model router, budget controller and Gemini

- Status: accepted
- Date: 2026-11-30 (prices and terms below were read from Google's pages on this date)

## Decision

Every model call goes through `app/llm/router.py` (`generate()`), which owns provider choice,
privacy rules, budget checks, retries and usage logging. Features never import a provider SDK
(CLAUDE.md rules 5 to 7). The first provider is Gemini through `google-genai`.

- **Model:** `gemini-3.5-flash-lite` for all three tasks. It is the current cost-efficient model,
  accepts images, and is free of charge on the free tier. `gemini-2.5-flash` is deprecated and
  Google routes it to 3.5 Flash-Lite from 2026-12-01, so it was not used.
- **Paid price (USD per million tokens):** $0.30 input, $2.50 output, thinking tokens included in
  output. Source: https://ai.google.dev/gemini-api/docs/pricing. Dollars are counted as euros (see
  `pricing.py`), which overstates cost on purpose.
- **Free tier vs paid tier** is a property of the API key, so it is a setting
  (`GEMINI_TIER=free|paid`), not something the code can detect. Free is the default.

## Privacy answer to a PRD open question

PRD 12.3 asked whether Google's paid tier is free of training use. Google's pricing page lists
"Used to improve our products": **Yes** on the free tier, **No** on the paid tier. So the free tier
is treated as unsafe for sensitive data (the router skips it when `sensitive=True`), and the paid
tier is the only way email content could ever be sent. Before enabling that, read the full terms
and record the result here; the pricing page is a summary.

## How the pieces behave

- **Order of checks per provider:** skip if sensitive and free tier, skip if a photo is attached and
  the provider cannot see, check the budget, call with a timeout. A budget refusal stops the whole
  chain; it does not try the next provider (FR-LLM-4).
- **Budget is checked before every call**, including the retry and the repair attempt.
- **What counts as spend:** the provider's reported cost, or the estimate when a call failed before
  reporting one. Blocked attempts never ran, so they are not spend. Free calls estimate zero, so
  they always pass, even with both limits at 0.
- **Failures:** HTTP 429, 5xx, timeouts and connection errors are retried once after 2 seconds,
  then the next provider is tried. HTTP 400, 401, 403 and refused content stop the request.
- **Structured output:** the reply is parsed and validated; if invalid, one repair attempt names the
  problem (locations and messages only, never the rejected values). A second failure raises.
- **Usage rows hold numbers and codes only.** No prompt text, reply text or image is stored.
- **Own database sessions:** the router writes usage rows in short sessions of its own, so a row
  survives if the caller's transaction rolls back, and it runs them in a worker thread so the
  event loop is never blocked.
- **One block, one push a day:** every blocked call is logged; only the first of the user's local
  day sends a push (FR-BUDGET-5). Quiet hours for pushes arrive in Phase 10.
- **No key, no AI:** without `GEMINI_API_KEY` there is no eligible provider and the router raises
  `NoEligibleProvider`, which features turn into their rule-based fallbacks.

## Not done, on purpose

- `openai` is not installed. The PRD makes it optional and only after budget approval.
- Voice (`voice_intent`) is added in Phase 7b.

## Hard spending limit (FR-BUDGET-7)

No paid provider account exists yet. Before setting `GEMINI_TIER=paid`, enable billing only with a
hard spending limit or budget alert in the provider's own console, and write the date and the limit
here. The in-app budget is a second line of defence, not the only one.
