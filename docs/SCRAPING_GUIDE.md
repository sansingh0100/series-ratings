# Data Scraping Guide

Comprehensive guide for gathering data from all target sources. Each section is self-contained — an agent can pick up any section and execute independently.

---

## Table of Contents

1. [Movies (IMDb)](#1-movies-imdb) — instant, SQL only
2. [Letterboxd](#2-letterboxd) — download Kaggle dataset
3. [Rotten Tomatoes (via OMDb)](#3-rotten-tomatoes-via-omdb) — free API
4. [Anime (MAL via Jikan)](#4-anime-mal-via-jikan) — free API crawl
5. [K-Drama (MDL)](#5-k-drama-mdl) — web scraping
6. [Cross-referencing](#6-cross-referencing-data) — linking IDs across sources

---

## 1. Movies (IMDb)

**Difficulty: Trivial** — data already exists in `imdb.db`.

### What We Have

The `titles` table contains 737,970 movies. Combined with `ratings`:
- 47,780 movies with 1,000+ votes
- 18,592 movies with 5,000+ votes
- 12,255 movies with 10,000+ votes

### Action Required

Create a `my_movies` materialized table similar to `my_shows`:

```sql
CREATE TABLE my_movies AS
SELECT
    t.tconst,
    t.primary_title,
    t.original_title,
    t.start_year,
    t.runtime_minutes,
    t.genres,
    r.average_rating,
    r.num_votes,
    t.title_type
FROM titles t
JOIN ratings r ON t.tconst = r.tconst
WHERE t.title_type = 'movie'
  AND t.is_adult = 0
  AND r.num_votes >= 1000;

CREATE INDEX idx_mymovies_rating ON my_movies(average_rating DESC);
CREATE INDEX idx_mymovies_votes ON my_movies(num_votes DESC);
CREATE INDEX idx_mymovies_title ON my_movies(primary_title COLLATE NOCASE);
CREATE INDEX idx_mymovies_year ON my_movies(start_year);
```

### Poster Images

Posters can be downloaded via TMDB API (same approach as TV shows). Use the existing `scripts/download_posters.py` as a template, changing the TMDB lookup to search `movie_results` instead of `tv_results`:

```python
# In fetch_poster_path(), change:
tv = data.get("tv_results", [])
# To:
movie = data.get("movie_results", [])
```

### Additional Data Available

From the existing database, movies also have:
- **Cast/crew** via `principals` + `people` tables
- **Directors/writers** via `crew` table
- **Regional titles** via `akas` table

---

## 2. Letterboxd

**Difficulty: Easy** — large Kaggle dataset available for download.

### Overview

- **Platform**: Movies only (no TV shows)
- **Rating scale**: 0.5 to 5.0 stars (10 buckets, multiply by 2 for 1-10 scale)
- **Unique value**: Cinephile community — different taste profile than IMDb. Better for arthouse, foreign, horror, indie.

### Data Source: Kaggle

**Primary dataset**: [Letterboxd Movies Dataset](https://www.kaggle.com/datasets/gsimonx37/letterboxd) — ~950,000 films

Contains 11 CSV files:
- `movies.csv` — title, year, tagline, description, runtime, rating, votes, poster URL
- `actors.csv` — actor credits per film
- `crew.csv` — directors, writers, etc.
- `genres.csv` — genre tags
- `themes.csv` — thematic tags (Letterboxd-specific)
- `studios.csv` — production studios
- `countries.csv` — countries of origin
- `languages.csv` — languages
- `releases.csv` — release dates by country
- `posters.csv` — poster image URLs

**Alternative**: [HuggingFace dataset](https://huggingface.co/datasets/pkchwy/letterboxd-all-movie-data) — ~847,000 films

**User ratings dataset**: [Letterboxd Movie Ratings Data](https://www.kaggle.com/datasets/samlearner/letterboxd-movie-ratings-data) — top 4,000 users' individual ratings (197 MB MongoDB export)

### Action Required

1. Download the Kaggle dataset (requires Kaggle account):
   ```bash
   # Install kaggle CLI
   pip install kaggle

   # Download
   kaggle datasets download -d gsimonx37/letterboxd -p data/letterboxd/
   unzip data/letterboxd/letterboxd.zip -d data/letterboxd/
   ```

2. Load into SQLite:
   ```python
   import csv, sqlite3

   conn = sqlite3.connect("letterboxd.db")
   # Read movies.csv → create letterboxd_movies table
   # Key fields: title, year, rating (0.5-5.0), votes, runtime, poster_url
   # Filter to movies with 500+ ratings for meaningful averages
   ```

3. Cross-reference with IMDb via title + year matching or TMDB IDs (see Section 6).

### Key Metrics Unique to Letterboxd

- **Weighted average rating** (Bayesian, requires 500+ ratings to display)
- **Watch count** (how many users have logged the film)
- **Like count** (hearts)
- **Fan count** (users who added to their 4 all-time favorites)
- **List appearances** (how many curated lists include this film)

### Anti-Scraping Notes

If scraping beyond the Kaggle dataset is needed:
- Letterboxd is behind Cloudflare (standard tier)
- ToS prohibits scraping
- Community scrapers (e.g., `sdl60660/letterboxd_recommendations` on GitHub) work at modest scale
- `cloudscraper` Python library bypasses basic Cloudflare challenges
- Film metadata comes from TMDB — get that via TMDB API instead

---

## 3. Rotten Tomatoes (via OMDb)

**Difficulty: Medium** — OMDb API is the practical path for movie scores.

### Overview

- **Unique value**: Critic vs. Audience score split — data nobody else has
- **Rating types**:
  - **Tomatometer**: % of critics who rated positively (0-100%)
  - **Audience Score**: % of users who rated 3.5+ stars (0-100%)
  - **Average Critic Rating**: actual average (e.g., 7.2/10)
- **Certified Fresh**: 75%+ Tomatometer with 80+ reviews (wide release)

### Why Not Scrape RT Directly?

- API is dead (stopped issuing keys ~2016, fully deprecated)
- Cloudflare + JS rendering (Next.js) + CAPTCHAs
- Site structure changes frequently, breaking scrapers
- Headless browser + residential proxies needed for any volume

### OMDb API (Recommended Path)

[OMDb API](https://www.omdbapi.com/) includes RT Tomatometer alongside IMDb data.

**Getting a key**:
1. Go to https://www.omdbapi.com/apikey.aspx
2. Free tier: 1,000 requests/day
3. Patron tier ($1/month): 100,000 requests/day

**API call**:
```
GET https://www.omdbapi.com/?i=tt0111161&apikey=YOUR_KEY
```

**Response includes**:
```json
{
  "Title": "The Shawshank Redemption",
  "Year": "1994",
  "Rated": "R",
  "Runtime": "142 min",
  "Genre": "Drama",
  "Director": "Frank Darabont",
  "Actors": "Tim Robbins, Morgan Freeman, Bob Gunton",
  "Plot": "...",
  "Ratings": [
    {"Source": "Internet Movie Database", "Value": "9.3/10"},
    {"Source": "Rotten Tomatoes", "Value": "91%"},
    {"Source": "Metacritic", "Value": "82/100"}
  ],
  "Metascore": "82",
  "imdbRating": "9.3",
  "imdbVotes": "2,961,381",
  "BoxOffice": "$28,767,189"
}
```

**Key fields from OMDb**: Tomatometer (%), Metacritic score, MPAA rating, box office, director, actors, plot.

### Scraping Strategy

1. **Get an OMDb API key** (free or $1/month patron)
2. **Query by IMDb tconst** — we already have all the tconsts in our database
3. **For movies** (my_movies table, ~18K-48K movies):
   - Free tier: 1,000/day = ~18 days for 18K movies
   - Patron tier: 100,000/day = done in 1 day
4. **For TV shows** (my_shows table, ~4,500 shows):
   - Free tier: 5 days
   - Patron tier: 1 hour

```python
# Pseudocode for OMDb scraper
import urllib.request, json, time

OMDB_KEY = "YOUR_KEY"

for tconst in all_tconsts:
    url = f"https://www.omdbapi.com/?i={tconst}&apikey={OMDB_KEY}"
    resp = json.loads(urllib.request.urlopen(url).read())

    rt_score = None
    metacritic = None
    for r in resp.get("Ratings", []):
        if r["Source"] == "Rotten Tomatoes":
            rt_score = r["Value"]  # e.g., "91%"
        if r["Source"] == "Metacritic":
            metacritic = r["Value"]  # e.g., "82/100"

    # Store: tconst, rt_score, metacritic, boxoffice, mpaa_rating, etc.
    time.sleep(0.1)  # ~10 req/sec, well under limits
```

### Data Storage

```sql
CREATE TABLE omdb_data (
    tconst TEXT PRIMARY KEY,
    rt_score TEXT,         -- e.g., "91%"
    metacritic INTEGER,    -- e.g., 82
    mpaa_rated TEXT,       -- e.g., "R", "PG-13"
    box_office TEXT,       -- e.g., "$28,767,189"
    director TEXT,
    actors TEXT,
    plot TEXT,
    awards TEXT
);
```

### Kaggle Alternatives

If OMDb is too slow, static RT datasets exist on Kaggle:
- Search "rotten tomatoes" on Kaggle — dozens of datasets
- Most contain: title, year, Tomatometer, Audience Score, critic consensus
- These are snapshots (not live) from 2020-2024

### RT Per-Episode TV Data

RT has per-episode Tomatometer scores for some shows, but coverage is sparse (only heavily-reviewed shows). These are NOT available via OMDb. Getting these would require scraping RT directly:

```
URL pattern: https://www.rottentomatoes.com/tv/{slug}/s{season}/e{episode}
```

This would need:
- Headless browser (Playwright/Selenium with stealth)
- Slug resolution (search RT to get slugs from titles)
- Very aggressive anti-bot measures to bypass
- Recommended to skip for now and focus on movie-level data

---

## 4. Anime (MAL via Jikan)

**Difficulty: Easy** — free API, no auth required.

### Overview

- **Source**: [Jikan API v4](https://api.jikan.moe/v4/) (unofficial MAL API)
- **Episode scores**: Yes, 1-5 scale (forum poll averages)
- **No vote counts** per episode (just the average)
- **Target**: ~5,300 scored TV anime with 10K+ members
- **Poster images**: Included in API response (multiple sizes)
- **Filler/recap flags**: Available per episode
- **Existing datasets with episode scores**: None — this would be novel

### Rate Limits

| Instance | Limit |
|----------|-------|
| Public API (api.jikan.moe) | 3 req/sec, 60 req/min |
| Self-hosted (Docker) | No limit (but respect MAL's rate limit on cache misses) |

**On exceeding limits**: HTTP 429 response, no Retry-After header. Implement your own backoff.

### Self-Hosting (Recommended for Full Scrape)

```bash
docker run -d --name=jikan-rest -p 8080:8080 jikanme/jikan-rest:latest
```

Requires: MongoDB (for caching), 2 vCPU, 2GB RAM. Once data is cached, queries are instant.

**Even self-hosted, pace requests at ~1-2/sec** to avoid MAL blocking you.

### Step 1: Get Anime List

```
GET https://api.jikan.moe/v4/anime?type=tv&min_score=1&order_by=members&sort=desc&limit=25&page={n}
```

- Returns 25 anime per page
- ~5,300 scored TV anime with 10K+ members = ~212 pages
- Filter: `type=tv`, `min_score=1` (scored only)
- Sort by `members` descending for most popular first

**Response per anime includes**:
```json
{
  "mal_id": 16498,
  "url": "https://myanimelist.net/anime/16498/Shingeki_no_Kyojin",
  "title": "Shingeki no Kyojin",
  "title_english": "Attack on Titan",
  "title_japanese": "進撃の巨人",
  "type": "TV",
  "episodes": 25,
  "status": "Finished Airing",
  "score": 8.54,
  "scored_by": 2539254,
  "members": 3891457,
  "favorites": 123456,
  "year": 2013,
  "season": "spring",
  "genres": [{"mal_id": 1, "name": "Action"}, ...],
  "studios": [{"mal_id": 858, "name": "Wit Studio"}],
  "images": {
    "jpg": {
      "image_url": "https://cdn.myanimelist.net/images/anime/10/47347.jpg",
      "large_image_url": "https://cdn.myanimelist.net/images/anime/10/47347l.jpg"
    }
  }
}
```

### Step 2: Get Episodes for Each Anime

```
GET https://api.jikan.moe/v4/anime/{mal_id}/episodes?page=1
```

- Returns up to 100 episodes per page
- Long-running shows (One Piece: 1000+ eps) need multiple pages
- **Use the list endpoint, NOT the detail endpoint** — only the list has scores

**Response per episode**:
```json
{
  "mal_id": 1,
  "title": "To You, 2,000 Years in the Future",
  "title_japanese": "二千年後の君へ",
  "title_romanji": "Nisen-nengo no Kimi e",
  "aired": "2013-04-07T00:00:00+00:00",
  "score": 4.55,
  "filler": false,
  "recap": false,
  "forum_url": "https://myanimelist.net/forum/?topicid=581821"
}
```

**Score is 1-5 scale** (not 1-10). Attack on Titan episodes range from 4.28 to 4.83.

**Score can be null** for episodes with insufficient votes (obscure shows, unaired episodes).

### Step 3: Download Poster Images

Images are included in the anime list response. Download `large_image_url` for each anime:

```python
image_url = anime["images"]["jpg"]["large_image_url"]
# Download to posters/mal_{mal_id}.jpg
```

### Complete Scraping Script Outline

```python
import json, time, urllib.request

BASE = "https://api.jikan.moe/v4"
DELAY = 1.0  # 1 req/sec to be safe

def fetch_json(url):
    time.sleep(DELAY)
    req = urllib.request.Request(url, headers={"User-Agent": "SeriesRatings/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())

# Step 1: Fetch all scored TV anime, page by page
all_anime = []
page = 1
while True:
    data = fetch_json(f"{BASE}/anime?type=tv&min_score=1&order_by=members&sort=desc&limit=25&page={page}")
    all_anime.extend(data["data"])
    if not data["pagination"]["has_next_page"]:
        break
    page += 1

# Step 2: For each anime, fetch episodes
for anime in all_anime:
    mal_id = anime["mal_id"]
    ep_page = 1
    episodes = []
    while True:
        ep_data = fetch_json(f"{BASE}/anime/{mal_id}/episodes?page={ep_page}")
        episodes.extend(ep_data["data"])
        if not ep_data["pagination"]["has_next_page"]:
            break
        ep_page += 1
    anime["episode_data"] = episodes

# Step 3: Save to SQLite
# Tables: mal_anime (show-level), mal_episodes (episode-level)
```

### Data Storage

```sql
CREATE TABLE mal_anime (
    mal_id INTEGER PRIMARY KEY,
    title TEXT,
    title_english TEXT,
    title_japanese TEXT,
    type TEXT,
    episodes INTEGER,
    status TEXT,
    score REAL,
    scored_by INTEGER,
    members INTEGER,
    favorites INTEGER,
    year INTEGER,
    season TEXT,
    genres TEXT,
    studios TEXT,
    image_url TEXT
);

CREATE TABLE mal_episodes (
    mal_id INTEGER,
    episode_number INTEGER,
    title TEXT,
    title_japanese TEXT,
    aired TEXT,
    score REAL,       -- 1-5 scale
    filler INTEGER,   -- 0 or 1
    recap INTEGER,    -- 0 or 1
    PRIMARY KEY (mal_id, episode_number)
);
```

### Time Estimates

| Approach | Anime List | Episodes | Total |
|----------|-----------|----------|-------|
| Public API (1 req/sec) | ~4 min (212 pages) | ~90 min (5,300 anime) | ~1.5 hours |
| Self-hosted (2 req/sec) | ~2 min | ~45 min | ~45 min |

### Existing Kaggle Datasets (Show-Level Only)

These do NOT have per-episode scores but are useful for metadata:
- [Anime Dataset 2023](https://www.kaggle.com/datasets/dbdmobile/myanimelist-dataset) — comprehensive metadata
- [MyAnimeList Dataset](https://www.kaggle.com/datasets/svanoo/myanimelist-dataset)

---

## 5. K-Drama (MDL)

**Difficulty: Hard** — requires web scraping with Cloudflare bypass.

### Overview

- **Source**: [MyDramaList](https://mydramalist.com/)
- **Episode ratings**: Yes, 0.5-10 scale (same as show ratings)
- **Vote counts per episode**: Yes
- **Target**: ~500-1,000 popular K-dramas, ~16K episode pages
- **Official API**: Private beta, no longer issuing keys
- **Existing episode-level datasets**: None — this would be the first

### URL Structure

```
Show page:     https://mydramalist.com/{ID}-{slug}
Episodes list: https://mydramalist.com/{ID}-{slug}/episodes
Episode page:  https://mydramalist.com/{ID}-{slug}/episode/{number}
```

**Examples** (Goblin):
```
https://mydramalist.com/18452-goblin
https://mydramalist.com/18452-goblin/episodes
https://mydramalist.com/18452-goblin/episode/1
```

**ID**: Numeric, auto-incrementing. Range: low thousands (old) to 795K+ (2025/2026).

### Anti-Scraping Measures

- **Cloudflare Bot Management** — JavaScript challenges, browser fingerprinting
- **403 Forbidden** for simple HTTP requests
- **Rate limiting** — exact thresholds unknown

### Required Tooling

Simple `requests` will be blocked. You need one of:

1. **cloudscraper** (Python) — easiest, bypasses basic Cloudflare
   ```bash
   pip install cloudscraper beautifulsoup4
   ```
   ```python
   import cloudscraper
   scraper = cloudscraper.create_scraper()
   resp = scraper.get("https://mydramalist.com/18452-goblin")
   ```

2. **Playwright/Selenium** (headless browser) — more reliable but slower
   ```bash
   pip install playwright
   playwright install chromium
   ```

3. **Commercial scraping API** (ScrapFly, ZenRows) — most reliable, costs money

### Step 1: Get Drama List

Scrape the top K-drama rankings:
```
https://mydramalist.com/shows/top_korean_dramas?page={N}
```
- 20 dramas per page, ~50 pages for top 1,000
- Extract: MDL ID, slug, title, year, overall rating, episode count

Alternative: use the [Kaggle Top 1500 K-drama dataset](https://www.kaggle.com/datasets/noorrizki/top-korean-drama-list-1500) for the initial list, then scrape episode data.

### Step 2: Get Per-Episode Ratings

For each drama, scrape each episode page:
```
https://mydramalist.com/{ID}-{slug}/episode/{N}
```

**Data to extract from each episode page**:
- Episode rating (0.5-10 scale)
- Number of votes
- Episode title (if available — many K-dramas don't title episodes)
- Air date

**Volume**: ~1,000 dramas × ~16 episodes avg = ~16,000 page fetches.

### Step 3: Show-Level Data

From each show page, extract:
- Title (English + native)
- Year, status (completed/ongoing)
- Overall rating + vote count
- Episode count, runtime per episode
- Genres, tags
- Network (tvN, KBS2, Netflix, etc.)
- Cast (actors + role names)
- Synopsis
- Poster image URL

### Scraping Strategy

```python
import cloudscraper
from bs4 import BeautifulSoup
import time, sqlite3

scraper = cloudscraper.create_scraper(browser={"browser": "chrome", "platform": "darwin"})

def fetch_page(url, retries=3):
    for attempt in range(retries):
        time.sleep(2 + attempt * 2)  # 2-6 second delays
        try:
            resp = scraper.get(url, timeout=30)
            if resp.status_code == 200:
                return BeautifulSoup(resp.text, "html.parser")
            elif resp.status_code == 429:
                time.sleep(30)  # Back off on rate limit
        except Exception as e:
            print(f"Error: {e}")
    return None

# 1. Get drama list from top rankings
dramas = []
for page in range(1, 51):  # 50 pages = 1,000 dramas
    soup = fetch_page(f"https://mydramalist.com/shows/top_korean_dramas?page={page}")
    # Parse drama cards: ID, slug, title, year, rating, episodes
    # ...

# 2. For each drama, fetch episode pages
for drama in dramas:
    for ep_num in range(1, drama["episodes"] + 1):
        soup = fetch_page(f"https://mydramalist.com/{drama['id']}-{drama['slug']}/episode/{ep_num}")
        # Parse: episode rating, vote count, air date
        # ...
```

### Data Storage

```sql
CREATE TABLE mdl_dramas (
    mdl_id INTEGER PRIMARY KEY,
    slug TEXT,
    title TEXT,
    native_title TEXT,
    year INTEGER,
    rating REAL,        -- 0.5-10 scale
    num_votes INTEGER,
    episodes INTEGER,
    runtime INTEGER,    -- minutes per episode
    genres TEXT,
    tags TEXT,
    network TEXT,
    status TEXT,
    synopsis TEXT,
    poster_url TEXT
);

CREATE TABLE mdl_episodes (
    mdl_id INTEGER,
    episode_number INTEGER,
    title TEXT,
    aired TEXT,
    rating REAL,        -- 0.5-10 scale
    num_votes INTEGER,
    PRIMARY KEY (mdl_id, episode_number)
);
```

### Time Estimate

At 2-3 seconds per page:
- Drama list: ~50 pages × 3s = ~2.5 min
- Episode pages: ~16,000 pages × 3s = ~13 hours

**Recommendation**: Run overnight. Save progress incrementally so you can resume.

### Existing Community Resources

| Resource | Notes |
|----------|-------|
| [kuryana](https://github.com/tbdsux/kuryana) (Python, 78 stars) | Most mature MDL scraper, has `/episodes` endpoint |
| [MyDramaScraper](https://github.com/Jordan9675/MyDramaScraper) | Scrapy-based |
| [Kaggle: 14M user-show ratings](https://www.kaggle.com/datasets/amarang/mydramalist-ratings) | Show-level only |
| [Kaggle: Top 1500 K-dramas](https://www.kaggle.com/datasets/noorrizki/top-korean-drama-list-1500) | Metadata, no episode scores |

**None of these have per-episode ratings scraped.** This would be novel work.

---

## 6. Cross-Referencing Data

To show IMDb + RT + Letterboxd scores side-by-side for the same movie, we need to link records across databases.

### IMDb ↔ TMDB

We already have this via our TMDB poster downloads. TMDB's `/find/{tconst}?external_source=imdb_id` returns the TMDB ID for any IMDb tconst.

### IMDb ↔ OMDb

Direct — OMDb accepts IMDb tconst as input parameter.

### IMDb ↔ Letterboxd

Letterboxd uses TMDB for its metadata. Cross-reference via:
1. IMDb tconst → TMDB ID (via TMDB API)
2. TMDB ID → Letterboxd (Letterboxd Kaggle dataset may include TMDB IDs)

Alternatively: match on title + year (fuzzy matching needed for edge cases).

### IMDb ↔ MAL

Many anime exist in both IMDb and MAL. Cross-reference via:
- Title matching (use `original_title` from IMDb which is often the Japanese title)
- Manual mapping for popular titles
- Community mapping datasets may exist

### IMDb ↔ MDL

K-dramas exist in both IMDb and MDL. Our `my_shows` table already has `is_kdrama` flag. Cross-reference via:
- Title + year matching
- Some MDL community datasets include IMDb IDs

### Recommended Schema for Cross-References

```sql
CREATE TABLE id_mapping (
    imdb_tconst TEXT,
    tmdb_id INTEGER,
    mal_id INTEGER,
    mdl_id INTEGER,
    letterboxd_slug TEXT,
    rt_slug TEXT,
    PRIMARY KEY (imdb_tconst)
);
```

---

## Priority Order

1. **Movies (IMDb)** — 5 minutes, SQL query
2. **Letterboxd** — download Kaggle dataset, load to SQLite, ~30 min
3. **RT via OMDb** — get API key, run scraper, ~1 day on free tier
4. **Anime (MAL)** — Jikan API crawl, ~1.5 hours
5. **K-Drama (MDL)** — Cloudflare bypass scraping, ~13 hours overnight

---

## Environment Setup

```bash
# Core dependencies
pip install flask

# For MDL scraping
pip install cloudscraper beautifulsoup4

# For Kaggle downloads
pip install kaggle
# Set up ~/.kaggle/kaggle.json with API credentials

# For Playwright (alternative to cloudscraper)
pip install playwright
playwright install chromium
```

## API Keys Needed

| Service | Key | Cost | Where |
|---------|-----|------|-------|
| TMDB | Set `TMDB_API_KEY` env var | Free | https://www.themoviedb.org/settings/api |
| OMDb | Need to register | Free (1K/day) or $1/mo (100K/day) | https://www.omdbapi.com/apikey.aspx |
| Jikan | None needed | Free | N/A |
| MAL (official) | Optional | Free | https://myanimelist.net/apiconfig |
| MDL | N/A (scraping) | Free | N/A |
| Kaggle | Need account | Free | https://www.kaggle.com/account |
