'use strict';

// ── State ──────────────────────────────────────────────────────────────────────
const S = {
  running: false,
  page: 1,
  pages: 1,
  total: 0,
  game: '',
  date: '',
  items: [],       // current page items
  lbIndex: -1,     // lightbox index within items[]
  lastSrc: '',     // last-capture img src for change detection
};

// ── DOM ────────────────────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);
const D = {
  toggleBtn:   $('toggle-btn'),
  captureBtn:  $('capture-btn'),
  refreshBtn:  $('refresh-btn'),
  sensitivity: $('sensitivity'),
  sensVal:     $('sens-val'),
  cooldown:    $('cooldown'),
  statusDot:   $('status-dot'),
  statusText:  $('status-text'),
  gameBadge:   $('game-badge'),
  filterGame:  $('filter-game'),
  filterDate:  $('filter-date'),
  stats:       $('stats'),
  gallery:     $('gallery'),
  emptyState:  $('empty-state'),
  pagination:  $('pagination'),
  lightbox:    $('lightbox'),
  lbOverlay:   $('lb-overlay'),
  lbClose:     $('lb-close'),
  lbPrev:      $('lb-prev'),
  lbNext:      $('lb-next'),
  lbImg:       $('lb-img'),
  lbGame:      $('lb-game'),
  lbDate:      $('lb-date'),
  lbTime:      $('lb-time'),
  lbDl:        $('lb-dl'),
  lastWidget:  $('last-widget'),
  lwImg:       $('lw-img'),
  toasts:      $('toasts'),
};

// ── Lazy loading ───────────────────────────────────────────────────────────────
const lazyObs = new IntersectionObserver(entries => {
  entries.forEach(e => {
    if (!e.isIntersecting) return;
    const img = e.target;
    if (!img.dataset.src) return;
    img.src = img.dataset.src;
    delete img.dataset.src;
    img.onload = img.onerror = () => img.classList.add('loaded');
    lazyObs.unobserve(img);
  });
}, { rootMargin: '120px' });

// ── API helpers ────────────────────────────────────────────────────────────────
async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

