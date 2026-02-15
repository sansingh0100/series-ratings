#!/usr/bin/env python3
"""
IMDb TV Show Search Tool

Search and filter TV shows from the local IMDb database.

Usage:
    python search.py                          # Interactive mode
    python search.py --genre Drama            # Filter by genre
    python search.py --min-rating 8.5         # Minimum rating
    python search.py --min-votes 10000        # Minimum vote count
    python search.py --year-from 2020         # Shows starting from 2020
    python search.py --title "breaking"       # Search by title
    python search.py --actor "Bryan Cranston" # Search by actor
    python search.py --limit 25              # Number of results
    python search.py --sort votes            # Sort by: rating, votes, year, title
    python search.py --type tvMiniSeries     # Filter: tvSeries, tvMiniSeries

Combine filters:
    python search.py --genre Sci-Fi --min-rating 8.0 --year-from 2015 --min-votes 5000
"""

import argparse
import os
import sqlite3
import sys
import textwrap

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "imdb.db")


def get_db():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        print("Run load_db.py first to create the database.")
        sys.exit(1)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def list_genres(conn):
    """Show all available genres with counts."""
    cur = conn.execute("""
        SELECT genres, COUNT(*) as cnt
        FROM tv_shows
        WHERE genres IS NOT NULL
        GROUP BY genres
        ORDER BY cnt DESC
        LIMIT 50
    """)
    genre_counts = {}
    for row in cur.fetchall():
        for g in row["genres"].split(","):
            g = g.strip()
            if g:
                genre_counts[g] = genre_counts.get(g, 0) + row["cnt"]

    print("\nAvailable genres (with TV show counts):")
    print("-" * 40)
    for genre, count in sorted(genre_counts.items(), key=lambda x: -x[1]):
        print(f"  {genre:<20} {count:>6,}")


def search_shows(conn, args):
    """Search TV shows with filters."""
    conditions = []
    params = []

    # Base query - use tv_shows view (already filtered for English + rated)
    base = "SELECT * FROM tv_shows WHERE 1=1"

    if args.genre:
        conditions.append("genres LIKE ?")
        params.append(f"%{args.genre}%")

    if args.min_rating:
        conditions.append("average_rating >= ?")
        params.append(args.min_rating)

    if args.max_rating:
        conditions.append("average_rating <= ?")
        params.append(args.max_rating)

    if args.min_votes:
        conditions.append("num_votes >= ?")
        params.append(args.min_votes)

    if args.year_from:
        conditions.append("start_year >= ?")
        params.append(args.year_from)

    if args.year_to:
        conditions.append("start_year <= ?")
        params.append(args.year_to)

    if args.title:
        conditions.append("primary_title LIKE ?")
        params.append(f"%{args.title}%")

    if args.type:
        conditions.append("title_type = ?")
        params.append(args.type)

    if args.ongoing:
        conditions.append("end_year IS NULL")

    if args.ended:
        conditions.append("end_year IS NOT NULL")

    where = " AND ".join(conditions)
    if where:
        base += " AND " + where

    sort_map = {
        "rating": "average_rating DESC, num_votes DESC",
        "votes": "num_votes DESC, average_rating DESC",
        "year": "start_year DESC, average_rating DESC",
        "title": "primary_title ASC",
        "new": "start_year DESC, num_votes DESC",
    }
    order = sort_map.get(args.sort, "average_rating DESC, num_votes DESC")
    base += f" ORDER BY {order}"

    limit = args.limit or 20
    base += f" LIMIT {limit}"

    cur = conn.execute(base, params)
    results = cur.fetchall()

    if not results:
        print("\nNo shows found matching your criteria.")
        return

    print(f"\n{'=' * 90}")
    print(f" Found {len(results)} TV show(s) (showing up to {limit})")
    print(f"{'=' * 90}")

    for i, row in enumerate(results, 1):
        year_range = str(row["start_year"] or "?")
        if row["end_year"]:
            year_range += f"-{row['end_year']}"
        elif row["title_type"] == "tvSeries":
            year_range += "-"  # ongoing

        runtime = f"{row['runtime_minutes']}min" if row["runtime_minutes"] else ""
        votes = f"{row['num_votes']:,}" if row["num_votes"] else "?"
        rating = f"{row['average_rating']}" if row["average_rating"] else "?"
        genres = row["genres"] or ""
        show_type = "Mini" if row["title_type"] == "tvMiniSeries" else "Series"

        print(f"\n  {i:>3}. {row['primary_title']} ({year_range})")
        print(f"       Rating: {rating}/10  |  Votes: {votes}  |  {show_type}  |  {runtime}")
        print(f"       Genres: {genres}")
        print(f"       ID: {row['tconst']}")


