# Invite

Mobile-friendly Python web app for setting up events, inviting a guest list, and tracking RSVPs. Built for Docker on a Raspberry Pi.

The first event is the **Gingerbread House Decorating Party on Sunday, December 13, 2026 at 1:30 PM** at **6008 Sweet Gum Drive, Wilmington, NC 28509**. That party stays in the app, including its candy sign-up. New events are created from the host dashboard.

Invite listens on **port 8060**. The public URL is **https://invite.nibrocsolutions.com** (AWS pointing at this app). Set `PUBLIC_BASE_URL` so copied invite links use that address.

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

`docker compose down` keeps the `invite-data` volume. Add `-v` only when you mean to erase events, guest lists, RSVPs, and sign-ups.

## Features

- Host dashboard to create and edit events
- Guest list with name, optional phone, and optional email
- Personal invite URL for each guest; RSVP happens only from that link
- Responses tracked as yes, no, maybe, or no response
- Headcount from yes and maybe replies, including party size
- Free contact options: copy the invite, or open the phone's text, email, or WhatsApp app
- Printable PDF invite with a QR code when the host does not have a phone number or email
- Reminder text for guests who have not replied
- Optional bring-something list, used for the candy sign-up on the first party
- SQLite data stored in a Docker volume
- Multi-arch image (amd64 + arm64) for Pi and desktop

Invites are not sent by a paid SMS or email service. The host copies a personal invite or opens their own messaging app. Guests without a phone number or email get a printable PDF whose QR code opens that guest's invite URL. The public event page shows details only. It does not offer a share link or an open RSVP form.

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
| `PUBLIC_BASE_URL` | Public URL used in copied invite links (default `https://invite.nibrocsolutions.com`) |
| `DATA_DIR` | SQLite directory (default `/data` in Docker) |
| `PORT` | HTTP port (default `8060`) |

## Pages

| Path | Who | What |
| --- | --- | --- |
| `/` | Everyone | How to open a personal invite |
| `/e/<event>` | Anyone with the address | Event details, with no open RSVP |
| `/i/<token>` | Invited guest | Personal invite and RSVP |
| `/admin/events/<id>/guests/<guest>/invite.pdf` | Host | Printable invite with that guest's QR code |
| `/e/<event>/bring` | Guests | Optional bring-something list |
| `/candy` | Guests | Shortcut to the first party's candy list |
| `/admin` | Host | Events, guest lists, and RSVP totals |
| `/api/health` | Ops | Health check |

## Tests

```bash
pytest
```
