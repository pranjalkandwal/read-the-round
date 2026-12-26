(function () {
  "use strict";

  // Public playable agent roles, bundled locally. No runtime requests.
  // https://valorant-api.com/v1/agents?isPlayableCharacter=true&language=en-US
  const roles = {
    Controller: ["Astra", "Brimstone", "Clove", "Harbor", "Miks", "Omen", "Viper"],
    Duelist: ["Hush", "Iso", "Jett", "Neon", "Phoenix", "Raze", "Reyna", "Waylay", "Yoru"],
    Initiator: ["Breach", "Fade", "Gekko", "KAY/O", "Skye", "Sova", "Tejo"],
    Sentinel: ["Chamber", "Cypher", "Deadlock", "Killjoy", "Sage", "Veto", "Vyse"]
  };

  const roleByName = new Map(
    Object.entries(roles).flatMap(([role, names]) =>
      names.map(name => [name.toLowerCase(), role])
    )
  );

  const choices = ["A", "B", "C", "N"];
  const validCount = n => Number.isInteger(n) && n >= 0 && n <= 5;

  function roleLine(names) {
    if (!Array.isArray(names)) return "";
    const groups = Object.fromEntries(
      [...Object.keys(roles), "Unknown"].map(role => [role, []])
    );

    for (const name of names) {
      if (typeof name !== "string" || !name.trim()) continue;
      const role = roleByName.get(name.trim().toLowerCase()) || "Unknown";
      groups[role].push(name.trim());
    }

    return Object.entries(groups)
      .filter(([, agents]) => agents.length)
      .map(([role, agents]) => `${role}: ${agents.join(", ")}`)
      .join(" · ");
  }

  function equipmentLine(s) {
    const unavailable = "Equipment breakdown unavailable";
    if (!s || typeof s.profile !== "string" || !s.profile.trim()) return unavailable;

    const { riflesSnipers, otherPrimary, sidearmOnly, unknown } = s;
    const counts = [riflesSnipers, otherPrimary, sidearmOnly, unknown];
    if (!counts.every(validCount) || counts.reduce((a, b) => a + b, 0) !== 5) {
      return unavailable;
    }

    const parts = [
      s.profile.trim(),
      `Rifle/sniper ${riflesSnipers}`,
      `Other primary ${otherPrimary}`,
      `Sidearm-only ${sidearmOnly}`
    ];
    if (unknown > 0) parts.push(`Unknown ${unknown}`);
    return parts.join(" · ");
  }

  function openingCounts(ctx) {
    const starts = ctx?.opening;
    const counts = [starts?.A, starts?.B, starts?.C, starts?.Other];
    return counts.every(validCount) && counts.reduce((a, b) => a + b, 0) === 5 ? starts : null;
  }

  function timingText(ctx, rv) {
    const actual = rv?.outcome;
    if (actual === "N") return "No completed plant observed.";

    const seconds = rv?.seconds;
    if (!choices.includes(actual) || !Number.isFinite(seconds) || seconds < 0) {
      return "";
    }

    // Descriptive timing thresholds only, not a predictive model.
    // Early <30s, mid-round 30–55s inclusive, late >55s.
    const phase = seconds < 30 ? "early" : seconds <= 55 ? "mid-round" : "late";
    const starts = openingCounts(ctx);
    const parts = [];

    if (starts) {
      parts.push(
        `At barrier drop, estimated A ${starts.A} · B ${starts.B} · C ${starts.C} · other ${starts.Other}.`
      );
    }

    parts.push(`Completed plant near ${actual} ${seconds}s after barrier drop (${phase}).`);
    parts.push("This doesn't establish a rotation or intended hit.");
    return parts.join(" ");
  }

  function reviewStats(drills, locked, hints, confidence) {
    const bucket = () => ({
      total: 0, correct: 0, unassisted: 0, unassistedCorrect: 0
    });
    const stats = {
      follow: bucket(),
      deviation: bucket(),
      confident: { total: 0, correct: 0, misses: [] }
    };

    function read(source, id, index) {
      if (source instanceof Map) return source.get(id);
      if (source instanceof Set) return source.has(id);
      if (Array.isArray(source)) return source[index];
      return source && Object.hasOwn(source, id) ? source[id] : undefined;
    }

    if (!Array.isArray(drills)) return stats;

    drills.forEach((drill, index) => {
      if (!drill) return;
      const id = drill.id ?? `drill-${index + 1}`;
      const pick = read(locked, id, index);
      if (!choices.includes(pick)) return;

      const actual = drill.reveal?.outcome;
      if (!choices.includes(actual)) return;

      const baseline = drill.prior?.baseline;
      const hinted = Boolean(read(hints, id, index));
      const correct = pick === actual;

      if (choices.includes(baseline)) {
        const group = actual === baseline ? stats.follow : stats.deviation;
        group.total++;
        if (correct) group.correct++;
        if (!hinted) {
          group.unassisted++;
          if (correct) group.unassistedCorrect++;
        }
      }

      if (read(confidence, id, index) === "confident") {
        stats.confident.total++;
        if (correct) {
          stats.confident.correct++;
        } else {
          stats.confident.misses.push({
            id,
            index,
            opponent: drill.opponent ?? drill.context?.opponent,
            round: drill.round ?? drill.context?.round,
            pick,
            actual,
            hinted
          });
        }
      }
    });

    return stats;
  }

  function keyFor(event, locked = false) {
    if (!event || event.repeat || event.isComposing || event.defaultPrevented ||
        event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
      return "";
    }

    const target = event.target;
    const tag = target?.tagName?.toLowerCase();
    if (target?.isContentEditable ||
        (["textarea", "select", "dialog"].includes(tag) || (tag === "input" && target?.type !== "radio")) ||
        target?.closest?.(
          'input:not([type="radio"]), textarea, select, dialog, [role="dialog"], [role="alertdialog"], ' +
          '[role="textbox"], [contenteditable]:not([contenteditable="false"])'
        )) {
      return "";
    }

    const digit = /^Digit([1-4])$/.exec(event.code);
    if (digit) return `choose:${choices[Number(digit[1]) - 1]}`;
    if (!event.code && /^[1-4]$/.test(event.key)) {
      return `choose:${choices[Number(event.key) - 1]}`;
    }

    if (event.key === "Enter" || event.code === "Enter") {
      if (tag === "button" || tag === "a" || tag === "summary" ||
          target?.closest?.('button, a, summary, [role="button"], [role="link"]')) {
        return "";
      }
      return "lock";
    }

    if (locked && event.key === "ArrowRight" && target?.type !== "radio") return "next";
    return "";
  }

  window.TacticalExtras = Object.freeze({
    roleLine,
    equipmentLine,
    openingCounts,
    timingText,
    reviewStats,
    keyFor
  });
})();

