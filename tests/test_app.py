def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_home_shows_event(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Gingerbread House Decorating Party" in response.text
    assert "Sunday, December 13, 2026" in response.text
    assert "1:30 PM" in response.text
    assert "6008 Sweet Gum Drive, Wilmington, NC 28509" in response.text
    assert "Copy link" in response.text


def test_candy_signup_flow(client):
    get_page = client.get("/candy")
    assert get_page.status_code == 200
    assert "Please tell us which candy you can contribute." in get_page.text
    assert "Sunday, December 13, 2026 at 1:30 PM" in get_page.text
    assert "not all peppermint" not in get_page.text.lower()
    assert "Already being contributed" in get_page.text
    assert "Nothing yet" in get_page.text
    assert 'placeholder="Jordan"' not in get_page.text
    assert "chocolate kisses" not in get_page.text

    submit = client.post(
        "/candy",
        data={"name": "Alex", "candy": "Peppermint bark"},
        follow_redirects=False,
    )
    assert submit.status_code == 303
    assert submit.headers["location"] == "/candy/thanks"

    thanks = client.get("/candy/thanks")
    assert thanks.status_code == 200
    assert "You're on the candy list" in thanks.text

    listed = client.get("/candy")
    assert "Peppermint bark" in listed.text
    assert "Alex" in listed.text
    assert "Nothing yet" not in listed.text


def test_candy_validation(client):
    response = client.post("/candy", data={"name": " ", "candy": "Gumdrops"})
    assert response.status_code == 400
    assert "add your name" in response.text.lower()


def test_admin_requires_password_and_lists_signups(client):
    locked = client.get("/admin")
    assert locked.status_code == 200
    assert "Host password" in locked.text

    bad = client.post("/admin/login", data={"password": "wrong"})
    assert bad.status_code == 401

    login = client.post("/admin/login", data={"password": "test-admin"}, follow_redirects=False)
    assert login.status_code == 303

    client.post("/candy", data={"name": "Sam", "candy": "Gumdrops"})
    client.post("/candy", data={"name": "Riley", "candy": "gumdrops"})
    client.post("/candy", data={"name": "Jordan", "candy": "Candy canes"})

    dashboard = client.get("/admin")
    assert dashboard.status_code == 200
    assert "3 people have signed up" in dashboard.text
    assert "Gumdrops" in dashboard.text or "gumdrops" in dashboard.text
    assert "Sam" in dashboard.text
    assert "Riley" in dashboard.text
    assert "Candy canes" in dashboard.text
    assert "/admin/candy/" in dashboard.text
    assert "Are you sure you want to remove this candy?" in dashboard.text

    # Grab the first delete action from the page and remove that signup.
    delete_marker = 'action="/admin/candy/'
    start = dashboard.text.index(delete_marker) + len(delete_marker)
    end = dashboard.text.index('/delete"', start)
    signup_id = dashboard.text[start:end]
    deleted = client.post(f"/admin/candy/{signup_id}/delete", follow_redirects=False)
    assert deleted.status_code == 303

    after = client.get("/admin")
    assert after.status_code == 200
    assert "2 people have signed up" in after.text
