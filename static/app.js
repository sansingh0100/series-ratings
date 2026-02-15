/* ── SeriesGraph Clone — Frontend ─────────────────── */

const searchInput   = document.getElementById("search-input");
const searchResults = document.getElementById("search-results");
const showContent   = document.getElementById("show-content");
const loadingState  = document.getElementById("loading-state");
const tooltip       = document.getElementById("tooltip");
const invertToggle  = document.getElementById("invert-toggle");

let currentShow = null;
let debounceTimer = null;

/* ── Search ──────────────────────────────────────── */

searchInput.addEventListener("input", () => {
  clearTimeout(debounceTimer);
  const q = searchInput.value.trim();
  if (q.length < 2) {
    searchResults.classList.add("hidden");
    return;
  }
  debounceTimer = setTimeout(() => doSearch(q), 200);
});

searchInput.addEventListener("focus", () => {
  if (searchResults.children.length > 0) {
    searchResults.classList.remove("hidden");
  }
});

document.addEventListener("click", (e) => {
  if (!e.target.closest(".search-container")) {
    searchResults.classList.add("hidden");
  }
});

searchInput.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    searchResults.classList.add("hidden");
    searchInput.blur();
  }
  // Arrow navigation
  const items = searchResults.querySelectorAll(".search-result-item");
  const active = searchResults.querySelector(".search-result-item.active");
  if (e.key === "ArrowDown") {
    e.preventDefault();
    if (!active) {
      items[0]?.classList.add("active");
    } else {
      const idx = [...items].indexOf(active);
      active.classList.remove("active");
      items[Math.min(idx + 1, items.length - 1)]?.classList.add("active");
    }
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    if (active) {
      const idx = [...items].indexOf(active);
      active.classList.remove("active");
      items[Math.max(idx - 1, 0)]?.classList.add("active");
    }
  } else if (e.key === "Enter") {
    e.preventDefault();
    const sel = active || items[0];
    if (sel) sel.click();
  }
});

async function doSearch(q) {
  const resp = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
  const data = await resp.json();
  renderSearchResults(data);
}

function renderSearchResults(results) {
  searchResults.innerHTML = "";
  if (results.length === 0) {
    searchResults.classList.add("hidden");
    return;
  }
  results.forEach((r) => {
    const item = document.createElement("div");
    item.className = "search-result-item";
    item.onclick = () => {
      searchResults.classList.add("hidden");
      searchInput.value = "";
      loadShow(r.tconst);
    };

    const year = r.start_year || "?";
    const votes = formatVotes(r.num_votes);

    item.innerHTML = `
      <img class="search-result-poster" src="/posters/${r.tconst}.jpg"
           onerror="this.style.display='none'" alt="">
      <div class="search-result-info">
        <div class="search-result-title">${escHtml(r.primary_title)}</div>
        <div class="search-result-meta">${year} &middot; ${votes} votes</div>
      </div>
      <div class="search-result-rating">${r.average_rating?.toFixed(1) || "—"}</div>
    `;
    searchResults.appendChild(item);
  });
  searchResults.classList.remove("hidden");
}

/* ── Load show ───────────────────────────────────── */

async function loadShow(tconst) {
  loadingState.classList.remove("hidden");
  showContent.innerHTML = "";

  const resp = await fetch(`/api/show/${tconst}`);
  const data = await resp.json();
  currentShow = data;

  // Update URL hash
  history.pushState(null, "", `#${tconst}`);

  renderShow(data);
  loadingState.classList.add("hidden");
}

async function loadRandom() {
  const resp = await fetch("/api/random");
  const data = await resp.json();
  loadShow(data.tconst);
}

/* ── Render show ─────────────────────────────────── */

