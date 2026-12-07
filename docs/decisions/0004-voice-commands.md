# 0004 -- Voice commands

Date: 2026-12-07. Status: accepted.

## Transcripts may use the free tier

The PRD left open whether voice transcripts are sensitive. The user chose the PRD default: they
may go to Gemini's free tier (`sensitive=False`), where Google may use them to improve its
products. Email content stays sensitive. Only the command and the current date are sent; the task
list is not.

## API keys built now

The PRD lists key creation under Phase 8, but the Siri Shortcut in Phase 7b needs a key. The user
approved building FR-AUTH-5/6 and FR-SET-7 now, with the single scope `assistant:write`.

## Smaller choices

- The displayed key prefix is the first 8 characters of the random part, because every key starts
  with the same `jrs_live_`.
- `idempotency_keys` stores the id of the message that answered a key, and the reply is rebuilt
  from it, so no response bodies are stored twice.
- The rate limit (30 a minute per key) is held in memory; Render runs one process.
- Food and briefing intents answer "not yet" until Phases 8 and 10 add those services.
- Not yet built: the 30-day deletion of raw transcripts (FR-VOICE-8) needs the scheduled jobs of a
  later phase, and the History page is not built, so history is available from the API only.
