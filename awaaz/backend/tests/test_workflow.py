import base64


PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/lYQAAAAASUVORK5CYII="
)


def register(client, username):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "name": username.title(),
            "password": "test-password-123",
            "preferred_language": "te",
            "role": "district_admin",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["user"]["role"] == "citizen"
    return response.json()["access_token"]


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def complaint_body(key="a" * 32, ward="Ward 4"):
    return {
        "idempotency_key": key,
        "title": "Leaking water pipe near community hall",
        "description": "Water is leaking onto the road.",
        "transcript": "పైప్‌లైన్ నుంచి నీరు కారుతోంది",
        "language": "te",
        "category_slug": "water",
        "subcategory_slug": "water.pipeline_leak",
        "priority": "high",
        "safety_flags": ["people_at_risk"],
        "affected_count": 8,
        "location_text": f"Near community hall, {ward}",
        "jurisdiction_id": None,
        "locality": "Example area",
        "ward": ward,
        "district": "Example District",
        "state_name": "Demo State",
        "latitude": 16.5,
        "longitude": 80.6,
    }


def test_citizen_submission_is_idempotent_private_and_completes_verified_lifecycle(client, civic_setup):
    citizen_token = register(client, "resident")
    other_token = register(client, "other-resident")
    supervisor_token = client.post(
        "/api/v1/auth/login",
        json={"username": "supervisor", "password": "test-password-123"},
    ).json()["access_token"]
    officer_token = client.post(
        "/api/v1/auth/login",
        json={"username": "officer", "password": "test-password-123"},
    ).json()["access_token"]

    created = client.post("/api/v1/complaints", headers=headers(citizen_token), json=complaint_body())
    assert created.status_code == 201, created.text
    report = created.json()
    assert report["reference"].startswith("AWZ-")
    assert report["status"] == "submitted"
    assert report["routing_state"] == "configured"
    assert report["original_transcript"] == "పైప్‌లైన్ నుంచి నీరు కారుతోంది"

    retry = client.post("/api/v1/complaints", headers=headers(citizen_token), json=complaint_body())
    assert retry.status_code == 201
    assert retry.json()["id"] == report["id"]
    assert retry.json()["reference"] == report["reference"]
    assert client.get(f"/api/v1/complaints/{report['id']}", headers=headers(other_token)).status_code == 404

    assigned = client.post(
        f"/api/v1/complaints/{report['id']}/assignment",
        headers=headers(supervisor_token),
        json={"officer_id": civic_setup["officer_id"], "reason": "Assigned to the water field team."},
    )
    assert assigned.status_code == 200, assigned.text
    citizen_notifications = client.get("/api/v1/notifications", headers=headers(citizen_token))
    assert citizen_notifications.status_code == 200
    assignment_notice = next(item for item in citizen_notifications.json() if item["event_type"] == "assignment")
    marked = client.patch(
        f"/api/v1/notifications/{assignment_notice['id']}/read",
        headers=headers(citizen_token),
    )
    assert marked.status_code == 200
    assert client.patch(
        f"/api/v1/notifications/{assignment_notice['id']}/read",
        headers=headers(other_token),
    ).status_code == 404
    ack = client.patch(
        f"/api/v1/complaints/{report['id']}/status",
        headers=headers(officer_token),
        json={"status": "acknowledged", "message": "Officer accepted the assignment."},
    )
    assert ack.status_code == 200
    inspection = client.post(
        f"/api/v1/complaints/{report['id']}/work-records",
        headers=headers(officer_token),
        json={"kind": "inspection", "summary": "Leak located at the pipe joint.", "details": "Water affects the walkway."},
    )
    assert inspection.status_code == 201, inspection.text
    plan = client.post(
        f"/api/v1/complaints/{report['id']}/work-plan",
        headers=headers(officer_token),
        json={"work_type": "Replace damaged pipeline joint", "team": "Water crew", "materials": "Pipe connector"},
    )
    assert plan.status_code == 201, plan.text
    progress = client.post(
        f"/api/v1/complaints/{report['id']}/work-records",
        headers=headers(officer_token),
        json={"kind": "progress", "summary": "Pipe joint repair is underway."},
    )
    assert progress.status_code == 409
    approved_plan = client.post(
        f"/api/v1/work-plans/{plan.json()['id']}/decision",
        headers=headers(supervisor_token),
        json={"decision": "approved", "reason": "Materials and team are available."},
    )
    assert approved_plan.status_code == 200, approved_plan.text
    progress = client.post(
        f"/api/v1/complaints/{report['id']}/work-records",
        headers=headers(officer_token),
        json={"kind": "progress", "summary": "Pipe joint repair is underway."},
    )
    assert progress.json()["status"] == "in_progress"

    photo = ("completion.png", PNG_1X1, "image/png")
    upload = client.post(
        f"/api/v1/complaints/{report['id']}/evidence?evidence_type=completion",
        headers=headers(officer_token),
        files=[("files", photo)],
        data={"description": "Fictional completion evidence"},
    )
    assert upload.status_code == 201, upload.text
    completion = client.post(
        f"/api/v1/complaints/{report['id']}/completion",
        headers=headers(officer_token),
        json={"description": "Replaced the damaged pipe joint and checked the flow.", "remaining_issues": ""},
    )
    assert completion.status_code == 201, completion.text
    assert completion.json()["status"] == "awaiting_citizen"

    detail = client.get(f"/api/v1/complaints/{report['id']}", headers=headers(citizen_token))
    assert detail.status_code == 200
    assert detail.json()["evidence"][0]["description"] == "Fictional completion evidence"
    verified = client.post(
        f"/api/v1/complaints/{report['id']}/resolution",
        headers=headers(citizen_token),
        json={"confirmed": True, "note": "The water leak has stopped."},
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "verified"
    assert client.patch(
        f"/api/v1/complaints/{report['id']}/status",
        headers=headers(officer_token),
        json={"status": "closed"},
    ).status_code == 403


def test_unmapped_routing_requires_staff_review_and_citizen_cannot_select_role(client, civic_setup):
    token = register(client, "resident")
    data = complaint_body(key="b" * 32, ward="Unmapped locality")
    created = client.post("/api/v1/complaints", headers=headers(token), json=data)
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "routing_review"
    assert created.json()["department_id"] is None

    escalated = client.post(
        f"/api/v1/complaints/{created.json()['id']}/escalations",
        headers=headers(token),
        json={"reason": "The safety issue needs district review."},
    )
    assert escalated.status_code == 201
    list_response = client.get("/api/v1/complaints", headers=headers(token))
    assert {item["id"] for item in list_response.json()} == {created.json()["id"]}

    admin = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "test-password-123"},
    ).json()["access_token"]
    corrected = client.patch(
        f"/api/v1/complaints/{created.json()['id']}/route",
        headers=headers(admin),
        json={"department_id": civic_setup["department_id"], "reason": "Verified asset owner for this ward."},
    )
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()["routing_state"] == "corrected"
    summary = client.get("/api/v1/admin/summary", headers=headers(admin))
    assert summary.status_code == 200, summary.text
    assert summary.json()["open"] == 1
    open_escalations = client.get("/api/v1/admin/escalations?status=open", headers=headers(admin))
    assert open_escalations.status_code == 200
    assert len(open_escalations.json()) == 1
    reviewed = client.patch(
        f"/api/v1/admin/escalations/{escalated.json()['id']}",
        headers=headers(admin),
        json={"status": "reviewed", "note": "The district team reviewed the request."},
    )
    assert reviewed.status_code == 200
    assert client.get("/api/v1/admin/escalations?status=open", headers=headers(admin)).json() == []


