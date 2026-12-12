import argparse

import torch

from ranker import fit_from_csv


parser = argparse.ArgumentParser(description="Train the Elsewhere place-relevance ranker.")
parser.add_argument("feedback_csv", help="CSV of consented first-party feedback and place features.")
parser.add_argument("--out", default="place-ranker.pt")
args = parser.parse_args()

model = fit_from_csv(args.feedback_csv)
torch.save(model.state_dict(), args.out)
print(f"Saved trained place ranker to {args.out}")
