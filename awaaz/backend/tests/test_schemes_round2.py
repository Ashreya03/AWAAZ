EXPECTED_NOTE = "Related schemes (informational). Informational only, no eligibility advice."


def register_token(client):
    response = client.post("/api/v1/auth/register", json={
        "username": "scheme_check",
        "name": "Scheme Check",
        "password": "a-long-password-for-tests",
        "preferred_language": "en",
    })
    assert response.status_code == 201, response.text
    return response.json()["access_token"]


def test_scheme_lists_are_identical_everywhere(client):
    headers = {"Authorization": f"Bearer {register_token(client)}"}
    schemes = client.get("/api/v1/schemes", headers=headers)
    assert schemes.status_code == 200
    rows = schemes.json()
    assert {row["name"] for row in rows} == {"CPGRAMS", "Swachh Bharat Mission-Urban"}
    assert all(row["description"] == EXPECTED_NOTE for row in rows)

    lookup = client.get(
        "/api/v1/offices/lookup?category=water&ward_id=ward-4",
        headers=headers,
    )
    assert lookup.status_code == 200
    listed = [(row["name"], row["note"]) for row in lookup.json()["schemes"]]
    assert listed == [(row["name"], row["description"]) for row in rows]
