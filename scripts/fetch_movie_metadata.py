#!/usr/bin/env python3
"""
Fetch rich metadata for all movies in my_movies from TMDB + OMDb.

Per movie, makes up to 3 API calls:
  1. TMDB /find/{imdb_id}  -> tmdb_id, overview
  2. TMDB /movie/{tmdb_id} -> tagline, budget, revenue, companies, collection
  3. OMDb ?i={imdb_id}     -> RT score, Metacritic, MPAA rating, awards, box office

Threaded for speed — processes 8 movies in parallel (~15-20 movies/sec).
Fully resumable — tracks fetch status per movie per source.
If OMDb daily limit is hit, continues TMDB-only and logs remaining OMDb count.

Usage:
    python scripts/fetch_movie_metadata.py

    # Tail the log from another terminal:
    tail -f movie_metadata.log
"""

import json
import logging
import os
import sqlite3
import sys
import threading
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

# ── Config ────────────────────────────────────────

TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "")
OMDB_API_KEY = os.environ.get("OMDB_API_KEY", "")
if not TMDB_API_KEY:
    raise SystemExit("Set TMDB_API_KEY environment variable")
if not OMDB_API_KEY:
    raise SystemExit("Set OMDB_API_KEY environment variable")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "imdb.db")
LOG_PATH = os.path.join(BASE_DIR, "movie_metadata.log")

TMDB_FIND_URL = "https://api.themoviedb.org/3/find/{}?external_source=imdb_id&api_key=" + TMDB_API_KEY
TMDB_MOVIE_URL = "https://api.themoviedb.org/3/movie/{}?api_key=" + TMDB_API_KEY
OMDB_URL = "https://www.omdbapi.com/?i={}&apikey=" + OMDB_API_KEY

WORKERS = 8  # parallel movies in flight
COMMIT_EVERY = 50  # commit to DB every N movies


# ── Logging ───────────────────────────────────────

def setup_logging():
    log = logging.getLogger("metadata")
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S")

    fh = logging.FileHandler(LOG_PATH, mode="w")
    fh.setFormatter(fmt)
    log.addHandler(fh)

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    log.addHandler(sh)

    return log


# ── Schema ────────────────────────────────────────

SCHEMA = """
CREATE TABLE IF NOT EXISTS movie_metadata (
    tconst TEXT PRIMARY KEY,

    -- TMDB data
    tmdb_id INTEGER,
    overview TEXT,
    tagline TEXT,
    release_date TEXT,
    budget INTEGER,
    revenue INTEGER,
    tmdb_rating REAL,
    tmdb_votes INTEGER,
    tmdb_popularity REAL,
    status TEXT,
    production_companies TEXT,
    production_countries TEXT,
    spoken_languages TEXT,
    collection_name TEXT,
    collection_id INTEGER,
    backdrop_path TEXT,

    -- OMDb data
    rt_score TEXT,
    metacritic INTEGER,
    mpaa_rating TEXT,
    plot TEXT,
    awards TEXT,
    box_office TEXT,

    -- Tracking
    tmdb_fetched INTEGER DEFAULT 0,
    omdb_fetched INTEGER DEFAULT 0
);
"""


# ── HTTP helpers ──────────────────────────────────

def fetch_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "MovieMetadata/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


# ── TMDB fetch ────────────────────────────────────

