#!/usr/bin/env python3
"""Benchmark various queries against the IMDb SQLite database."""

import sqlite3
import time
import os

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "imdb.db")

queries = [
    ("Top 10 TV shows (popular_tv_shows view)",
     "SELECT primary_title, average_rating, num_votes, genres FROM popular_tv_shows LIMIT 10"),

    ("Sci-Fi shows rated 8.5+ with 5000+ votes",
     """SELECT primary_title, start_year, average_rating, num_votes, genres
        FROM tv_shows WHERE genres LIKE '%Sci-Fi%' AND average_rating >= 8.5 AND num_votes >= 5000
        ORDER BY average_rating DESC LIMIT 10"""),

    ("Search title LIKE '%stranger%'",
     """SELECT primary_title, start_year, average_rating, num_votes
        FROM tv_shows WHERE primary_title LIKE '%stranger%' AND num_votes >= 1000
        ORDER BY num_votes DESC LIMIT 10"""),

    ("Shows started in 2024 sorted by votes",
     """SELECT primary_title, start_year, average_rating, num_votes, genres
        FROM tv_shows WHERE start_year = 2024 AND num_votes >= 5000
        ORDER BY num_votes DESC LIMIT 15"""),

    ("Comedy + Drama combo, 8.0+ rating, 10k+ votes",
     """SELECT primary_title, start_year, average_rating, num_votes
        FROM tv_shows WHERE genres LIKE '%Comedy%' AND genres LIKE '%Drama%'
        AND average_rating >= 8.0 AND num_votes >= 10000
        ORDER BY average_rating DESC LIMIT 10"""),

    ("Actor lookup: find shows with 'Jenna Ortega'",
     """SELECT t.primary_title, t.start_year, r.average_rating, r.num_votes, pr.characters
        FROM people p
        JOIN principals pr ON p.nconst = pr.nconst
        JOIN titles t ON pr.tconst = t.tconst
        LEFT JOIN ratings r ON t.tconst = r.tconst
        WHERE p.primary_name = 'Jenna Ortega'
        AND pr.category IN ('actor','actress')
        AND t.title_type IN ('tvSeries','tvMiniSeries')
        ORDER BY r.num_votes DESC LIMIT 10"""),

    ("Mini-series, 8.5+ rating, sorted by rating",
     """SELECT primary_title, start_year, average_rating, num_votes, genres
        FROM tv_shows WHERE title_type = 'tvMiniSeries' AND average_rating >= 8.5 AND num_votes >= 5000
        ORDER BY average_rating DESC LIMIT 10"""),

    ("Thriller shows from 2015-2023, 8.0+, 20k+ votes",
     """SELECT primary_title, start_year, average_rating, num_votes
        FROM tv_shows WHERE genres LIKE '%Thriller%'
        AND start_year BETWEEN 2015 AND 2023
        AND average_rating >= 8.0 AND num_votes >= 20000
        ORDER BY average_rating DESC LIMIT 10"""),

    ("Count all English TV shows by genre (aggregation)",
     """SELECT
          SUM(CASE WHEN genres LIKE '%Drama%' THEN 1 ELSE 0 END) as drama,
          SUM(CASE WHEN genres LIKE '%Comedy%' THEN 1 ELSE 0 END) as comedy,
          SUM(CASE WHEN genres LIKE '%Sci-Fi%' THEN 1 ELSE 0 END) as scifi,
          SUM(CASE WHEN genres LIKE '%Thriller%' THEN 1 ELSE 0 END) as thriller,
          SUM(CASE WHEN genres LIKE '%Horror%' THEN 1 ELSE 0 END) as horror,
          COUNT(*) as total
        FROM tv_shows"""),

    ("Cross-table: shows where 2+ Breaking Bad actors appeared",
     """SELECT t.primary_title, t.start_year, r.average_rating, r.num_votes, COUNT(*) as shared_actors
        FROM principals pr
        JOIN titles t ON pr.tconst = t.tconst
        LEFT JOIN ratings r ON t.tconst = r.tconst
        WHERE pr.nconst IN (
            SELECT nconst FROM principals WHERE tconst = 'tt0903747' AND category IN ('actor','actress')
        )
        AND t.title_type IN ('tvSeries','tvMiniSeries')
        AND t.tconst != 'tt0903747'
        AND pr.category IN ('actor','actress')
        GROUP BY t.tconst
        HAVING shared_actors >= 2
        ORDER BY r.average_rating DESC
        LIMIT 10"""),

    ("Full table count: titles",
     "SELECT COUNT(*) FROM titles"),

    ("Full table count: principals (97M rows)",
     "SELECT COUNT(*) FROM principals"),

    ("Ongoing shows with highest ratings (no end_year, 50k+ votes)",
     """SELECT primary_title, start_year, average_rating, num_votes, genres
        FROM tv_shows WHERE end_year IS NULL AND num_votes >= 50000
        ORDER BY average_rating DESC LIMIT 10"""),

    ("Episode count per top show (join + group by)",
     """SELECT t.primary_title, t.start_year, r.average_rating,
              COUNT(e.tconst) as episodes, COUNT(DISTINCT e.season_number) as seasons
        FROM titles t
        JOIN ratings r ON t.tconst = r.tconst
        JOIN episodes e ON t.tconst = e.parent_tconst
        WHERE t.title_type IN ('tvSeries','tvMiniSeries')
        AND r.num_votes >= 100000
        GROUP BY t.tconst
        ORDER BY r.average_rating DESC
        LIMIT 10"""),

    ("Ratings distribution: how many shows per rating bracket",
     """SELECT
          CAST(average_rating AS INTEGER) as rating_bucket,
          COUNT(*) as show_count
        FROM tv_shows
        GROUP BY rating_bucket
        ORDER BY rating_bucket DESC"""),

    ("Year-over-year: new English TV shows per year (2000-2025)",
     """SELECT start_year, COUNT(*) as shows
        FROM tv_shows
        WHERE start_year BETWEEN 2000 AND 2025
        GROUP BY start_year
        ORDER BY start_year"""),
]


