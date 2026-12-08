(function (global) {
  'use strict';
  /* 月間の予定 (text calendar) + optional plan times.
     Plan times are optional fields on `plans` records: startTime / endTime ("HH:MM").
     Records without them behave exactly as before (all-day). No DB schema change. */
  const COLORS = ['#2563eb', '#8b5cf6', '#10b981', '#f59e0b', '#ef4444', '#ec4899'];
  const pad = (n) => String(n).padStart(2, '0');
  const key = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const WDN = ['日', '月', '火', '水', '木', '金', '土'];
  const weekStart = () => (localStorage.getItem('weekStart') === '1' ? 1 : 0);

  /* "9:05" / "09:05" / "09:05:00" -> "09:05"; anything else -> '' */
  function normTime(t) {
    if (typeof t !== 'string') return '';
    const m = t.trim().match(/^(\d{1,2}):(\d{2})(?::\d{2})?$/);
    if (!m) return '';
    const h = +m[1], mi = +m[2];
    if (h > 23 || mi > 59) return '';
    return `${pad(h)}:${m[2]}`;
  }
  const startOf = (p) => p.start;
  const endOf = (p) => (p.end && p.end > p.start ? p.end : p.start);
  const isBig = (p) => p.type === 'big';
  const colorOf = (p) => (/^#[0-9a-f]{6}$/i.test(p.color || '') ? p.color : isBig(p) ? COLORS[0] : COLORS[3]);

  /* Compact time for the small month cells: "14:00" -> "14", "14:30" -> "14:30". */
  function shortT(t) { return t ? t.replace(/^0/, '') : t; }
  /* Time shown for a plan on a given day (short = compact month-cell form).
     - single day: "14:00" / "14:00–15:30" / "〜15:30" (end time only); '' when untimed
     - multi-day: start day "14:00→", last day "→11:00", middle days '' */
  function dayTime(p, k, short) {
    let st = normTime(p.startTime), et = normTime(p.endTime);
    if (short) { st = shortT(st); et = shortT(et); }
    const s = startOf(p), e = endOf(p);
    if (s === e) {
      if (st && et) return short ? st : `${st}–${et}`;
      if (st) return st;
      if (et) return `〜${et}`;
      return '';
    }
    if (k === s) return st ? `${st}→` : '';
    if (k === e) return et ? `→${et}` : '';
    return '';
  }
  /* Sort key within a day: untimed (all-day) first, then by the time relevant to that day. */
  function sortTime(p, k) {
    const st = normTime(p.startTime), et = normTime(p.endTime);
    const s = startOf(p), e = endOf(p);
    if (k === s) return st || (s === e ? et : '') || '';
    if (k === e) return et || '';
    return '';
  }
  function cmpOnDay(k) {
    return (a, b) => {
      const ta = sortTime(a, k), tb = sortTime(b, k);
      if (!ta !== !tb) return ta ? 1 : -1;
      return ta.localeCompare(tb) || (isBig(a) === isBig(b) ? 0 : isBig(a) ? -1 : 1)
        || String(a.title || '').localeCompare(String(b.title || ''), 'ja');
    };
  }
  function covers(p, k) { return !!p.start && startOf(p) <= k && k <= endOf(p); }
  function plansOnDay(plans, k) { return plans.filter((p) => covers(p, k)).sort(cmpOnDay(k)); }

  /* Compact label for gantt bars: "14:00 タイトル" / "14:00–15:30 タイトル" / "14:00→ タイトル". '' if untimed. */
  function ganttTime(p) {
    return dayTime(p, startOf(p)) || (endOf(p) !== startOf(p) && normTime(p.endTime) ? `→${normTime(p.endTime)}` : '');
  }

  /* ---------- month grid ---------- */
  let openDay = null; // day key shown in the day dialog
  async function render(anchor) {
    const grid = document.getElementById('mp-grid');
    if (!grid) return;
    const y = anchor.getFullYear(), m = anchor.getMonth();
    const ws = weekStart();
    const wd = document.getElementById('mp-weekdays');
    wd.innerHTML = '';
    for (let i = 0; i < 7; i++) {
      const d = (i + ws) % 7;
      const s = document.createElement('span');
      s.textContent = WDN[d];
      if (d === 0) s.className = 'sun'; else if (d === 6) s.className = 'sat';
      wd.appendChild(s);
    }
    const plans = (await DB.getAll('plans')).filter((p) => p.start);
    const todayK = key(new Date());
    const lead = (new Date(y, m, 1).getDay() - ws + 7) % 7;
    const dim = new Date(y, m + 1, 0).getDate();
    const weeks = Math.ceil((lead + dim) / 7);
    grid.style.gridTemplateRows = `repeat(${weeks}, minmax(0, 1fr))`;
    let h = '';
    for (let i = 0; i < weeks * 7; i++) {
      const d = new Date(y, m, 1 - lead + i);
      const k = key(d);
      const out = d.getMonth() !== m;
      const hol = Holidays.name(k);
      const dow = d.getDay();
      const cls = ['mp-cell', out ? 'out' : '', dow === 0 || hol ? 'sun' : dow === 6 ? 'sat' : '', hol ? 'holiday' : '', k === todayK ? 'today' : ''].filter(Boolean).join(' ');
      const items = plansOnDay(plans, k);
      h += `<button type="button" class="${cls}" data-date="${k}" aria-label="${d.getMonth() + 1}月${d.getDate()}日 予定${items.length}件">`;
      h += `<span class="mp-num">${d.getDate()}</span><span class="mp-evs">`;
      for (const p of items) {
        const t = dayTime(p, k, true);
        h += `<span class="mp-ev ${isBig(p) ? 'big' : 'small'}" style="--c:${colorOf(p)}"><span class="mp-t">${t ? `<b>${esc(t)}</b> ` : ''}${esc(p.title || '')}</span></span>`;
      }
      h += '</span></button>';
    }
    grid.innerHTML = h;
    fitCells();
    if (openDay && document.getElementById('modal-mpday').open) await renderDayList(openDay);
  }

  /* Show as many items as fit in each cell; if some don't fit, drop the last shown ones
     to make room for a "+N" line. */
  function fitCells() {
    document.querySelectorAll('#mp-grid .mp-cell').forEach((cell) => {
      const box = cell.querySelector('.mp-evs');
      const old = box.querySelector('.mp-more'); if (old) old.remove();
      const evs = Array.from(box.querySelectorAll('.mp-ev'));
      evs.forEach((e) => { e.hidden = false; });
      if (!evs.length) return;
      const avail = box.clientHeight;
      const fits = () => box.scrollHeight <= avail + 1;
      if (fits()) return;
      const more = document.createElement('span');
      more.className = 'mp-more';
      box.appendChild(more);
      let shown = evs.length;
      while (shown > 0) {
        shown--;
        evs[shown].hidden = true;
        more.textContent = `+${evs.length - shown}`;
        if (fits()) break;
      }
    });
  }

  /* ---------- day list dialog ---------- */
  function fmtDay(k) {
    const d = new Date(k + 'T00:00:00');
    return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日（${WDN[d.getDay()]}）`;
  }
  function md(k) { const d = new Date(k + 'T00:00:00'); return `${d.getMonth() + 1}/${d.getDate()}`; }
  async function renderDayList(k) {
    const plans = (await DB.getAll('plans')).filter((p) => p.start);
    const items = plansOnDay(plans, k);
    document.getElementById('mpday-title').textContent = fmtDay(k);
    const ul = document.getElementById('mpday-list');
    ul.innerHTML = items.map((p) => {
      const t = dayTime(p, k);
      const s = startOf(p), e = endOf(p);
      const span = s !== e ? `${md(s)}〜${md(e)}` : '';
      const meta = [isBig(p) ? '大事' : '小さな用事', t ? '' : '終日', span].filter(Boolean).join(' ・ ');
      return `<li><button type="button" class="mpday-item ${isBig(p) ? 'big' : 'small'}" data-id="${esc(p.id)}" style="--c:${colorOf(p)}">
        <span class="mpday-time">${t ? esc(t) : '終日'}</span>
        <span class="mpday-body"><span class="mpday-title">${p.icon ? esc(p.icon) + ' ' : ''}${esc(p.title || '')}</span><small>${esc(meta)}</small></span>
      </button></li>`;
    }).join('');
    document.getElementById('mpday-empty').hidden = items.length > 0;
  }
  async function showDay(k) {
    openDay = k;
    await renderDayList(k);
    document.getElementById('modal-mpday').showModal();
  }

  function init() {
    const grid = document.getElementById('mp-grid');
    if (!grid) return;
    grid.addEventListener('click', (e) => {
      const c = e.target.closest('.mp-cell'); if (c) showDay(c.dataset.date);
    });
    document.getElementById('mpday-close').addEventListener('click', () => document.getElementById('modal-mpday').close());
    document.getElementById('modal-mpday').addEventListener('close', () => { openDay = null; });
    document.getElementById('mpday-list').addEventListener('click', async (e) => {
      const b = e.target.closest('.mpday-item'); if (!b) return;
      const p = await DB.get('plans', b.dataset.id);
      if (p) Gantt.openForm(p);
    });
    document.getElementById('mpday-add').addEventListener('click', () => {
      const k = openDay;
      Gantt.openForm(null, k);
    });
    let rt;
    window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(fitCells, 100); });
  }

  global.MonthPlan = { init, render, fitCells, normTime, dayTime, ganttTime, plansOnDay, cmpOnDay };
})(window);