def show_details(conn, tconst):
    """Show detailed info about a specific show."""
    cur = conn.execute("""
        SELECT t.*, r.average_rating, r.num_votes
        FROM titles t
        LEFT JOIN ratings r ON t.tconst = r.tconst
        WHERE t.tconst = ?
    """, (tconst,))
    show = cur.fetchone()

    if not show:
        print(f"Show {tconst} not found.")
        return

    print(f"\n{'=' * 70}")
    print(f"  {show['primary_title']}")
    if show["original_title"] != show["primary_title"]:
        print(f"  Original: {show['original_title']}")
    print(f"{'=' * 70}")

    year_range = str(show["start_year"] or "?")
    if show["end_year"]:
        year_range += f"-{show['end_year']}"
    elif show["title_type"] == "tvSeries":
        year_range += "-"

    print(f"  Year:    {year_range}")
    print(f"  Type:    {show['title_type']}")
    print(f"  Rating:  {show['average_rating']}/10 ({show['num_votes']:,} votes)")
    print(f"  Runtime: {show['runtime_minutes'] or '?'} min/episode")
    print(f"  Genres:  {show['genres'] or '?'}")

    # Episode count
    cur = conn.execute("""
        SELECT COUNT(*) as ep_count,
               COUNT(DISTINCT season_number) as seasons
        FROM episodes WHERE parent_tconst = ?
    """, (tconst,))
    ep = cur.fetchone()
    if ep["ep_count"] > 0:
        print(f"  Seasons: {ep['seasons']}  |  Episodes: {ep['ep_count']}")

    # Cast
    cur = conn.execute("""
        SELECT p.primary_name, pr.category, pr.characters
        FROM principals pr
        JOIN people p ON pr.nconst = p.nconst
        WHERE pr.tconst = ?
        ORDER BY pr.ordering
        LIMIT 15
    """, (tconst,))
    cast = cur.fetchall()
    if cast:
        print(f"\n  Cast & Crew:")
        for person in cast:
            role = person["category"]
            chars = person["characters"]
            if chars and chars != "\\N":
                # Parse the JSON-like array
                chars = chars.strip('[]"').replace('","', ", ")
                print(f"    {person['primary_name']:<30} {role:<12} ({chars})")
            else:
                print(f"    {person['primary_name']:<30} {role}")

    # Directors from crew table
    cur = conn.execute("SELECT directors FROM crew WHERE tconst = ?", (tconst,))
    crew_row = cur.fetchone()
    if crew_row and crew_row["directors"]:
        director_ids = crew_row["directors"].split(",")
        placeholders = ",".join("?" * len(director_ids))
        cur = conn.execute(
            f"SELECT primary_name FROM people WHERE nconst IN ({placeholders})",
            director_ids,
        )
        directors = [r["primary_name"] for r in cur.fetchall()]
        if directors:
            print(f"\n  Director(s): {', '.join(directors)}")


def find_by_actor(conn, actor_name, args):
    """Find TV shows featuring a specific actor."""
    conditions = ["pr.category IN ('actor', 'actress')"]
    params = [f"%{actor_name}%"]

    extra_where = ""
    if args.min_rating:
        extra_where += " AND r.average_rating >= ?"
        params.append(args.min_rating)
    if args.min_votes:
        extra_where += " AND r.num_votes >= ?"
        params.append(args.min_votes)
    if args.genre:
        extra_where += " AND t.genres LIKE ?"
        params.append(f"%{args.genre}%")

    query = f"""
        SELECT DISTINCT t.tconst, t.primary_title, t.start_year, t.end_year,
               t.runtime_minutes, t.genres, t.title_type,
               r.average_rating, r.num_votes,
               p.primary_name, pr.characters
        FROM people p
        JOIN principals pr ON p.nconst = pr.nconst
        JOIN titles t ON pr.tconst = t.tconst
        LEFT JOIN ratings r ON t.tconst = r.tconst
        WHERE p.primary_name LIKE ?
          AND {" AND ".join(conditions)}
          AND t.title_type IN ('tvSeries', 'tvMiniSeries')
          AND t.is_adult = 0
          {extra_where}
        ORDER BY r.average_rating DESC, r.num_votes DESC
        LIMIT {args.limit or 20}
    """

    cur = conn.execute(query, params)
    results = cur.fetchall()

    if not results:
        print(f"\nNo TV shows found for actor matching '{actor_name}'.")
        return

    print(f"\n{'=' * 90}")
    print(f" TV shows with actor matching '{actor_name}'")
    print(f"{'=' * 90}")

    for i, row in enumerate(results, 1):
        year_range = str(row["start_year"] or "?")
        if row["end_year"]:
            year_range += f"-{row['end_year']}"
        elif row["title_type"] == "tvSeries":
            year_range += "-"

        rating = f"{row['average_rating']}" if row["average_rating"] else "?"
        votes = f"{row['num_votes']:,}" if row["num_votes"] else "?"
        chars = row["characters"] or ""
        if chars:
            chars = chars.strip('[]"').replace('","', ", ")

        print(f"\n  {i:>3}. {row['primary_title']} ({year_range})")
        print(f"       Rating: {rating}/10  |  Votes: {votes}")
        print(f"       As: {row['primary_name']} - {chars}")
        print(f"       Genres: {row['genres'] or '?'}")


