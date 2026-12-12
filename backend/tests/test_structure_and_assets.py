def test_frontend_static_assets_are_served(client):
    css = client.get("/assets/css/styles.css")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]

    js = client.get("/assets/js/app.js")
    assert js.status_code == 200
    assert "loadDashboard" in js.text

    for asset in ("/assets/js/explorer.js", "/assets/js/annotator.js", "/assets/img/vision-hero.jpg"):
        res = client.get(asset)
        assert res.status_code == 200


def test_overview_and_user_profile_endpoints(client, auth_headers):
    overview = client.get("/api/v1/overview")
    assert overview.status_code == 200
    assert overview.json()["product"] == "AI Vision Studio"

    me = client.get("/api/v1/users/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["email"] == "demo@visionstudio.ai"


def test_collection_endpoints_return_lists(client, auth_headers):
    for path in ("/api/v1/trainings", "/api/v1/models", "/api/v1/deployments"):
        response = client.get(path, headers=auth_headers)
        assert response.status_code == 200
        assert isinstance(response.json(), list)