(() => {
  'use strict';

  const SITES = ['A', 'B', 'C'];
  const OUTCOMES = ['A', 'B', 'C', 'N'];
  const ECON_KEYS = ['behind', 'even', 'ahead'];
  const ECON_LABEL = { all: 'All', behind: 'Behind', even: 'Even', ahead: 'Ahead' };
  const OUTCOME_LABEL = { A: 'Site A', B: 'Site B', C: 'Site C', N: 'No observed plant' };
  const OUTCOME_SHORT = { A: 'A', B: 'B', C: 'C', N: 'No plant' };

  const state = {
    data: null,
    view: 'scout',
    econ: 'all',
    idx: 0,
    drafts: {},
    hints: {},
    locked: {},
    confidence: {}
  };

  const $ = (id) => document.getElementById(id);

  function el(tag, attrs, ...kids) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === 'class') node.className = v;
        else if (k === 'text') node.textContent = String(v);
        else if (k === 'hidden' || k === 'disabled' || k === 'checked') node[k] = Boolean(v);
        else node.setAttribute(k, String(v));
      }
    }
    for (const kid of kids) {
      if (kid === null || kid === undefined || kid === false) continue;
      node.appendChild(typeof kid === 'object' ? kid : document.createTextNode(String(kid)));
    }
    return node;
  }

  function svgEl(tag, attrs, ...kids) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v !== null && v !== undefined) node.setAttribute(k, String(v));
      }
    }
    for (const kid of kids) {
      if (kid) node.appendChild(kid);
    }
    return node;
  }

  function fmtInt(n) {
    return Number(n || 0).toLocaleString('en-US');
  }

  function fmtSigned(n) {
    const num = Number(n || 0);
    return (num > 0 ? '+' : '') + fmtInt(num);
  }

  function fmtDelta(a, b) { return fmtSigned(a - b); }
  function fmtPct(n, total) {
    if (!total || total <= 0) return '—';
    const val = Math.round((n * 1000) / total) / 10;
    return val + '%';
  }

  function fmtSec(s) {
    if (s === null || s === undefined || !Number.isFinite(Number(s))) return 'No plant time';
    return (Math.round(Number(s) * 10) / 10) + 's';
  }

  function makeBar(count, total, key, isBase) {
    const pct = total > 0 ? Math.max(0, Math.min(100, (count / total) * 100)) : 0;
    const fillClass = 'bar-fill-' + key.toLowerCase();
    return svgEl('svg', {
      class: 'bar-svg',
      viewBox: '0 0 100 8',
      preserveAspectRatio: 'none',
      'aria-hidden': 'true'
    },
      svgEl('rect', { class: 'bar-track', x: 0, y: 0, width: 100, height: 8 }),
      svgEl('rect', { class: fillClass, x: 0, y: 0, width: pct.toFixed(1), height: 8 })
    );
  }

  function makeSchematicHeader() {
    return svgEl('svg', {
      class: 'schematic-lanes',
      viewBox: '0 0 600 30',
      preserveAspectRatio: 'xMidYMid meet',
      'aria-hidden': 'true'
    },
      svgEl('text', { class: 'lane-label', x: 300, y: 10, 'text-anchor': 'middle' }, null),
      svgEl('line', { class: 'lane-line', x1: 100, y1: 14, x2: 500, y2: 14 }),
      svgEl('line', { class: 'lane-line', x1: 100, y1: 14, x2: 100, y2: 29 }),
      svgEl('line', { class: 'lane-line', x1: 300, y1: 8, x2: 300, y2: 29 }),
      svgEl('line', { class: 'lane-line', x1: 500, y1: 14, x2: 500, y2: 29 }),
      svgEl('circle', { class: 'lane-node', cx: 300, cy: 6, r: 3 })
    );
  }

  function announce(msg) {
    const live = $('live-status');
    if (live) live.textContent = msg;
  }

  function getBucket(key) {
    const scout = state.data.scout;
    if (key === 'all') return scout.overall;
    const found = (scout.byEconomy || []).find((b) => b.bucket === key);
    return found || { bucket: key, sample: 0, counts: { A: 0, B: 0, C: 0, N: 0 }, baseline: null };
  }

  function computeStats() {
    const drills = state.data ? state.data.drills : [];
    let locked = 0;
    let correct = 0;
    let baseCorrect = 0;
    let hintedLocked = 0;
    let unCount = 0;
    let unCorrect = 0;
    let unBase = 0;
    for (const d of drills) {
      const pick = state.locked[d.id];
      if (!pick) continue;
      const actual = d.reveal.outcome;
      const hit = pick === actual;
      const bHit = d.prior.baseline === actual;
      locked += 1;
      if (hit) correct += 1;
      if (bHit) baseCorrect += 1;
      if (state.hints[d.id]) {
        hintedLocked += 1;
      } else {
        unCount += 1;
        if (hit) unCorrect += 1;
        if (bHit) unBase += 1;
      }
    }
    return { total: drills.length, locked, correct, baseCorrect, hintedLocked, unCount, unCorrect, unBase };
  }

  function firstUnlockedIdx() {
    const drills = state.data ? state.data.drills : [];
    const found = drills.findIndex((d) => !state.locked[d.id]);
    return found >= 0 ? found : Math.min(state.idx, Math.max(0, drills.length - 1));
  }

  function updateChrome() {
    if (!state.data) return;
    const d = state.data;
    $('context-line').textContent = d.team + ' · ' + d.map;
    const badge = $('mode-badge');
    if (d.mode === 'synthetic') {
      badge.textContent = 'Synthetic data';
      badge.className = 'mode-badge is-synthetic';
    } else if (d.mode === 'licensed-local') {
      badge.textContent = 'Licensed local';
      badge.className = 'mode-badge is-licensed';
    } else {
      badge.textContent = String(d.mode || 'Local');
      badge.className = 'mode-badge';
    }

    const st = computeStats();
    $('tab-drill-meta').textContent = st.total > 0 ? (st.locked + '/' + st.total) : '';
    const ctaText = st.total === 0 ? 'No Drills' : (st.locked === 0 ? 'Start Drill' : (st.locked < st.total ? 'Resume Drill' : 'Review Drills'));
    const startBtn = $('start-drill');
    startBtn.textContent = ctaText;
    startBtn.disabled = st.total === 0;
    const resBtn = $('results-resume');
    resBtn.textContent = ctaText;
    resBtn.disabled = st.total === 0;
  }

  function setView(view) {
    state.view = view;
    const order = ['scout', 'drill', 'results'];
    for (const key of order) {
      const active = key === view;
      const tab = $('tab-' + key);
      const panel = $(key);
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
      panel.hidden = !active;
    }
    if (state.data) {
      if (view === 'scout') renderScout();
      else if (view === 'drill') renderDrill();
      else renderResults();
    }
  }

  function renderScout() {
    const data = state.data;
    if (!data) return;
    $('scout-metric').textContent = data.metric || 'Completed spike plant outcome';
    const bucket = getBucket(state.econ);
    const sample = bucket.sample || 0;
    const counts = bucket.counts || { A: 0, B: 0, C: 0, N: 0 };
    const base = bucket.baseline;
    const econName = state.econ === 'all' ? 'All economies' : (ECON_LABEL[state.econ] + ' economy');
    $('scout-sub').textContent = 'Earlier training series · ' + econName + ' · n = ' + fmtInt(sample);

    for (const btn of $('econ-filter').querySelectorAll('[data-econ]')) {
      const active = btn.getAttribute('data-econ') === state.econ;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', String(active));
    }

    const sum = $('scout-summary');
    const baseText = base ? OUTCOME_LABEL[base] : 'None';
    const meta = el('div', { class: 'band-meta' },
      el('span', { text: 'Abstract 3-site schematic — not a map' }),
      el('span', null, 'Majority baseline: ', el('strong', { text: baseText }), ' (n = ' + fmtInt(sample) + ')')
    );

    const zones = el('div', { class: 'scout-zones' });
    for (const s of SITES) {
      const c = counts[s] || 0;
      const isBase = base === s;
      zones.appendChild(el('div', { class: 'zone-card site-' + s.toLowerCase() + (isBase ? ' is-baseline' : '') },
        el('div', { class: 'zone-top' },
          el('span', { class: 'zone-letter', text: s }),
          isBase ? el('span', { class: 'tag-baseline', text: 'Baseline' }) : el('span', { class: 'sr-only' })
        ),
        el('div', { class: 'zone-stats' },
          el('span', { class: 'zone-pct', text: fmtPct(c, sample) }),
          el('span', { class: 'zone-count', text: c + (c === 1 ? ' attack' : ' attacks') })
        ),
        makeBar(c, sample, s, isBase)
      ));
    }

    const nCount = counts.N || 0;
    const nBase = base === 'N';
    const nBand = el('div', { class: 'no-plant-band' + (nBase ? ' is-baseline' : '') },
      el('div', { class: 'no-plant-label' },
        'N · No observed plant',
        nBase ? el('span', { class: 'tag-baseline', text: 'Baseline' }) : null
      ),
      makeBar(nCount, sample, 'N', nBase),
      el('div', { class: 'no-plant-nums' },
        el('strong', { text: fmtPct(nCount, sample) }),
        nCount + (nCount === 1 ? ' attack' : ' attacks')
      )
    );

    sum.replaceChildren(meta, makeSchematicHeader(), zones, nBand);
    renderScoutDetails();
  }

  function renderScoutDetails() {
    const data = state.data;
    const body = $('scout-details-body');
    const rows = [ { key: 'all', label: 'All attacks', b: data.scout.overall } ];
    for (const k of ECON_KEYS) {
      rows.push({ key: k, label: ECON_LABEL[k], b: getBucket(k) });
    }

    const tbody = el('tbody');
    for (const r of rows) {
      const n = r.b.sample || 0;
      const c = r.b.counts || { A: 0, B: 0, C: 0, N: 0 };
      const tr = el('tr', { class: state.econ === r.key ? 'is-current' : '' },
        el('td', { text: r.label }),
        el('td', { class: 'num', text: fmtInt(n) })
      );
      for (const k of OUTCOMES) {
        const cnt = c[k] || 0;
        tr.appendChild(el('td', { class: 'num', text: cnt + ' (' + fmtPct(cnt, n) + ')' }));
      }
      tr.appendChild(el('td', { text: r.b.baseline ? OUTCOME_SHORT[r.b.baseline] : 'None' }));
      tbody.appendChild(tr);
    }

    const table = el('div', { class: 'table-scroll' },
      el('table', { class: 'data-table' },
        el('thead', null,
          el('tr', null,
            el('th', { scope: 'col', text: 'Economy' }),
            el('th', { scope: 'col', class: 'num', text: 'n' }),
            el('th', { scope: 'col', class: 'num', text: 'A' }),
            el('th', { scope: 'col', class: 'num', text: 'B' }),
            el('th', { scope: 'col', class: 'num', text: 'C' }),
            el('th', { scope: 'col', class: 'num', text: 'N' }),
            el('th', { scope: 'col', text: 'Baseline' })
          )
        ),
        tbody
      )
    );

    const p = data.provenance || {};
    const dl = el('dl', { class: 'prov-grid' },
      provItem('Training series', fmtInt(p.trainingSeries)),
      provItem('Holdout series', fmtInt(p.holdoutSeries)),
      provItem('Training rounds', fmtInt(p.trainingRounds)),
      provItem('Holdout rounds', fmtInt(p.holdoutRounds)),
      provItem('Excluded', fmtInt(p.excluded)),
      provItem('Mode', data.mode || 'local')
    );

    const notes = el('ul', { class: 'prov-notes' });
    for (const note of (p.notes || [])) {
      notes.appendChild(el('li', { text: note }));
    }

    body.replaceChildren(table, dl, (p.notes && p.notes.length) ? notes : el('span'));
  }

  function provItem(label, val) {
    return el('div', { class: 'prov-item' }, el('dt', { text: label }), el('dd', { text: val }));
  }

  function buildPriorDisplay(prior) {
    const total = prior.sample || 0;
    const counts = prior.counts || { A: 0, B: 0, C: 0, N: 0 };
    const grid = el('div', { class: 'prior-grid' });
    for (const k of OUTCOMES) {
      const c = counts[k] || 0;
      const isBase = prior.baseline === k;
      grid.appendChild(el('div', { class: 'prior-cell' + (isBase ? ' is-baseline' : '') },
        el('div', { class: 'prior-cell-top' },
          el('span', { text: k === 'N' ? 'N · No plant' : 'Site ' + k }),
          isBase ? el('span', { class: 'tag-baseline', text: 'Baseline' }) : null
        ),
        el('div', { class: 'prior-cell-val' },
          el('strong', { text: fmtPct(c, total) }),
          ' · ' + c + ' of ' + total
        ),
        makeBar(c, total, k, isBase)
      ));
    }
    return el('div', { id: 'prior-display', class: 'prior-display', tabindex: '-1' }, grid);
  }

  function renderDrillSteps() {
    const steps = $('drill-steps');
    const drills = state.data.drills;
    const nodes = drills.map((d, i) => {
      const isCur = i === state.idx;
      const lockedPick = state.locked[d.id];
      const isHint = Boolean(state.hints[d.id]);
      let cls = 'step-btn';
      const desc = ['Drill ' + (i + 1), 'Round ' + d.context.round + ' vs ' + d.context.opponent];
      if (isCur) cls += ' is-current';
      if (lockedPick) {
        const hit = lockedPick === d.reveal.outcome;
        cls += hit ? ' is-locked-hit' : ' is-locked-miss';
        desc.push(hit ? 'locked match' : 'locked miss');
      }
      if (isHint) desc.push('hinted');
      const btn = el('button', {
        type: 'button',
        class: cls,
        'aria-label': desc.join(', '),
        'aria-current': isCur ? 'step' : null
      }, String(i + 1), isHint ? el('span', { class: 'step-dot', 'aria-hidden': 'true' }) : null);
      btn.addEventListener('click', () => {
        state.idx = i;
        renderDrill();
      });
      return btn;
    });
    steps.replaceChildren(...nodes);
    $('drill-pos').textContent = drills.length ? ('Drill ' + (state.idx + 1) + ' of ' + drills.length) : '';
  }

  function renderDrill() {
    const data = state.data;
    if (!data) return;
    const drills = data.drills;
    renderDrillSteps();
    const body = $('drill-body');
    if (!drills.length) {
      body.replaceChildren(el('p', { class: 'kpi-empty', text: 'No drills available in this local dataset.' }));
      return;
    }
    if (state.idx >= drills.length) state.idx = drills.length - 1;
    const d = drills[state.idx];
    const ctx = d.context;
    const lockedPick = state.locked[d.id] || null;
    const isLocked = Boolean(lockedPick);
    const isHinted = Boolean(state.hints[d.id]);
    const selected = isLocked ? lockedPick : (state.drafts[d.id] || null);
    const opening = TacticalExtras.openingCounts(ctx);
    const [tmLoad, enLoad] = ctx.loadout || [0, 0];
    const [tmScore, enScore] = ctx.score || [0, 0];
    const econClass = ctx.economy === 'ahead' ? 'tag-ahead' : (ctx.economy === 'behind' ? 'tag-behind' : 'tag-even');

    const lineups = el('dl', { class: 'comp-list lineups' },
      el('dt', { text: data.team }),
      el('dd', { text: TacticalExtras.roleLine(ctx.agents || []) }),
      el('dt', { text: ctx.opponent }),
      el('dd', { text: TacticalExtras.roleLine(ctx.enemyAgents || []) })
    );
    const comps = el('details', { class: 'comp-disclosure' },
      el('summary', { text: 'Equipment details' }),
      el('dl', { class: 'comp-list' },
        el('dt', { text: data.team + ' equipment' }),
        el('dd', { text: TacticalExtras.equipmentLine(ctx.equipment?.own) }),
        el('dt', { text: ctx.opponent + ' equipment' }),
        el('dd', { text: TacticalExtras.equipmentLine(ctx.equipment?.enemy) })
      ),
      el('p', { class: 'equipment-note', text: 'Owned in-game items at barrier drop. Profiles describe equipment, not a verified buy type.' })
    );

    const ctxStrip = el('div', { class: 'context-strip' },
      el('div', { class: 'ctx-metrics' },
        el('span', { class: 'ctx-title', text: 'Round ' + ctx.round + ' vs ' + ctx.opponent }),
        el('span', { class: 'ctx-pair' }, 'Score ', el('strong', { text: tmScore + '–' + enScore })),
        el('span', { class: 'ctx-pair' }, 'Loadout ', el('strong', { text: fmtInt(tmLoad) + ' vs ' + fmtInt(enLoad) + ' (' + fmtSigned(tmLoad - enLoad) + ')' })),
        el('span', { class: 'tag-econ ' + econClass, text: ECON_LABEL[ctx.economy] || ctx.economy })
      ),
      ctx.equipment ? el('p', { class: 'equipment-glance', text: 'Equipment: ' + ctx.equipment.own.profile + ' vs ' + ctx.equipment.enemy.profile }) : null,
      lineups,
      comps
    );

    const tileNodes = [];
    const updateSelectionUI = (val) => {
      state.drafts[d.id] = val;
      for (const item of tileNodes) {
        item.label.classList.toggle('is-selected', item.val === val);
      }
      const lb = $('lock-btn');
      if (lb && !isLocked) lb.disabled = false;
      const ah = $('lock-hint');
      if (ah) ah.textContent = 'Selected: ' + OUTCOME_LABEL[val];
    };

    const grid = el('div', { class: 'site-grid' });
    for (const [index, s] of SITES.entries()) {
      const est = opening?.[s];
      const isSel = selected === s;
      const isActual = isLocked && d.reveal.outcome === s;
      const isMissPick = isLocked && isSel && !isActual;
      let cls = 'site-tile site-' + s.toLowerCase();
      if (isSel) cls += ' is-selected';
      if (isActual) cls += ' is-actual';
      if (isMissPick) cls += ' is-miss';
      if (isLocked) cls += ' is-disabled';
      const radio = el('input', {
        class: 'site-radio',
        type: 'radio',
        name: 'prediction',
        value: s,
        'aria-keyshortcuts': isLocked ? null : String(index + 1),
        checked: isSel,
        disabled: isLocked
      });
      const tags = el('div', { class: 'site-tags' });
      if (isLocked && isActual) tags.appendChild(el('span', { class: 'tag-match', text: 'Actual' }));
      if (isLocked && isMissPick) tags.appendChild(el('span', { class: 'tag-miss', text: 'Your pick' }));
      if (isLocked && isSel && isActual) tags.appendChild(el('span', { class: 'tag-match', text: 'Your pick' }));
      const tile = el('label', { class: cls },
        el('div', { class: 'site-tile-head' },
          el('span', { class: 'site-tile-key' },
            radio,
            el('span', { class: 'sr-only', text: 'Site ' }),
            el('span', { class: 'site-letter', text: s }),
            el('kbd', { class: 'site-key', 'aria-hidden': 'true', text: '[' + (index + 1) + ']' })
          ),
          tags.childNodes.length ? tags : null
        ),
        el('div', { class: 'site-est' },
          opening ? el('span', { class: 'site-dots', 'aria-hidden': 'true' },
            ...Array.from({ length: est }, () => el('span', { class: 'site-dot' }))
          ) : null,
          el('span', { class: 'sr-only', text: ', ' }),
          opening ? est + ' est.' : 'Estimate unavailable',
          opening ? el('span', { class: 'site-est-sub', text: est === 1 ? 'start' : 'starts' }) : null
        )
      );
      radio.addEventListener('change', () => updateSelectionUI(s));
      tileNodes.push({ val: s, label: tile });
      grid.appendChild(tile);
    }

    const nSel = selected === 'N';
    const nActual = isLocked && d.reveal.outcome === 'N';
    const nMiss = isLocked && nSel && !nActual;
    let nCls = 'site-tile site-tile-n';
    if (nSel) nCls += ' is-selected';
    if (nActual) nCls += ' is-actual';
    if (nMiss) nCls += ' is-miss';
    if (isLocked) nCls += ' is-disabled';
    const nRadio = el('input', {
      class: 'site-radio',
      type: 'radio',
      name: 'prediction',
      value: 'N',
      'aria-keyshortcuts': isLocked ? null : '4',
      checked: nSel,
      disabled: isLocked
    });
    const nTags = el('div', { class: 'site-tags' });
    if (isLocked && nActual) nTags.appendChild(el('span', { class: 'tag-match', text: 'Actual' }));
    if (isLocked && nMiss) nTags.appendChild(el('span', { class: 'tag-miss', text: 'Your pick' }));
    if (isLocked && nSel && nActual) nTags.appendChild(el('span', { class: 'tag-match', text: 'Your pick' }));
    const nTile = el('label', { class: nCls },
      el('span', { class: 'site-n-main' },
        nRadio,
        el('kbd', { class: 'site-key', 'aria-hidden': 'true', text: '[4]' }),
        el('span', { class: 'site-n-title', text: 'N · No observed plant' })
      ),
      el('span', { class: 'site-n-sub', text: 'Round ended without a completed plant snapshot.' }),
      nTags.childNodes.length ? nTags : null
    );
    nRadio.addEventListener('change', () => updateSelectionUI('N'));
    tileNodes.push({ val: 'N', label: nTile });

    const fieldset = el('fieldset', { class: 'choice-fieldset' },
      el('legend', { class: 'sr-only', text: 'Predict completed spike plant outcome' }),
      el('div', { class: 'prompt-row' },
        el('p', { class: 'prompt-title', text: 'Opening setup estimates (barrier drop)' }),
        el('span', { class: 'prompt-other' }, 'Other: ', el('strong', { text: opening ? opening.Other + ' est.' : 'Unavailable' }), ' · Not exact map positions')
      ),
      grid,
      nTile
    );

    const priorBand = el('div', { class: 'prior-band' });
    const sampleLine = 'n = ' + fmtInt(d.prior.sample) + ' (' + d.prior.basis + ')' + (d.prior.sample < 10 ? ' · small sample' : '');
    if (isLocked || isHinted) {
      const statusRow = el('div', { class: 'prior-status' },
        el('span', null, el('strong', { text: 'Training prior' }), ' · ' + sampleLine + ' · Baseline: ' + (OUTCOME_LABEL[d.prior.baseline] || 'None')),
        isHinted ? el('span', { class: 'tag-hint', text: 'Hinted before lock' }) : el('span', { class: 'tag-even', text: 'Unassisted' })
      );
      const headChildren = [statusRow];
      if (!isLocked) {
        headChildren.push(el('button', { id: 'peek-prior', type: 'button', class: 'btn-secondary', disabled: true, text: 'Prior shown (hinted)' }));
      }
      priorBand.appendChild(el('div', { class: 'prior-head' }, ...headChildren));
      priorBand.appendChild(buildPriorDisplay(d.prior));
    } else {
      const peekBtn = el('button', { id: 'peek-prior', type: 'button', class: 'btn-secondary', text: 'Peek prior (hint)' });
      peekBtn.addEventListener('click', () => {
        state.hints[d.id] = true;
        renderDrill();
        const pd = $('prior-display');
        if (pd) pd.focus();
        announce('Training prior revealed. This drill is flagged as hinted.');
      });
      priorBand.appendChild(el('div', { class: 'prior-head' },
        el('span', null, el('strong', { text: 'Training prior hidden' }), ' · ' + sampleLine),
        peekBtn
      ));
    }

    const prevBtn = el('button', { id: 'prev-btn', type: 'button', class: 'btn-ghost', disabled: state.idx === 0, text: 'Previous' });
    prevBtn.addEventListener('click', () => {
      if (state.idx > 0) {
        state.idx -= 1;
        renderDrill();
      }
    });

    const nextBtn = el('button', {
      id: 'next-btn', type: 'button', class: isLocked ? 'btn-primary' : 'btn-ghost',
      disabled: state.idx >= drills.length - 1,
      'aria-keyshortcuts': isLocked && state.idx < drills.length - 1 ? 'ArrowRight' : null
    }, 'Next', isLocked ? el('span', { 'aria-hidden': 'true', text: ' →' }) : null);
    nextBtn.addEventListener('click', () => {
      if (state.idx < drills.length - 1) {
        state.idx += 1;
        renderDrill();
      }
    });

    const conf = state.confidence[d.id] || 'lean';
    const confSelect = el('select', { id: 'confidence-select', disabled: isLocked, 'aria-label': 'Prediction confidence' },
      el('option', { value: 'lean', text: 'Lean' }),
      el('option', { value: 'confident', text: 'Confident' })
    );
    confSelect.value = conf;
    confSelect.addEventListener('change', () => { if (!state.locked[d.id]) state.confidence[d.id] = confSelect.value; });
    const confControl = el('label', { class: 'confidence-control' }, 'Confidence ', confSelect);
    const lockBtn = el('button', {
      id: 'lock-btn',
      type: 'button',
      class: 'btn-primary',
      disabled: isLocked || !selected,
      text: isLocked ? 'Locked' : 'Lock Prediction'
    });
    lockBtn.addEventListener('click', () => {
      const choice = state.drafts[d.id];
      if (!choice || state.locked[d.id]) return;
      state.confidence[d.id] = state.confidence[d.id] || 'lean';
      state.locked[d.id] = choice;
      updateChrome();
      renderDrill();
      const vh = $('verdict-h');
      if (vh) vh.focus();
      announce(choice === d.reveal.outcome ? 'Prediction locked: match.' : 'Prediction locked: miss.');
    });

    const rightWrap = el('div', { class: 'action-right' }, nextBtn);
    const st = computeStats();
    if (isLocked && (state.idx === drills.length - 1 || st.locked === st.total)) {
      const resLink = el('button', { type: 'button', class: 'btn-secondary', text: 'View Results' });
      resLink.addEventListener('click', () => setView('results'));
      rightWrap.appendChild(resLink);
    }

    const actionRow = el('div', { class: 'action-row' },
      prevBtn,
      el('div', { class: 'action-mid' },
        confControl,
        lockBtn,
        !isLocked ? el('span', { id: 'lock-hint', class: 'action-hint', text: selected ? ('Selected: ' + OUTCOME_LABEL[selected]) : 'Select A, B, C, or N to lock.' }) : null
      ),
      rightWrap
    );

    const question = el('h2', { class: 'drill-question', text: 'Where will ' + data.team + ' complete the spike plant, if any?' });
    const parts = [ctxStrip, question];
    if (isLocked) {
      const rv = d.reveal;
      const hit = lockedPick === rv.outcome;
      const bHit = d.prior.baseline === rv.outcome;
      const verdictText = hit
        ? ('Correct - ' + OUTCOME_LABEL[rv.outcome])
        : ('Missed - predicted ' + OUTCOME_SHORT[lockedPick] + ', actual ' + OUTCOME_LABEL[rv.outcome]);
      parts.push(el('article', { class: 'reveal-panel ' + (hit ? 'is-match' : 'is-miss') },
        el('h2', { id: 'verdict-h', class: 'verdict-h', tabindex: '-1', text: verdictText }),
        actionRow,
        el('div', { class: 'reveal-meta' },
          el('span', null, 'Your pick: ', el('strong', { text: OUTCOME_SHORT[lockedPick] })),
          el('span', null, 'Actual: ', el('strong', { text: OUTCOME_SHORT[rv.outcome] })),
          el('span', null, 'Baseline: ', el('strong', { text: OUTCOME_SHORT[d.prior.baseline] + (bHit ? ' (match)' : ' (miss)') })),
          el('span', null, 'Round: ', el('strong', { text: rv.won ? (data.team + ' won') : (data.team + ' lost') })),
          el('span', null, 'Plant time: ', el('strong', { text: fmtSec(rv.seconds) }))
        ),
        el('p', { class: 'reveal-text', text: rv.explanation }),
        el('p', { class: 'timing-detail', text: TacticalExtras.timingText(ctx, rv) }),
        el('p', { class: 'confidence-detail', text: 'Your confidence: ' + ((state.confidence[d.id] || 'lean') === 'confident' ? 'Confident' : 'Lean') })
      ));
    }
    parts.push(fieldset, priorBand);
    if (!isLocked) parts.push(actionRow);
    parts.push(el('p', { class: 'shortcut-note', text: 'Keys: 1–4 choose · Enter lock · Right Arrow next after lock' }));
    body.replaceChildren(...parts);
  }

  function kpiBlock(label, value, sub) {
    return el('div', null,
      el('div', { class: 'kpi-label', text: label }),
      el('div', { class: 'kpi-val', text: value }),
      sub ? el('div', { class: 'kpi-sub', text: sub }) : null
    );
  }

  function renderResults() {
    const data = state.data;
    if (!data) return;
    const st = computeStats();
    const kpis = $('res-kpis');

    if (st.locked === 0) {
      kpis.replaceChildren(el('p', { class: 'kpi-empty', text: '0 of ' + st.total + ' drills locked. Lock at least one drill to compare your predictions against the training majority baseline.' }));
    } else {
      function comparisonRow(scope, hits, baseline, total) {
        const delta = hits - baseline;
        return el('section', { class: 'kpi-row' },
          el('h4', { class: 'kpi-group-title', text: scope }),
          el('div', { class: 'kpi-grid' },
            kpiBlock('Your accuracy', fmtPct(hits, total), total ? hits + ' / ' + total + ' matched' : null),
            kpiBlock('Majority baseline', fmtPct(baseline, total), total ? baseline + ' / ' + total + ' same drills' : null),
            kpiBlock('vs baseline', total ? fmtDelta(hits, baseline) : '—', total ? (Math.abs(delta) === 1 ? 'drill' : 'drills') : null)
          )
        );
      }

      const comparison = el('div', { class: 'kpi-group' },
        el('div', { class: 'kpi-group-head' },
          el('h3', { class: 'kpi-group-title', text: 'Accuracy vs training majority baseline' }),
          el('span', { class: 'kpi-group-note', text: st.locked + ' of ' + st.total + ' locked · ' + st.hintedLocked + ' hinted · ' + st.unCount + ' unassisted' })
        ),
        comparisonRow('Whole session (all locked)', st.correct, st.baseCorrect, st.locked),
        comparisonRow('Unassisted', st.unCorrect, st.unBase, st.unCount),
        el('p', { class: 'kpi-group-note', text:
          (st.unCount ? '' : 'Unavailable for unassisted drills. No unassisted predictions locked. ') +
          'Unassisted means no in-drill prior peek. Scout remains available.'
        })
      );

      const review = TacticalExtras.reviewStats(data.drills, state.locked, state.hints, state.confidence);
      const fmtGroup = (g) => g.total ? g.correct + ' / ' + g.total + ' correct' : 'No locked rounds';
      const insights = el('div', { id: 'tendency-review', class: 'review-insights' },
        el('h3', { text: 'How you read the tendency' }),
        el('p', { class: 'review-caption', text: 'Compare outcome with the earlier-series majority baseline. Small groups are descriptive only.' }),
        el('dl', { class: 'insight-lines' },
          el('dt', { text: 'Opponent followed baseline' }), el('dd', { id: 'tendency-follow', text: fmtGroup(review.follow) }),
          el('dt', { text: 'Opponent broke baseline' }), el('dd', { id: 'tendency-deviation', text: fmtGroup(review.deviation) }),
          el('dt', { text: 'Confident predictions' }), el('dd', { id: 'confidence-review', text: review.confident.correct + ' / ' + review.confident.total + ' correct · ' + review.confident.misses.length + ' misses' })
        )
      );
      if (review.confident.misses.length) {
        const missed = el('details', { class: 'disclosure confidence-misses' }, el('summary', { text: 'Review high-confidence misses (' + review.confident.misses.length + ')' }));
        const list = el('ul', { class: 'miss-list' });
        for (const m of review.confident.misses) {
          const open = el('button', { class: 'link-btn', type: 'button', text: 'Drill ' + (m.index + 1) + ' · Round ' + m.round + ' vs ' + m.opponent + ' · Pick ' + OUTCOME_SHORT[m.pick] + ', actual ' + OUTCOME_SHORT[m.actual] + (m.hinted ? ' (hinted)' : '') });
          open.addEventListener('click', () => { state.idx = m.index; setView('drill'); });
          list.appendChild(el('li', null, open));
        }
        missed.appendChild(list); insights.appendChild(missed);
      }
      kpis.replaceChildren(comparison, insights);
    }

    const columns = ['#', 'Round', 'Economy', 'Hint', 'Confidence', 'Pick', 'Actual', 'Baseline', 'Result', 'Action'];
    const tbody = el('tbody', { role: 'rowgroup' });
    data.drills.forEach((d, i) => {
      const pick = state.locked[d.id];
      const isLocked = Boolean(pick);
      const isHint = Boolean(state.hints[d.id]);
      const hit = isLocked && pick === d.reveal.outcome;
      const openBtn = el('button', { type: 'button', class: 'link-btn', text: isLocked ? 'Review' : 'Open' });
      openBtn.addEventListener('click', () => {
        state.idx = i;
        setView('drill');
      });
      const hintCell = isHint
        ? el('span', { class: 'tag-hint', text: 'Hinted' })
        : el('span', { class: isLocked ? '' : 'muted-cell', text: isLocked ? 'Unassisted' : '—' });
      const resCell = isLocked
        ? el('span', { class: hit ? 'tag-match' : 'tag-miss', text: hit ? 'Match' : 'Miss' })
        : el('span', { class: 'muted-cell', text: 'Pending' });
      const row = el('tr', { role: 'row' },
        el('td', { text: String(i + 1) }),
        el('td', { text: 'R' + d.context.round + ' vs ' + d.context.opponent }),
        el('td', { text: ECON_LABEL[d.context.economy] || d.context.economy }),
        el('td', null, hintCell),
        el('td', { text: isLocked ? ((state.confidence[d.id] || 'lean') === 'confident' ? 'Confident' : 'Lean') : '-' }),
        el('td', { class: isLocked ? '' : 'muted-cell', text: isLocked ? OUTCOME_SHORT[pick] : '—' }),
        el('td', { class: isLocked ? '' : 'muted-cell', text: isLocked ? OUTCOME_SHORT[d.reveal.outcome] : '—' }),
        el('td', { class: isLocked ? '' : 'muted-cell', text: isLocked ? OUTCOME_SHORT[d.prior.baseline] : '—' }),
        el('td', null, resCell),
        el('td', null, openBtn)
      );
      Array.from(row.cells).forEach((cell, index) => {
        cell.setAttribute('role', 'cell');
        cell.prepend(el('span', { class: 'review-label', 'aria-hidden': 'true', text: columns[index] }));
      });
      tbody.appendChild(row);
    });

    const wrap = $('review-wrap');
    wrap.replaceChildren(
      el('h3', { text: 'Drill review' }),
      el('div', { class: 'table-scroll' },
        el('table', { class: 'data-table', role: 'table' },
          el('thead', { role: 'rowgroup' },
            el('tr', { role: 'row' },
              ...columns.map(text => el('th', { role: 'columnheader', scope: 'col', text })))
          ),
          tbody
        )
      )
    );
  }

  function resetSession() {
    state.drafts = {};
    state.hints = {};
    state.locked = {};
    state.confidence = {};
    state.idx = 0;
    state.econ = 'all';
    if (!state.data) return;
    updateChrome();
    renderScout(); renderDrill(); renderResults();
    announce('Session reset. All predictions and hints cleared.');
  }

  function bindEvents() {
    const tabOrder = ['scout', 'drill', 'results'];
    tabOrder.forEach((key, i) => {
      const tab = $('tab-' + key);
      tab.addEventListener('click', () => setView(key));
      tab.addEventListener('keydown', (e) => {
        let next = -1;
        if (e.key === 'ArrowRight') next = (i + 1) % tabOrder.length;
        else if (e.key === 'ArrowLeft') next = (i + tabOrder.length - 1) % tabOrder.length;
        else if (e.key === 'Home') next = 0;
        else if (e.key === 'End') next = tabOrder.length - 1;
        if (next >= 0) {
          e.preventDefault();
          const target = tabOrder[next];
          setView(target);
          $('tab-' + target).focus();
        }
      });
    });

    for (const btn of $('econ-filter').querySelectorAll('[data-econ]')) {
      btn.addEventListener('click', () => {
        state.econ = btn.getAttribute('data-econ') || 'all';
        if (state.data) renderScout();
      });
    }

    const goDrill = () => {
      if (!state.data || !state.data.drills.length) return;
      state.idx = firstUnlockedIdx();
      setView('drill');
    };
    $('start-drill').addEventListener('click', goDrill);
    $('results-resume').addEventListener('click', goDrill);
    $('reset-btn').addEventListener('click', resetSession);
    document.addEventListener('keydown', (e) => {
      if (state.view !== 'drill' || !state.data || !state.data.drills.length) return;
      const d = state.data.drills[state.idx];
      const action = TacticalExtras.keyFor(e, Boolean(state.locked[d.id]));
      if (action.startsWith('choose:') && !state.locked[d.id]) {
        const key = action.slice(7); const radio = $('drill-body').querySelector('input[value="' + key + '"]');
        if (radio && !radio.disabled) { e.preventDefault(); radio.click(); }
      } else if (action === 'lock' && $('lock-btn') && !$('lock-btn').disabled) {
        e.preventDefault(); $('lock-btn').click();
      } else if (action === 'next' && state.locked[d.id] && $('next-btn') && !$('next-btn').disabled) {
        e.preventDefault(); $('next-btn').click();
      }
    });
  }

  async function init() {
    bindEvents();
    try {
      const res = await fetch('/api/tactical', { headers: { Accept: 'application/json' } });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      if (!data || !data.scout || !data.scout.overall || !Array.isArray(data.drills)) {
        throw new Error('Unexpected /api/tactical schema');
      }
      state.data = data;
      updateChrome();
      renderScout();
    } catch (err) {
      const box = $('load-error');
      box.textContent = 'Unable to load /api/tactical (' + err.message + '). Ensure the local server is running and reload.';
      box.hidden = false;
      $('context-line').textContent = 'Unavailable';
      $('start-drill').disabled = true;
      $('results-resume').disabled = true;
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
