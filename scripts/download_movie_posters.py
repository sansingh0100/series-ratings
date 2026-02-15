#!/usr/bin/env python3
"""Download movie poster images from TMDB for all movies in my_movies table."""

import json
import logging
import os
import sqlite3
import sys
import time
import urllib.request
import urllib.error

TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "")
if not TMDB_API_KEY:
    raise SystemExit("Set TMDB_API_KEY environment variable")
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "imdb.db")
POSTERS_DIR = os.path.join(BASE_DIR, "movie_posters")
MAPPING_PATH = os.path.join(BASE_DIR, "movie_poster_mapping.json")
LOG_PATH = os.path.join(BASE_DIR, "movie_posters.log")

FIND_URL = "https://api.themoviedb.org/3/find/{}?external_source=imdb_id&api_key=" + TMDB_API_KEY
IMAGE_URL = "https://image.tmdb.org/t/p/original{}"

# Rate limiting: ~30 req/sec to stay under TMDB's ~40/sec limit
MIN_INTERVAL = 1.0 / 30


def setup_logging():
    """Log to both stdout and movie_posters.log."""
    log = logging.getLogger("posters")
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S")

    # File handler — the one you tail
    fh = logging.FileHandler(LOG_PATH, mode="w")
    fh.setFormatter(fmt)
    log.addHandler(fh)

    # Stdout
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    log.addHandler(sh)

    return log


def load_movies():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT tconst, primary_title FROM my_movies ORDER BY num_votes DESC"
    ).fetchall()
    conn.close()
    return rows


def load_mapping():
    if os.path.exists(MAPPING_PATH):
        with open(MAPPING_PATH, "r") as f:
            return json.load(f)
    return {}


def save_mapping(mapping):
    with open(MAPPING_PATH, "w") as f:
        json.dump(mapping, f, indent=2)


def fetch_poster_path(tconst):
    url = FIND_URL.format(tconst)
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode())
    movie = data.get("movie_results", [])
    if movie and movie[0].get("poster_path"):
        return movie[0]["poster_path"]
    return None


def download_image(poster_path, dest):
    url = IMAGE_URL.format(poster_path)
    urllib.request.urlretrieve(url, dest)


def main():
    log = setup_logging()

    if not os.path.exists(DB_PATH):
        log.error("Database not found at %s — run create_my_movies.py first.", DB_PATH)
        return

    os.makedirs(POSTERS_DIR, exist_ok=True)
    movies = load_movies()
    mapping = load_mapping()

    total = len(movies)
    already = 0
    downloaded = 0
    not_found = 0
    errors = 0

    # Count already done
    for tconst, _ in movies:
        dest = os.path.join(POSTERS_DIR, f"{tconst}.jpg")
        if os.path.exists(dest) and os.path.getsize(dest) > 0:
            already += 1

    remaining = total - already
    log.info("Movies: %s  |  Already: %s  |  Remaining: %s", f"{total:,}", f"{already:,}", f"{remaining:,}")
    log.info("Log file: %s", LOG_PATH)
    log.info("")

    last_api_call = 0
    batch_start = time.time()
    batch_count = 0

    for i, (tconst, title) in enumerate(movies, 1):
        dest = os.path.join(POSTERS_DIR, f"{tconst}.jpg")

        # Skip if already downloaded
        if os.path.exists(dest) and os.path.getsize(dest) > 0:
            continue

        # Skip if we already know there's no poster
        if mapping.get(tconst) == "NONE":
            not_found += 1
            continue

        # Rate limit
        elapsed = time.time() - last_api_call
        if elapsed < MIN_INTERVAL:
            time.sleep(MIN_INTERVAL - elapsed)

        try:
            # Step 1: Get poster path from TMDB
            poster_path = mapping.get(tconst)
            if not poster_path:
                poster_path = fetch_poster_path(tconst)
                last_api_call = time.time()

                if not poster_path:
                    mapping[tconst] = "NONE"
                    not_found += 1
                    log.info("[%d/%d] %s — no poster", i, total, title)
                    continue
                mapping[tconst] = poster_path

            # Step 2: Download the image
            download_image(poster_path, dest)
            downloaded += 1
            batch_count += 1
            size_kb = os.path.getsize(dest) / 1024
            log.info("[%d/%d] %s — %d KB", i, total, title, size_kb)

        except (urllib.error.HTTPError, urllib.error.URLError) as e:
            errors += 1
            log.warning("[%d/%d] %s — ERROR: %s", i, total, title, e)
            if hasattr(e, "code") and e.code == 429:
                log.warning("Rate limited! Waiting 5s...")
                time.sleep(5)
        except Exception as e:
            errors += 1
            log.warning("[%d/%d] %s — ERROR: %s", i, total, title, e)

        # Progress summary every 100 downloads
        if batch_count > 0 and batch_count % 100 == 0:
            elapsed_batch = time.time() - batch_start
            rate = batch_count / elapsed_batch if elapsed_batch > 0 else 0
            done = already + downloaded
            eta_sec = (remaining - downloaded - not_found - errors) / rate if rate > 0 else 0
            eta_min = eta_sec / 60
            log.info("── PROGRESS: %d/%d done (%.1f%%)  |  %.1f/sec  |  ETA %.0f min ──",
                     done, total, 100 * done / total, rate, eta_min)

        # Save mapping periodically
        if (downloaded + not_found + errors) % 100 == 0:
            save_mapping(mapping)

    save_mapping(mapping)

    total_time = time.time() - batch_start
    done = already + downloaded

    log.info("")
    log.info("=" * 55)
    log.info("  FINISHED in %.0f min", total_time / 60)
    log.info("  Downloaded:  %s", f"{downloaded:,}")
    log.info("  Already had: %s", f"{already:,}")
    log.info("  Not found:   %s", f"{not_found:,}")
    log.info("  Errors:      %s", f"{errors:,}")
    log.info("  Coverage:    %s/%s (%.1f%%)", f"{done:,}", f"{total:,}", 100 * done / total)
    log.info("=" * 55)


if __name__ == "__main__":
    main()
