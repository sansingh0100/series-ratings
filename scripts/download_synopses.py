#!/usr/bin/env python3
"""Download show and episode synopses from TMDB for all shows in my_shows."""

import json
import os
import sqlite3
import time
import urllib.request
import urllib.error

TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "")
if not TMDB_API_KEY:
    raise SystemExit("Set TMDB_API_KEY environment variable")
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "imdb.db")

FIND_URL = "https://api.themoviedb.org/3/find/{}?external_source=imdb_id&api_key=" + TMDB_API_KEY
SEASON_URL = "https://api.themoviedb.org/3/tv/{}/season/{}?api_key=" + TMDB_API_KEY

# Rate limiting: ~25 req/sec to stay safely under TMDB's ~40/sec limit
MIN_INTERVAL = 1.0 / 25


def create_tables(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS show_synopses (
            tconst TEXT PRIMARY KEY,
            tmdb_id INTEGER,
            overview TEXT
        );
        CREATE TABLE IF NOT EXISTS episode_synopses (
            parent_tconst TEXT,
            season_number INTEGER,
            episode_number INTEGER,
            overview TEXT,
            PRIMARY KEY (parent_tconst, season_number, episode_number)
        );
    """)
    conn.commit()


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "SeriesRatings/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode())


def get_shows(conn):
    """Get all shows with their season lists."""
    shows = conn.execute(
        "SELECT tconst, primary_title FROM my_shows ORDER BY num_votes DESC"
    ).fetchall()

    # Get seasons per show
    seasons = {}
    rows = conn.execute("""
        SELECT DISTINCT e.parent_tconst, e.season_number
        FROM episodes e
        JOIN my_shows m ON e.parent_tconst = m.tconst
        WHERE e.season_number IS NOT NULL AND e.season_number > 0
        ORDER BY e.parent_tconst, e.season_number
    """).fetchall()
    for r in rows:
        seasons.setdefault(r[0], []).append(r[1])

    return shows, seasons


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    create_tables(conn)

    shows, seasons_map = get_shows(conn)
    total = len(shows)

    # Check what's already done
    done_shows = set(
        r[0] for r in conn.execute("SELECT tconst FROM show_synopses").fetchall()
    )

    remaining = [(t, title) for t, title in shows if t not in done_shows]
    print(f"Shows: {total}  |  Already done: {len(done_shows)}  |  Remaining: {len(remaining)}")

    fetched = 0
    errors = 0
    episodes_saved = 0
    last_call = 0

    for i, (tconst, title) in enumerate(remaining, 1):
        # Rate limit
        elapsed = time.time() - last_call
        if elapsed < MIN_INTERVAL:
            time.sleep(MIN_INTERVAL - elapsed)

        # Step 1: Find TMDB ID + show overview
        try:
            data = fetch_json(FIND_URL.format(tconst))
            last_call = time.time()
        except (urllib.error.HTTPError, urllib.error.URLError) as e:
            if hasattr(e, "code") and e.code == 429:
                print(f"  Rate limited! Waiting 10s...")
                time.sleep(10)
                try:
                    data = fetch_json(FIND_URL.format(tconst))
                    last_call = time.time()
                except Exception:
                    errors += 1
                    continue
            else:
                errors += 1
                print(f"  [{i}/{len(remaining)}] {title} — ERROR find: {e}")
                continue
        except Exception as e:
            errors += 1
            print(f"  [{i}/{len(remaining)}] {title} — ERROR find: {e}")
            continue

        tv = data.get("tv_results", [])
        if not tv:
            # Save with no overview so we don't retry
            conn.execute(
                "INSERT OR REPLACE INTO show_synopses VALUES (?, NULL, NULL)",
                (tconst,),
            )
            continue

        tmdb_id = tv[0]["id"]
        overview = tv[0].get("overview", "")

        conn.execute(
            "INSERT OR REPLACE INTO show_synopses VALUES (?, ?, ?)",
            (tconst, tmdb_id, overview),
        )

        # Step 2: Fetch each season's episodes
        show_seasons = seasons_map.get(tconst, [])
        ep_count = 0

        for sn in show_seasons:
            elapsed = time.time() - last_call
            if elapsed < MIN_INTERVAL:
                time.sleep(MIN_INTERVAL - elapsed)

            try:
                sdata = fetch_json(SEASON_URL.format(tmdb_id, sn))
                last_call = time.time()
            except (urllib.error.HTTPError, urllib.error.URLError) as e:
                if hasattr(e, "code") and e.code == 429:
                    time.sleep(10)
                    try:
                        sdata = fetch_json(SEASON_URL.format(tmdb_id, sn))
                        last_call = time.time()
                    except Exception:
                        continue
                elif hasattr(e, "code") and e.code == 404:
                    continue  # Season not on TMDB
                else:
                    continue
            except Exception:
                continue

            for ep in sdata.get("episodes", []):
                ep_num = ep.get("episode_number")
                ep_overview = ep.get("overview", "")
                if ep_num is not None and ep_overview:
                    conn.execute(
                        "INSERT OR REPLACE INTO episode_synopses VALUES (?, ?, ?, ?)",
                        (tconst, sn, ep_num, ep_overview),
                    )
                    ep_count += 1

        episodes_saved += ep_count
        fetched += 1

        if fetched % 10 == 0:
            conn.commit()
            pct = (i / len(remaining)) * 100
            print(
                f"  [{i}/{len(remaining)}] ({pct:.1f}%) {title} — "
                f"{len(show_seasons)}S, {ep_count} eps | "
                f"Total: {fetched} shows, {episodes_saved} eps, {errors} errors",
                flush=True,
            )

    conn.commit()

    # Final stats
    show_count = conn.execute("SELECT COUNT(*) FROM show_synopses WHERE overview IS NOT NULL").fetchone()[0]
    ep_count = conn.execute("SELECT COUNT(*) FROM episode_synopses").fetchone()[0]
    conn.close()

    print(f"\n{'=' * 60}")
    print(f"  Shows with synopses: {show_count}")
    print(f"  Episode synopses: {ep_count}")
    print(f"  New this run: {fetched} shows, {episodes_saved} episodes")
    print(f"  Errors: {errors}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