def fetch_tmdb(tconst):
    """Fetch TMDB /find + /movie. Returns dict of fields or None on failure."""
    find_data = fetch_json(TMDB_FIND_URL.format(tconst))
    movies = find_data.get("movie_results", [])
    if not movies:
        return None

    hit = movies[0]
    tmdb_id = hit["id"]

    movie_data = fetch_json(TMDB_MOVIE_URL.format(tmdb_id))

    companies = [c["name"] for c in movie_data.get("production_companies", [])]
    countries = [c["iso_3166_1"] for c in movie_data.get("production_countries", [])]
    languages = [l["english_name"] for l in movie_data.get("spoken_languages", [])]

    collection = movie_data.get("belongs_to_collection")

    return {
        "tmdb_id": tmdb_id,
        "overview": movie_data.get("overview") or hit.get("overview"),
        "tagline": movie_data.get("tagline"),
        "release_date": movie_data.get("release_date") or hit.get("release_date"),
        "budget": movie_data.get("budget") or None,
        "revenue": movie_data.get("revenue") or None,
        "tmdb_rating": movie_data.get("vote_average"),
        "tmdb_votes": movie_data.get("vote_count"),
        "tmdb_popularity": movie_data.get("popularity"),
        "status": movie_data.get("status"),
        "production_companies": json.dumps(companies) if companies else None,
        "production_countries": json.dumps(countries) if countries else None,
        "spoken_languages": json.dumps(languages) if languages else None,
        "collection_name": collection["name"] if collection else None,
        "collection_id": collection["id"] if collection else None,
        "backdrop_path": movie_data.get("backdrop_path"),
    }


# ── OMDb fetch ────────────────────────────────────

def fetch_omdb(tconst):
    """Fetch OMDb data. Returns dict, None on not found, raises on daily limit."""
    try:
        data = fetch_json(OMDB_URL.format(tconst))
    except urllib.error.HTTPError as e:
        if e.code in (401, 402, 429):
            raise RuntimeError("OMDb daily limit reached")
        raise

    if data.get("Response") == "False":
        error = data.get("Error", "")
        if "limit" in error.lower():
            raise RuntimeError("OMDb daily limit reached")
        return None

    rt_score = None
    metacritic = None
    for r in data.get("Ratings", []):
        if r["Source"] == "Rotten Tomatoes":
            rt_score = r["Value"]
        elif r["Source"] == "Metacritic":
            metacritic = r["Value"]

    meta_int = None
    if metacritic:
        try:
            meta_int = int(metacritic.split("/")[0])
        except (ValueError, IndexError):
            pass

    return {
        "rt_score": rt_score,
        "metacritic": meta_int,
        "mpaa_rating": data.get("Rated") if data.get("Rated") != "N/A" else None,
        "plot": data.get("Plot") if data.get("Plot") != "N/A" else None,
        "awards": data.get("Awards") if data.get("Awards") != "N/A" else None,
        "box_office": data.get("BoxOffice") if data.get("BoxOffice") != "N/A" else None,
    }


# ── Worker: fetch one movie (runs in thread) ─────

omdb_stopped = False
omdb_lock = threading.Lock()


def process_movie(tconst, title, need_tmdb, need_omdb):
    """Fetch all data for one movie. Returns (tconst, tmdb_result, omdb_result, parts)."""
    global omdb_stopped
    parts = []
    tmdb_result = None
    omdb_result = None
    tmdb_status = None  # "ok", "not_found", "error"
    omdb_status = None

    if need_tmdb:
        try:
            tmdb_result = fetch_tmdb(tconst)
            if tmdb_result:
                tmdb_status = "ok"
                parts.append("TMDB ok")
            else:
                tmdb_status = "not_found"
                parts.append("TMDB not found")
        except Exception as e:
            tmdb_status = "error"
            parts.append(f"TMDB err: {e}")
            if "429" in str(e):
                time.sleep(2)

    if need_omdb and not omdb_stopped:
        try:
            omdb_result = fetch_omdb(tconst)
            if omdb_result:
                omdb_status = "ok"
                rt = omdb_result["rt_score"] or "—"
                mc = omdb_result["metacritic"] or "—"
                parts.append(f"OMDb ok (RT:{rt} MC:{mc})")
            else:
                omdb_status = "not_found"
                parts.append("OMDb not found")
        except RuntimeError:
            with omdb_lock:
                omdb_stopped = True
            omdb_status = "limit"
            parts.append("OMDb LIMIT")
        except Exception as e:
            omdb_status = "error"
            parts.append(f"OMDb err: {e}")

    return tconst, tmdb_result, tmdb_status, omdb_result, omdb_status, parts


# ── Main ──────────────────────────────────────────

