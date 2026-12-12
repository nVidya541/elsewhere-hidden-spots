# Elsewhere — Hidden Places

A React + FastAPI destination discovery app that surfaces nearby public places and lets travelers contribute useful tips.

## What works

- Geocode a destination with OpenStreetMap Nominatim.
- Search nearby tourism, historic, park, natural, and viewpoint features through Overpass.
- Show map links, source attribution, tags, and approximate distances.
- Save places in the browser and export a CSV with map and share links.
- Share a link to one place that opens directly to its map details and community thread.
- Add item-specific local tips and reactions. The API persists shared discussions; the static demo stores them in that browser.
- Generate a cautious place guide with LangGraph + LangChain when an LLM key is configured. Without a key, it only summarizes OSM metadata.
- Includes an optional PyTorch place-relevance model trained on consented first-party feedback; it does not claim hiddenness or safety from weak proxy signals.

## Data sourcing and safety

- OpenStreetMap is the source of place features and mapping tags; users can follow OSM links to inspect/edit the source.
- The project does not scrape Facebook, Instagram, Google Reviews, or private social content. Those platforms restrict bulk access, and their user data must not be copied without authorization.
- Public blog material is not bulk-scraped. Community tips are first-party submissions; additional publishers should be connected through permissioned APIs or RSS feeds whose terms allow reuse.
- Popularity, hidden status, opening hours, and safety are not inferred unless explicitly supported by data. Always verify local access and current conditions.
- Nominatim and Overpass are shared public services. Respect their usage policies, rate limits, and attribution requirements. For production traffic, use a hosted provider or self-hosted OSM data with caching.

### Optional PyTorch relevance model

Use the feature/label schema in `api/interactions.example.csv`; labels must be genuine, consented user feedback. At least 10 events are required for a prototype training run:

```powershell
cd api
pip install -r requirements-ml.txt
python export_training_data.py --out my_consent_based_feedback.csv
python train_ranker.py my_consent_based_feedback.csv --out place-ranker.pt
```

This is an experimental learning-to-rank baseline, not a pre-trained model or a claim that a place is truly "hidden."

## Run locally

Terminal 1 — API:

```powershell
cd api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app:app --reload
```

Terminal 2 — React:

```powershell
npm install
Copy-Item .env.example .env
npm run dev
```

Search a city or neighborhood. The Vite app reads `VITE_API_URL` from `.env` to connect to FastAPI. Saved places persist in that browser's local storage; community tips and reactions are stored by the API in PostgreSQL when `DATABASE_URL` is set, or in local SQLite during development. Browser-local saves are not synchronized across browsers or devices. The included Render blueprint provisions PostgreSQL for shared community threads. Configure `OPENAI_API_KEY` in `api/.env` to enable LLM-generated grounded travel notes. Never commit API keys.

## Tests

```powershell
cd api
pip install pytest
pytest -q
```

## Deployment

The GitHub Pages workflow keeps the UI live. The `render.yaml` blueprint provisions PostgreSQL and deploys the FastAPI backend (Render paid plans required).

1. In Render, create a Blueprint from this repository and deploy `render.yaml`.
2. Set `CORS_ORIGINS` on the API service to `https://nvidya541.github.io`.
3. Copy the API service's public URL. In the GitHub repository settings, add an Actions variable named `VITE_API_URL` with that base URL (no trailing slash).
4. Run the **Deploy Elsewhere UI** workflow again so the frontend is built with its API URL.

The API health check and discussion endpoints are available after deployment. Without an API URL configured, tips are stored only in that browser and are not shared; never present that fallback as shared persistence. Optional OpenAI API keys can be added in Render's secret settings.
