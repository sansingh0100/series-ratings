#!/usr/bin/env python3
"""
Create the my_movies materialized table in imdb.db.

Filters for non-adult movies with 1,000+ votes, adds indexes for fast search.
Similar to my_shows but for feature films.
"""

import os
import sqlite3
import time

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "imdb.db")


def main():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        print("Run load_db.py first to create the database.")
        return

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    cur = conn.cursor()

    # Drop if exists so this script is re-runnable
    print("Dropping existing my_movies table (if any)...")
    cur.execute("DROP TABLE IF EXISTS my_movies")
    conn.commit()

    print("Creating my_movies table...")
    start = time.time()

    cur.execute("""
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
          AND r.num_votes >= 1000
    """)
    conn.commit()

    row_count = cur.execute("SELECT COUNT(*) FROM my_movies").fetchone()[0]
    elapsed = time.time() - start
    print(f"  {row_count:,} movies in {elapsed:.1f}s")

    print("\nCreating indexes...")
    start = time.time()
    cur.executescript("""
        CREATE INDEX idx_mymovies_tconst ON my_movies(tconst);
        CREATE INDEX idx_mymovies_rating ON my_movies(average_rating DESC);
        CREATE INDEX idx_mymovies_votes ON my_movies(num_votes DESC);
        CREATE INDEX idx_mymovies_title ON my_movies(primary_title COLLATE NOCASE);
        CREATE INDEX idx_mymovies_year ON my_movies(start_year);
        CREATE INDEX idx_mymovies_genres ON my_movies(genres);
    """)
    conn.commit()
    elapsed = time.time() - start
    print(f"  Indexes created in {elapsed:.1f}s")

    # Stats
    print(f"\n{'=' * 60}")
    print(f" my_movies — {row_count:,} movies")
    print(f"{'=' * 60}")

    print("\nVote tiers:")
    for threshold in [1000, 5000, 10000, 25000, 50000, 100000]:
        count = cur.execute(
            "SELECT COUNT(*) FROM my_movies WHERE num_votes >= ?", (threshold,)
        ).fetchone()[0]
        print(f"  {threshold:>7,}+ votes: {count:>6,}")

    print("\nRating distribution:")
    for bucket in range(10, 0, -1):
        low = bucket
        high = bucket + 1
        count = cur.execute(
            "SELECT COUNT(*) FROM my_movies WHERE average_rating >= ? AND average_rating < ?",
            (low, high),
        ).fetchone()[0]
        if count > 0:
            print(f"  {low}-{high}: {count:>6,}")

    print("\nYear range:")
    row = cur.execute(
        "SELECT MIN(start_year), MAX(start_year) FROM my_movies WHERE start_year IS NOT NULL"
    ).fetchone()
    print(f"  {row[0]} - {row[1]}")

    print("\nTop genres:")
    rows = cur.execute("""
        SELECT genres, COUNT(*) as cnt
        FROM my_movies
        WHERE genres IS NOT NULL
        GROUP BY genres
        ORDER BY cnt DESC
        LIMIT 15
    """).fetchall()
    for genre, cnt in rows:
        print(f"  {genre:<35} {cnt:>5,}")

    print(f"\nTop 10 movies by votes:")
    rows = cur.execute("""
        SELECT primary_title, start_year, average_rating, num_votes, genres
        FROM my_movies
        ORDER BY num_votes DESC
        LIMIT 10
    """).fetchall()
    for title, year, rating, votes, genres in rows:
        print(f"  {title} ({year}) — {rating}/10  ({votes:,} votes)  [{genres}]")

    print(f"\nTop 10 movies by rating (10K+ votes):")
    rows = cur.execute("""
        SELECT primary_title, start_year, average_rating, num_votes, genres
        FROM my_movies
        WHERE num_votes >= 10000
        ORDER BY average_rating DESC
        LIMIT 10
    """).fetchall()
    for title, year, rating, votes, genres in rows:
        print(f"  {title} ({year}) — {rating}/10  ({votes:,} votes)  [{genres}]")

    conn.close()
    print(f"\nDone!")


if __name__ == "__main__":
    main()
