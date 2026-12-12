"""Optional PyTorch spot-relevance ranker trained on consented first-party feedback."""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Iterable

import torch
from torch import nn


class SpotRelevanceRanker(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.layers = nn.Sequential(nn.Linear(5, 16), nn.ReLU(), nn.Linear(16, 8), nn.ReLU(), nn.Linear(8, 1), nn.Sigmoid())

    def forward(self, features: torch.Tensor) -> torch.Tensor:
        return self.layers(features)


def feature_vector(distance_km: float, tag_count: int, has_description: bool, community_notes: int, has_wikipedia: bool) -> list[float]:
    return [
        min(max(float(distance_km), 0.0), 20.0) / 20.0,
        min(max(int(tag_count), 0), 30) / 30.0,
        float(has_description),
        min(max(int(community_notes), 0), 100) / 100.0,
        float(has_wikipedia),
    ]


def fit_from_csv(path: str | Path, epochs: int = 80) -> SpotRelevanceRanker:
    """Train from columns: distance_km, tag_count, has_description, community_notes, has_wikipedia, relevant."""
    examples: list[list[float]] = []
    labels: list[float] = []
    with open(path, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            examples.append(feature_vector(
                float(row["distance_km"]), int(row["tag_count"]),
                row["has_description"].lower() in {"1", "true", "yes"},
                int(row["community_notes"]),
                row["has_wikipedia"].lower() in {"1", "true", "yes"},
            ))
            labels.append(float(row["relevant"].lower() in {"1", "true", "yes"}))
    if len(examples) < 10:
        raise ValueError("Collect at least 10 consented, labeled place-feedback events before training.")
    model = SpotRelevanceRanker()
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.01)
    features = torch.tensor(examples, dtype=torch.float32)
    targets = torch.tensor(labels, dtype=torch.float32).unsqueeze(1)
    for _ in range(epochs):
        prediction = model(features)
        loss = nn.functional.binary_cross_entropy(prediction, targets)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
    return model


def rank_candidates(model: SpotRelevanceRanker, candidates: Iterable[dict]) -> list[dict]:
    model.eval()
    ranked = []
    with torch.no_grad():
        for place in candidates:
            tags = place.get("tags", {})
            features = feature_vector(
                place.get("distance_km", 0), len(tags), bool(place.get("description")),
                place.get("community_count", 0), bool(tags.get("wikipedia")),
            )
            score = float(model(torch.tensor([features], dtype=torch.float32)).item())
            ranked.append({**place, "relevance_score": round(score, 4)})
    return sorted(ranked, key=lambda item: item["relevance_score"], reverse=True)
