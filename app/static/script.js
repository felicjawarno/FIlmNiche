const API = "";
const posterCache = new Map();

const $ = (sel) => document.querySelector(sel);

function setStatus(msg, type = "") {
  const el = $("#status-msg");
  el.textContent = msg;
  el.className = "status-msg" + (type ? ` ${type}` : "");
}

async function apiFetch(path, options = {}) {
  const res = await fetch(`${API}${path}`, options);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || res.statusText);
  }
  return res.json();
}

function wikiTitle(film) {
  const t = film.wikipedia_title;
  if (!t) return null;
  if (t.startsWith("http")) return decodeURIComponent(t.split("/wiki/").pop());
  return t;
}

async function fetchPoster(title) {
  if (!title) return null;
  if (posterCache.has(title)) return posterCache.get(title);
  try {
    const res = await fetch(
      `https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(title)}`
    );
    if (!res.ok) return null;
    const data = await res.json();
    const url = data.thumbnail?.source || null;
    posterCache.set(title, url);
    return url;
  } catch {
    return null;
  }
}

function scoreBar(label, value, cssClass) {
  const pct = Math.round((value || 0) * 100);
  return `
    <div class="score-bar-item">
      <label><span>${label}</span><span>${pct}%</span></label>
      <div class="bar-track"><div class="bar-fill ${cssClass}" style="width:${pct}%"></div></div>
    </div>`;
}

function createFilmCard(film, { showNiche = true, showPop = false } = {}) {
  const card = document.createElement("article");
  card.className = "film-card";
  const title = wikiTitle(film);
  const meta = [film.year, film.country, film.genre].filter(Boolean).join(" · ") || "—";

  card.innerHTML = `
    <div class="poster-wrap">
      <div class="poster-fallback">🎬</div>
    </div>
    <div class="card-body">
      <div class="card-title">${film.title}</div>
      <div class="card-meta">${meta}</div>
      <div class="score-row">
        ${showNiche ? `<span class="badge badge-niche">Niche ${(film.niche_score ?? 0).toFixed(2)}</span>` : ""}
        ${showPop ? `<span class="badge badge-pop">Pop ${(film.popularity_score ?? 0).toFixed(2)}</span>` : ""}
      </div>
    </div>`;

  card.addEventListener("click", () => showFilmDetail(film.id));

  if (title) {
    fetchPoster(title).then((url) => {
      if (!url) return;
      const wrap = card.querySelector(".poster-wrap");
      wrap.innerHTML = `<img src="${url}" alt="${film.title} poster" loading="lazy">`;
    });
  }

  return card;
}

function renderGrid(containerId, films, options = {}) {
  const grid = $(containerId);
  grid.innerHTML = "";
  if (!films.length) {
    grid.innerHTML = '<p class="empty-msg">No films yet — click "Load / Refresh Data" above.</p>';
    return;
  }
  films.forEach((f) => grid.appendChild(createFilmCard(f, options)));
}

async function loadStats() {
  try {
    const stats = await apiFetch("/api/stats");
    $("#stats-bar").hidden = stats.total_films === 0;
    $("#stat-films").textContent = stats.total_films;
    $("#stat-countries").textContent = stats.distinct_countries;
    $("#stat-niche").textContent = stats.average_niche_score.toFixed(2);
    $("#stat-pop").textContent = stats.average_popularity_score.toFixed(2);
  } catch {
    /* ignore */
  }
}

async function loadAllData() {
  const [filmsRes, nicheRes, mainstreamRes] = await Promise.all([
    apiFetch("/api/films"),
    apiFetch("/api/rankings/niche?limit=24"),
    apiFetch("/api/rankings/mainstream?limit=24"),
  ]);

  $("#films-count").textContent = `${filmsRes.count} films in catalogue`;
  renderGrid("#films-list", filmsRes.films);
  renderGrid("#niche-list", nicheRes.films, { showNiche: true });
  renderGrid("#mainstream-list", mainstreamRes.films, { showPop: true });
  await loadStats();
}

async function showFilmDetail(filmId) {
  const [film, similarRes] = await Promise.all([
    apiFetch(`/api/films/${filmId}`),
    apiFetch(`/api/films/${filmId}/similar`),
  ]);

  const title = wikiTitle(film);
  $("#detail-title").textContent = film.title;
  $("#detail-meta").textContent = [film.year, film.country, film.genre, film.director]
    .filter(Boolean)
    .join(" · ");

  $("#detail-scores").innerHTML =
    scoreBar("Niche Score", film.niche_score, "niche") +
    scoreBar("Popularity", film.popularity_score, "pop");

  $("#film-detail").innerHTML = `
    <dt>Director</dt><dd>${film.director || "N/A"}</dd>
    <dt>Pageviews</dt><dd>${(film.pageviews ?? 0).toLocaleString()} <span style="color:var(--muted)">(30 days)</span></dd>
    <dt>Wikidata</dt><dd>${film.wikidata_id}</dd>
  `;

  const poster = title ? await fetchPoster(title) : null;
  const img = $("#detail-poster");
  const fallback = $("#detail-poster-fallback");
  if (poster) {
    img.src = poster;
    img.alt = film.title;
    img.hidden = false;
    fallback.hidden = true;
  } else {
    img.hidden = true;
    fallback.hidden = false;
  }

  const similarGrid = $("#similar-list");
  similarGrid.innerHTML = "";
  if (similarRes.similar_films.length) {
    similarRes.similar_films.forEach((f) => {
      similarGrid.appendChild(createFilmCard(f, { showNiche: true }));
    });
  } else {
    similarGrid.innerHTML = '<p class="empty-msg">No similar films found.</p>';
  }

  $("#detail-panel").hidden = false;
  $("#detail-panel").scrollIntoView({ behavior: "smooth", block: "start" });
}

$("#close-detail").addEventListener("click", () => {
  $("#detail-panel").hidden = true;
});

$("#load-btn").addEventListener("click", async () => {
  const btn = $("#load-btn");
  btn.disabled = true;
  setStatus("Fetching films from Wikidata + pageviews… (1–3 min for ~150 titles)");

  try {
    const result = await apiFetch("/api/ingest", { method: "POST" });
    setStatus(`✓ ${result.message}`, "success");
    await loadAllData();
  } catch (err) {
    setStatus(`Error: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
});

loadAllData().catch(() => {
  setStatus('Click "Load / Refresh Data" to fetch films from Wikidata.');
});
