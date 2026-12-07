# Jr Sanzy

Personal AI assistant: one FastAPI backend and one Next.js dashboard that runs on the
laptop and on the iPhone as a PWA. Full spec in [docs/PRD.md](docs/PRD.md); rules for
Claude Code in [CLAUDE.md](CLAUDE.md); decisions in [docs/decisions/](docs/decisions/).

Status: Phases 0-11 built. Checks on real devices are pending; see PRD section 9 and
[docs/PROCESS_LOG.md](docs/PROCESS_LOG.md).

## What it does

- Tasks by priority, with voice and text commands (Siri Shortcut or the dashboard).
- Food logging from a photo, with daily calorie and protein targets.
- Read-only Gmail triage that proposes tasks; nothing changes until you approve it.
- A morning briefing when your phone or laptop shows you are up, with a spoken laptop greeting.
- History, data export and account deletion.

## Architecture

```mermaid
flowchart LR
  phone[iPhone PWA and Shortcuts] --> api
  laptop[Browser and PowerShell greeter] --> api
  web[Next.js on Vercel] --> api
  cron[GitHub Actions jobs] --> api
  api[FastAPI on Render] --> db[(Supabase Postgres and Auth)]
  api --> router[LLM router and budget check] --> ai[Gemini or Claude]
  api --> gmail[Gmail, read only]
  api --> push[Web push]
```

All business logic is in FastAPI; the frontend only renders and calls `/api/v1`.

## Cost and privacy

- Hosting uses free tiers. The AI budget starts at 0 EUR, and cost is checked before every call.
- Email content never goes to a free-tier AI provider. The briefing sends task titles, counts and
  dates, and replaces titles that came from email with a generic phrase.
- Food photos are sent to the AI provider to be read and are not stored.
- Email snippets and voice transcripts are deleted after 30 days, usage and history after 12
  months. Settings, **Your data** exports or deletes everything. The sign-in itself stays in
  Supabase Auth until you delete it there.

## Backend

Requires [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 itself).

```bash
cd backend
cp .env.example .env
uv sync
uv run uvicorn app.main:app --reload
```

- Health: http://localhost:8000/api/v1/health
- OpenAPI docs: http://localhost:8000/docs

Checks:

```bash
uv run ruff check && uv run mypy app && uv run pytest
```

## Frontend

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Fill in `.env.local` with your Supabase project URL and publishable key. Dashboard: http://localhost:3000. The header shows "Backend: OK" when the backend is running.

Regenerate API types after any backend API change (backend must be running on port 8000):

```bash
npm run gen:api
```

Checks:

```bash
npm run lint && npx tsc --noEmit && npm test
```

## Deploy

Backend on Render, frontend on Vercel, both free. Step by step in
[docs/DEPLOY.md](docs/DEPLOY.md).

## Siri Shortcut "Jr Sanzy"

First create a key: open Jr Sanzy, go to Settings, then API keys, and choose Create key. Copy it
once. Then on the iPhone, in the Shortcuts app, tap + and name the shortcut `Jr Sanzy`. Add these
actions in order:

1. **Dictate Text**.
2. **Get Contents of URL**:
   - URL: `https://<your Render backend>/api/v1/assistant/message`
   - Method: `POST`
   - Headers: `X-API-Key` = your key
   - Request Body: `JSON`, with `text` = *Dictated Text* and `channel` = `siri`
3. **Get Dictionary Value**: key `reply_text` from *Contents of URL*.
4. **Speak Text**: *Dictionary Value*.

Say "Hey Siri, Jr Sanzy". The first request after a quiet spell can take about a minute while the
free server wakes. Do not share the shortcut: it contains your key. If it leaks, revoke the key in
Settings.

## iOS Shortcut "Log food"

Create a second key: Settings, API keys, choose **Food photos**, then Create key. In the Shortcuts
app, tap +, name it `Log food`, and add these actions in order:

1. **Get Contents of URL**: `https://<your Render backend>/api/v1/health` (wakes the free server).
2. **Take Photo**.
3. **Resize Image**: *Photo* to width `1024`, height Auto.
4. **Convert Image**: *Resized Image* to `JPEG`.
5. **Get Contents of URL**:
   - URL: `https://<your Render backend>/api/v1/food/photo`
   - Method: `POST`
   - Headers: `X-API-Key` = your food key
   - Request Body: `Form`, with a **File** field named `image` = *Converted Image*
6. **Get Dictionary Value**: key `summary_text` from *Contents of URL*.
7. **Show Notification**: *Dictionary Value*.

All numbers are estimates; correct them on the Food page. The photo is sent to the AI provider to be
read and is not stored by Jr Sanzy.

## Gmail job emails

Jr Sanzy reads email with the `gmail.readonly` permission only. It never sends or changes mail.

1. In [Google Cloud Console](https://console.cloud.google.com), create a project and enable the
   **Gmail API**.
2. **OAuth consent screen**: External, leave it in **Testing**, add your own address as a test
   user, and add the scope `.../auth/gmail.readonly`.
3. **Credentials**, Create credentials, OAuth client ID, **Web application**. Add the redirect URI
   `https://<your Render backend>/api/v1/integrations/gmail/callback`.
4. On Render, set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` (the address
   from step 3), `APP_URL` (your Vercel address), `JOB_SECRET` (a long random string) and
   `TOKEN_ENCRYPTION_KEY`, made with:
   `uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
5. On GitHub, Settings, Secrets and variables, Actions: add the secret `JOB_SECRET` (same value)
   and the variable `BACKEND_URL` (your Render address, no trailing slash).
6. In Jr Sanzy, open Settings, fill in **Job search**, then **Connect Gmail**.

Enter these values only on Google, Render and GitHub. Never put them in the repository or a chat.

In testing mode Google ends the permission after about 7 days; Jr Sanzy then asks you to connect
again. With a zero AI budget, only emails from your job-alert addresses are read by the AI; all
others are scored by rules.

## Wake signals (iPhone automations)

Create a key with **Wake signals** in Settings. In the Shortcuts app, open **Automation** and add
three automations, each set to **Run Immediately**:

| When | `signal_type` |
| --- | --- |
| Sleep Focus turns on | `sleep_focus_on` |
| Sleep Focus turns off | `sleep_focus_off` |
| Your alarm is stopped | `alarm_stopped` |

Each has one **Get Contents of URL** action: `https://<your Render backend>/api/v1/wake/signal`,
method `POST`, header `X-API-Key` = your wake key, JSON body with `signal_type` as in the table.

A signal before your earliest wake time (05:30) or after a very short night is only tentative, so a
5 a.m. phone call does not start your day. If no wake is confirmed, the briefing is written at
10:00. Change these in Settings, **Wake and briefing**.

## Laptop greeting (Windows)

Create another **Wake signals** key, then in PowerShell, from the repository folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\desktop\install-greeter.ps1
```

It asks for the key once and stores it encrypted for your Windows account in `%APPDATA%\JrSanzy`.
Check `api_url` in `config.json` there. At your first logon or unlock of the day it speaks a
greeting with the briefing headline and opens the dashboard. Failures add a line to `greeter.log`.
Remove it with `desktop\uninstall-greeter.ps1`.

## Scheduled jobs

[.github/workflows/jobs.yml](.github/workflows/jobs.yml) checks email, expires old proposals,
writes late briefings and cleans old data. It needs the `JOB_SECRET` secret and `BACKEND_URL`
variable described above. GitHub may start a scheduled run late.