function renderShow(show) {
  const tmpl = document.getElementById("show-template");
  const page = tmpl.content.cloneNode(true).querySelector(".show-page");

  // Poster
  const img = page.querySelector(".poster-img");
  if (show.has_poster) {
    img.src = `/posters/${show.tconst}.jpg`;
    img.alt = show.primary_title;
  } else {
    img.classList.add("no-poster");
  }

  // Info
  page.querySelector(".rating-value").textContent = show.average_rating?.toFixed(1) || "—";
  page.querySelector(".vote-count").textContent = `(${formatVotes(show.num_votes)})`;
  const titleEl = page.querySelector(".show-title");
  titleEl.href = `https://www.imdb.com/title/${show.tconst}/`;
  titleEl.textContent = show.primary_title;

  const endYear = show.end_year || "now";
  page.querySelector(".show-years").textContent = `${show.start_year || "?"} - ${endYear}`;
  page.querySelector(".show-genres").textContent = (show.genres || "").replace(/,/g, " \u00B7 ");

  // Overview
  if (show.overview) {
    page.querySelector(".show-overview").textContent = show.overview;
  }

  // Tags
  const tags = page.querySelector(".show-tags");
  if (show.is_anime) {
    const t = document.createElement("span");
    t.className = "tag tag-anime";
    t.textContent = "Anime";
    tags.appendChild(t);
  }
  if (show.is_kdrama) {
    const t = document.createElement("span");
    t.className = "tag tag-kdrama";
    t.textContent = "K-Drama";
    tags.appendChild(t);
  }
  if (show.title_type === "tvMiniSeries") {
    const t = document.createElement("span");
    t.className = "tag tag-mini";
    t.textContent = "Mini-Series";
    tags.appendChild(t);
  }

  // Grid
  const table = page.querySelector(".rating-grid");
  renderGrid(table, show.episodes, invertToggle.checked);

  showContent.appendChild(page);
}

/* ── Render grid ─────────────────────────────────── */

function renderGrid(table, episodes, inverted) {
  table.innerHTML = "";
  if (!episodes || Object.keys(episodes).length === 0) {
    table.innerHTML = "<tr><td style='padding:20px;color:var(--text-muted)'>No episode data available</td></tr>";
    return;
  }

  // Get all seasons and episodes, sorted numerically
  const seasons = Object.keys(episodes)
    .map(Number)
    .filter((s) => s > 0)
    .sort((a, b) => a - b);

  let maxEp = 0;
  seasons.forEach((s) => {
    const eps = Object.keys(episodes[String(s)]).map(Number);
    maxEp = Math.max(maxEp, ...eps);
  });

  const epNums = [];
  for (let i = 1; i <= maxEp; i++) epNums.push(i);

  if (!inverted) {
    // Default: seasons = columns, episodes = rows
    const thead = document.createElement("thead");
    const headerRow = document.createElement("tr");
    headerRow.appendChild(el("th", ""));
    seasons.forEach((s) => headerRow.appendChild(el("th", `S${s}`)));
    thead.appendChild(headerRow);
    table.appendChild(thead);

    const tbody = document.createElement("tbody");
    epNums.forEach((ep) => {
      const row = document.createElement("tr");
      row.appendChild(el("th", `E${ep}`));
      seasons.forEach((s) => {
        const cell = episodes[String(s)]?.[String(ep)];
        row.appendChild(ratingCell(cell, s, ep));
      });
      tbody.appendChild(row);
    });
    table.appendChild(tbody);

    // Averages footer — per season
    const tfoot = document.createElement("tfoot");
    const avgRow = document.createElement("tr");
    avgRow.appendChild(el("th", "AVG."));
    seasons.forEach((s) => {
      avgRow.appendChild(avgCell(seasonAvg(episodes, s)));
    });
    tfoot.appendChild(avgRow);
    table.appendChild(tfoot);
  } else {
    // Inverted: episodes = columns, seasons = rows
    const thead = document.createElement("thead");
    const headerRow = document.createElement("tr");
    headerRow.appendChild(el("th", ""));
    epNums.forEach((ep) => headerRow.appendChild(el("th", `E${ep}`)));
    thead.appendChild(headerRow);
    table.appendChild(thead);

    const tbody = document.createElement("tbody");
    seasons.forEach((s) => {
      const row = document.createElement("tr");
      row.appendChild(el("th", `S${s}`));
      epNums.forEach((ep) => {
        const cell = episodes[String(s)]?.[String(ep)];
        row.appendChild(ratingCell(cell, s, ep));
      });
      tbody.appendChild(row);
    });
    table.appendChild(tbody);

    // When inverted, add AVG as an extra column header + cells per season row
    // Add AVG to header
    const avgHeader = el("th", "AVG.");
    headerRow.appendChild(avgHeader);

    // Add avg cell to each season row
    const rows = tbody.querySelectorAll("tr");
    rows.forEach((row, i) => {
      const s = seasons[i];
      row.appendChild(avgCell(seasonAvg(episodes, s)));
    });
  }
}