def main():
    global omdb_stopped
    log = setup_logging()

    if not os.path.exists(DB_PATH):
        log.error("Database not found at %s", DB_PATH)
        return

    conn = sqlite3.connect(DB_PATH, check_same_thread=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    cur = conn.cursor()

    # Create table
    cur.executescript(SCHEMA)
    conn.commit()

    # Seed rows for any movies not yet in movie_metadata
    cur.execute("""
        INSERT OR IGNORE INTO movie_metadata (tconst)
        SELECT tconst FROM my_movies
    """)
    conn.commit()
    total = cur.execute("SELECT COUNT(*) FROM movie_metadata").fetchone()[0]

    # Counts
    tmdb_done = cur.execute("SELECT COUNT(*) FROM movie_metadata WHERE tmdb_fetched = 1").fetchone()[0]
    omdb_done = cur.execute("SELECT COUNT(*) FROM movie_metadata WHERE omdb_fetched = 1").fetchone()[0]
    tmdb_remaining = total - tmdb_done
    omdb_remaining = total - omdb_done

    log.info("Total movies:     %s", f"{total:,}")
    log.info("TMDB done:        %s  |  remaining: %s", f"{tmdb_done:,}", f"{tmdb_remaining:,}")
    log.info("OMDb done:        %s  |  remaining: %s", f"{omdb_done:,}", f"{omdb_remaining:,}")
    log.info("Workers: %d  |  Commit every: %d", WORKERS, COMMIT_EVERY)
    log.info("Log: %s", LOG_PATH)
    log.info("")

    if tmdb_remaining == 0 and omdb_remaining == 0:
        log.info("All metadata already fetched!")
        conn.close()
        return

    # Get unfetched movies (ordered by votes desc via my_movies join)
    rows = cur.execute("""
        SELECT mm.tconst, m.primary_title, mm.tmdb_fetched, mm.omdb_fetched
        FROM movie_metadata mm
        JOIN my_movies m ON mm.tconst = m.tconst
        WHERE mm.tmdb_fetched = 0 OR mm.omdb_fetched = 0
        ORDER BY m.num_votes DESC
    """).fetchall()

    # Build work list
    work = []
    for r in rows:
        need_tmdb = r["tmdb_fetched"] == 0
        need_omdb = r["omdb_fetched"] == 0
        work.append((r["tconst"], r["primary_title"], need_tmdb, need_omdb))

    start_time = time.time()
    tmdb_fetched = 0
    omdb_fetched = 0
    tmdb_errors = 0
    omdb_errors = 0
    tmdb_not_found = 0
    omdb_not_found = 0
    processed = 0
    uncommitted = 0

    log.info("Fetching %d movies with %d threads...", len(work), WORKERS)
    log.info("")

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {}
        for idx, (tconst, title, need_tmdb, need_omdb) in enumerate(work):
            f = pool.submit(process_movie, tconst, title, need_tmdb, need_omdb)
            futures[f] = (idx, tconst, title)

        for f in as_completed(futures):
            idx, tconst, title = futures[f]
            try:
                _, tmdb_result, tmdb_status, omdb_result, omdb_status, parts = f.result()
            except Exception as e:
                log.warning("[?/%d] %s — THREAD ERROR: %s", len(work), title, e)
                continue

            processed += 1

            # Write TMDB to DB
            if tmdb_status == "ok" and tmdb_result:
                cur.execute("""
                    UPDATE movie_metadata SET
                        tmdb_id = ?, overview = ?, tagline = ?, release_date = ?,
                        budget = ?, revenue = ?, tmdb_rating = ?, tmdb_votes = ?,
                        tmdb_popularity = ?, status = ?, production_companies = ?,
                        production_countries = ?, spoken_languages = ?,
                        collection_name = ?, collection_id = ?, backdrop_path = ?,
                        tmdb_fetched = 1
                    WHERE tconst = ?
                """, (
                    tmdb_result["tmdb_id"], tmdb_result["overview"], tmdb_result["tagline"],
                    tmdb_result["release_date"], tmdb_result["budget"], tmdb_result["revenue"],
                    tmdb_result["tmdb_rating"], tmdb_result["tmdb_votes"],
                    tmdb_result["tmdb_popularity"], tmdb_result["status"],
                    tmdb_result["production_companies"], tmdb_result["production_countries"],
                    tmdb_result["spoken_languages"], tmdb_result["collection_name"],
                    tmdb_result["collection_id"], tmdb_result["backdrop_path"],
                    tconst,
                ))
                tmdb_fetched += 1
            elif tmdb_status == "not_found":
                cur.execute("UPDATE movie_metadata SET tmdb_fetched = 1 WHERE tconst = ?", (tconst,))
                tmdb_not_found += 1
            elif tmdb_status == "error":
                tmdb_errors += 1

            # Write OMDb to DB
            if omdb_status == "ok" and omdb_result:
                cur.execute("""
                    UPDATE movie_metadata SET
                        rt_score = ?, metacritic = ?, mpaa_rating = ?,
                        plot = ?, awards = ?, box_office = ?,
                        omdb_fetched = 1
                    WHERE tconst = ?
                """, (
                    omdb_result["rt_score"], omdb_result["metacritic"],
                    omdb_result["mpaa_rating"], omdb_result["plot"],
                    omdb_result["awards"], omdb_result["box_office"],
                    tconst,
                ))
                omdb_fetched += 1
            elif omdb_status == "not_found":
                cur.execute("UPDATE movie_metadata SET omdb_fetched = 1 WHERE tconst = ?", (tconst,))
                omdb_not_found += 1
            elif omdb_status == "limit":
                log.warning("")
                log.warning("!! OMDb daily limit reached after %d calls !!", omdb_done + omdb_fetched)
                log.warning("!! Continuing TMDB-only. Re-run tomorrow for remaining OMDb. !!")
                log.warning("")
            elif omdb_status == "error":
                omdb_errors += 1

            uncommitted += 1

            # Batch commit
            if uncommitted >= COMMIT_EVERY:
                conn.commit()
                uncommitted = 0

            detail = "  |  ".join(parts)
            log.info("[%d/%d] %s — %s", processed, len(work), title, detail)

            # Progress summary every 200
            if processed % 200 == 0:
                elapsed = time.time() - start_time
                rate = processed / elapsed if elapsed > 0 else 0
                left = len(work) - processed
                eta = left / rate / 60 if rate > 0 else 0
                log.info(
                    "── PROGRESS: %d/%d (%.1f%%)  |  TMDB: %d ok / %d nf / %d err  |  OMDb: %d ok / %d nf / %d err  |  %.1f/sec  |  ETA %.0f min ──",
                    processed, len(work), 100 * processed / len(work),
                    tmdb_fetched, tmdb_not_found, tmdb_errors,
                    omdb_fetched, omdb_not_found, omdb_errors,
                    rate, eta,
                )

    # Final commit
    conn.commit()
    conn.close()

    elapsed = time.time() - start_time
    done_tmdb = tmdb_done + tmdb_fetched + tmdb_not_found
    done_omdb = omdb_done + omdb_fetched + omdb_not_found

    log.info("")
    log.info("=" * 70)
    log.info("  FINISHED in %.1f min (%.1f movies/sec)", elapsed / 60, processed / elapsed if elapsed else 0)
    log.info("  TMDB:  %s fetched  |  %s not found  |  %s errors  |  %s/%s total",
             f"{tmdb_fetched:,}", f"{tmdb_not_found:,}", f"{tmdb_errors:,}",
             f"{done_tmdb:,}", f"{total:,}")
    log.info("  OMDb:  %s fetched  |  %s not found  |  %s errors  |  %s/%s total",
             f"{omdb_fetched:,}", f"{omdb_not_found:,}", f"{omdb_errors:,}",
             f"{done_omdb:,}", f"{total:,}")
    if omdb_stopped:
        remaining = total - done_omdb - omdb_errors
        log.info("  OMDb daily limit hit — %s movies still need OMDb. Re-run tomorrow.", f"{remaining:,}")
    log.info("=" * 70)


if __name__ == "__main__":
    main()