def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    print(f"{'=' * 90}")
    print(f" IMDb Database Benchmark - {len(queries)} queries")
    print(f" Database size: {os.path.getsize(DB) / (1024**3):.2f} GB")
    print(f"{'=' * 90}")
    print()

    total = 0
    results_summary = []

    for i, (label, sql) in enumerate(queries, 1):
        start = time.perf_counter()
        cur = conn.execute(sql)
        rows = cur.fetchall()
        elapsed = time.perf_counter() - start
        total += elapsed
        ms = elapsed * 1000

        results_summary.append((label, ms, len(rows)))

        print(f"  {i:>2}. {label}")
        print(f"      {ms:>9.1f} ms  |  {len(rows)} row(s)")

        # Print first 3 rows as preview
        for row in rows[:3]:
            vals = [str(v)[:40] for v in tuple(row)]
            print(f"      -> {', '.join(vals[:5])}")
        if len(rows) > 3:
            print(f"      ... +{len(rows) - 3} more")
        print()

    print(f"{'=' * 90}")
    print(f" RESULTS SUMMARY")
    print(f"{'=' * 90}")
    print()
    print(f"  {'#':<4} {'Query':<55} {'Time':>10} {'Rows':>6}")
    print(f"  {'-'*4} {'-'*55} {'-'*10} {'-'*6}")
    for i, (label, ms, rows) in enumerate(results_summary, 1):
        short_label = label[:55]
        if ms >= 1000:
            time_str = f"{ms/1000:.2f} s"
        else:
            time_str = f"{ms:.1f} ms"
        print(f"  {i:<4} {short_label:<55} {time_str:>10} {rows:>6}")

    print()
    print(f"  Total:   {total*1000:.0f} ms ({total:.1f} s)")
    print(f"  Average: {(total/len(queries))*1000:.0f} ms per query")
    fast = sum(1 for _, ms, _ in results_summary if ms < 500)
    slow = sum(1 for _, ms, _ in results_summary if ms >= 1000)
    print(f"  Fast (<500ms): {fast}/{len(queries)}  |  Slow (>1s): {slow}/{len(queries)}")
    print(f"{'=' * 90}")

    conn.close()


if __name__ == "__main__":
    main()