function ratingCell(data, season, episode) {
  const td = document.createElement("td");
  if (!data) {
    td.className = "empty";
    return td;
  }

  const r = data.rating;
  td.textContent = r.toFixed(1);
  td.className = ratingClass(r);
  td.style.cursor = "pointer";

  // Click to open IMDb page
  td.addEventListener("click", () => {
    if (data.tconst) {
      window.open(`https://www.imdb.com/title/${data.tconst}/`, "_blank");
    }
  });

  // Tooltip events
  td.addEventListener("mouseenter", (e) => {
    const synText = currentShow?.synopses?.[String(season)]?.[String(episode)];
    const synHtml = synText ? `<div class="tooltip-synopsis">${escHtml(synText)}</div>` : "";
    tooltip.innerHTML = `
      <div class="tooltip-title">S${season}E${episode}: ${escHtml(data.title || "")}</div>
      <div class="tooltip-meta">${r.toFixed(1)}/10 &middot; ${formatVotes(data.votes)} votes</div>
      ${synHtml}
    `;
    tooltip.classList.remove("hidden");
    positionTooltip(e);
  });
  td.addEventListener("mousemove", positionTooltip);
  td.addEventListener("mouseleave", () => tooltip.classList.add("hidden"));

  return td;
}

function positionTooltip(e) {
  const pad = 12;
  let x = e.clientX + pad;
  let y = e.clientY + pad;
  // Keep on screen
  const rect = tooltip.getBoundingClientRect();
  if (x + rect.width > window.innerWidth) x = e.clientX - rect.width - pad;
  if (y + rect.height > window.innerHeight) y = e.clientY - rect.height - pad;
  tooltip.style.left = x + "px";
  tooltip.style.top = y + "px";
}

function seasonAvg(episodes, season) {
  const eps = episodes[String(season)];
  if (!eps) return null;
  const ratings = Object.values(eps).map((e) => e.rating).filter((r) => r != null);
  if (ratings.length === 0) return null;
  return ratings.reduce((a, b) => a + b, 0) / ratings.length;
}

function avgCell(avg) {
  const td = document.createElement("td");
  if (avg == null) {
    td.className = "empty";
    td.style.border = "none";
    td.style.background = "transparent";
    return td;
  }
  td.innerHTML = `
    <div class="avg-cell">
      <span class="avg-value">${avg.toFixed(1)}</span>
      <span class="avg-bar ${ratingClass(avg)}"></span>
    </div>
  `;
  return td;
}

function ratingClass(r) {
  if (r >= 9.5) return "cinema";
  if (r >= 9.0) return "awesome";
  if (r >= 8.0) return "great";
  if (r >= 7.0) return "good";
  if (r >= 6.0) return "regular";
  if (r >= 5.0) return "bad";
  return "garbage";
}

/* ── Settings ────────────────────────────────────── */

function toggleSettings() {
  document.getElementById("settings-dropdown").classList.toggle("hidden");
}

// Close settings when clicking outside
document.addEventListener("click", (e) => {
  if (!e.target.closest(".settings-wrap")) {
    document.getElementById("settings-dropdown").classList.add("hidden");
  }
});

/* ── Theme ───────────────────────────────────────── */

function toggleTheme() {
  const html = document.documentElement;
  const current = html.getAttribute("data-theme");
  const next = current === "dark" ? "light" : "dark";
  html.setAttribute("data-theme", next);
  localStorage.setItem("theme", next);
}

// Restore theme
const saved = localStorage.getItem("theme");
if (saved) document.documentElement.setAttribute("data-theme", saved);

// Invert toggle — re-render grid when changed
invertToggle.addEventListener("change", () => {
  if (!currentShow) return;
  const table = showContent.querySelector(".rating-grid");
  if (table) renderGrid(table, currentShow.episodes, invertToggle.checked);
});

/* ── Hash routing ────────────────────────────────── */

window.addEventListener("hashchange", () => {
  const hash = location.hash.replace("#", "");
  if (hash && hash.startsWith("tt")) {
    loadShow(hash);
  }
});

// Initial load
(function init() {
  const hash = location.hash.replace("#", "");
  if (hash && hash.startsWith("tt")) {
    loadShow(hash);
  } else {
    loadRandom();
  }
})();

/* ── Helpers ─────────────────────────────────────── */

function el(tag, text) {
  const e = document.createElement(tag);
  e.textContent = text;
  return e;
}

function escHtml(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

function formatVotes(n) {
  if (!n) return "0";
  if (n >= 1000000) return (n / 1000000).toFixed(1) + "M";
  if (n >= 1000) return (n / 1000).toFixed(0) + "K";
  return n.toLocaleString();
}
