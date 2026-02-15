#!/usr/bin/env python3
"""
Load IMDb TSV datasets into a SQLite database, filtered for English-language content.
Optimized for TV show discovery and search.
"""

import csv
import gzip
import os
import sqlite3
import sys
import time

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
DB_PATH = os.path.join(os.path.dirname(__file__), "imdb.db")

csv.field_size_limit(sys.maxsize)


def timer(label):
    class Timer:
        def __enter__(self):
            self.start = time.time()
            print(f"  {label}...", flush=True)
            return self

        def __exit__(self, *args):
            elapsed = time.time() - self.start
            print(f"  {label} done in {elapsed:.1f}s", flush=True)

    return Timer()


def tsv_reader(filename):
    path = os.path.join(DATA_DIR, filename)
    with gzip.open(path, "rt", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        for row in reader:
            # Replace \N with None
            yield {k: (None if v == "\\N" else v) for k, v in row.items()}


def create_schema(cur):
    cur.executescript("""
        DROP TABLE IF EXISTS titles;
        DROP TABLE IF EXISTS ratings;
        DROP TABLE IF EXISTS episodes;
        DROP TABLE IF EXISTS people;
        DROP TABLE IF EXISTS principals;
        DROP TABLE IF EXISTS crew;
        DROP TABLE IF EXISTS akas;

        CREATE TABLE titles (
            tconst TEXT PRIMARY KEY,
            title_type TEXT NOT NULL,
            primary_title TEXT,
            original_title TEXT,
            is_adult INTEGER,
            start_year INTEGER,
            end_year INTEGER,
            runtime_minutes INTEGER,
            genres TEXT
        );

        CREATE TABLE ratings (
            tconst TEXT PRIMARY KEY,
            average_rating REAL,
            num_votes INTEGER
        );

        CREATE TABLE episodes (
            tconst TEXT PRIMARY KEY,
            parent_tconst TEXT,
            season_number INTEGER,
            episode_number INTEGER
        );

        CREATE TABLE people (
            nconst TEXT PRIMARY KEY,
            primary_name TEXT,
            birth_year INTEGER,
            death_year INTEGER,
            primary_professions TEXT,
            known_for_titles TEXT
        );

        CREATE TABLE principals (
            tconst TEXT,
            ordering INTEGER,
            nconst TEXT,
            category TEXT,
            job TEXT,
            characters TEXT,
            PRIMARY KEY (tconst, ordering)
        );

        CREATE TABLE crew (
            tconst TEXT,
            directors TEXT,
            writers TEXT
        );

        CREATE TABLE akas (
            tconst TEXT,
            ordering INTEGER,
            title TEXT,
            region TEXT,
            language TEXT,
            types TEXT,
            attributes TEXT,
            is_original_title INTEGER,
            PRIMARY KEY (tconst, ordering)
        );
    """)


def safe_int(val):
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def safe_float(val):
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def load_titles(cur):
    with timer("Loading title.basics"):
        batch = []
        count = 0
        for row in tsv_reader("title.basics.tsv.gz"):
            batch.append((
                row["tconst"],
                row["titleType"],
                row["primaryTitle"],
                row["originalTitle"],
                safe_int(row.get("isAdult")),
                safe_int(row.get("startYear")),
                safe_int(row.get("endYear")),
                safe_int(row.get("runtimeMinutes")),
                row.get("genres"),
            ))
            if len(batch) >= 50000:
                cur.executemany(
                    "INSERT OR IGNORE INTO titles VALUES (?,?,?,?,?,?,?,?,?)",
                    batch,
                )
                count += len(batch)
                batch.clear()
                print(f"    {count:,} titles...", end="\r", flush=True)
        if batch:
            cur.executemany(
                "INSERT OR IGNORE INTO titles VALUES (?,?,?,?,?,?,?,?,?)", batch
            )
            count += len(batch)
        print(f"    {count:,} titles loaded.     ")


def load_ratings(cur):
    with timer("Loading title.ratings"):
        batch = []
        count = 0
        for row in tsv_reader("title.ratings.tsv.gz"):
            batch.append((
                row["tconst"],
                safe_float(row.get("averageRating")),
                safe_int(row.get("numVotes")),
            ))
            if len(batch) >= 50000:
                cur.executemany(
                    "INSERT OR IGNORE INTO ratings VALUES (?,?,?)", batch
                )
                count += len(batch)
                batch.clear()
        if batch:
            cur.executemany(
                "INSERT OR IGNORE INTO ratings VALUES (?,?,?)", batch
            )
            count += len(batch)
        print(f"    {count:,} ratings loaded.")


def load_episodes(cur):
    with timer("Loading title.episode"):
        batch = []
        count = 0
        for row in tsv_reader("title.episode.tsv.gz"):
            batch.append((
                row["tconst"],
                row.get("parentTconst"),
                safe_int(row.get("seasonNumber")),
                safe_int(row.get("episodeNumber")),
            ))
            if len(batch) >= 50000:
                cur.executemany(
                    "INSERT OR IGNORE INTO episodes VALUES (?,?,?,?)", batch
                )
                count += len(batch)
                batch.clear()
                print(f"    {count:,} episodes...", end="\r", flush=True)
        if batch:
            cur.executemany(
                "INSERT OR IGNORE INTO episodes VALUES (?,?,?,?)", batch
            )
            count += len(batch)
        print(f"    {count:,} episodes loaded.     ")


def load_people(cur):
    with timer("Loading name.basics"):
        batch = []
        count = 0
        for row in tsv_reader("name.basics.tsv.gz"):
            batch.append((
                row["nconst"],
                row.get("primaryName"),
                safe_int(row.get("birthYear")),
                safe_int(row.get("deathYear")),
                row.get("primaryProfession"),
                row.get("knownForTitles"),
            ))
            if len(batch) >= 50000:
                cur.executemany(
                    "INSERT OR IGNORE INTO people VALUES (?,?,?,?,?,?)", batch
                )
                count += len(batch)
                batch.clear()
                print(f"    {count:,} people...", end="\r", flush=True)
        if batch:
            cur.executemany(
                "INSERT OR IGNORE INTO people VALUES (?,?,?,?,?,?)", batch
            )
            count += len(batch)
        print(f"    {count:,} people loaded.     ")


def load_principals(cur):
    with timer("Loading title.principals"):
        batch = []
        count = 0
        for row in tsv_reader("title.principals.tsv.gz"):
            batch.append((
                row["tconst"],
                safe_int(row.get("ordering")),
                row.get("nconst"),
                row.get("category"),
                row.get("job"),
                row.get("characters"),
            ))
            if len(batch) >= 50000:
                cur.executemany(
                    "INSERT OR IGNORE INTO principals VALUES (?,?,?,?,?,?)",
                    batch,
                )
                count += len(batch)
                batch.clear()
                print(f"    {count:,} principals...", end="\r", flush=True)
        if batch:
            cur.executemany(
                "INSERT OR IGNORE INTO principals VALUES (?,?,?,?,?,?)", batch
            )
            count += len(batch)
        print(f"    {count:,} principals loaded.     ")


def load_crew(cur):
    with timer("Loading title.crew"):
        batch = []
        count = 0
        for row in tsv_reader("title.crew.tsv.gz"):
            batch.append((
                row["tconst"],
                row.get("directors"),
                row.get("writers"),
            ))
            if len(batch) >= 50000:
                cur.executemany(
                    "INSERT OR IGNORE INTO crew VALUES (?,?,?)", batch
                )
                count += len(batch)
                batch.clear()
        if batch:
            cur.executemany(
                "INSERT OR IGNORE INTO crew VALUES (?,?,?)", batch
            )
            count += len(batch)
        print(f"    {count:,} crew records loaded.")


def load_akas(cur):
    with timer("Loading title.akas"):
        batch = []
        count = 0
        for row in tsv_reader("title.akas.tsv.gz"):
            batch.append((
                row.get("titleId"),
                safe_int(row.get("ordering")),
                row.get("title"),
                row.get("region"),
                row.get("language"),
                row.get("types"),
                row.get("attributes"),
                safe_int(row.get("isOriginalTitle")),
            ))
            if len(batch) >= 50000:
                cur.executemany(
                    "INSERT OR IGNORE INTO akas VALUES (?,?,?,?,?,?,?,?)", batch
                )
                count += len(batch)
                batch.clear()
                print(f"    {count:,} akas...", end="\r", flush=True)
        if batch:
            cur.executemany(
                "INSERT OR IGNORE INTO akas VALUES (?,?,?,?,?,?,?,?)", batch
            )
            count += len(batch)
        print(f"    {count:,} akas loaded.     ")


def create_indexes(cur):
    with timer("Creating indexes"):
        cur.executescript("""
            -- Core lookup indexes
            CREATE INDEX IF NOT EXISTS idx_titles_type ON titles(title_type);
            CREATE INDEX IF NOT EXISTS idx_titles_type_year ON titles(title_type, start_year);
            CREATE INDEX IF NOT EXISTS idx_titles_primary_title ON titles(primary_title COLLATE NOCASE);
            CREATE INDEX IF NOT EXISTS idx_titles_genres ON titles(genres);

            -- Ratings indexes
            CREATE INDEX IF NOT EXISTS idx_ratings_score ON ratings(average_rating DESC);
            CREATE INDEX IF NOT EXISTS idx_ratings_votes ON ratings(num_votes DESC);

            -- Episode indexes
            CREATE INDEX IF NOT EXISTS idx_episodes_parent ON episodes(parent_tconst);

            -- Principals indexes
            CREATE INDEX IF NOT EXISTS idx_principals_nconst ON principals(nconst);
            CREATE INDEX IF NOT EXISTS idx_principals_tconst ON principals(tconst);
            CREATE INDEX IF NOT EXISTS idx_principals_category ON principals(category);

            -- People indexes
            CREATE INDEX IF NOT EXISTS idx_people_name ON people(primary_name COLLATE NOCASE);

            -- AKAs indexes
            CREATE INDEX IF NOT EXISTS idx_akas_tconst ON akas(tconst);
            CREATE INDEX IF NOT EXISTS idx_akas_region ON akas(region);

            -- Crew index
            CREATE INDEX IF NOT EXISTS idx_crew_tconst ON crew(tconst);
        """)


def create_tv_views(cur):
    """Create views optimized for TV show discovery."""
    with timer("Creating TV show views"):
        cur.executescript("""
            -- View: All English-language TV series with ratings
            -- This is the main view for TV show discovery
            CREATE VIEW IF NOT EXISTS tv_shows AS
            SELECT DISTINCT
                t.tconst,
                t.primary_title,
                t.original_title,
                t.start_year,
                t.end_year,
                t.runtime_minutes,
                t.genres,
                r.average_rating,
                r.num_votes,
                t.title_type
            FROM titles t
            INNER JOIN ratings r ON t.tconst = r.tconst
            WHERE t.title_type IN ('tvSeries', 'tvMiniSeries')
              AND t.is_adult = 0
              AND EXISTS (
                  SELECT 1 FROM akas a
                  WHERE a.tconst = t.tconst
                    AND (a.region IN ('US', 'GB', 'AU', 'CA', 'NZ', 'IE')
                         OR a.language = 'en')
              );

            -- View: Top rated TV shows (1000+ votes)
            CREATE VIEW IF NOT EXISTS top_tv_shows AS
            SELECT *
            FROM tv_shows
            WHERE num_votes >= 1000
            ORDER BY average_rating DESC, num_votes DESC;

            -- View: Popular TV shows (10000+ votes)
            CREATE VIEW IF NOT EXISTS popular_tv_shows AS
            SELECT *
            FROM tv_shows
            WHERE num_votes >= 10000
            ORDER BY average_rating DESC, num_votes DESC;
        """)


def print_stats(cur):
    print("\n=== Database Stats ===")
    for table in ["titles", "ratings", "episodes", "people", "principals", "crew", "akas"]:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        count = cur.fetchone()[0]
        print(f"  {table}: {count:,} rows")

    print("\n=== TV Show Stats ===")
    cur.execute("SELECT COUNT(*) FROM tv_shows")
    print(f"  English TV shows with ratings: {cur.fetchone()[0]:,}")
    cur.execute("SELECT COUNT(*) FROM top_tv_shows")
    print(f"  With 1000+ votes: {cur.fetchone()[0]:,}")
    cur.execute("SELECT COUNT(*) FROM popular_tv_shows")
    print(f"  With 10000+ votes: {cur.fetchone()[0]:,}")

    print("\n=== Sample: Top 10 TV Shows ===")
    cur.execute("""
        SELECT primary_title, start_year, average_rating, num_votes, genres
        FROM popular_tv_shows
        LIMIT 10
    """)
    for row in cur.fetchall():
        print(f"  {row[0]} ({row[1]}) - {row[2]}/10 ({row[3]:,} votes) [{row[4]}]")


def main():
    # Check all files exist
    required_files = [
        "title.basics.tsv.gz",
        "title.ratings.tsv.gz",
        "title.episode.tsv.gz",
        "title.crew.tsv.gz",
        "title.principals.tsv.gz",
        "title.akas.tsv.gz",
        "name.basics.tsv.gz",
    ]
    missing = [f for f in required_files if not os.path.exists(os.path.join(DATA_DIR, f))]
    if missing:
        print(f"ERROR: Missing files in {DATA_DIR}:")
        for f in missing:
            print(f"  - {f}")
        sys.exit(1)

    # Remove existing DB
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print(f"Removed existing {DB_PATH}")

    print(f"Creating database at {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA cache_size=-2000000")  # 2GB cache
    conn.execute("PRAGMA temp_store=MEMORY")
    cur = conn.cursor()

    total_start = time.time()

    print("\n[1/9] Creating schema...")
    create_schema(cur)
    conn.commit()

    print("\n[2/9] Loading titles...")
    load_titles(cur)
    conn.commit()

    print("\n[3/9] Loading ratings...")
    load_ratings(cur)
    conn.commit()

    print("\n[4/9] Loading episodes...")
    load_episodes(cur)
    conn.commit()

    print("\n[5/9] Loading people...")
    load_people(cur)
    conn.commit()

    print("\n[6/9] Loading principals...")
    load_principals(cur)
    conn.commit()

    print("\n[7/9] Loading crew...")
    load_crew(cur)
    conn.commit()

    print("\n[8/9] Loading akas...")
    load_akas(cur)
    conn.commit()

    print("\n[9/9] Building indexes and views...")
    create_indexes(cur)
    create_tv_views(cur)
    conn.commit()

    print_stats(cur)

    conn.execute("PRAGMA synchronous=FULL")
    conn.close()

    total_elapsed = time.time() - total_start
    db_size = os.path.getsize(DB_PATH) / (1024 ** 3)
    print(f"\nTotal time: {total_elapsed:.0f}s")
    print(f"Database size: {db_size:.2f} GB")
    print("Done!")


if __name__ == "__main__":
    main()
