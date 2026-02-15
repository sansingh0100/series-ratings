# IMDb Database Guide

**Database:** `imdb.db` (SQLite, 22.64 GB)
**Source:** IMDb Non-Commercial Datasets (https://datasets.imdbws.com/)
**Total rows:** ~204 million across 7 tables
**Last loaded:** February 2026

---

## Tables Overview

| Table | Rows | Description |
|---|---|---|
| `titles` | 12,291,947 | Every movie, TV show, episode, short, video game, etc. |
| `ratings` | 1,635,266 | User ratings (only titles with 5+ votes) |
| `principals` | 97,772,247 | Cast and crew credits per title |
| `akas` | 55,108,683 | Alternative/localized titles by region |
| `people` | 15,085,440 | Actors, directors, writers, crew |
| `crew` | 12,289,955 | Directors and writers per title (comma-separated IDs) |
| `episodes` | 9,486,770 | TV episode-to-series mapping |

---

## Table: `titles`

Core table for all content. Each row is a unique title (movie, show, episode, etc.)

| Column | Type | Description | Nulls | Sample Values |
|---|---|---|---|---|
| `tconst` | TEXT PK | Unique IMDb title ID | never | `tt0903747`, `tt0111161` |
| `title_type` | TEXT | Content format | never | `movie`, `tvSeries`, `tvEpisode`, `short`, `tvMiniSeries`, `tvMovie`, `video`, `videoGame`, `tvSpecial`, `tvShort`, `tvPilot` |
| `primary_title` | TEXT | Display title (usually English) | rare | `Breaking Bad`, `The Shawshank Redemption` |
| `original_title` | TEXT | Original-language title | rare | `La casa de papel`, `Breaking Bad` |
| `is_adult` | INTEGER | 0 = no, 1 = adult content | never | `0`, `1` |
| `start_year` | INTEGER | Release year or series start year | 1,458,300 (~12%) | `2008`, `1999`, `2024` |
| `end_year` | INTEGER | Series end year (NULL if ongoing or movie) | most | `2013`, `2019` |
| `runtime_minutes` | INTEGER | Runtime in minutes (per episode for series) | 7,887,478 (~64%) | `48`, `142`, `22` |
| `genres` | TEXT | Comma-separated genres (up to 3) | 532,596 (~4%) | `Crime,Drama,Thriller`, `Comedy`, `Documentary,Family` |

### title_type distribution

| Type | Count | Description |
|---|---|---|
| `tvEpisode` | 9,486,770 | Individual TV episodes (77.2%) |
| `short` | 1,113,025 | Short films (9.1%) |
| `movie` | 737,970 | Feature films (6.0%) |
| `video` | 321,651 | Direct-to-video (2.6%) |
| `tvSeries` | 294,660 | TV series (2.4%) |
| `tvMovie` | 153,913 | Made-for-TV movies (1.3%) |
| `tvMiniSeries` | 68,260 | Limited/mini-series (0.6%) |
| `tvSpecial` | 57,033 | TV specials (0.5%) |
| `videoGame` | 47,762 | Video games (0.4%) |
| `tvShort` | 10,902 | TV shorts (0.1%) |
| `tvPilot` | 1 | Pilot episodes (<0.01%) |

### Top genre combinations

| Genres | Count |
|---|---|
| Drama | 1,364,616 |
| Comedy | 785,471 |
| Talk-Show | 766,014 |
| News | 705,165 |
| Documentary | 589,401 |
| Drama,Romance | 551,636 |
| Reality-TV | 389,309 |

### Year range

- Earliest: 1874
- Latest: 2115 (future releases)
- Average: 2007
- Peak production years: 2018-2024

---

## Table: `ratings`

User ratings for titles. Only includes titles with 5+ votes. Approximately 13% of all titles have ratings.

| Column | Type | Description | Nulls | Sample Values |
|---|---|---|---|---|
| `tconst` | TEXT PK | IMDb title ID (FK to titles) | never | `tt0903747` |
| `average_rating` | REAL | Weighted average rating (1.0 - 10.0) | never | `9.5`, `7.3`, `4.1` |
| `num_votes` | INTEGER | Total number of user votes | never | `2479440`, `1234`, `7` |

### Rating distribution

| Range | Count | Notes |
|---|---|---|
| 1.0-1.9 | 7,650 | Bottom of the barrel |
| 2.0-2.9 | 14,731 | Very bad |
| 3.0-3.9 | 35,732 | Bad |
| 4.0-4.9 | 81,466 | Below average |
| 5.0-5.9 | 189,086 | Average |
| 6.0-6.9 | 374,778 | Above average (most common) |
| 7.0-7.9 | 538,095 | Good (most common) |
| 8.0-8.9 | 310,445 | Very good |
| 9.0-9.9 | 76,096 | Exceptional |
| 10.0 | 7,187 | Perfect scores (mostly very few votes) |

### Vote count percentiles

| Percentile | Votes | Interpretation |
|---|---|---|
| p50 (median) | 27 | Half of rated titles have fewer than 27 votes |
| p75 | 103 | |
| p90 | 493 | |
| p95 | 1,387 | Top 5% have 1,387+ votes |
| p99 | 10,770 | Top 1% have 10,770+ votes |

Average: 1,039 votes. Max: 3,155,974 (The Shawshank Redemption).

---

## Table: `episodes`

Maps individual TV episodes to their parent series. One row per episode.

| Column | Type | Description | Nulls | Sample Values |
|---|---|---|---|---|
| `tconst` | TEXT PK | Episode's title ID (FK to titles) | never | `tt0959621` |
| `parent_tconst` | TEXT | Parent series title ID (FK to titles) | rare | `tt0903747` (Breaking Bad) |
| `season_number` | INTEGER | Season number | 1,950,828 (~21%) | `1`, `5`, `12` |
| `episode_number` | INTEGER | Episode number within season | 1,950,828 (~21%) | `1`, `13`, `24` |

### Notes
- Season/episode numbers are NULL for ~21% of episodes (specials, unnumbered)
- `season_number` ranges from 1 to 2024 (some data quality issues at the extremes)
- `episode_number` ranges from 0 to 91,334 (daily shows have very high episode counts)

### Sample (Breaking Bad)

```
tconst=tt0959621, parent=tt0903747, season=1, episode=1  (Pilot)
tconst=tt1054724, parent=tt0903747, season=1, episode=2
tconst=tt1054725, parent=tt0903747, season=1, episode=3
```

---

## Table: `people`

Every person in the IMDb database — actors, directors, writers, crew, etc.

| Column | Type | Description | Nulls | Sample Values |
|---|---|---|---|---|
| `nconst` | TEXT PK | Unique person ID | never | `nm0186505` (Bryan Cranston) |
| `primary_name` | TEXT | Primary credited name | rare | `Bryan Cranston`, `Jenna Ortega` |
| `birth_year` | INTEGER | Year of birth | 14,419,490 (~96%) | `1956`, `2002` |
| `death_year` | INTEGER | Year of death (NULL if alive) | most | `2009` |
| `primary_professions` | TEXT | Comma-separated professions (up to 3) | many | `actor,producer,writer` |
| `known_for_titles` | TEXT | Comma-separated tconsts of notable work | many | `tt0903747,tt0212671,tt3203606,tt1024648` |

### Top professions (from first 500K records)

| Profession | Count |
|---|---|
| actor | 180,572 |
| actress | 109,930 |
| writer | 66,278 |
| producer | 61,412 |
| miscellaneous | 60,314 |
| director | 46,799 |
| camera_department | 32,349 |
| art_department | 23,277 |
| production_department | 22,624 |
| soundtrack | 18,773 |
| sound_department | 17,435 |
| cinematographer | 16,082 |

### Notes
- 96% of people have no birth year recorded — only well-known figures have biographical data
- `primary_professions` lists up to 3 roles, comma-separated
- `known_for_titles` lists up to 4 title IDs the person is most known for
- There are duplicate names (e.g., multiple "Christopher Nolan" entries — only one is the famous director, identified by `nconst`)

---

## Table: `principals`

The main cast/crew relationship table. Links people to titles with their role. **This is the largest table (97.7M rows).**

| Column | Type | Description | Nulls | Sample Values |
|---|---|---|---|---|
| `tconst` | TEXT | Title ID (FK to titles) | never | `tt0903747` |
| `ordering` | INTEGER | Billing order (1 = top-billed) | never | `1`, `2`, `10` |
| `nconst` | TEXT | Person ID (FK to people) | never | `nm0186505` |
| `category` | TEXT | Role type | rare | `actor`, `actress`, `director`, `writer`, `producer`, `composer`, `editor`, `cinematographer`, `self` |
| `job` | TEXT | Specific job description | often | `created by`, `screenplay by`, `novel` |
| `characters` | TEXT | Character name(s) as JSON-like array | often | `["Walter White"]`, `["Jesse Pinkman"]` |

### Category distribution

| Category | Count | % |
|---|---|---|
| actor | 23,109,981 | 23.6% |
| actress | 17,470,912 | 17.9% |
| self | 14,643,393 | 15.0% |
| writer | 11,747,739 | 12.0% |
| director | 8,350,785 | 8.5% |
| producer | 7,285,194 | 7.5% |
| editor | 5,130,926 | 5.2% |
| cinematographer | 3,948,086 | 4.0% |
| composer | 3,153,732 | 3.2% |
| production_designer | 1,168,729 | 1.2% |
| casting_director | 1,130,093 | 1.2% |
| archive_footage | 619,758 | 0.6% |
| archive_sound | 12,919 | <0.1% |

### Notes
- Each title typically has 5-15 principal entries
- `ordering` starts at 1 and indicates billing position
- `characters` is a JSON-like array string: `["Walter White"]` or `["Character 1","Character 2"]`
- `self` category is common for talk shows, documentaries, reality TV
- Queries joining through this table are slow (~60s) due to 97M rows — consider filtering by category

---

## Table: `crew`

Directors and writers per title, stored as comma-separated `nconst` IDs. This is a denormalized companion to `principals`.

| Column | Type | Description | Nulls | Sample Values |
|---|---|---|---|---|
| `tconst` | TEXT | Title ID (FK to titles) | never | `tt0903747` |
| `directors` | TEXT | Comma-separated director nconsts | 5,404,258 (~44%) | `nm0533713,nm0002835,nm0319213` |
| `writers` | TEXT | Comma-separated writer nconsts | 6,012,328 (~49%) | `nm0319213,nm0332467,nm2297407` |

### Notes
- 6,885,697 titles have directors listed
- 6,277,627 titles have writers listed
- You need to split the comma-separated IDs and join with `people` to get names
- For most queries, `principals` is more useful since it has per-person rows

---

## Table: `akas`

Alternative and localized titles. Multiple rows per title (one per region/language variant).

| Column | Type | Description | Nulls | Sample Values |
|---|---|---|---|---|
| `tconst` | TEXT | Title ID (FK to titles) | never | `tt0903747` |
| `ordering` | INTEGER | Row number per title | never | `1`, `10`, `25` |
| `title` | TEXT | The localized title text | rare | `Breaking Bad`, `Во все тяжкие` |
| `region` | TEXT | ISO country code | 12,370,048 (~22%) | `US`, `GB`, `DE`, `JP`, `FR` |
| `language` | TEXT | ISO language code | 18,180,706 (~33%) | `en`, `ja`, `fr`, `de`, `es` |
| `types` | TEXT | Title type classification | many | `original`, `imdbDisplay`, `alternative`, `working`, `festival`, `dvd`, `tv`, `video` |
| `attributes` | TEXT | Additional attributes | most | `literal English title`, `informal title` |
| `is_original_title` | INTEGER | 1 if this is the original title | rare | `0`, `1` |

### Top regions

| Region | Count | Notes |
|---|---|---|
| DE (Germany) | 5,415,366 | Largest localized catalog |
| JP (Japan) | 5,394,371 | |
| FR (France) | 5,374,914 | |
| IN (India) | 5,332,080 | |
| ES (Spain) | 5,289,035 | |
| IT (Italy) | 5,262,096 | |
| PT (Portugal) | 5,169,993 | |
| US | 1,713,313 | English-speaking |
| GB | 549,941 | English-speaking |
| CA (Canada) | 314,855 | |
| AU (Australia) | 204,466 | |
| NULL | 12,370,048 | No region specified |

### Top languages (where populated)

| Language | Count |
|---|---|
| ja (Japanese) | 5,234,670 |
| fr (French) | 5,172,816 |
| hi (Hindi) | 5,137,748 |
| es (Spanish) | 5,115,393 |
| de (German) | 5,102,378 |
| it (Italian) | 5,099,933 |
| pt (Portuguese) | 5,099,763 |
| en (English) | 720,872 |

### Notes
- This table is used to determine language/region of a title (the `titles` table has no language field)
- Most titles have 5-10 AKA entries (one per region)
- The `language` field is NULL for 33% of rows — `region` is more reliable for filtering
- English content filter: `region IN ('US', 'GB', 'AU', 'CA', 'NZ', 'IE') OR language = 'en'`

---

## Views (Pre-built Queries)

### `tv_shows`
All English-language TV series and mini-series with ratings (non-adult). This is the main view for searching.
- **95,458 rows**
- Joins `titles` + `ratings`, filtered by English-speaking regions via `akas`
- Columns: `tconst`, `primary_title`, `original_title`, `start_year`, `end_year`, `runtime_minutes`, `genres`, `average_rating`, `num_votes`, `title_type`

### `top_tv_shows`
Same as `tv_shows` but with `num_votes >= 1000`. Sorted by rating descending.
- **12,118 rows**

### `popular_tv_shows`
Same as `tv_shows` but with `num_votes >= 10000`. Sorted by rating descending.
- **2,707 rows**

---

## Indexes

| Index | Table | Column(s) | Purpose |
|---|---|---|---|
| `idx_titles_type` | titles | title_type | Filter by content type |
| `idx_titles_type_year` | titles | title_type, start_year | Filter by type + year |
| `idx_titles_primary_title` | titles | primary_title (NOCASE) | Title search |
| `idx_titles_genres` | titles | genres | Genre filtering |
| `idx_ratings_score` | ratings | average_rating DESC | Sort by rating |
| `idx_ratings_votes` | ratings | num_votes DESC | Sort by popularity |
| `idx_episodes_parent` | episodes | parent_tconst | Find episodes of a series |
| `idx_principals_nconst` | principals | nconst | Find all credits for a person |
| `idx_principals_tconst` | principals | tconst | Find cast/crew for a title |
| `idx_principals_category` | principals | category | Filter by role type |
| `idx_people_name` | people | primary_name (NOCASE) | Name search |
| `idx_akas_tconst` | akas | tconst | Find AKAs for a title |
| `idx_akas_region` | akas | region | Filter by region |
| `idx_crew_tconst` | crew | tconst | Find crew for a title |

---

## Key Relationships

```
titles.tconst ──────┬──── ratings.tconst        (1:1, only rated titles)
                    ├──── episodes.parent_tconst (1:many, series->episodes)
                    ├──── principals.tconst      (1:many, title->cast/crew)
                    ├──── crew.tconst            (1:1, directors/writers)
                    └──── akas.tconst            (1:many, localized titles)

people.nconst ──────┬──── principals.nconst      (1:many, person->credits)

episodes.tconst ────┴──── titles.tconst          (1:1, episode is also a title)
```

---

## Common Query Patterns

### Find TV shows by genre + rating
```sql
SELECT * FROM tv_shows
WHERE genres LIKE '%Sci-Fi%' AND average_rating >= 8.0 AND num_votes >= 5000
ORDER BY average_rating DESC;
```

### Find shows by actor
```sql
SELECT t.primary_title, r.average_rating, r.num_votes, pr.characters
FROM people p
JOIN principals pr ON p.nconst = pr.nconst
JOIN titles t ON pr.tconst = t.tconst
LEFT JOIN ratings r ON t.tconst = r.tconst
WHERE p.primary_name = 'Bryan Cranston'
AND pr.category IN ('actor','actress')
AND t.title_type IN ('tvSeries','tvMiniSeries')
ORDER BY r.num_votes DESC;
```
**Note:** Actor queries are slow (~60s) because they scan the 97M-row principals table.

### Get episode list for a series
```sql
SELECT e.season_number, e.episode_number, t.primary_title, r.average_rating
FROM episodes e
JOIN titles t ON e.tconst = t.tconst
LEFT JOIN ratings r ON e.tconst = r.tconst
WHERE e.parent_tconst = 'tt0903747'
ORDER BY e.season_number, e.episode_number;
```

### Get full cast for a title
```sql
SELECT p.primary_name, pr.category, pr.characters
FROM principals pr
JOIN people p ON pr.nconst = p.nconst
WHERE pr.tconst = 'tt0903747'
ORDER BY pr.ordering;
```

---

## Performance Notes

| Query Type | Typical Speed | Notes |
|---|---|---|
| View-based filters (tv_shows) | 20-300ms | Fast — hits pre-filtered view |
| Title search (LIKE) | 150-250ms | Uses index on primary_title |
| Genre + rating combos | 50-200ms | |
| Aggregations (COUNT/GROUP BY on views) | 600-800ms | Full view scan |
| Episode lookups | <50ms | Indexed on parent_tconst |
| Cast for a specific title | <100ms | Indexed on principals.tconst |
| Actor filmography (people -> principals -> titles) | 60-85s | Slow — scans 97M row principals table |
| Cross-actor queries (shared cast) | 8-10s | Subquery into principals |
| Full table counts | 40-240ms | |
