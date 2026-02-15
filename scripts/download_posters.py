#!/usr/bin/env python3
"""Download TV show poster images from TMDB for all shows in my_shows.db."""

import json
import os
import sqlite3
import time
import urllib.request
import urllib.error

TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "")
if not TMDB_API_KEY:
    raise SystemExit("Set TMDB_API_KEY environment variable")
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "my_shows.db")
POSTERS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "posters")
MAPPING_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "poster_mapping.json")

FIND_URL = "https://api.themoviedb.org/3/find/{}?external_source=imdb_id&api_key=" + TMDB_API_KEY
IMAGE_URL = "https://image.tmdb.org/t/p/original{}"

# Rate limiting: ~30 req/sec to stay under TMDB's ~40/sec limit
MIN_INTERVAL = 1.0 / 30


def load_shows():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT tconst, primary_title FROM my_shows ORDER BY num_votes DESC").fetchall()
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
    tv = data.get("tv_results", [])
    if tv and tv[0].get("poster_path"):
        return tv[0]["poster_path"]
    return None


def download_image(poster_path, dest):
    url = IMAGE_URL.format(poster_path)
    urllib.request.urlretrieve(url, dest)


def main():
    os.makedirs(POSTERS_DIR, exist_ok=True)
    shows = load_shows()
    mapping = load_mapping()

    total = len(shows)
    already = 0
    downloaded = 0
    not_found = 0
    errors = 0

    # Count already done
    for tconst, _ in shows:
        dest = os.path.join(POSTERS_DIR, f"{tconst}.jpg")
        if os.path.exists(dest) and os.path.getsize(dest) > 0:
            already += 1

    print(f"Shows: {total}  |  Already downloaded: {already}  |  Remaining: {total - already}")
    print()

    last_api_call = 0

    for i, (tconst, title) in enumerate(shows, 1):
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
                    print(f"  [{i}/{total}] {title} — no poster found")
                    continue
                mapping[tconst] = poster_path

            # Step 2: Download the image
            download_image(poster_path, dest)
            downloaded += 1
            size_kb = os.path.getsize(dest) / 1024
            print(f"  [{i}/{total}] {title} — {size_kb:.0f} KB")

        except (urllib.error.HTTPError, urllib.error.URLError) as e:
            errors += 1
            print(f"  [{i}/{total}] {title} — ERROR: {e}")
            if hasattr(e, "code") and e.code == 429:
                print("  Rate limited! Waiting 5s...")
                time.sleep(5)
        except Exception as e:
            errors += 1
            print(f"  [{i}/{total}] {title} — ERROR: {e}")

        # Save mapping periodically
        if (downloaded + not_found + errors) % 100 == 0:
            save_mapping(mapping)

    save_mapping(mapping)

    print()
    print(f"{'=' * 50}")
    print(f"  Downloaded: {downloaded}")
    print(f"  Already had: {already}")
    print(f"  Not found: {not_found}")
    print(f"  Errors: {errors}")
    print(f"  Total coverage: {already + downloaded}/{total}")
    print(f"{'=' * 50}")


if __name__ == "__main__":
    main()
