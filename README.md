# Series Ratings Explorer

A local web app that visualizes TV show episode ratings as color-coded grids. Built on IMDb data with synopses from TMDB.

## Features

- **Episode rating grid** -- color-coded cells from blue (9.5+) to purple (<5.0)
- **Season averages** with colored indicator bars
- **Search** with autocomplete, poster thumbnails, and ratings
- **Show synopses** and per-episode descriptions on hover
- **Clickable IMDb links** for shows and individual episodes
- **Dark/light theme** with persistence
- **Inverted grid** toggle (seasons as rows vs columns)
- **Random show** button
- **Movie support** with cast, directors, and metadata

## Setup

```bash
pip install flask

# Set API keys for data scripts (not needed to run the app)
export TMDB_API_KEY=your_key_here
export OMDB_API_KEY=your_key_here    # only for movie metadata

python app.py
# Open http://localhost:8080
```

The app requires `imdb.db` (built from IMDb's public TSV dumps) and `posters/` (downloaded from TMDB). These are too large for git -- see the data pipeline section below.

## Project Structure

```
app.py                          Flask server (port 8080)
templates/index.html            Single-page app
static/app.js                   Search, grid rendering, tooltips, theme
static/style.css                Styling with dark/light themes

scripts/
  load_db.py                    Load IMDb TSV dumps -> imdb.db
  download_posters.py           Download TV show posters from TMDB
  download_movie_posters.py     Download movie posters from TMDB
  download_synopses.py          Fetch show + episode synopses from TMDB
  fetch_movie_metadata.py       Fetch TMDB + OMDb metadata for movies
  create_my_movies.py           Materialize curated movies table
  search.py                     CLI search tool
  benchmark.py                  Database query benchmarks

docs/
  DATABASE_GUIDE.md             Full schema reference for imdb.db
  SCRAPING_GUIDE.md             Guide for all data sources
```

## Data Pipeline

1. **Download** IMDb TSV dumps from https://datasets.imdbws.com into `data/`
2. **Load** into SQLite: `python scripts/load_db.py` (creates 22 GB `imdb.db`)
3. **Download posters**: `python scripts/download_posters.py` (~4,400 images)
4. **Download synopses**: `python scripts/download_synopses.py` (~244K episode synopses)
5. **Run the app**: `python app.py`

## Data

| Dataset | Count |
|---------|-------|
| Curated TV shows | 4,493 |
| Curated movies | 47,780+ |
| Episode synopses | 243,632 |
| Show synopses | 4,445 |
| Poster images | ~4,400 |

The curated show list includes English TV shows (5K+ votes), anime, and K-dramas. See `docs/DATABASE_GUIDE.md` for the full schema.

## API

| Endpoint | Description |
|----------|-------------|
| `GET /api/search?q=...` | Search shows by title |
| `GET /api/show/<tconst>` | Show data + episode grid + synopses |
| `GET /api/random` | Random show (10K+ votes) |
| `GET /api/movies/search?q=...` | Search movies |
| `GET /api/movie/<tconst>` | Movie data with cast and directors |
| `GET /api/movies/random` | Random movie |

## Tech Stack

- **Backend**: Python, Flask, SQLite
- **Frontend**: Vanilla HTML/CSS/JS (no frameworks)
- **Data**: IMDb TSV dumps, TMDB API, OMDb API
