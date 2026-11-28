# Invite

Mobile-friendly Python web app for event invites, RSVP follow-ups, and candy sign-up. Built for Docker on a Raspberry Pi.

The first event is a **Gingerbread House Party on Saturday, December 13, 2026**. Paper invites already went out; this app starts with a shareable candy sign-up link and a host dashboard of responses.

## Clone

```bash
git clone https://github.com/nibrocsolutions/invite.git
cd invite
```

## Features

- Festive party home page with a one-tap **Copy link** for the candy sign-up
- Guest page to enter a name and the candy they will bring
- Password-protected host page with response list and candy summary
- SQLite data stored in a Docker volume
- Multi-arch image (amd64 + arm64) for Pi and desktop

## Quick start (local)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8060 --reload
```

Open http://127.0.0.1:8060

Default host password: `changeme` (set `ADMIN_PASSWORD` in `.env`).

## Docker on a Raspberry Pi

```bash
cp .env.example .env
# edit ADMIN_PASSWORD, SECRET_KEY, and optionally PUBLIC_BASE_URL
docker compose up -d --build
```

App listens on port **8060**.

Useful env vars:

| Variable | Purpose |
| --- | --- |
| `ADMIN_PASSWORD` | Host dashboard password |
| `SECRET_KEY` | Session cookie signing secret |
| `PUBLIC_BASE_URL` | Public URL used when copying the candy link (e.g. `http://pi.local:8060`) |
| `DATA_DIR` | SQLite directory (default `/data` in Docker) |
| `PORT` | HTTP port (default `8060`) |

## Pages

| Path | Who | What |
| --- | --- | --- |
| `/` | Everyone | Party home + copy candy link |
| `/candy` | Guests | Name + candy form |
| `/admin` | Host | Responses and candy summary |
| `/api/health` | Ops | Health check |

## Tests

```bash
pytest
```
