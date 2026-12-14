(function (global) {
  'use strict';
  // Gantt-style plan view: items {id,title,start,end?,type:'big'|'small',icon?,color}
  const COLORS = ['#2563eb', '#8b5cf6', '#10b981', '#f59e0b', '#ef4444', '#ec4899'];
  const DAY = 864e5;
  let prevTab = null, mpAnchor = null;
  const st = {
    tab: localStorage.getItem('gtTab') || 'all',
    unit: 'm', n: 3, anchor: null, editing: null, groups: [], pop: null
  };
  const pad = (n) => String(n).padStart(2, '0');
  const key = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const parse = (k) => new Date(k + 'T00:00:00');
  const md = (d) => `${d.getMonth() + 1}/${d.getDate()}`;
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  let ctx2d;
  function textW(s, px) {
    ctx2d = ctx2d || document.createElement('canvas').getContext('2d');
    ctx2d.font = `600 ${px}px system-ui, -apple-system, sans-serif`;
    return ctx2d.measureText(s).width;
  }
  function shade(hex, amt) {
    const n = parseInt(hex.slice(1), 16);
    const f = (v) => Math.max(0, Math.min(255, Math.round(v + amt)));
    return `rgb(${f(n >> 16)},${f((n >> 8) & 255)},${f(n & 255)})`;
  }

  /* Display span (gtRange): 'd' = 1日, 'w' = 1週間, '1'/'3'/'6' = months (old values), 'c' = 期間指定.
     Custom range dates live in gtCustomStart / gtCustomEnd (YYYY-MM-DD, both inclusive). */
  const WDN = ['日', '月', '火', '水', '木', '金', '土'];
  /* v14: gtRange = unit + count: 'd1'..'d6' (日), 'w1'..'w3' (週), 'm1','m2','m3','m6','m12' (月), 'c' (期間指定).
     Old saved values map: 'd'→d1, 'w'→w1, '1'→m1, '3'→m3, '6'→m6. Unknown values → m3. */
  const SCALES = { d: [1, 2, 3, 4, 5, 6], w: [1, 2, 3], m: [1, 2, 3, 6, 12] };
  const UNIT_JA = { d: '日', w: '週', m: '月' };
  const scaleText = (u, n) => (u === 'm' ? n + 'か月' : n + UNIT_JA[u]);
  function parseRange(v) {
    if (v === 'c') return { unit: 'c', n: 1 };
    const L = { d: ['d', 1], w: ['w', 1], 1: ['m', 1], 3: ['m', 3], 6: ['m', 6] };
    if (typeof v === 'string' && Object.prototype.hasOwnProperty.call(L, v)) return { unit: L[v][0], n: L[v][1] };
    const m = /^([dwm])(\d{1,2})$/.exec(v || '');
    if (m && SCALES[m[1]].includes(+m[2])) return { unit: m[1], n: +m[2] };
    return { unit: 'm', n: 3 };
  }
  const readRange = () => parseRange(localStorage.getItem('gtRange'));
  const saveRange = () => localStorage.setItem('gtRange', st.unit === 'c' ? 'c' : st.unit + st.n);
  Object.assign(st, readRange());
  const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
  const dayDiff = (a, b) => Math.round((new Date(b.getFullYear(), b.getMonth(), b.getDate()) - new Date(a.getFullYear(), a.getMonth(), a.getDate())) / DAY);
  const wsDay = () => (localStorage.getItem('weekStart') === '1' ? 1 : 0);
  const isKey = (k) => typeof k === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(k) && !isNaN(parse(k));
  function customRange() {
    const a = localStorage.getItem('gtCustomStart'), b = localStorage.getItem('gtCustomEnd');
    if (!isKey(a) || !isKey(b) || b < a) return null;
    return { s: parse(a), last: parse(b) };
  }
  function setCustom(s, last) {
    localStorage.setItem('gtCustomStart', key(s));
    localStorage.setItem('gtCustomEnd', key(last));
  }

  function window_() {
    const a = st.anchor;
    const r = st.unit;
    let s, e;
    if (r === 'd') {
      s = new Date(a.getFullYear(), a.getMonth(), a.getDate()); e = addDays(s, st.n);
    } else if (r === 'w') {
      const d0 = new Date(a.getFullYear(), a.getMonth(), a.getDate());
      s = addDays(d0, -((d0.getDay() - wsDay() + 7) % 7)); e = addDays(s, 7 * st.n);
    } else if (r === 'c') {
      const c = customRange();
      if (c) { s = c.s; e = addDays(c.last, 1); }
      else { s = new Date(a.getFullYear(), a.getMonth(), a.getDate()); e = addDays(s, 7); }
    } else {
      s = new Date(a.getFullYear(), a.getMonth(), 1);
      e = new Date(a.getFullYear(), a.getMonth() + st.n, 1);
    }
    const days = Math.max(1, dayDiff(s, e));
    // hour scale for 1日 and custom ranges of 1–2 days; day scale otherwise
    const scale = days <= 2 ? 'hour' : 'day';
    return { s, e, days, scale };
  }

  /* ---------- plan times as absolute datetimes ---------- */
  const normT = (t) => (window.MonthPlan ? MonthPlan.normTime(t) : '');
  const toMin = (t) => { const n = normT(t); return n ? (+n.slice(0, 2)) * 60 + (+n.slice(3, 5)) : null; };
  const MIN_DUR = 30; // minutes: visual length for a timed plan that has only a start or only an end time
  function atMin(day, m) { return new Date(day.getFullYear(), day.getMonth(), day.getDate(), 0, m); }
  /* Absolute [start, end) in ms of a plan, honouring optional times.
     untimed -> whole days (start 00:00 .. day after end 00:00)
     single day, start only / end only -> MIN_DUR long block from the start / ending at the end time
     multi-day -> start time on the first day (00:00 if none) .. end time on the last day (24:00 if none) */
  function planSpan(p) {
    const ps = parse(p.start), pe = parse(p.end && p.end > p.start ? p.end : p.start);
    const stM = toMin(p.startTime), etM = toMin(p.endTime);
    const timed = stM != null || etM != null;
    const multi = pe > ps;
    let a, b;
    if (!multi) {
      if (stM != null) { a = stM; b = etM != null && etM > stM ? etM : Math.min(1440, stM + MIN_DUR); if (b <= a) b = a + MIN_DUR; }
      else if (etM != null) { b = etM; a = Math.max(0, etM - MIN_DUR); if (b <= a) { b = a + MIN_DUR; } }
      else { a = 0; b = 1440; }
    } else {
      a = stM != null ? stM : 0;
      b = etM != null ? etM : 1440;
    }
    return { a: +atMin(ps, a), b: +atMin(pe, b), timed, allDay: !timed };
  }

  function dowCls(d) {
    const hol = Holidays.name(key(d));
    return hol || d.getDay() === 0 ? 'hol' : d.getDay() === 6 ? 'sat' : '';
  }
  /* Day-column axis label for the day-scale chart (old month ranges, long custom ranges, habits). */
  function dayAxisLabel(d, i, days, dw, ws) {
    const r = st.unit;
    if (r === 'd' && st.n === 1) return i === 0 ? `${md(d)}(${WDN[d.getDay()]})` : '';
    if (r === 'd' || r === 'w' || (r === 'c' && days <= 31)) {
      if (dw >= 40) return `${md(d)}(${WDN[d.getDay()]})`;
      if (dw >= 22) return md(d);
      return d.getDate() === 1 ? `${d.getMonth() + 1}月` : (i % 5 === 0 || d.getDay() === ws ? String(d.getDate()) : '');
    }
    if (r === 'm' && st.n <= 2) return d.getDate() === 1 || d.getDay() === ws ? md(d) : '';
    if (d.getDate() !== 1) return r === 'm' && st.n === 3 && d.getDate() === 15 ? '15' : '';
    if (r === 'm' && st.n >= 12) return d.getMonth() === 0 ? `${d.getFullYear() % 100}/1` : String(d.getMonth() + 1);
    return `${d.getMonth() + 1}月`;
  }
  function planLabel(p) {
    const big = p.type === 'big';
    const ps = parse(p.start), pe = parse(p.end || p.start);
    const gt = window.MonthPlan ? MonthPlan.ganttTime(p) : '';
    return `${gt ? gt + ' ' : ''}${p.icon ? p.icon + ' ' : ''}${p.title}${big ? '' : ' 〆' + md(pe)}${big && p.end && p.end !== p.start ? ` ${md(ps)}–${md(pe)}` : ''}`;
  }
  async function loadPlans(s, e) {
    let all = await DB.getAll('plans');
    all = all.filter((p) => p.start && parse(p.start) < e && parse(p.end || p.start) >= s);
    if (st.tab !== 'all') all = all.filter((p) => p.type === st.tab);
    return all;
  }
  /* Draw one plan row at vertical offset y.
     o: {x0, x1 (px of bar), W, label, dot: px|null, cls} -> html; returns row height */
  function planRow(p, y, o) {
    const big = p.type === 'big';
    const c = p.color || (big ? COLORS[0] : COLORS[3]);
    const label = o.label;
    const fs = big ? 12 : 11;
    const tw = textW(label, fs) + 4;
    const bh = big ? 22 : 6;
    const W = o.W;
    let x0 = o.x0, bw = Math.max(o.x1 - o.x0, o.minW || (big ? 6 : 3));
    if (x0 + bw > W && o.allowOverflow !== true) bw = Math.max(W - x0, 2);
    let pos;
    if (big && bw >= tw + 12) pos = 'in';
    else if (x0 + bw + 6 + tw <= W) pos = 'right';
    else if (x0 - 6 - tw >= 0) pos = 'left';
    else pos = 'above';
    const rh = (big ? 38 : 28) + (pos === 'above' ? 14 : 0);
    const cy = y + rh - (big ? 19 : 14);
    const grad = `linear-gradient(135deg, ${shade(c, 40)}, ${c} 60%, ${shade(c, -25)})`;
    let h = `<div class="gt-item ${big ? 'big' : 'small'}${o.cls ? ' ' + o.cls : ''}" data-id="${esc(p.id)}" style="top:${y}px;height:${rh}px">`;
    h += `<div class="gt-bar" style="left:${x0.toFixed(1)}px;width:${bw.toFixed(1)}px;top:${cy - bh / 2 - y}px;height:${bh}px;background:${grad};--c:${c}${big ? '' : ';opacity:.75'}"></div>`;
    if (o.dot != null) h += `<div class="gt-dot" style="left:${o.dot.toFixed(1)}px;top:${cy - y}px;background:${c};--c:${c}"></div>`;
    const ls = `font-size:${fs}px;`;
    const ly = cy - y;
    if (pos === 'in') h += `<span class="gt-lbl in" style="${ls}left:${(x0 + 6).toFixed(1)}px;top:${ly}px">${esc(label)}</span>`;
    else if (pos === 'right') h += `<span class="gt-lbl" style="${ls}left:${(x0 + bw + (big ? 6 : 10)).toFixed(1)}px;top:${ly}px;color:${shade(c, -40)}">${esc(label)}</span>`;
    else if (pos === 'left') h += `<span class="gt-lbl" style="${ls}left:${(x0 - 6 - tw).toFixed(1)}px;top:${ly}px;color:${shade(c, -40)}">${esc(label)}</span>`;
    else h += `<span class="gt-lbl" style="${ls}left:${Math.max(0, Math.min(W - tw, x0)).toFixed(1)}px;top:9px;color:${shade(c, -40)}">${esc(label)}</span>`;
    h += '</div>';
    return { h, rh };
  }
  const typeOrder = (a, b) => (a.type === b.type ? 0 : a.type === 'big' ? -1 : 1);
  const tOf = (p) => (window.MonthPlan ? (MonthPlan.normTime(p.startTime) || (p.end && p.end > p.start ? '' : MonthPlan.normTime(p.endTime))) : '');
  const oldSort = (a, b) => typeOrder(a, b) || (a.start || '').localeCompare(b.start || '')
    || ((!tOf(a) !== !tOf(b)) ? (tOf(a) ? 1 : -1) : tOf(a).localeCompare(tOf(b)));
  /* v14 manual order: optional numeric p.order. Plans that have one come first (ascending);
     plans without (all old data) keep the previous ordering after them. */
  const hasOrd = (p) => typeof p.order === 'number' && isFinite(p.order);
  const manual = (a, b) => (hasOrd(a) && hasOrd(b) ? a.order - b.order : hasOrd(a) ? -1 : hasOrd(b) ? 1 : 0);
  const viewSort = (a, b) => typeOrder(a, b) || manual(a, b) || oldSort(a, b);
  /* remember the groups of rows drawn (for the 並べ替え dialog): [{name, ids}] in display order */
  function setGroups(list) {
    if (st.tab === 'all') {
      st.groups = [['大事', 'big'], ['小さな用事', 'small']].map(([name, t]) => ({ name, ids: list.filter((p) => p.type === t).map((p) => p.id) })).filter((g) => g.ids.length);
    } else st.groups = [{ name: st.tab === 'small' ? '小さな用事' : '大事', ids: list.map((p) => p.id) }];
  }

  /* Is the part of the plan visible in [s,e) a whole-day block (no time inside the window)? */
  function allDayInWindow(p, s, e) {
    const sp = planSpan(p);
    if (!sp.timed) return true;
    const a = Math.max(sp.a, +s), b = Math.min(sp.b, +e);
    const mid = (t) => { const d = new Date(t); return d.getHours() === 0 && d.getMinutes() === 0; };
    return mid(a) && mid(b);
  }

  /* ---------- hour scale: 1日 / custom 1–2 days ---------- */
  async function renderHours(root, { s, e, days }) {
    const W = root.clientWidth || 312;
    const total = +e - +s;
    const X = (t) => ((t - +s) / total) * W;
    const all = await loadPlans(s, e);
    const ad = all.filter((p) => allDayInWindow(p, s, e)).sort((a, b) => manual(a, b) || oldSort(a, b));
    const tm = all.filter((p) => !allDayInWindow(p, s, e)).sort((a, b) => manual(a, b) || planSpan(a).a - planSpan(b).a || typeOrder(a, b));
    st.groups = [{ name: '終日', ids: ad.map((p) => p.id) }, { name: '時間あり', ids: tm.map((p) => p.id) }].filter((g) => g.ids.length);
    // background: day tint + hour gridlines
    let bg = '';
    for (let i = 0; i < days; i++) {
      const d = addDays(s, i), cls = dowCls(d);
      if (cls) bg += `<i class="gt-col ${cls}" style="left:${X(+d).toFixed(2)}px;width:${(W / days).toFixed(2)}px"></i>`;
    }
    const hw = W / (days * 24);
    let ax = '';
    for (let h = 1; h < days * 24; h++) {
      const major = h % 6 === 0, dayb = h % 24 === 0;
      bg += `<i class="gt-hl${major ? ' major' : ''}${dayb ? ' dayb' : ''}" style="left:${(h * hw).toFixed(2)}px"></i>`;
    }
    for (let h = 0, step = days > 1 ? 6 : 3; h < days * 24; h += step) {
      const d = addDays(s, Math.floor(h / 24)), hod = h % 24;
      // the date label at midnight is wide; skip the 6時 tick right after it
      if (days > 1 && hod === 6) continue;
      const lbl = days > 1 && hod === 0 ? `${md(d)}(${WDN[d.getDay()]})` : String(hod);
      ax += `<span style="left:${(h * hw).toFixed(1)}px" class="${days > 1 && hod === 0 ? 'm' : ''}">${lbl}</span>`;
    }
    let rows = '', y = 0;
    if (ad.length) {
      rows += `<div class="gt-sec allday" style="top:${y}px">終日</div>`; y += 20;
      for (const p of ad) {
        const ps = parse(p.start), pe = addDays(parse(p.end && p.end > p.start ? p.end : p.start), 1);
        const x0 = Math.max(0, X(+ps)), x1 = Math.min(W, X(+pe));
        const big = p.type === 'big';
        // untimed small items: ● deadline marker in the middle of the end day (as in month views)
        let dot = null;
        const peDay = parse(p.end && p.end > p.start ? p.end : p.start);
        if (!big && peDay >= s && +peDay < +e) dot = X(+peDay) + (W / days) / 2;
        const r = planRow(p, y, { x0, x1, W, label: planLabel(p), dot, cls: 'allday' });
        rows += r.h; y += r.rh;
      }
    }
    if (tm.length && ad.length) { rows += `<div class="gt-sec" style="top:${y}px">時間あり</div>`; y += 20; }
    for (const p of tm) {
      const sp = planSpan(p);
      const x0 = Math.max(0, X(sp.a)), x1 = Math.min(W, X(sp.b));
      const r = planRow(p, y, { x0, x1: Math.max(x1, x0), W, label: planLabel(p), dot: null, minW: 4 });
      rows += r.h; y += r.rh;
    }
    const H = Math.max(y, 60);
    const now = new Date();
    let today = '';
    if (+now >= +s && +now < +e) today = `<div class="gt-today now" style="left:${X(+now).toFixed(1)}px"><b>今</b></div>`;
    root.innerHTML = `<div class="gt-axis hours">${ax}</div><div class="gt-body" style="height:${H + 8}px">${bg}${rows}${today}</div>`;
    document.getElementById('gt-help').textContent = '横軸＝時刻。時間なしの予定は上の「終日」に表示。太いバー＝大事 / 細いバー＝小さな用事。タップで編集。';
    document.getElementById('gt-empty').textContent = 'この日の予定はありません';
    document.getElementById('gt-empty').hidden = all.length > 0;
  }

  /* ---------- day columns with timed items placed within the day: 1週間 / custom ≤31 days ---------- */
  async function renderDaysTimed(root, { s, e, days }) {
    const W = root.clientWidth || 312;
    const dw = W / days;
    const X = (t) => ((t - +s) / DAY) * dw;
    const all = (await loadPlans(s, e)).sort(viewSort);
    setGroups(all);
    const ws = wsDay();
    // two-line axis labels (date / weekday) when a day column is too narrow for "12/10(木)"
    const stack = dw < 58 && dw >= 22;
    let bg = '';
    for (let i = 0; i < days; i++) {
      const d = addDays(s, i), cls = dowCls(d);
      bg += `<i class="gt-col ${cls || (i % 2 ? 'stripe' : '')}" style="left:${(i * dw).toFixed(2)}px;width:${dw.toFixed(2)}px;${i ? 'border-left:1px solid var(--border);' : ''}"></i>`;
    }
    let ax = '';
    for (let i = 0; i < days; i++) {
      const d = addDays(s, i);
      const dc = dowCls(d);
      if (stack) {
        ax += stackedDayLabel(d, i, dw);
        continue;
      }
      const lbl = dayAxisLabel(d, i, days, dw, ws);
      if (lbl) ax += `<span style="left:${(i * dw).toFixed(1)}px" class="${d.getDate() === 1 ? 'm' : ''} ${dc}">${lbl}</span>`;
    }
    let rows = '', y = 0, section = null;
    for (const p of all) {
      if (st.tab === 'all' && p.type !== section) {
        section = p.type;
        rows += `<div class="gt-sec" style="top:${y}px">${p.type === 'big' ? '大事' : '小さな用事'}</div>`;
        y += 22;
      }
      const big = p.type === 'big';
      const sp = planSpan(p);
      const x0 = Math.max(0, X(sp.a)), x1 = Math.min(W, X(sp.b));
      const pe = parse(p.end && p.end > p.start ? p.end : p.start);
      let dot = null;
      if (!big && pe >= s) {
        // ● = deadline: end time if given on the last day, otherwise middle of the end day
        const etM = toMin(p.endTime);
        const dt = etM != null ? X(+atMin(pe, etM)) : X(+pe) + dw / 2;
        if (dt <= W) dot = Math.min(W - 5, dt);
      }
      const r = planRow(p, y, { x0, x1, W, label: planLabel(p), dot, minW: sp.timed ? 5 : (big ? 6 : 3) });
      rows += r.h; y += r.rh;
    }
    const H = Math.max(y, 60);
    const t = new Date(); t.setHours(0, 0, 0, 0);
    let today = '';
    if (t >= s && t < e) today = `<div class="gt-today" style="left:${(X(+t) + dw / 2).toFixed(1)}px"><b>今日</b></div>`;
    root.innerHTML = `<div class="gt-axis${stack ? ' stack' : ''}">${ax}</div><div class="gt-body" style="height:${H + 8}px">${bg}${rows}${today}</div>`;
    document.getElementById('gt-help').textContent = '太いバー＝大事 / 細いバー＝小さな用事（●＝期限日）。時間ありの予定は、その日の中で時刻の位置に表示。タップで編集。';
    document.getElementById('gt-empty').textContent = 'この期間の予定はありません';
    document.getElementById('gt-empty').hidden = all.length > 0;
  }

  /* 月間の予定: text calendar sharing the 予定 view's tabs and ‹ › navigation */
  function setMonthMode(on) {
    const root = document.getElementById('gt-chart');
    root.hidden = on;
    document.getElementById('mp-wrap').hidden = !on;
    document.getElementById('gt-ranges').hidden = on;
    if (on) closeScale();
    document.getElementById('gt-tools').hidden = on || st.tab === 'habit';
    document.getElementById('view-gantt').classList.toggle('mp-mode', on);
    document.getElementById('mp-legend').hidden = !on;
    if (on) document.getElementById('gt-empty').hidden = true;
  }
  async function renderMonth() {
    setMonthMode(true);
    if (!mpAnchor) mpAnchor = new Date(st.anchor.getFullYear(), st.anchor.getMonth(), 1);
    document.getElementById('gt-label').textContent = `${mpAnchor.getFullYear()}年${mpAnchor.getMonth() + 1}月`;
    document.getElementById('gt-help').textContent = '各日に予定の名前を表示（入りきらない分は「+N」）。日付をタップすると、その日の予定を全部見られます（編集・追加もできます）。';
    if (window.MonthPlan) await MonthPlan.render(mpAnchor);
  }

  async function render() {
    const root = document.getElementById('gt-chart');
    if (!root) return;
    document.querySelectorAll('#gt-tabs button').forEach((b) => b.classList.toggle('active', b.dataset.t === st.tab));
    st.groups = [];
    syncRangeButtons();
    if (st.tab === 'month') return renderMonth();
    setMonthMode(false);
    const { s, e, days, scale } = window_();
    const last = addDays(e, -1);
    const r = st.unit;
    const ymd = (d) => `${d.getFullYear()}/${md(d)}`;
    const full = (d) => `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日(${WDN[d.getDay()]})`;
    let lblText;
    if (days === 1) lblText = full(s);
    else if (r === 'd' || r === 'w' || r === 'c') lblText = `${ymd(s)}–${s.getFullYear() !== last.getFullYear() ? ymd(last) : md(last)}`;
    else if (st.n === 1) lblText = `${s.getFullYear()}年${s.getMonth() + 1}月`;
    else lblText = `${s.getFullYear()}/${s.getMonth() + 1}–${last.getFullYear() !== s.getFullYear() ? last.getFullYear() + '/' : ''}${last.getMonth() + 1}月`;
    document.getElementById('gt-label').textContent = lblText;
    if (st.tab !== 'habit' && scale === 'hour') return renderHours(root, { s, e, days });
    if (st.tab !== 'habit' && (r === 'd' || r === 'w' || (r === 'c' && days <= 31))) return renderDaysTimed(root, { s, e, days });
    const W = root.clientWidth || 366;
    const dw = W / days;
    const x = (d) => ((d - s) / DAY) * dw;

    document.getElementById('gt-help').textContent = '太いバー＝大事 / 細いバー＝小さな用事（●＝期限日）。タップで編集。';
    let all = st.tab === 'habit' ? [] : await DB.getAll('plans');
    all = all.filter((p) => p.start && parse(p.start) < e && parse(p.end || p.start) >= s);
    if (st.tab !== 'all') all = all.filter((p) => p.type === st.tab);
    all.sort(viewSort);
    setGroups(all);

    // background: weekend/holiday tint + alternating week stripes
    const ws = +(localStorage.getItem('weekStart') || 0);
    let bg = '', wk = 0;
    for (let i = 0; i < days; i++) {
      const d = new Date(s.getFullYear(), s.getMonth(), s.getDate() + i);
      if (d.getDay() === ws && i > 0) wk++;
      const hol = Holidays.name(key(d));
      const cls = hol || d.getDay() === 0 ? 'hol' : d.getDay() === 6 ? 'sat' : wk % 2 ? 'stripe' : '';
      if (cls) bg += `<i class="gt-col ${cls}" style="left:${(i * dw).toFixed(2)}px;width:${dw.toFixed(2) }px"${hol ? ` title="${hol}"` : ''}></i>`;
    }
    // axis
    const stackOld = st.tab === 'habit' && (st.unit === 'w' || st.unit === 'd' || (st.unit === 'c' && days <= 31)) && dw < 58 && dw >= 14;
    let ax = '';
    for (let i = 0; i < days; i++) {
      const d = new Date(s.getFullYear(), s.getMonth(), s.getDate() + i);
      if (stackOld) { ax += stackedDayLabel(d, i, dw); continue; }
      const lbl = dayAxisLabel(d, i, days, dw, ws);
      if (lbl) ax += `<span style="left:${(i * dw).toFixed(1)}px" class="${d.getDate() === 1 ? 'm' : ''}">${lbl}</span>`;
    }

    if (st.tab === 'habit') return renderHabits(root, { s, e, days, W, dw, bg, ax, stack: stackOld });
    let rows = '', y = 0, section = null;
    for (const p of all) {
      if (st.tab === 'all' && p.type !== section) {
        section = p.type;
        rows += `<div class="gt-sec" style="top:${y}px">${p.type === 'big' ? '大事' : '小さな用事'}</div>`;
        y += 22;
      }
      const big = p.type === 'big';
      const c = p.color || (big ? COLORS[0] : COLORS[3]);
      const ps = parse(p.start), pe = parse(p.end || p.start);
      const x0 = Math.max(0, x(ps)), x1 = Math.min(W, x(new Date(+pe + DAY)));
      const gt = window.MonthPlan ? MonthPlan.ganttTime(p) : '';
      const label = `${gt ? gt + ' ' : ''}${p.icon ? p.icon + ' ' : ''}${p.title}${big ? '' : ' 〆' + md(pe)}${big && p.end && p.end !== p.start ? ` ${md(ps)}–${md(pe)}` : ''}`;
      const fs = big ? 12 : 11;
      const tw = textW(label, fs) + 4;
      const bh = big ? 22 : 6;
      const bw = Math.max(x1 - x0, big ? 6 : 3);
      // label placement: inside (big & fits) / right / left / above
      let pos;
      if (big && bw >= tw + 12) pos = 'in';
      else if (x0 + bw + 6 + tw <= W) pos = 'right';
      else if (x0 - 6 - tw >= 0) pos = 'left';
      else pos = 'above';
      const rh = (big ? 38 : 28) + (pos === 'above' ? 14 : 0);
      const cy = y + rh - (big ? 19 : 14);
      const grad = `linear-gradient(135deg, ${shade(c, 40)}, ${c} 60%, ${shade(c, -25)})`;
      let h = `<div class="gt-item ${big ? 'big' : 'small'}" data-id="${esc(p.id)}" style="top:${y}px;height:${rh}px">`;
      h += `<div class="gt-bar" style="left:${x0}px;width:${bw}px;top:${cy - bh / 2 - y}px;height:${bh}px;background:${grad};--c:${c}${big ? '' : ';opacity:.75'}"></div>`;
      if (!big && x(pe) + dw / 2 <= W && pe >= s) h += `<div class="gt-dot" style="left:${Math.min(W - 5, x(pe) + dw / 2)}px;top:${cy - y}px;background:${c};--c:${c}"></div>`;
      const ls = `font-size:${fs}px;`;
      const ly = cy - y;
      if (pos === 'in') h += `<span class="gt-lbl in" style="${ls}left:${x0 + 6}px;top:${ly}px">${esc(label)}</span>`;
      else if (pos === 'right') h += `<span class="gt-lbl" style="${ls}left:${x0 + bw + (big ? 6 : 10)}px;top:${ly}px;color:${shade(c, -40)}">${esc(label)}</span>`;
      else if (pos === 'left') h += `<span class="gt-lbl" style="${ls}left:${x0 - 6 - tw}px;top:${ly}px;color:${shade(c, -40)}">${esc(label)}</span>`;
      else h += `<span class="gt-lbl" style="${ls}left:${Math.max(0, Math.min(W - tw, x0))}px;top:9px;color:${shade(c, -40)}">${esc(label)}</span>`;
      h += '</div>';
      rows += h;
      y += rh;
    }
    const H = Math.max(y, 60);
    const t = new Date(); t.setHours(0, 0, 0, 0);
    let today = '';
    if (t >= s && t < e) today = `<div class="gt-today" style="left:${x(t) + dw / 2}px"><b>今日</b></div>`;
    root.innerHTML = `<div class="gt-axis">${ax}</div><div class="gt-body" style="height:${H + 8}px">${bg}${rows}${today}</div>`;
    document.getElementById('gt-empty').textContent = 'この期間の予定はありません';
    document.getElementById('gt-empty').hidden = all.length > 0;
  }

  /* 12 & 17b: habit Gantt — one row per habit, achieved days as filled segments (consecutive days merged).
     Past days where every habit was achieved are dimmed; missed days are tinted so they stand out. */
  function stackedDayLabel(d, i, dw) {
    const top = d.getDate() === 1 || i === 0 ? md(d) : String(d.getDate());
    return `<span style="left:${(i * dw).toFixed(1)}px;width:${dw.toFixed(1)}px" class="stk ${dowCls(d)}"><b>${top}</b><small>${WDN[d.getDay()]}</small></span>`;
  }
  async function renderHabits(root, { s, e, days, W, dw, bg, ax, stack }) {
    document.getElementById('gt-help').textContent = '緑の帯＝達成した日（連続はつながる）。全部達成した日はうすく、未達の日は赤く表示。タップで習慣タブへ。';
    const ds = await Habits.dayStatus();
    const hs = ds.hs.sort((a, b) => (a.order || 0) - (b.order || 0));
    const t0 = new Date(); t0.setHours(0, 0, 0, 0);
    const todayK = key(t0);
    let rows = '', y = 0;
    for (const h of hs) {
      const set = new Set(ds.logs.filter((l) => l.habit === h.id).map((l) => l.date));
      const born = ds.born[h.id] || '0000-00-00';
      let segs = '', miss = '', n = 0, runStart = -1, runAll = null;
      const flush = (i) => {
        if (runStart < 0) return;
        segs += `<i class="gt-hseg${runAll ? ' all' : ''}" style="left:${(runStart * dw).toFixed(2)}px;width:${Math.max(2, (i - runStart) * dw - (dw > 4 ? 1 : 0)).toFixed(2)}px;--c:${h.color || '#10b981'}"></i>`;
        runStart = -1;
      };
      for (let i = 0; i < days; i++) {
        const d = new Date(s.getFullYear(), s.getMonth(), s.getDate() + i), k = key(d);
        const on = set.has(k), all = k < todayK && ds.allDone(k);
        if (on) {
          n++;
          if (runStart >= 0 && runAll !== all) flush(i);
          if (runStart < 0) { runStart = i; runAll = all; }
        } else {
          flush(i);
          if (k < todayK && k >= born) miss += `<i class="gt-hmiss" style="left:${(i * dw).toFixed(2)}px;width:${dw.toFixed(2)}px"></i>`;
        }
      }
      flush(days);
      rows += `<div class="gt-hrow" data-habit="${esc(h.id)}" style="top:${y}px"><span class="gt-hlbl">${esc((h.emoji ? h.emoji + ' ' : '') + h.name)} <small>${n}日</small></span><div class="gt-htrack">${miss}${segs}</div></div>`;
      y += 40;
    }
    const H = Math.max(y, 60);
    let today = '';
    if (t0 >= s && t0 < e) today = `<div class="gt-today" style="left:${((t0 - s) / DAY) * dw + dw / 2}px"><b>今日</b></div>`;
    root.innerHTML = `<div class="gt-axis${stack ? ' stack' : ''}">${ax}</div><div class="gt-body habit" style="height:${H + 8}px">${bg}${rows}${today}</div>`;
    const empty = document.getElementById('gt-empty');
    empty.textContent = '習慣がありません（習慣タブで追加）';
    empty.hidden = hs.length > 0;
  }

  /* ---------- 期間指定 dialog ---------- */
  function rangeInfo() {
    const a = document.getElementById('gtr-start').value, b = document.getElementById('gtr-end').value;
    const info = document.getElementById('gtr-info');
    if (!isKey(a) || !isKey(b)) { info.textContent = '開始日と終了日を選んでください。'; return; }
    if (b < a) { info.textContent = '終了日が開始日より前です。'; return; }
    const n = dayDiff(parse(a), parse(b)) + 1;
    info.textContent = `${n}日間。${n <= 2 ? '時間ごとの目盛りで表示します。' : '日ごとの目盛りで表示します。'}‹ › はこの日数ずつ移動します。`;
  }
  function openRangeDialog() {
    const c = customRange();
    const w = window_();
    const s0 = c ? c.s : w.s, l0 = c ? c.last : addDays(w.e, -1);
    document.getElementById('gtr-start').value = key(s0);
    document.getElementById('gtr-end').value = key(l0);
    rangeInfo();
    document.getElementById('modal-gtrange').showModal();
  }
  function initRangeDialog() {
    const dlg = document.getElementById('modal-gtrange'); if (!dlg) return;
    ['gtr-start', 'gtr-end'].forEach((id) => document.getElementById(id).addEventListener('input', rangeInfo));
    document.getElementById('gtr-cancel').addEventListener('click', () => dlg.close());
    document.getElementById('form-gtrange').addEventListener('submit', (ev) => {
      ev.preventDefault();
      const a = document.getElementById('gtr-start').value, b = document.getElementById('gtr-end').value;
      if (!isKey(a) || !isKey(b)) { App.toast('開始日と終了日を選んでください'); return; }
      if (b < a) { App.toast('終了日が開始日より前です'); return; }
      setCustom(parse(a), parse(b));
      st.unit = 'c'; saveRange();
      st.anchor = parse(a);
      dlg.close();
      render();
    });
  }

  /* ---------- 日 / 週 / 月 scale picker ---------- */
  function syncRangeButtons() {
    document.querySelectorAll('#gt-ranges button').forEach((b) => {
      const u = b.dataset.r, on = u === st.unit;
      b.classList.toggle('active', on);
      if (u !== 'c') {
        b.textContent = on ? scaleText(u, st.n) : UNIT_JA[u];
        b.setAttribute('aria-expanded', String(st.pop === u));
      }
    });
    const pop = document.getElementById('gt-scale');
    if (pop) pop.hidden = !st.pop;
  }
  function openScale(u) {
    st.pop = u;
    const pop = document.getElementById('gt-scale');
    pop.innerHTML = `<b>${UNIT_JA[u]}の長さ</b>` + SCALES[u].map((n) => `<button type="button" data-u="${u}" data-n="${n}" class="${st.unit === u && st.n === n ? 'on' : ''}">${scaleText(u, n)}</button>`).join('');
    syncRangeButtons();
  }
  function closeScale() { st.pop = null; const pop = document.getElementById('gt-scale'); if (pop) pop.hidden = true; }
  function applyScale(u, n) {
    // keep the period on screen when switching span
    if (st.unit === 'c' || st.unit === 'd' || st.unit === 'w') st.anchor = window_().s;
    st.unit = u; st.n = n; saveRange();
    closeScale();
    return render();
  }

  /* ---------- reorder (並べ替え) & deadline sort (期限が近い順) ---------- */
  async function applyOrder(list) {
    // list: plans in desired global order -> additive numeric 'order' 0..N-1; returns previous values of changed ones
    const prev = [];
    for (let i = 0; i < list.length; i++) {
      const p = list[i];
      if (p.order === i) continue;
      prev.push({ id: p.id, order: hasOrd(p) ? p.order : undefined });
      p.order = i;
      await DB.put('plans', p);
    }
    return prev;
  }
  async function restoreOrder(prev) {
    for (const o of prev) {
      const p = await DB.get('plans', o.id); if (!p) continue;
      if (o.order === undefined) delete p.order; else p.order = o.order;
      await DB.put('plans', p);
    }
  }
  const baseOrder = (a, b) => manual(a, b) || oldSort(a, b) || String(a.id).localeCompare(String(b.id));
  async function moveItem(id, dir) {
    const g = st.groups.find((x) => x.ids.includes(id)); if (!g) return;
    const i = g.ids.indexOf(id), j = i + dir;
    if (j < 0 || j >= g.ids.length) return;
    const all = (await DB.getAll('plans')).sort(baseOrder);
    const byId = new Map(all.map((p) => [p.id, p]));
    const ids = g.ids.slice(); [ids[i], ids[j]] = [ids[j], ids[i]];
    const pos = ids.map((x) => all.findIndex((p) => p.id === x)).sort((a, b) => a - b);
    if (pos.some((x) => x < 0)) return;
    ids.forEach((x, k) => { all[pos[k]] = byId.get(x); });
    await applyOrder(all);
  }
  function openOrderDialog() {
    document.getElementById('modal-gtorder').showModal();
    return fillOrderDialog();
  }
  async function fillOrderDialog(movedId) {
    const box = document.getElementById('gto-list'), top = box.scrollTop;
    const plans = new Map((await DB.getAll('plans')).map((p) => [p.id, p]));
    if (!st.groups.length) { box.innerHTML = '<p class="gto-empty">この表示には並べ替える予定がありません。</p>'; return; }
    box.innerHTML = st.groups.map((g) => `<div class="gto-sec">${esc(g.name)}</div>` + g.ids.map((id, i) => {
      const p = plans.get(id); if (!p) return '';
      const c = p.color || (p.type === 'big' ? COLORS[0] : COLORS[3]);
      return `<div class="gto-row${id === movedId ? ' moved' : ''}" data-id="${esc(id)}"><span class="gto-t" style="--c:${c}"><i></i>${esc(planLabel(p))}</span><button type="button" data-d="-1" aria-label="上へ" ${i === 0 ? 'disabled' : ''}>↑</button><button type="button" data-d="1" aria-label="下へ" ${i === g.ids.length - 1 ? 'disabled' : ''}>↓</button></div>`;
    }).join('')).join('');
    box.scrollTop = top;
  }
  /* deadline = end date (or the start date when there is no end) + end time
     (no end time: the start time of a single-day plan, else end of day) */
  function deadlineKey(p) {
    const multi = p.end && p.end > p.start;
    const d = multi ? p.end : p.start || '9999-99-99';
    const t = normT(p.endTime) || (!multi && normT(p.startTime)) || '24:00';
    return d + ' ' + t;
  }
  function undoToast(msg, undo) {
    const el = document.getElementById('gt-undo-toast');
    el.querySelector('span').textContent = msg; el.hidden = false;
    el.querySelector('button').onclick = async () => { el.hidden = true; await undo(); };
    clearTimeout(el._t); el._t = setTimeout(() => { el.hidden = true; }, 6000);
  }
  async function sortByDeadline() {
    const all = await DB.getAll('plans');
    if (all.length < 2) { App.toast('並べ替える予定がありません'); return; }
    all.sort((a, b) => deadlineKey(a).localeCompare(deadlineKey(b)) || (a.start || '').localeCompare(b.start || '') || baseOrder(a, b));
    const prev = await applyOrder(all);
    await render();
    if (!prev.length) { App.toast('すでに期限が近い順です'); return; }
    undoToast('期限が近い順に並べました', async () => { await restoreOrder(prev); await render(); });
  }

  function openForm(p, defaultDate) {
    st.editing = p || null;
    const today = defaultDate || key(new Date());
    document.getElementById('plan-modal-title').textContent = p ? '予定を編集' : '予定を追加';
    document.getElementById('plan-title').value = p ? p.title : '';
    document.getElementById('plan-icon').value = p ? p.icon || '' : '';
    document.getElementById('plan-type').value = p ? p.type : (st.tab === 'small' ? 'small' : 'big');
    document.getElementById('plan-start').value = p ? p.start : today;
    document.getElementById('plan-end').value = p ? p.end || '' : '';
    setTimeField('plan-start-time', p && window.MonthPlan ? MonthPlan.normTime(p.startTime) : '');
    setTimeField('plan-end-time', p && window.MonthPlan ? MonthPlan.normTime(p.endTime) : '');
    document.getElementById('plan-delete').hidden = !p;
    const col = p ? p.color : null;
    const box = document.getElementById('plan-colors');
    box.innerHTML = COLORS.map((c, i) => `<label><input type="radio" name="plan-color" value="${c}" ${(col ? col === c : i === (document.getElementById('plan-type').value === 'big' ? 0 : 3)) ? 'checked' : ''}><i style="background:${c}"></i></label>`).join('');
    document.getElementById('modal-plan').showModal();
  }

  async function save(ev) {
    ev.preventDefault();
    const start = document.getElementById('plan-start').value;
    let end = document.getElementById('plan-end').value || null;
    if (end && end < start) { App.toast('終了日が開始日より前です'); return; }
    if (end === start) end = null;
    const nt = (v) => (window.MonthPlan ? MonthPlan.normTime(v) : '');
    const startTime = nt(document.getElementById('plan-start-time').value);
    const endTime = nt(document.getElementById('plan-end-time').value);
    if (!end && startTime && endTime && endTime < startTime) { App.toast('終了時刻が開始時刻より前です'); return; }
    const p = Object.assign(st.editing || { id: DB.uid(), createdAt: new Date().toISOString() }, {
      title: document.getElementById('plan-title').value.trim(),
      icon: document.getElementById('plan-icon').value.trim(),
      type: document.getElementById('plan-type').value,
      start, end,
      color: (document.querySelector('input[name=plan-color]:checked') || {}).value
    });
    if (!p.title) return;
    // optional times: store only when set, so untimed plans keep the old format
    if (startTime) p.startTime = startTime; else delete p.startTime;
    if (endTime) p.endTime = endTime; else delete p.endTime;
    await DB.put('plans', p);
    document.getElementById('modal-plan').close();
    if (st.tab === 'month') {
      // stay on the shown month if the plan touches it (incl. multi-day spanning into it), else jump to the plan's start month
      mpAnchor = mpAnchor || new Date(st.anchor.getFullYear(), st.anchor.getMonth(), 1);
      const mStart = key(mpAnchor);
      const mEnd = key(new Date(mpAnchor.getFullYear(), mpAnchor.getMonth() + 1, 0));
      const touches = start <= mEnd && (end || start) >= mStart;
      if (!touches) { const ps = parse(start); mpAnchor = new Date(ps.getFullYear(), ps.getMonth(), 1); }
    } else {
      const w = window_();
      const inWin = parse(start) >= w.s && parse(start) < w.e;
      if (!inWin && st.unit === 'c') { const ps = parse(start); setCustom(ps, addDays(ps, w.days - 1)); }
      st.anchor = st.anchor && inWin ? st.anchor : parse(start);
    }
    render();
  }

  /* v14: 24h time entry = hour select (-- or 00–23) + minute select (5-min steps, plus an existing odd minute).
     The hidden input #plan-start-time / #plan-end-time keeps the stored 'HH:MM' string ('' = no time),
     so saved data stays exactly as before. Independent of the Android locale AM/PM picker. */
  function fillMinutes(sel, keep) {
    const mins = [];
    for (let m = 0; m < 60; m += 5) mins.push(m);
    if (keep != null && !mins.includes(keep)) { mins.push(keep); mins.sort((a, b) => a - b); }
    sel.innerHTML = mins.map((m) => `<option value="${pad(m)}">${pad(m)}</option>`).join('');
  }
  function setTimeField(id, val) {
    const v = normT(val);
    const inp = document.getElementById(id), h = document.getElementById(id + '-h'), m = document.getElementById(id + '-m');
    inp.value = v;
    h.value = v ? v.slice(0, 2) : '';
    fillMinutes(m, v ? +v.slice(3, 5) : null);
    m.value = v ? v.slice(3, 5) : '00';
    m.disabled = !v;
    syncTimeClear();
  }
  function composeTime(id) {
    const inp = document.getElementById(id), h = document.getElementById(id + '-h'), m = document.getElementById(id + '-m');
    if (!h.value) { inp.value = ''; m.disabled = true; m.value = '00'; }
    else { m.disabled = false; inp.value = h.value + ':' + (m.value || '00'); }
    syncTimeClear();
  }
  /* clear buttons (×) next to the optional time inputs */
  function syncTimeClear() {
    document.querySelectorAll('#modal-plan .time-clear').forEach((b) => {
      b.hidden = !document.getElementById(b.dataset.for).value;
    });
  }
  function initTimeFields() {
    const modal = document.getElementById('modal-plan');
    ['plan-start-time', 'plan-end-time'].forEach((id) => {
      fillMinutes(document.getElementById(id + '-m'), null);
      document.getElementById(id + '-h').addEventListener('change', () => composeTime(id));
      document.getElementById(id + '-m').addEventListener('change', () => composeTime(id));
    });
    modal.addEventListener('click', (e) => {
      const b = e.target.closest('.time-clear'); if (!b) return;
      setTimeField(b.dataset.for, '');
    });
    modal.addEventListener('close', () => { if (window.MonthPlan) MonthPlan.render(mpAnchor || new Date()); });
  }

  function init() {
    st.anchor = new Date();
    prevTab = st.tab;
    if (window.MonthPlan) MonthPlan.init();
    initTimeFields();
    document.getElementById('gt-tabs').addEventListener('click', (e) => {
      const t = e.target.dataset.t; if (!t) return;
      st.tab = t;
      // leaving the month view: bring the gantt to the month that was shown
      if (prevTab === 'month' && t !== 'month' && mpAnchor) st.anchor = new Date(mpAnchor.getFullYear(), mpAnchor.getMonth(), 1);
      prevTab = t;
      localStorage.setItem('gtTab', t); render();
    });
    document.getElementById('gt-ranges').addEventListener('click', (e) => {
      const b = e.target.closest('button'); if (!b) return;
      const r = b.dataset.r; if (!['d', 'w', 'm', 'c'].includes(r)) return;
      if (r === 'c') { closeScale(); syncRangeButtons(); openRangeDialog(); return; }
      if (st.pop === r) { closeScale(); syncRangeButtons(); } else openScale(r);
    });
    document.getElementById('gt-scale').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-n]'); if (!b) return;
      applyScale(b.dataset.u, +b.dataset.n);
    });
    document.getElementById('gt-reorder').addEventListener('click', openOrderDialog);
    document.getElementById('gt-deadline').addEventListener('click', sortByDeadline);
    document.getElementById('gto-close').addEventListener('click', () => document.getElementById('modal-gtorder').close());
    document.getElementById('gto-list').addEventListener('click', async (e) => {
      const b = e.target.closest('button[data-d]'); if (!b || b.disabled) return;
      const id = b.closest('.gto-row').dataset.id;
      await moveItem(id, +b.dataset.d);
      await render();
      await fillOrderDialog(id);
    });
    const nav = (dir) => {
      if (st.tab === 'month') { mpAnchor = new Date(mpAnchor.getFullYear(), mpAnchor.getMonth() + dir, 1); render(); return; }
      const w = window_();
      if (st.unit === 'd') st.anchor = addDays(w.s, dir * st.n);
      else if (st.unit === 'w') st.anchor = addDays(w.s, dir * 7 * st.n);
      else if (st.unit === 'c') { const ns = addDays(w.s, dir * w.days); setCustom(ns, addDays(ns, w.days - 1)); st.anchor = ns; }
      else st.anchor = new Date(w.s.getFullYear(), w.s.getMonth() + dir * st.n, 1);
      render();
    };
    document.getElementById('gt-prev').addEventListener('click', () => nav(-1));
    document.getElementById('gt-next').addEventListener('click', () => nav(1));
    document.getElementById('gt-today').addEventListener('click', () => {
      const t = new Date(); const t0 = new Date(t.getFullYear(), t.getMonth(), t.getDate());
      if (st.tab === 'month') mpAnchor = new Date(t0.getFullYear(), t0.getMonth(), 1);
      else if (st.unit === 'c') {
        const w = window_();
        if (!(t0 >= w.s && t0 < w.e)) { setCustom(t0, addDays(t0, w.days - 1)); }
        st.anchor = t0;
      } else st.anchor = t0;
      render();
    });
    initRangeDialog();
    document.getElementById('gt-add').addEventListener('click', () => (st.tab === 'habit' ? Habits.openEditor(null) : openForm()));
    document.getElementById('gt-chart').addEventListener('click', async (e) => {
      if (e.target.closest('.gt-hrow')) { App.showView('habits'); return; }
      const it = e.target.closest('.gt-item'); if (!it) return;
      openForm(await DB.get('plans', it.dataset.id));
    });
    document.getElementById('form-plan').addEventListener('submit', save);
    document.getElementById('plan-cancel').addEventListener('click', () => document.getElementById('modal-plan').close());
    document.getElementById('plan-delete').addEventListener('click', async () => {
      if (!st.editing || !confirm('この予定を削除しますか？')) return;
      await DB.del('plans', st.editing.id);
      document.getElementById('modal-plan').close();
      render();
    });
    window.addEventListener('resize', () => { if (document.getElementById('view-gantt').classList.contains('active')) render(); });
  }

  function showHabits() { st.tab = 'habit'; localStorage.setItem('gtTab', 'habit'); App.showView('gantt'); }
  global.Gantt = { init, render, showHabits, setAnchor: (d) => { st.anchor = d; }, openForm };
})(window);
