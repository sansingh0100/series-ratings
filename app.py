#!/usr/bin/env python3
"""SeriesGraph clone — Flask backend serving episode rating grids."""

import os
import sqlite3

from flask import Flask, jsonify, render_template, request, send_from_directory

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "imdb.db")
POSTERS_DIR = os.path.join(BASE_DIR, "posters")
MOVIE_POSTERS_DIR = os.path.join(BASE_DIR, "movie_posters")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ── Pages ──────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


# ── Static assets ──────────────────────────────────

@app.route("/posters/<path:filename>")
def poster(filename):
    return send_from_directory(POSTERS_DIR, filename)


@app.route("/movie_posters/<path:filename>")
def movie_poster(filename):
    return send_from_directory(MOVIE_POSTERS_DIR, filename)


# ── API ────────────────────────────────────────────

@app.route("/api/search")
def api_search():
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify([])
    conn = get_db()
    rows = conn.execute(
        """SELECT tconst, primary_title, start_year, end_year,
                  average_rating, num_votes, genres
           FROM my_shows
           WHERE primary_title LIKE ?
           ORDER BY num_votes DESC
           LIMIT 20""",
        (f"%{q}%",),
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/show/<tconst>")
def api_show(tconst):
    conn = get_db()

    show = conn.execute(
        "SELECT * FROM my_shows WHERE tconst = ?", (tconst,)
    ).fetchone()
    if not show:
        conn.close()
        return jsonify({"error": "not found"}), 404

    episodes = conn.execute(
        """SELECT e.tconst AS episode_tconst,
                  e.season_number, e.episode_number,
                  r.average_rating, r.num_votes,
                  t.primary_title AS episode_title
           FROM episodes e
           JOIN ratings r ON e.tconst = r.tconst
           JOIN titles t  ON e.tconst = t.tconst
           WHERE e.parent_tconst = ?
             AND e.season_number IS NOT NULL
             AND e.episode_number IS NOT NULL
           ORDER BY e.season_number, e.episode_number""",
        (tconst,),
    ).fetchall()

    # Synopsis data
    syn = conn.execute(
        "SELECT overview FROM show_synopses WHERE tconst = ?", (tconst,)
    ).fetchone()

    ep_syns = conn.execute(
        "SELECT season_number, episode_number, overview FROM episode_synopses WHERE parent_tconst = ?",
        (tconst,),
    ).fetchall()
    conn.close()

    grid = {}
    for ep in episodes:
        s = str(ep["season_number"])
        e = str(ep["episode_number"])
        if s not in grid:
            grid[s] = {}
        grid[s][e] = {
            "tconst": ep["episode_tconst"],
            "rating": ep["average_rating"],
            "votes": ep["num_votes"],
            "title": ep["episode_title"],
        }

    result = dict(show)
    result["episodes"] = grid
    result["has_poster"] = os.path.exists(
        os.path.join(POSTERS_DIR, f"{tconst}.jpg")
    )

    result["overview"] = (syn["overview"] if syn and syn["overview"] else None)

    ep_syn_map = {}
    for row in ep_syns:
        s = str(row["season_number"])
        e = str(row["episode_number"])
        if s not in ep_syn_map:
            ep_syn_map[s] = {}
        ep_syn_map[s][e] = row["overview"]
    result["synopses"] = ep_syn_map

    return jsonify(result)


@app.route("/api/random")
def api_random():
    conn = get_db()
    show = conn.execute(
        """SELECT tconst FROM my_shows
           WHERE num_votes >= 10000
           ORDER BY RANDOM() LIMIT 1"""
    ).fetchone()
    conn.close()
    return jsonify({"tconst": show["tconst"]})


# ── Movies API ────────────────────────────────────

@app.route("/api/movies/search")
def api_movies_search():
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify([])
    conn = get_db()
    rows = conn.execute(
        """SELECT tconst, primary_title, start_year,
                  average_rating, num_votes, genres, runtime_minutes
           FROM my_movies
           WHERE primary_title LIKE ?
           ORDER BY num_votes DESC
           LIMIT 20""",
        (f"%{q}%",),
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/movie/<tconst>")
def api_movie(tconst):
    conn = get_db()

    movie = conn.execute(
        "SELECT * FROM my_movies WHERE tconst = ?", (tconst,)
    ).fetchone()
    if not movie:
        conn.close()
        return jsonify({"error": "not found"}), 404

    result = dict(movie)

    # Director(s)
    crew_row = conn.execute(
        "SELECT directors FROM crew WHERE tconst = ?", (tconst,)
    ).fetchone()
    directors = []
    if crew_row and crew_row["directors"]:
        director_ids = crew_row["directors"].split(",")
        placeholders = ",".join("?" * len(director_ids))
        rows = conn.execute(
            f"SELECT primary_name FROM people WHERE nconst IN ({placeholders})",
            director_ids,
        ).fetchall()
        directors = [r["primary_name"] for r in rows]
    result["directors"] = directors

    # Top cast (actors/actresses, top 10)
    cast = conn.execute(
        """SELECT p.primary_name, pr.category, pr.characters
           FROM principals pr
           JOIN people p ON pr.nconst = p.nconst
           WHERE pr.tconst = ?
             AND pr.category IN ('actor', 'actress')
           ORDER BY pr.ordering
           LIMIT 10""",
        (tconst,),
    ).fetchall()
    result["cast"] = [
        {
            "name": c["primary_name"],
            "character": (c["characters"] or "").strip('[]"').replace('","', ", "),
        }
        for c in cast
    ]

    conn.close()

    result["has_poster"] = os.path.exists(
        os.path.join(MOVIE_POSTERS_DIR, f"{tconst}.jpg")
    )
    return jsonify(result)


@app.route("/api/movies/random")
def api_movies_random():
    conn = get_db()
    movie = conn.execute(
        """SELECT tconst FROM my_movies
           WHERE num_votes >= 10000
           ORDER BY RANDOM() LIMIT 1"""
    ).fetchone()
    conn.close()
    return jsonify({"tconst": movie["tconst"]})


if __name__ == "__main__":
    app.run(debug=True, port=8080)
