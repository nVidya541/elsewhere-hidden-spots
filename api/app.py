from __future__ import annotations

import os
import math
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv()

DB_PATH = os.getenv("ELSEWHERE_DB_PATH", "elsewhere.db")
DATABASE_URL = os.getenv("DATABASE_URL", "")
USER_AGENT = os.getenv("APP_USER_AGENT", "ElsewherePortfolio/1.0 (contact: srividyarani.narala@csueastbay.edu)")


def execute_sql(connection: Any, query: str, params: tuple[Any, ...] = ()) -> Any:
    if DATABASE_URL:
        query = query.replace("?", "%s")
    return connection.execute(query, params)


def table_columns(connection: Any, table: str) -> set[str]:
    if DATABASE_URL:
        rows = execute_sql(
            connection,
            "SELECT column_name AS name FROM information_schema.columns WHERE table_name = ?",
            (table,),
        ).fetchall()
    else:
        rows = execute_sql(connection, f"PRAGMA table_info({table})").fetchall()
    return {row["name"] for row in rows}


@contextmanager
def db():
    if DATABASE_URL:
        import psycopg
        from psycopg.rows import dict_row

        connection = psycopg.connect(DATABASE_URL.replace("postgres://", "postgresql://", 1), row_factory=dict_row)
    else:
        connection = sqlite3.connect(DB_PATH)
        connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db() -> None:
    with db() as connection:
        id_type = "SERIAL PRIMARY KEY" if DATABASE_URL else "INTEGER PRIMARY KEY AUTOINCREMENT"
        statements = f"""
            CREATE TABLE IF NOT EXISTS reviews (
                id {id_type},
                place_id TEXT NOT NULL,
                display_name TEXT NOT NULL,
                text TEXT NOT NULL,
                source_url TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS reactions (
                id {id_type},
                review_id INTEGER NOT NULL REFERENCES reviews(id) ON DELETE CASCADE,
                reaction TEXT NOT NULL,
                actor_key TEXT NOT NULL,
                UNIQUE(review_id, reaction, actor_key)
            );
            CREATE TABLE IF NOT EXISTS feedback (
                id {id_type},
                place_id TEXT NOT NULL,
                distance_km REAL NOT NULL,
                tag_count INTEGER NOT NULL,
                has_description INTEGER NOT NULL,
                community_notes INTEGER NOT NULL,
                has_wikipedia INTEGER NOT NULL,
                relevant INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        for statement in statements.split(";"):
            if statement.strip():
                execute_sql(connection, statement)
        columns = table_columns(connection, "reviews")
        if "source_url" not in columns:
            execute_sql(connection, "ALTER TABLE reviews ADD COLUMN source_url TEXT")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Elsewhere Discovery API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


class ReviewInput(BaseModel):
    display_name: str = Field(min_length=1, max_length=50)
    text: str = Field(min_length=1, max_length=1500)
    tip_type: str = "local_tip"
    source_url: str | None = Field(default=None, max_length=500, pattern=r"^https?://")


class ReactionInput(BaseModel):
    reaction: str = Field(pattern=r"^(helpful|love|thanks)$")
    actor_key: str = Field(min_length=8, max_length=80)


class GuideInput(BaseModel):
    place: dict[str, Any]


class RankInput(BaseModel):
    candidates: list[dict[str, Any]] = Field(min_length=1, max_length=100)


class FeedbackInput(BaseModel):
    place_id: str = Field(min_length=1, max_length=120)
    distance_km: float = Field(ge=0, le=100)
    tag_count: int = Field(ge=0, le=100)
    has_description: bool
    community_notes: int = Field(ge=0)
    has_wikipedia: bool
    relevant: bool


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 1)


def classify(tags: dict[str, Any]) -> str:
    if any(key in tags for key in ("historic", "memorial", "archaeological_site")):
        return "History"
    if any(key in tags for key in ("natural", "leisure")):
        return "Nature"
    if any(key in tags for key in ("artwork_type", "museum", "gallery", "craft")):
        return "Art & culture"
    return "Local spot"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/places/search")
async def search_places(q: str, radius_m: int = 5000) -> dict[str, Any]:
    if not q.strip():
        raise HTTPException(400, "Provide a destination.")
    headers = {"User-Agent": USER_AGENT}
    try:
        async with httpx.AsyncClient(timeout=20, headers=headers) as client:
            geo_response = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": q, "format": "jsonv2", "limit": 1},
            )
            geo_response.raise_for_status()
            geocoded = geo_response.json()
            if not geocoded:
                return {"items": [], "destination": q, "source": "OpenStreetMap"}
            center = geocoded[0]
            lat, lon = float(center["lat"]), float(center["lon"])
            radius = min(max(radius_m, 1000), 15000)
            overpass_query = f"""
            [out:json][timeout:18];
            (
              node(around:{radius},{lat},{lon})[tourism];
              way(around:{radius},{lat},{lon})[tourism];
              node(around:{radius},{lat},{lon})[historic];
              way(around:{radius},{lat},{lon})[historic];
              node(around:{radius},{lat},{lon})[leisure=park];
              way(around:{radius},{lat},{lon})[leisure=park];
              node(around:{radius},{lat},{lon})[natural~"viewpoint|beach|wood|water"];
              way(around:{radius},{lat},{lon})[natural~"viewpoint|beach|wood|water"];
              node(around:{radius},{lat},{lon})[amenity=arts_centre];
              way(around:{radius},{lat},{lon})[amenity=arts_centre];
            );
            out center tags 80;
            """
            places_response = await client.post("https://overpass-api.de/api/interpreter", data={"data": overpass_query})
            places_response.raise_for_status()
    except httpx.HTTPError as error:
        raise HTTPException(502, "OpenStreetMap geocoding or place search is temporarily unavailable.") from error

    items = []
    for element in places_response.json().get("elements", []):
        tags = element.get("tags", {})
        name = tags.get("name") or tags.get("name:en")
        if not name:
            continue
        place_lat = element.get("lat", element.get("center", {}).get("lat"))
        place_lon = element.get("lon", element.get("center", {}).get("lon"))
        if place_lat is None or place_lon is None:
            continue
        place_id = f"osm-{element['type']}-{element['id']}"
        address = ", ".join(filter(None, [tags.get("addr:street"), tags.get("addr:city")])) or center.get("display_name", q)
        items.append({
            "id": place_id,
            "name": name,
            "category": classify(tags),
            "description": tags.get("description", ""),
            "address": address,
            "lat": place_lat,
            "lon": place_lon,
            "distance_km": distance_km(lat, lon, float(place_lat), float(place_lon)),
            "source": "OpenStreetMap",
            "osm_url": f"https://www.openstreetmap.org/{element['type']}/{element['id']}",
            "community_count": 0,
            "tags": tags,
            "wikipedia_url": (
                f"https://{tags['wikipedia'].split(':')[0]}.wikipedia.org/wiki/{tags['wikipedia'].split(':', 1)[1].replace(' ', '_')}"
                if tags.get("wikipedia") and ":" in tags["wikipedia"]
                else f"https://en.wikipedia.org/wiki/{tags['wikipedia'].replace(' ', '_')}"
                if tags.get("wikipedia")
                else ""
            ),
        })
    items.sort(key=lambda item: (item["distance_km"], item["name"].lower()))
    with db() as connection:
        for item in items:
            item["community_count"] = execute_sql(
                connection, "SELECT COUNT(*) AS count FROM reviews WHERE place_id = ?", (item["id"],)
            ).fetchone()["count"]
    return {"items": items, "destination": center.get("display_name", q), "source": "OpenStreetMap"}


@app.get("/api/places/{place_id}/reviews")
def get_reviews(place_id: str) -> list[dict[str, Any]]:
    with db() as connection:
        rows = execute_sql(connection,
            """SELECT r.*, COUNT(x.id) AS reactions
               FROM reviews r LEFT JOIN reactions x ON x.review_id = r.id
               WHERE r.place_id = ? GROUP BY r.id ORDER BY r.created_at DESC""",
            (place_id,),
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/places/{place_id}/reviews")
def add_review(place_id: str, review: ReviewInput) -> dict[str, Any]:
    with db() as connection:
        cursor = execute_sql(connection,
            "INSERT INTO reviews (place_id, display_name, text, source_url, created_at) VALUES (?, ?, ?, ?, ?) RETURNING id",
            (place_id, review.display_name.strip(), review.text.strip(), review.source_url, datetime.now(timezone.utc).isoformat()),
        )
        row = execute_sql(connection, "SELECT * FROM reviews WHERE id = ?", (cursor.fetchone()["id"],)).fetchone()
    return {**dict(row), "reactions": 0, "tip_type": review.tip_type}


@app.post("/api/reviews/{review_id}/reactions")
def react_to_review(review_id: int, reaction: ReactionInput) -> dict[str, Any]:
    with db() as connection:
        exists = execute_sql(connection, "SELECT id FROM reviews WHERE id = ?", (review_id,)).fetchone()
        if not exists:
            raise HTTPException(404, "Review not found.")
        execute_sql(connection,
            "INSERT INTO reactions (review_id, reaction, actor_key) VALUES (?, ?, ?) ON CONFLICT(review_id, reaction, actor_key) DO NOTHING",
            (review_id, reaction.reaction, reaction.actor_key),
        )
        counts = execute_sql(connection,
            "SELECT reaction, COUNT(*) AS count FROM reactions WHERE review_id = ? GROUP BY reaction", (review_id,)
        ).fetchall()
    return {item["reaction"]: item["count"] for item in counts}


@app.post("/api/places/feedback")
def record_feedback(feedback: FeedbackInput) -> dict[str, str]:
    with db() as connection:
        execute_sql(connection,
            """INSERT INTO feedback
               (place_id, distance_km, tag_count, has_description, community_notes, has_wikipedia, relevant, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                feedback.place_id, feedback.distance_km, feedback.tag_count,
                int(feedback.has_description), feedback.community_notes, int(feedback.has_wikipedia),
                int(feedback.relevant), datetime.now(timezone.utc).isoformat(),
            ),
        )
    return {"status": "recorded"}


@app.post("/api/places/guide")
async def local_guide(payload: GuideInput) -> dict[str, Any]:
    try:
        from guide import generate_guide
        return {"text": await generate_guide(payload.place)}
    except ImportError:
        return {"text": "Optional LangGraph guide not installed. Use the linked OpenStreetMap feature details and community tips to plan responsibly."}


@app.post("/api/places/rank")
def rank_places(payload: RankInput) -> dict[str, Any]:
    model_path = os.getenv("PLACE_RANKER_PATH", "place-ranker.pt")
    if not os.path.isfile(model_path):
        raise HTTPException(503, "Train the optional PyTorch ranker on consented first-party feedback before requesting personalized ranking.")
    try:
        import torch
        from ranker import SpotRelevanceRanker, rank_candidates
    except ImportError as error:
        raise HTTPException(503, "Install api/requirements-ml.txt to enable PyTorch ranking.") from error
    model = SpotRelevanceRanker()
    model.load_state_dict(torch.load(model_path, map_location="cpu", weights_only=True))
    return {"items": rank_candidates(model, payload.candidates)}