def similar_shows(conn, tconst, limit=10):
    """Find shows similar to a given show (by genre overlap and rating)."""
    cur = conn.execute("SELECT genres FROM titles WHERE tconst = ?", (tconst,))
    row = cur.fetchone()
    if not row or not row["genres"]:
        print("Show not found or has no genres.")
        return

    genres = row["genres"].split(",")
    # Find shows that share at least one genre
    genre_conditions = " OR ".join(["t.genres LIKE ?" for _ in genres])
    params = [f"%{g.strip()}%" for g in genres]
    params.append(tconst)

    query = f"""
        SELECT t.tconst, t.primary_title, t.start_year, t.end_year,
               t.runtime_minutes, t.genres, t.title_type,
               r.average_rating, r.num_votes
        FROM titles t
        JOIN ratings r ON t.tconst = r.tconst
        WHERE ({genre_conditions})
          AND t.tconst != ?
          AND t.title_type IN ('tvSeries', 'tvMiniSeries')
          AND t.is_adult = 0
          AND r.num_votes >= 5000
        ORDER BY r.average_rating DESC, r.num_votes DESC
        LIMIT {limit}
    """

    cur = conn.execute(query, params)
    results = cur.fetchall()

    if not results:
        print("No similar shows found.")
        return

    print(f"\n{'=' * 90}")
    print(f" Shows similar to {row['genres']} (genre match)")
    print(f"{'=' * 90}")

    for i, r in enumerate(results, 1):
        year_range = str(r["start_year"] or "?")
        if r["end_year"]:
            year_range += f"-{r['end_year']}"
        votes = f"{r['num_votes']:,}" if r["num_votes"] else "?"
        print(f"\n  {i:>3}. {r['primary_title']} ({year_range})")
        print(f"       Rating: {r['average_rating']}/10  |  Votes: {votes}")
        print(f"       Genres: {r['genres']}")


