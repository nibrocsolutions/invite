from tests.conftest import login


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_home_points_guests_to_personal_invites(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Open the invite link" in response.text
    assert "Send RSVP" not in response.text
    assert "/e/gingerbread-house-decorating-party" not in response.text


def test_event_page_shows_details_without_open_rsvp(client):
    response = client.get("/e/gingerbread-house-decorating-party")
    assert response.status_code == 200
    assert "Gingerbread House Decorating Party" in response.text
    assert "Sunday, December 13, 2026" in response.text
    assert "1:30 PM" in response.text
    assert "6008 Sweet Gum Drive, Wilmington, NC 28509" in response.text
    assert "Copy link" not in response.text
    assert "Share this event" not in response.text
    assert "Send RSVP" not in response.text
    assert "personal invite" in response.text.lower()

    closed = client.post(
        "/e/gingerbread-house-decorating-party/rsvp",
        data={"name": "Alex", "rsvp_status": "yes", "party_size": "1", "note": ""},
        follow_redirects=False,
    )
    assert closed.status_code == 404


def test_guest_list_invite_and_no_response(client):
    login(client)
    created = client.post(
        "/admin/events/1/guests",
        data={"name": "Jordan Lee", "phone": "9105550100", "email": "jordan@example.com"},
        follow_redirects=False,
    )
    assert created.status_code == 303

    dashboard = client.get("/admin/events/1")
    assert "Jordan Lee" in dashboard.text
    assert "No response" in dashboard.text
    assert "sms:+19105550100" in dashboard.text
    assert "mailto:jordan@example.com" in dashboard.text
    assert "https://wa.me/19105550100" in dashboard.text
    assert "Copy invite" in dashboard.text
    assert "Print invite" in dashboard.text
    assert "Copy event link" not in dashboard.text

    # Personal link is copied from the dashboard data, so pull it from the copy button payload.
    start = dashboard.text.index("/i/")
    token = dashboard.text[start + 3 :].split('"', 1)[0].split("<", 1)[0]
    invite = client.get(f"/i/{token}")
    assert invite.status_code == 200
    assert "Hi Jordan" in invite.text

    saved = client.post(
        f"/i/{token}",
        data={"rsvp_status": "yes", "party_size": "2", "note": "See you there"},
        follow_redirects=False,
    )
    assert saved.status_code == 303

    updated = client.get("/admin/events/1")
    assert "Yes" in updated.text
    assert "See you there" in updated.text
    assert "Party of 2" in updated.text

    pending = client.get("/admin/events/1?status=pending")
    assert "Party of 2" not in pending.text
    assert "See you there" not in pending.text
    assert "No guests match that filter." in pending.text


def test_bulk_guest_list_and_host_can_record_reply(client):
    login(client)
    bulk = client.post(
        "/admin/events/1/guests/bulk",
        data={
            "guest_lines": "Casey Ng\nMorgan Diaz, 9105550144\nAvery <avery@example.com>",
        },
        follow_redirects=False,
    )
    assert bulk.status_code == 303
    dashboard = client.get("/admin/events/1")
    assert "Casey Ng" in dashboard.text
    assert "Morgan Diaz" in dashboard.text
    assert "Avery" in dashboard.text
    assert "3" in dashboard.text

    # Record a paper reply for the first guest form on the page.
    marker = 'action="/admin/events/1/guests/'
    guest_id = None
    search_from = 0
    while True:
        start = dashboard.text.find(marker, search_from)
        assert start != -1
        start += len(marker)
        candidate = dashboard.text[start:].split('"', 1)[0]
        if candidate.isdigit():
            guest_id = candidate
            break
        search_from = start
    assert guest_id is not None
    saved = client.post(
        f"/admin/events/1/guests/{guest_id}",
        data={
            "name": "Avery",
            "phone": "",
            "email": "avery@example.com",
            "rsvp_status": "maybe",
            "party_size": "1",
            "note": "Checking the calendar",
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303
    after = client.get("/admin/events/1?status=maybe")
    assert "Avery" in after.text
    assert "Checking the calendar" in after.text


def test_host_can_create_and_edit_event(client):
    login(client)
    created = client.post(
        "/admin/events/new",
        data={
            "title": "Neighborhood Potluck",
            "event_date": "2027-04-18",
            "event_time": "17:30",
            "location": "Community hall",
            "details": "Bring a dish if you can.",
            "signup_enabled": "on",
            "signup_title": "Dish sign-up",
            "signup_prompt": "Tell us what you will bring.",
            "signup_item_label": "Dish you'll bring",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    location = created.headers["location"]
    dashboard = client.get(location)
    assert dashboard.status_code == 200
    assert "Neighborhood Potluck" in dashboard.text
    assert "Dish sign-up" in dashboard.text

    public = client.get("/e/neighborhood-potluck")
    assert public.status_code == 200
    assert "Sunday, April 18, 2027" in public.text
    assert "5:30 PM" in public.text
    assert "Community hall" in public.text

    event_id = location.rstrip("/").split("/")[-1]
    edited = client.post(
        f"/admin/events/{event_id}/edit",
        data={
            "title": "Neighborhood Potluck",
            "event_date": "2027-04-18",
            "event_time": "18:00",
            "location": "Community hall",
            "details": "Doors at 6.",
            "signup_title": "Dish sign-up",
            "signup_prompt": "Tell us what you will bring.",
            "signup_item_label": "Dish you'll bring",
        },
        follow_redirects=False,
    )
    assert edited.status_code == 303
    updated = client.get("/e/neighborhood-potluck")
    assert "6:00 PM" in updated.text
    assert "Doors at 6." in updated.text
    assert "Dish sign-up" not in updated.text


def test_candy_signup_flow(client):
    get_page = client.get("/candy", follow_redirects=True)
    assert get_page.status_code == 200
    assert "Gingerbread House Decorating Party" in get_page.text
    assert "Candy you" in get_page.text
    assert "bring" in get_page.text.lower()
    assert "Sunday, December 13, 2026 at 1:30 PM" in get_page.text
    assert "Already on the list" in get_page.text
    assert "Nothing yet" in get_page.text

    submit = client.post(
        "/candy",
        data={"name": "Alex", "candy": "Peppermint bark"},
        follow_redirects=False,
    )
    assert submit.status_code == 303
    assert submit.headers["location"] == "/candy/thanks"

    thanks = client.get("/candy/thanks", follow_redirects=True)
    assert thanks.status_code == 200
    assert "You're on the list" in thanks.text
    assert "See the list" in thanks.text

    listed = client.get("/e/gingerbread-house-decorating-party/bring")
    assert "Peppermint bark" in listed.text
    assert "Alex" in listed.text
    assert "Nothing yet" not in listed.text


def test_candy_validation(client):
    response = client.post("/candy", data={"name": " ", "candy": "Gumdrops"})
    assert response.status_code == 400
    assert "add your name" in response.text.lower()


def test_admin_requires_password_and_manages_signups(client):
    locked = client.get("/admin")
    assert locked.status_code == 200
    assert "Host password" in locked.text

    bad = client.post("/admin/login", data={"password": "wrong"})
    assert bad.status_code == 401
    login_get = client.get("/admin/login", follow_redirects=False)
    assert login_get.status_code == 303
    assert login_get.headers["location"] == "/admin"

    login(client)

    client.post("/candy", data={"name": "Sam", "candy": "Gumdrops"})
    client.post("/candy", data={"name": "Riley", "candy": "gumdrops"})
    client.post("/candy", data={"name": "Jordan", "candy": "Candy canes"})

    dashboard = client.get("/admin/events/1")
    assert dashboard.status_code == 200
    assert "Gumdrops" in dashboard.text or "gumdrops" in dashboard.text
    assert "Sam" in dashboard.text
    assert "Riley" in dashboard.text
    assert "Candy canes" in dashboard.text
    assert "/admin/candy/" in dashboard.text
    assert "Are you sure you want to remove this item?" in dashboard.text

    delete_marker = 'action="/admin/candy/'
    start = dashboard.text.index(delete_marker) + len(delete_marker)
    end = dashboard.text.index('/delete"', start)
    signup_id = dashboard.text[start:end]
    deleted = client.post(f"/admin/candy/{signup_id}/delete", follow_redirects=False)
    assert deleted.status_code == 303

    after = client.get("/admin/events/1")
    assert after.status_code == 200
    assert after.text.count("Candy canes") + after.text.lower().count("gumdrops") >= 1
    assert "Jordan" in after.text or "Sam" in after.text


def test_invite_rsvp_validation(client):
    login(client)
    client.post("/admin/events/1/guests", data={"name": "Alex", "phone": "", "email": ""})
    dashboard = client.get("/admin/events/1")
    start = dashboard.text.index("/i/")
    token = dashboard.text[start + 3 :].split('"', 1)[0].split("<", 1)[0]

    response = client.post(
        f"/i/{token}",
        data={"rsvp_status": "later", "party_size": "1", "note": ""},
    )
    assert response.status_code == 400
    assert "yes, no, or maybe" in response.text.lower()

    saved = client.post(
        f"/i/{token}",
        data={"rsvp_status": "yes", "party_size": "3", "note": "Bringing cocoa"},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    invite = client.get(saved.headers["location"])
    assert "Your response is saved" in invite.text
    assert "Alex" in invite.text


def test_printed_invite_pdf_requires_host_and_contains_guest_url(client):
    login(client)
    client.post(
        "/admin/events/1/guests",
        data={"name": "Paper Guest", "phone": "", "email": ""},
    )
    client.post(
        "/admin/events/1/guests",
        data={"name": "Phone Guest", "phone": "9105550100", "email": ""},
    )
    dashboard = client.get("/admin/events/1")
    assert "Print 1 invite with no phone or email" in dashboard.text

    import re

    tokens = re.findall(r"/i/([A-Za-z0-9_-]+)", dashboard.text)
    assert tokens
    token = tokens[0]
    # Guests are listed by name, so Paper Guest's invite is the first personal link.
    assert "Paper Guest" in dashboard.text

    guest_marker = 'href="/admin/events/1/guests/'
    pdf_start = dashboard.text.index('/invite.pdf"')
    before = dashboard.text[:pdf_start]
    guest_id = before[before.rfind(guest_marker) + len(guest_marker) :]

    locked = client.get(
        f"/admin/events/1/guests/{guest_id}/invite.pdf",
        follow_redirects=False,
    )
    # Still signed in from earlier login.
    assert locked.status_code == 200
    assert locked.headers["content-type"].startswith("application/pdf")
    assert locked.content.startswith(b"%PDF")

    from pypdf import PdfReader
    from io import BytesIO

    text = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(locked.content)).pages)
    assert "Paper Guest" in text
    assert f"/i/{token}" in text
    assert "Gingerbread House Decorating Party" in text

    batch = client.get("/admin/events/1/print-invites.pdf")
    assert batch.status_code == 200
    batch_text = "\n".join(
        page.extract_text() or "" for page in PdfReader(BytesIO(batch.content)).pages
    )
    assert "Paper Guest" in batch_text
    assert "Phone Guest" not in batch_text

    client.post("/admin/logout")
    denied = client.get(
        f"/admin/events/1/guests/{guest_id}/invite.pdf",
        follow_redirects=False,
    )
    assert denied.status_code == 303
    assert denied.headers["location"] == "/admin"
