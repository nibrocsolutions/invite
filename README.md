# Invite

Mobile-friendly Python web app for event invites, RSVP follow-ups, and candy sign-up. Built for Docker on a Raspberry Pi.

The first event is a **Gingerbread House Decorating Party on Sunday, December 13, 2026 at 1:30 PM** at **6008 Sweet Gum Drive, Wilmington, NC 28509**. Paper invites already went out; this app starts with a shareable candy sign-up link and a host dashboard of responses.

Invite listens on **port 8060**. The public URL is **https://invite.nibrocsolutions.com** (AWS pointing at this app). Set `PUBLIC_BASE_URL` so the candy **Copy link** uses that address.

## Quick start (Raspberry Pi or any Docker host)

```bash
git clone https://github.com/nibrocsolutions/invite.git
```

```bash
cd invite
cp .env.example .env
# edit ADMIN_PASSWORD and SECRET_KEY
# PUBLIC_BASE_URL defaults to https://invite.nibrocsolutions.com
docker compose up -d --build
```

Point your AWS / reverse-proxy host `invite.nibrocsolutions.com` at this container on port **8060**.

On the phone you can open https://invite.nibrocsolutions.com, or on the local Wi-Fi `http://<pi-ip>:8060`.

### Useful commands

```bash
docker compose logs -f
git pull && docker compose up -d --build
docker compose down
```

`docker compose down` keeps the `invite-data` volume. Add `-v` only when you mean to erase candy sign-ups.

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

## Configuration

| Variable | Purpose |
| --- | --- |
| `ADMIN_PASSWORD` | Host dashboard password |
| `SECRET_KEY` | Session cookie signing secret |
| `PUBLIC_BASE_URL` | Public URL used when copying the candy link (default `https://invite.nibrocsolutions.com`) |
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