def test_evidence_signature_and_role_are_enforced(client, civic_setup):
    citizen_token = register(client, "resident")
    other_token = register(client, "other-resident")
    created = client.post("/api/v1/complaints", headers=headers(citizen_token), json=complaint_body())
    complaint_id = created.json()["id"]
    invalid = client.post(
        f"/api/v1/complaints/{complaint_id}/evidence",
        headers=headers(citizen_token),
        files=[("files", ("fake.png", b"not an image", "image/png"))],
        data={"description": "invalid"},
    )
    assert invalid.status_code == 400
    cross_upload = client.post(
        f"/api/v1/complaints/{complaint_id}/evidence",
        headers=headers(other_token),
        files=[("files", ("photo.png", PNG_1X1, "image/png"))],
    )
    assert cross_upload.status_code == 404
    assert client.get("/api/v1/complaints", headers=headers(other_token)).json() == []


def test_district_admin_can_configure_localized_catalog_department_office_and_rule(client, civic_setup):
    admin = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "test-password-123"},
    ).json()["access_token"]
    category = client.post(
        "/api/v1/categories",
        headers=headers(admin),
        json={"slug": "parks", "labels": {"en": "Parks", "hi": "पार्क", "te": "పార్కులు"}},
    )
    assert category.status_code == 201, category.text
    subcategory = client.post(
        "/api/v1/categories",
        headers=headers(admin),
        json={
            "slug": "parks.broken_bench",
            "parent_id": category.json()["id"],
            "labels": {"en": "Broken bench", "hi": "टूटी बेंच", "te": "విరిగిన బెంచ్"},
        },
    )
    assert subcategory.status_code == 201, subcategory.text
    department = client.post("/api/v1/departments", headers=headers(admin), json={"name": "Parks Department"})
    assert department.status_code == 201, department.text
    departments = client.get("/api/v1/departments", headers=headers(admin))
    assert departments.status_code == 200
    assert any(item["name"] == "Parks Department" for item in departments.json())
    jurisdiction = client.post(
        "/api/v1/jurisdictions",
        headers=headers(admin),
        json={
            "name": "Example municipal area",
            "state_name": "Demo State",
            "district": "Example District",
            "authority": "Fictional Example Authority",
        },
    )
    assert jurisdiction.status_code == 201, jurisdiction.text
    assert client.get("/api/v1/jurisdictions", headers=headers(admin)).status_code == 200
    office = client.post(
        "/api/v1/offices",
        headers=headers(admin),
        json={
            "name": "Parks Help Desk",
            "department_id": department.json()["id"],
            "jurisdiction_id": jurisdiction.json()["id"],
            "address": "Example ward office",
            "source_url": "https://example.invalid/office",
        },
    )
    assert office.status_code == 201, office.text
    assert client.get("/api/v1/offices", headers=headers(admin)).status_code == 200
    rule = client.post(
        "/api/v1/authority-rules",
        headers=headers(admin),
        json={
            "jurisdiction_id": jurisdiction.json()["id"],
            "category_id": category.json()["id"],
            "subcategory_slug": "parks.broken_bench",
            "locality_match": "Ward 12",
            "department_id": department.json()["id"],
            "asset_owner": "Fictional Parks Department",
            "authority": "Local Example Authority",
            "confidence": 0.9,
        },
    )
    assert rule.status_code == 201, rule.text
    token = register(client, "resident")
    report = complaint_body(key="c" * 32, ward="Ward 12")
    report.update({
        "category_slug": "parks",
        "subcategory_slug": "parks.broken_bench",
        "district": "Example District",
        "state_name": "Demo State",
        "jurisdiction_id": jurisdiction.json()["id"],
    })
    created = client.post("/api/v1/complaints", headers=headers(token), json=report)
    assert created.status_code == 201, created.text
    assert created.json()["routing_state"] == "configured"
    assert created.json()["department_id"] == department.json()["id"]