def interactive_mode(conn):
    """Interactive search mode."""
    print("\n" + "=" * 60)
    print("  IMDb TV Show Finder - Interactive Mode")
    print("=" * 60)
    print("""
  Commands:
    search [title]    - Search by title
    top [genre]       - Top rated shows (optional genre)
    popular [genre]   - Most popular shows (optional genre)
    new [genre]       - Newest highly rated shows
    actor [name]      - Find shows by actor
    detail [id]       - Show details (e.g., detail tt0903747)
    similar [id]      - Find similar shows
    genres            - List all genres
    help              - Show this help
    quit              - Exit
    """)

    while True:
        try:
            user_input = input("\nimdb> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if not user_input:
            continue

        parts = user_input.split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1] if len(parts) > 1 else ""

        if cmd in ("quit", "exit", "q"):
            print("Bye!")
            break

        elif cmd == "genres":
            list_genres(conn)

        elif cmd == "help":
            print("""
  Commands:
    search [title]    - Search by title
    top [genre]       - Top rated shows (optional genre filter)
    popular [genre]   - Most popular shows by votes
    new [genre]       - Newest highly rated shows
    actor [name]      - Find shows by actor
    detail [id]       - Full details (e.g., detail tt0903747)
    similar [id]      - Find similar shows
    genres            - List all genres
    quit              - Exit
            """)

        elif cmd == "search":
            a = argparse.Namespace(
                genre=None, min_rating=None, max_rating=None,
                min_votes=1000, year_from=None, year_to=None,
                title=arg, type=None, ongoing=False, ended=False,
                sort="rating", limit=20,
            )
            search_shows(conn, a)

        elif cmd == "top":
            a = argparse.Namespace(
                genre=arg or None, min_rating=8.0, max_rating=None,
                min_votes=5000, year_from=None, year_to=None,
                title=None, type=None, ongoing=False, ended=False,
                sort="rating", limit=25,
            )
            search_shows(conn, a)

        elif cmd == "popular":
            a = argparse.Namespace(
                genre=arg or None, min_rating=7.0, max_rating=None,
                min_votes=10000, year_from=None, year_to=None,
                title=None, type=None, ongoing=False, ended=False,
                sort="votes", limit=25,
            )
            search_shows(conn, a)

        elif cmd == "new":
            a = argparse.Namespace(
                genre=arg or None, min_rating=7.5, max_rating=None,
                min_votes=5000, year_from=2020, year_to=None,
                title=None, type=None, ongoing=False, ended=False,
                sort="new", limit=25,
            )
            search_shows(conn, a)

        elif cmd == "actor":
            if not arg:
                print("Usage: actor <name>")
                continue
            a = argparse.Namespace(
                genre=None, min_rating=None, min_votes=None, limit=20,
            )
            find_by_actor(conn, arg, a)

        elif cmd == "detail":
            if not arg:
                print("Usage: detail <tconst>  (e.g., detail tt0903747)")
                continue
            show_details(conn, arg)

        elif cmd == "similar":
            if not arg:
                print("Usage: similar <tconst>  (e.g., similar tt0903747)")
                continue
            similar_shows(conn, arg)

        else:
            # Default to title search
            a = argparse.Namespace(
                genre=None, min_rating=None, max_rating=None,
                min_votes=1000, year_from=None, year_to=None,
                title=user_input, type=None, ongoing=False, ended=False,
                sort="rating", limit=20,
            )
            search_shows(conn, a)


def main():
    parser = argparse.ArgumentParser(
        description="Search IMDb TV shows",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Examples:
              %(prog)s --genre Drama --min-rating 8.5 --min-votes 10000
              %(prog)s --title "breaking" --sort votes
              %(prog)s --actor "Bryan Cranston"
              %(prog)s --genre Sci-Fi --year-from 2020 --sort new
              %(prog)s --detail tt0903747
              %(prog)s --similar tt0903747
              %(prog)s                  (interactive mode)
        """),
    )
    parser.add_argument("--genre", "-g", help="Filter by genre (e.g., Drama, Comedy, Sci-Fi)")
    parser.add_argument("--min-rating", "-r", type=float, help="Minimum rating (1-10)")
    parser.add_argument("--max-rating", type=float, help="Maximum rating (1-10)")
    parser.add_argument("--min-votes", "-v", type=int, help="Minimum number of votes")
    parser.add_argument("--year-from", "-y", type=int, help="Start year (from)")
    parser.add_argument("--year-to", type=int, help="Start year (to)")
    parser.add_argument("--title", "-t", help="Search by title (partial match)")
    parser.add_argument("--actor", "-a", help="Search by actor name")
    parser.add_argument("--type", choices=["tvSeries", "tvMiniSeries"], help="Show type")
    parser.add_argument("--ongoing", action="store_true", help="Only ongoing shows")
    parser.add_argument("--ended", action="store_true", help="Only ended shows")
    parser.add_argument("--sort", "-s", choices=["rating", "votes", "year", "title", "new"],
                        default="rating", help="Sort order (default: rating)")
    parser.add_argument("--limit", "-l", type=int, default=20, help="Max results (default: 20)")
    parser.add_argument("--detail", "-d", help="Show details for a specific tconst")
    parser.add_argument("--similar", help="Find shows similar to tconst")
    parser.add_argument("--genres", action="store_true", help="List all genres")

    args = parser.parse_args()

    conn = get_db()

    # Handle specific commands
    if args.genres:
        list_genres(conn)
        return

    if args.detail:
        show_details(conn, args.detail)
        return

    if args.similar:
        similar_shows(conn, args.similar)
        return

    # If no filters specified, go interactive
    has_filters = any([
        args.genre, args.min_rating, args.max_rating, args.min_votes,
        args.year_from, args.year_to, args.title, args.actor, args.type,
        args.ongoing, args.ended,
    ])

    if not has_filters:
        interactive_mode(conn)
        return

    if args.actor:
        find_by_actor(conn, args.actor, args)
    else:
        search_shows(conn, args)

    conn.close()


if __name__ == "__main__":
    main()