function postJson(path, body = {}) {
  return api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

// ── Toast ──────────────────────────────────────────────────────────────────────
function toast(msg, type = '') {
  const el = document.createElement('div');
  el.className = 'toast' + (type ? ` ${type}` : '');
  el.textContent = msg;
  D.toasts.appendChild(el);
  requestAnimationFrame(() => {
    requestAnimationFrame(() => el.classList.add('show'));
  });
  setTimeout(() => {
    el.classList.remove('show');
    el.addEventListener('transitionend', () => el.remove(), { once: true });
  }, 2200);
}

// ── Filters ────────────────────────────────────────────────────────────────────
async function loadGames() {
  const games = await api('/api/games');
  const prev = D.filterGame.value;
  D.filterGame.innerHTML = '<option value="">All Games</option>';
  games.forEach(g => {
    const o = new Option(`${g.name} (${g.count})`, g.name);
    if (g.name === prev) o.selected = true;
    D.filterGame.appendChild(o);
  });
}

async function loadDates(game) {
  D.filterDate.innerHTML = '<option value="">All Dates</option>';
  D.filterDate.disabled = !game;
  if (!game) return;
  const dates = await api(`/api/dates?game=${enc(game)}`);
  const prev = D.filterDate.value;
  dates.forEach(d => {
    const o = new Option(`${d.date} (${d.count})`, d.date);
    if (d.date === prev) o.selected = true;
    D.filterDate.appendChild(o);
  });
}

// ── Gallery ────────────────────────────────────────────────────────────────────
async function loadScreenshots(page = S.page) {
  const params = new URLSearchParams({ page, per_page: 24 });
  if (S.game) params.set('game', S.game);
  if (S.date) params.set('date', S.date);

  const data = await api(`/api/screenshots?${params}`);
  S.items  = data.items;
  S.page   = data.page;
  S.pages  = data.pages;
  S.total  = data.total;

  D.stats.textContent = `${data.total} screenshot${data.total !== 1 ? 's' : ''}`;

  const empty = data.total === 0;
  D.emptyState.classList.toggle('hidden', !empty);
  D.gallery.classList.toggle('hidden', empty);

  if (!empty) {
    renderGallery(data.items);
    renderPagination(data.page, data.pages);
  } else {
    D.gallery.innerHTML = '';
    D.pagination.innerHTML = '';
  }
}

function renderGallery(items) {
  D.gallery.innerHTML = '';
  items.forEach((item, idx) => {
    const card = document.createElement('div');
    card.className = 'card';
    card.tabIndex = 0;
    card.dataset.idx = idx;
    card.innerHTML = `
      <div class="card-thumb">
        <img data-src="${item.thumb}" alt="${esc(item.name)}">
        <div class="card-placeholder">&#9633;</div>
      </div>
      <div class="card-body">
        <div class="card-game">${esc(item.game)}</div>
        <div class="card-meta">${item.date} &middot; ${fmtTime(item.name)}</div>
      </div>`;

    const img = card.querySelector('img');
    lazyObs.observe(img);

    card.addEventListener('click', () => openLightbox(idx));
    card.addEventListener('keydown', e => { if (e.key === 'Enter') openLightbox(idx); });
    D.gallery.appendChild(card);
  });
}

// ── Pagination ─────────────────────────────────────────────────────────────────
function renderPagination(page, pages) {
  D.pagination.innerHTML = '';
  if (pages <= 1) return;

  const go = (p, label, disabled = false, active = false) => {
    if (label === '…') {
      const s = document.createElement('span');
      s.className = 'page-ellipsis';
      s.textContent = '…';
      D.pagination.appendChild(s);
      return;
    }
    const b = document.createElement('button');
    b.className = 'page-btn' + (active ? ' active' : '');
    b.textContent = label;
    b.disabled = disabled;
    if (!disabled) b.addEventListener('click', () => {
      S.page = p;
      loadScreenshots(p);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
    D.pagination.appendChild(b);
  };

  go(page - 1, '‹ Prev', page <= 1);
  pageRange(page, pages, 9).forEach(p => go(p, p === '…' ? '…' : String(p), false, p === page));
  go(page + 1, 'Next ›', page >= pages);
}

function pageRange(cur, total, max) {
  if (total <= max) return range(1, total);
  const half = Math.floor(max / 2);
  let s = Math.max(1, cur - half);
  let e = Math.min(total, s + max - 1);
  if (e - s < max - 1) s = Math.max(1, e - max + 1);
  const out = [];
  if (s > 1)     { out.push(1); if (s > 2) out.push('…'); }
  for (let i = s; i <= e; i++) out.push(i);
  if (e < total) { if (e < total - 1) out.push('…'); out.push(total); }
  return out;
}

const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);

// ── Lightbox ───────────────────────────────────────────────────────────────────
function openLightbox(idx) {
  S.lbIndex = idx;
  showLbItem(idx);
  D.lightbox.classList.remove('hidden');
  D.lbImg.focus();
}

function showLbItem(idx) {
  const item = S.items[idx];
  if (!item) return;
  S.lbIndex = idx;
  D.lbImg.src = item.url;
  D.lbGame.textContent = item.game;
  D.lbDate.textContent = item.date;
  D.lbTime.textContent = fmtTime(item.name);
  D.lbDl.href = item.url;
  D.lbDl.download = item.name;
  D.lbPrev.classList.toggle('hidden', idx <= 0);
  D.lbNext.classList.toggle('hidden', idx >= S.items.length - 1);
}

function closeLightbox() {
  D.lightbox.classList.add('hidden');
  D.lbImg.src = '';
}

D.lbClose.addEventListener('click', closeLightbox);
D.lbOverlay.addEventListener('click', closeLightbox);
D.lbPrev.addEventListener('click', () => showLbItem(S.lbIndex - 1));
D.lbNext.addEventListener('click', () => showLbItem(S.lbIndex + 1));

document.addEventListener('keydown', e => {
  if (D.lightbox.classList.contains('hidden')) return;
  if (e.key === 'Escape')      closeLightbox();
  if (e.key === 'ArrowLeft')   showLbItem(S.lbIndex - 1);
  if (e.key === 'ArrowRight')  showLbItem(S.lbIndex + 1);
});

// Last-capture widget opens lightbox if that shot is on current page
D.lastWidget.addEventListener('click', () => {
  const src = D.lwImg.src;
  const idx = S.items.findIndex(i => src.endsWith(i.url.split('/').pop()));
  if (idx !== -1) openLightbox(idx);
});

// ── Status polling ─────────────────────────────────────────────────────────────
async function pollStatus() {
  const s = await api('/api/status');
  S.running = s.running;

  D.statusDot.className = 'status-dot' +
    (s.running ? ' running' : s.status === 'Stopped' ? ' stopped' : '');
  D.statusText.textContent = s.status || (s.running ? 'Running' : 'Idle');
  D.gameBadge.textContent  = s.game ? `🎮 ${s.game}` : '';

  D.toggleBtn.textContent = s.running ? '■ Stop' : '▶ Start';
  D.toggleBtn.classList.toggle('active', s.running);

  if (s.last) {
    const newSrc = `/screenshots/${s.last}?t=${Date.now()}`;
    if (D.lwImg.dataset.last !== s.last) {
      D.lwImg.dataset.last = s.last;
      D.lwImg.src = newSrc;
      D.lastWidget.classList.remove('hidden');
      // Refresh the gallery so the new shot appears
      await loadGames();
      if (S.game) await loadDates(S.game);
      await loadScreenshots(1);
      S.page = 1;
      toast('Screenshot captured!', 'success');
    }
  }
}

// ── Controls ───────────────────────────────────────────────────────────────────
D.toggleBtn.addEventListener('click', async () => {
  try {
    if (S.running) {
      await postJson('/api/stop');
    } else {
      await postJson('/api/start', {
        sensitivity: parseFloat(D.sensitivity.value),
        cooldown:    parseFloat(D.cooldown.value),
      });
    }
    await pollStatus();
  } catch (e) {
    toast('Request failed', 'error');
  }
});

D.captureBtn.addEventListener('click', async () => {
  try {
    const r = await postJson('/api/capture');
    if (r.ok) {
      toast('Manual capture saved!', 'success');
      await loadGames();
      if (S.game) await loadDates(S.game);
      await loadScreenshots(1);
    } else {
      toast('No game detected — start capture first', 'error');
    }
  } catch (e) {
    toast('Capture failed', 'error');
  }
});

D.refreshBtn.addEventListener('click', async () => {
  await loadGames();
  if (S.game) await loadDates(S.game);
  await loadScreenshots(S.page);
});

D.sensitivity.addEventListener('input', () => {
  D.sensVal.value = D.sensitivity.value;
});

D.filterGame.addEventListener('change', async () => {
  S.game = D.filterGame.value;
  S.date = '';
  S.page = 1;
  await loadDates(S.game);
  await loadScreenshots(1);
});

D.filterDate.addEventListener('change', async () => {
  S.date = D.filterDate.value;
  S.page = 1;
  await loadScreenshots(1);
});

// ── Utilities ──────────────────────────────────────────────────────────────────
function esc(s) {
  return String(s).replace(/[&<>"']/g, c =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
}

function enc(s) { return encodeURIComponent(s); }

function fmtTime(filename) {
  // e.g. "14-30-45-123456.png" → "14:30:45"
  const m = filename.match(/(\d{2})-(\d{2})-(\d{2})/);
  return m ? `${m[1]}:${m[2]}:${m[3]}` : filename.replace('.png', '');
}

// ── Init ───────────────────────────────────────────────────────────────────────
(async function init() {
  await loadGames();
  await loadScreenshots(1);
  await pollStatus();
  setInterval(pollStatus, 3000);
})();
