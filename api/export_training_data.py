import argparse
import csv
import os
import sqlite3


parser = argparse.ArgumentParser(description="Export Elsewhere's anonymous first-party feedback for its PyTorch ranker.")
parser.add_argument("--out", default="training_data.csv")
parser.add_argument("--db", default=os.getenv("ELSEWHERE_DB_PATH", "elsewhere.db"))
args = parser.parse_args()

with sqlite3.connect(args.db) as connection, open(args.out, "w", newline="", encoding="utf-8") as output:
    rows = connection.execute(
        """SELECT distance_km, tag_count, has_description, community_notes, has_wikipedia, relevant
           FROM feedback"""
    )
    writer = csv.writer(output)
    writer.writerow(["distance_km", "tag_count", "has_description", "community_notes", "has_wikipedia", "relevant"])
    writer.writerows(rows)

print(f"Exported place features and save/unsave feedback without user identifiers to {args.out}")
