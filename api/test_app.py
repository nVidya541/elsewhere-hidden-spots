import app as api
from fastapi.testclient import TestClient


def test_distance_and_category():
    assert api.distance_km(0, 0, 0, 1) > 100
    assert api.classify({"historic": "ruins"}) == "History"
    assert api.classify({"leisure": "park"}) == "Nature"


def test_place_thread_and_reaction(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB_PATH", str(tmp_path / "elsewhere-test.db"))
    api.init_db()
    client = TestClient(api.app)
    review = client.post(
        "/api/places/osm-node-123/reviews",
        json={"display_name": "Local guide", "text": "Visit early for quiet trails."},
    )
    assert review.status_code == 200
    review_id = review.json()["id"]
    reaction = client.post(
        f"/api/reviews/{review_id}/reactions",
        json={"reaction": "helpful", "actor_key": "test-visitor-456"},
    )
    assert reaction.status_code == 200
    assert reaction.json()["helpful"] == 1
    assert client.get("/api/places/osm-node-123/reviews").json()[0]["reactions"] == 1


def test_reaction_is_idempotent_for_visitor(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB_PATH", str(tmp_path / "elsewhere-repeat.db"))
    api.init_db()
    client = TestClient(api.app)
    review = client.post(
        "/api/places/osm-way-8/reviews",
        json={"display_name": "Local guide", "text": "A quiet spot."},
    ).json()
    payload = {"reaction": "helpful", "actor_key": "visitor-unique-001"}
    client.post(f"/api/reviews/{review['id']}/reactions", json=payload)
    response = client.post(f"/api/reviews/{review['id']}/reactions", json=payload)
    assert response.json()["helpful"] == 1


def test_personalized_ranker_requires_trained_model(tmp_path, monkeypatch):
    monkeypatch.setenv("PLACE_RANKER_PATH", str(tmp_path / "not-trained.pt"))
    response = TestClient(api.app).post("/api/places/rank", json={"candidates": [{"name": "Example"}]})
    assert response.status_code == 503
    assert "Train the optional PyTorch ranker" in response.json()["detail"]


def test_save_feedback_is_recorded_without_personal_data(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB_PATH", str(tmp_path / "elsewhere-feedback.db"))
    api.init_db()
    client = TestClient(api.app)
    result = client.post(
        "/api/places/feedback",
        json={
            "place_id": "osm-node-55",
            "distance_km": 1.2,
            "tag_count": 8,
            "has_description": True,
            "community_notes": 2,
            "has_wikipedia": False,
            "relevant": True,
        },
    )
    assert result.status_code == 200
    with api.db() as connection:
        row = connection.execute("SELECT place_id, relevant FROM feedback").fetchone()
    assert tuple(row) == ("osm-node-55", 1)
