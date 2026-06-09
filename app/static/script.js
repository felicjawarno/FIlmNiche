const $ = (id) => document.getElementById(id);

function setStatus(msg, type = "") {
  const el = $("status");
  el.textContent = msg;
  el.className = "status" + (type ? ` ${type}` : "");
}

async function api(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || err.error || res.statusText);
  }
  return res.json();
}

function filmLine(film, scoreKey) {
  const li = document.createElement("li");
  const score = scoreKey && film[scoreKey] != null ? film[scoreKey].toFixed(2) : "";
  li.innerHTML = `<span>${film.title} (${film.year || "?"}) — ${film.country || "?"}</span>${score ? `<span class="score">${score}</span>` : ""}`;
  li.onclick = () => showDetail(film.id);
  return li;
}

function renderList(elId, films, scoreKey) {
  const ul = $(elId);
  ul.innerHTML = "";
  if (!films.length) {
    ul.innerHTML = '<li class="empty">Brak danych — kliknij „Załaduj dane”.</li>';
    return;
  }
  films.forEach((f) => ul.appendChild(filmLine(f, scoreKey)));
}

function renderNiches(groups) {
  const box = $("niche-groups");
  box.innerHTML = "";
  if (!groups.length) {
    box.innerHTML = '<p class="empty">Brak nisz — załaduj dane.</p>';
    return;
  }
  groups.forEach((g) => {
    const div = document.createElement("div");
    div.className = "niche-group";
    div.innerHTML = `
      <h3>${g.label}</h3>
      <div class="niche-tags">
        <span>${g.country}</span><span>${g.genre}</span><span>${g.decade_label}</span>
        <span>${g.film_count} filmy</span>
      </div>
      <div class="chips"></div>`;
    const chips = div.querySelector(".chips");
    g.films.forEach((f) => {
      const btn = document.createElement("button");
      btn.className = "chip";
      btn.textContent = f.title;
      btn.onclick = () => showDetail(f.id);
      chips.appendChild(btn);
    });
    box.appendChild(div);
  });
}

async function loadStats() {
  const s = await api("/api/stats");
  $("stats").hidden = s.total_films === 0;
  $("stat-films").textContent = s.total_films;
  $("stat-groups").textContent = s.niche_groups || 0;
  $("stat-countries").textContent = s.distinct_countries;
}

async function loadPage() {
  const [films, niches, gems, mainstream] = await Promise.all([
    api("/api/films"),
    api("/api/niches?limit=10"),
    api("/api/rankings/niche?limit=15"),
    api("/api/rankings/mainstream?limit=15"),
  ]);
  $("films-count").textContent = `${films.count} filmów w bazie`;
  renderNiches(niches.niches);
  renderList("niche-list", gems.films, "niche_score");
  renderList("mainstream-list", mainstream.films, "popularity_score");
  renderList("films-list", films.films);
  await loadStats();
}

async function showDetail(id) {
  const [film, similar] = await Promise.all([
    api(`/api/films/${id}`),
    api(`/api/films/${id}/similar`),
  ]);

  const imdb = film.imdb_url || (film.imdb_id ? `https://www.imdb.com/title/${film.imdb_id}/` : null);

  $("film-detail").innerHTML = `
    <div class="detail-box">
      <p><strong>${film.title}</strong> (${film.year || "?"})</p>
      <p>${film.country || "—"} · ${film.genre || "—"} · ${film.director || "—"}</p>
      <p>Nisza: <strong>${(film.niche_score ?? 0).toFixed(2)}</strong> · Popularność: <strong>${(film.popularity_score ?? 0).toFixed(2)}</strong></p>
      <p>Pageviews (30 dni): ${(film.pageviews ?? 0).toLocaleString()}</p>
      ${film.niche_group ? `<p>Nisza: ${film.niche_group.label}</p>` : ""}
      ${imdb ? `<p><a href="${imdb}" target="_blank" rel="noopener">Otwórz w IMDb</a></p>` : ""}
      <p style="color:#888;font-size:0.85rem">Wikidata: ${film.wikidata_id}</p>
    </div>`;

  const ul = $("similar-list");
  ul.innerHTML = "";
  if (similar.similar_films.length) {
    similar.similar_films.forEach((f) => ul.appendChild(filmLine(f, "similarity_score")));
  } else {
    ul.innerHTML = '<li class="empty">Brak podobnych.</li>';
  }

  $("detail-block").hidden = false;
  $("detail-block").scrollIntoView({ behavior: "smooth" });
}

$("close-detail").onclick = () => { $("detail-block").hidden = true; };

async function waitIngest() {
  // Poczekaj aż wystartuje (max 15 s)
  for (let i = 0; i < 30; i++) {
    const st = await api("/api/ingest/status");
    if (st.running) break;
    await new Promise((r) => setTimeout(r, 500));
  }

  for (let i = 0; i < 600; i++) {
    const st = await api("/api/ingest/status");
    if (st.message) setStatus(st.message);
    if (st.running) {
      await new Promise((r) => setTimeout(r, 1000));
      continue;
    }
    if (st.error) throw new Error(st.error);
    if (st.status === "success" || st.phase === "done") return st;
    await new Promise((r) => setTimeout(r, 1000));
  }
  throw new Error("Timeout (>10 min) — spróbuj ponownie");
}

async function runIngest() {
  const btn = $("load-btn");
  btn.disabled = true;
  setStatus("Wikidata + pageviews Wikipedii (~2–4 min, nie zamykaj strony)…");

  try {
    await api("/api/ingest", { method: "POST" });
    const result = await waitIngest();
    const msg = result.message || `Załadowano ${result.films_ingested} filmów`;
    setStatus(`Gotowe: ${msg}`, "ok");
    await loadPage();
  } catch (e) {
    setStatus("Błąd: " + e.message, "err");
  } finally {
    btn.disabled = false;
  }
}

$("load-btn").onclick = () => runIngest();

loadPage().catch(() => setStatus('Kliknij „Załaduj dane”, aby pobrać filmy z Wikidata i pageviews.'));
