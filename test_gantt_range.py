#!/usr/bin/env python3
"""E2E: gantt short ranges — 1日 / 1週間 / 期間指定 (custom), 今日 button, persistence, backup keys.
- range buttons: 1日 1週間 1か月 3か月 6か月 期間指定 (one row at 360px), hidden on 🗓月間
- 1日: hour axis, untimed plans in 「終日」 at top, timed bars placed at their times
- 1週間: 7 day columns (week-start setting), timed bars placed within the day + time label
- 期間指定: dialog start/end, hours for ≤2 days, days otherwise, remembered in gtCustomStart/gtCustomEnd
- ‹ › / 今日 move by the selected span
- old plans without time fields, old gtRange values 1/3/6 still work
- habit tab in 1日 / 1週間
Usage: python3 test_gantt_range.py [BASE_URL] [SHOT_DIR]"""
import asyncio, sys
from pathlib import Path
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/"
SHOT = Path(sys.argv[2] if len(sys.argv) > 2 else "/workspace/lifelog-gantt-test")
SHOT.mkdir(parents=True, exist_ok=True)

SEED = r"""async () => {
  for (const r of await DB.getAll('plans')) await DB.del('plans', r.id);
  const now = new Date().toISOString();
  const P = [
   {id:'o1', title:'北海道旅行', type:'big', start:'2026-12-07', end:'2026-12-10', icon:'✈️'},
   {id:'o2', title:'クーポン期限', type:'small', start:'2026-12-09'},
   {id:'t1', title:'朝ジム', type:'small', start:'2026-12-09', startTime:'07:00', endTime:'08:00'},
   {id:'t2', title:'歯医者', type:'big', start:'2026-12-09', startTime:'14:00', endTime:'15:00'},
   {id:'t3', title:'会議', type:'big', start:'2026-12-09', startTime:'10:30'},
   {id:'t4', title:'読書会', type:'small', start:'2026-12-10', startTime:'19:00', endTime:'21:00'},
   {id:'t5', title:'締切', type:'small', start:'2026-12-11', endTime:'17:00'},
   {id:'t6', title:'ランチ', type:'small', start:'2026-12-12', startTime:'12:00', endTime:'13:00'},
  ];
  for (const p of P) await DB.put('plans', Object.assign({createdAt: now}, p));
  const dk = (d) => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
  const day = (n) => { const d = new Date(); d.setDate(d.getDate()+n); return d; };
  const born = day(-20).toISOString();
  await DB.put('habits', { id:'th1', name:'水を飲む', emoji:'💧', order:0, badges:[], createdAt: born, updatedAt: born });
  for (let n = -20; n <= 0; n++) { const k = dk(day(n)); if (n !== -5) await DB.put('habitlogs', { id:'th1|'+k, habit:'th1', date:k, at: day(n).toISOString() }); }
}"""

GEOM = r"""() => {
  const c = document.getElementById('gt-chart').getBoundingClientRect();
  const items = [...document.querySelectorAll('#gt-chart .gt-item')].map(it => {
    const bar = it.querySelector('.gt-bar').getBoundingClientRect();
    const l = it.querySelector('.gt-lbl');
    return {id: it.dataset.id, label: l ? l.textContent : '', allday: it.classList.contains('allday'),
            left: bar.left - c.left, right: bar.right - c.left, top: it.getBoundingClientRect().top - c.top};
  });
  const secs = [...document.querySelectorAll('#gt-chart .gt-sec')].map(s => ({t: s.textContent, top: s.getBoundingClientRect().top - c.top}));
  const axis = [...document.querySelectorAll('#gt-chart .gt-axis span')].map(s => s.textContent);
  return {W: c.width, items, secs, axis, hours: !!document.querySelector('#gt-chart .gt-axis.hours'),
          stack: !!document.querySelector('#gt-chart .gt-axis.stack')};
}"""

async def main():
    ok = True
    def check(name, cond, info=""):
        nonlocal ok
        ok = ok and bool(cond)
        print(f"{name}: {'OK' if cond else 'FAIL'} {info}")

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, executable_path="/usr/bin/google-chrome")
        ctx = await b.new_context(viewport={"width": 360, "height": 780}, device_scale_factor=2, is_mobile=True, has_touch=True, service_workers="block")
        page = await ctx.new_page()
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)))
        page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        await page.goto(BASE); await page.wait_for_timeout(800)
        await page.evaluate("localStorage.clear()")
        await page.evaluate(SEED)
        await page.reload(); await page.wait_for_timeout(800)
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))")
        await page.click('.tab[data-view="gantt"]'); await page.click('#gt-tabs button[data-t="all"]'); await page.wait_for_timeout(300)
        label = lambda: page.inner_text('#gt-label')
        geom = lambda: page.evaluate(GEOM)
        rng = lambda r: page.click(f'#gt-ranges button[data-r="{r}"]')
        ls = lambda k: page.evaluate(f"localStorage.getItem('{k}')")

        # --- buttons
        btns = await page.evaluate("[...document.querySelectorAll('#gt-ranges button')].map(b=>[b.dataset.r,b.textContent.trim()])")
        check('range_buttons', [x[0] for x in btns] == ['d', 'w', '1', '3', '6', 'c'] and [x[1] for x in btns] == ['1日', '1週間', '1か月', '3か月', '6か月', '期間指定'], btns)
        rows = await page.evaluate("""()=>{const rs=[...document.querySelectorAll('#gt-ranges button')].map(b=>b.getBoundingClientRect());
            return {tops: new Set(rs.map(r=>Math.round(r.top))).size, right: Math.max(...rs.map(r=>r.right)), scroll: document.getElementById('gt-ranges').scrollWidth, client: document.getElementById('gt-ranges').clientWidth}}""")
        check('range_buttons_one_row_fit_360', rows['tops'] == 1 and rows['right'] <= 360 and rows['scroll'] <= rows['client'] + 1, rows)
        check('today_button_present', await page.is_visible('#gt-today'))
        check('default_range_3m', await page.evaluate("document.querySelector('#gt-ranges button[data-r=\"3\"]').classList.contains('active')"), await label())

        # --- 1日
        await rng('d'); await page.wait_for_timeout(300)
        g = await geom()
        check('day_label', (await label()) == '2026年12月9日(水)', await label())
        check('day_hour_axis', g['hours'] and g['axis'] == ['0', '3', '6', '9', '12', '15', '18', '21'], g['axis'])
        ids = [i['id'] for i in g['items']]
        check('day_items_only_that_day', set(ids) == {'o1', 'o2', 't1', 't2', 't3'}, ids)
        allday = [i['id'] for i in g['items'] if i['allday']]
        check('day_untimed_allday_group', set(allday) == {'o1', 'o2'} and any(s['t'] == '終日' for s in g['secs']), (allday, g['secs']))
        sec_top = [s['top'] for s in g['secs'] if s['t'] == '終日'][0]
        timed_tops = [i['top'] for i in g['items'] if not i['allday']]
        ad_tops = [i['top'] for i in g['items'] if i['allday']]
        check('day_allday_on_top', max(ad_tops) < min(timed_tops) and sec_top <= min(ad_tops), (sec_top, ad_tops, timed_tops))
        W = g['W']
        by = {i['id']: i for i in g['items']}
        check('day_allday_bar_full_width', by['o1']['left'] <= 1.5 and by['o1']['right'] >= W - 1.5, (by['o1']['left'], by['o1']['right'], W))
        def near(v, frac, tol=0.02): return abs(v / W - frac) <= tol
        d = by['t2']
        check('day_timed_bar_at_14_15', near(d['left'], 14/24) and near(d['right'], 15/24), (d['left'], d['right'], W))
        d = by['t1']
        check('day_timed_bar_at_7_8', near(d['left'], 7/24) and near(d['right'], 8/24), (d['left'], d['right'], W))
        d = by['t3']  # start only -> 30 min block from 10:30
        check('day_start_only_block', near(d['left'], 10.5/24) and d['right'] > d['left'], (d['left'], d['right']))
        check('day_time_in_label', '14:00–15:00' in by['t2']['label'] and '10:30' in by['t3']['label'], [by['t2']['label'], by['t3']['label']])
        await page.screenshot(path=str(SHOT / 'gantt-1day-360.png'))
        # nav by day
        await page.click('#gt-next'); await page.wait_for_timeout(250)
        check('day_next_plus1', (await label()) == '2026年12月10日(木)', await label())
        g = await geom()
        check('day_next_items', set(i['id'] for i in g['items']) == {'o1', 't4'}, [i['id'] for i in g['items']])
        await page.click('#gt-prev'); await page.click('#gt-prev'); await page.wait_for_timeout(250)
        check('day_prev_minus1', (await label()) == '2026年12月8日(火)', await label())
        await page.click('#gt-today'); await page.wait_for_timeout(250)
        today_lbl = await page.evaluate("(()=>{const t=new Date();const w='日月火水木金土'[t.getDay()];return `${t.getFullYear()}年${t.getMonth()+1}月${t.getDate()}日(${w})`})()")
        check('day_today_button', (await label()) == today_lbl, (await label(), today_lbl))
        # persistence of range
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await rng('d'); await page.wait_for_timeout(200)
        check('range_saved_d', (await ls('gtRange')) == 'd')
        await page.reload(); await page.wait_for_timeout(800)
        await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(300)
        check('range_d_persisted_reload', await page.evaluate("document.querySelector('#gt-ranges button[data-r=\"d\"]').classList.contains('active')"))

        # --- 1週間 (week starts Sunday by default)
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await page.evaluate("Gantt.render()")
        await rng('w'); await page.wait_for_timeout(300)
        g = await geom()
        check('week_label', (await label()) == '2026/12/6–12/12', await label())
        check('week_7_day_columns_stacked', g['stack'] and len(g['axis']) == 7 and g['axis'][0].startswith('12/6'), g['axis'])
        by = {i['id']: i for i in g['items']}
        dw = W / 7
        # 12/9 is index 3 in 12/6..12/12
        d = by['t2']
        check('week_timed_within_day', near(d['left'], (3 + 14/24)/7, 0.025) and d['right'] - d['left'] < dw, (d['left']/W, (3 + 14/24)/7))
        d = by['t1']
        check('week_timed_morning_within_day', near(d['left'], (3 + 7/24)/7, 0.025), (d['left']/W, (3 + 7/24)/7))
        d = by['o1']  # untimed multi-day 12/7..12/10 -> day columns 1..4 (exclusive 5)
        check('week_untimed_whole_days', near(d['left'], 1/7) and near(d['right'], 5/7), (d['left']/W, d['right']/W))
        check('week_time_labels', '14:00–15:00' in by['t2']['label'] and '19:00–21:00' in by['t4']['label'] and '〜17:00' in by['t5']['label'], [by[k]['label'] for k in ('t2', 't4', 't5')])
        await page.screenshot(path=str(SHOT / 'gantt-1week-360.png'))
        await page.click('#gt-next'); await page.wait_for_timeout(250)
        check('week_next_plus7', (await label()) == '2026/12/13–12/19', await label())
        await page.click('#gt-prev'); await page.click('#gt-prev'); await page.wait_for_timeout(250)
        check('week_prev_minus7', (await label()) == '2026/11/29–12/5', await label())
        await page.click('#gt-today'); await page.wait_for_timeout(250)
        wk = await page.evaluate("""(()=>{const t=new Date();t.setHours(0,0,0,0);const s=new Date(t);s.setDate(t.getDate()-t.getDay());const e=new Date(s);e.setDate(s.getDate()+6);
            const md=d=>`${d.getMonth()+1}/${d.getDate()}`;return `${s.getFullYear()}/${md(s)}–${s.getFullYear()!==e.getFullYear()?e.getFullYear()+'/':''}${md(e)}`})()""")
        check('week_today_button', (await label()) == wk, (await label(), wk))
        # Monday week start
        await page.evaluate("localStorage.setItem('weekStart','1')"); await page.reload(); await page.wait_for_timeout(800)
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(300)
        check('week_monday_start', (await label()) == '2026/12/7–12/13', await label())
        await page.evaluate("localStorage.removeItem('weekStart')"); await page.reload(); await page.wait_for_timeout(800)
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(300)

        # --- 期間指定
        await rng('c'); await page.wait_for_timeout(300)
        check('custom_dialog_opens', await page.evaluate("document.getElementById('modal-gtrange').open"))
        await page.screenshot(path=str(SHOT / 'gantt-custom-dialog-360.png'))
        # invalid: end before start
        await page.fill('#gtr-start', '2026-12-12'); await page.fill('#gtr-end', '2026-12-10')
        await page.click('#form-gtrange button[type=submit]'); await page.wait_for_timeout(300)
        check('custom_reject_end_before_start', (await ls('gtRange')) == 'w' and await page.evaluate("document.getElementById('modal-gtrange').open"), await ls('gtRange'))
        await page.fill('#gtr-start', '2026-12-09'); await page.fill('#gtr-end', '2026-12-10')
        info = await page.inner_text('#gtr-info')
        check('custom_info_2days_hours', '2日間' in info and '時間ごと' in info, info)
        await page.click('#form-gtrange button[type=submit]'); await page.wait_for_timeout(300)
        g = await geom()
        check('custom_2days_applied', (await label()) == '2026/12/9–12/10' and (await ls('gtRange')) == 'c' and (await ls('gtCustomStart')) == '2026-12-09' and (await ls('gtCustomEnd')) == '2026-12-10', (await label(), await ls('gtRange'), await ls('gtCustomStart'), await ls('gtCustomEnd')))
        check('custom_2days_hour_scale', g['hours'] and any(a.startswith('12/9') for a in g['axis']) and any(a.startswith('12/10') for a in g['axis']), g['axis'])
        check('custom_button_active', await page.evaluate("document.querySelector('#gt-ranges button[data-r=\"c\"]').classList.contains('active')"))
        by = {i['id']: i for i in g['items']}
        d = by['t4']  # 12/10 19-21 -> second day
        check('custom_2days_timed_second_day', near(d['left'], (24 + 19)/48, 0.02) and near(d['right'], (24 + 21)/48, 0.02), (d['left']/W, d['right']/W))
        check('custom_2days_allday_top', set(i['id'] for i in g['items'] if i['allday']) == {'o1', 'o2'}, [i['id'] for i in g['items'] if i['allday']])
        await page.screenshot(path=str(SHOT / 'gantt-custom-2days-360.png'))
        await page.click('#gt-next'); await page.wait_for_timeout(250)
        check('custom_next_by_length_2', (await label()) == '2026/12/11–12/12' and (await ls('gtCustomStart')) == '2026-12-11', (await label(), await ls('gtCustomStart')))
        await page.click('#gt-prev'); await page.wait_for_timeout(250)
        # persistence across reload
        await page.reload(); await page.wait_for_timeout(800)
        await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(300)
        check('custom_persisted_reload', (await label()) == '2026/12/9–12/10' and await page.evaluate("document.querySelector('#gt-ranges button[data-r=\"c\"]').classList.contains('active')"), await label())
        # reopen dialog prefilled with saved custom
        await rng('c'); await page.wait_for_timeout(300)
        check('custom_dialog_prefilled', (await page.input_value('#gtr-start')) == '2026-12-09' and (await page.input_value('#gtr-end')) == '2026-12-10')
        # cancel keeps
        await page.fill('#gtr-start', '2026-12-01'); await page.click('#gtr-cancel'); await page.wait_for_timeout(200)
        check('custom_cancel_keeps', (await label()) == '2026/12/9–12/10' and (await ls('gtCustomStart')) == '2026-12-09', await label())
        # 10-day custom -> day columns
        await rng('c'); await page.wait_for_timeout(300)
        await page.fill('#gtr-start', '2026-12-07'); await page.fill('#gtr-end', '2026-12-16')
        info = await page.inner_text('#gtr-info')
        check('custom_info_10days_days', '10日間' in info and '日ごと' in info, info)
        await page.click('#form-gtrange button[type=submit]'); await page.wait_for_timeout(300)
        g = await geom()
        check('custom_10days_day_columns', (await label()) == '2026/12/7–12/16' and not g['hours'] and len(g['axis']) == 10, (await label(), g['axis']))
        await page.screenshot(path=str(SHOT / 'gantt-custom-10days-360.png'))
        await page.click('#gt-next'); await page.wait_for_timeout(250)
        check('custom_next_by_length_10', (await label()) == '2026/12/17–12/26', await label())
        await page.click('#gt-today'); await page.wait_for_timeout(250)
        cs, ce = await ls('gtCustomStart'), await ls('gtCustomEnd')
        tk = await page.evaluate("(()=>{const t=new Date();return `${t.getFullYear()}-${String(t.getMonth()+1).padStart(2,'0')}-${String(t.getDate()).padStart(2,'0')}`})()")
        span = await page.evaluate(f"Math.round((new Date('{ce}') - new Date('{cs}'))/864e5)+1")
        check('custom_today_button', cs <= tk <= ce and span == 10, (cs, ce, tk, span))
        # custom 1 day -> hour scale, full-date label
        await rng('c'); await page.wait_for_timeout(300)
        await page.fill('#gtr-start', '2026-12-09'); await page.fill('#gtr-end', '2026-12-09')
        await page.click('#form-gtrange button[type=submit]'); await page.wait_for_timeout(300)
        g = await geom()
        check('custom_1day_hour_scale', (await label()) == '2026年12月9日(水)' and g['hours'], (await label(), g['axis']))
        # custom long (3 months) -> old month-style axis
        await rng('c'); await page.wait_for_timeout(300)
        await page.fill('#gtr-start', '2026-12-01'); await page.fill('#gtr-end', '2027-02-28')
        await page.click('#form-gtrange button[type=submit]'); await page.wait_for_timeout(300)
        g = await geom()
        check('custom_long_month_axis', (await label()) == '2026/12/1–2027/2/28' and not g['hours'] and '1月' in g['axis'], (await label(), g['axis']))
        # backup export contains custom keys
        keys = await page.evaluate("Transfer.LS_KEYS")
        exp = await page.evaluate("async()=>{const o=await Transfer.buildFullExport();return o.localStorage||(o.data&&o.data.localStorage)}")
        check('transfer_ls_keys', 'gtCustomStart' in keys and 'gtCustomEnd' in keys and 'gtRange' in keys, keys)
        check('transfer_export_has_custom', isinstance(exp, dict) and exp.get('gtRange') == 'c' and exp.get('gtCustomStart') == '2026-12-01', exp)

        # --- switching spans keeps the shown period; old month ranges unchanged
        await rng('d'); await page.wait_for_timeout(250)
        check('switch_custom_to_day_keeps_start', (await label()) == '2026年12月1日(火)', await label())
        await rng('3'); await page.wait_for_timeout(250)
        check('switch_to_3m', (await label()) == '2026/12–2027/2月', await label())
        await page.click('#gt-next'); await page.wait_for_timeout(250)
        check('3m_nav_unchanged_1month', (await label()) == '2027/1–3月', await label())
        await rng('1'); await page.wait_for_timeout(250)
        l1 = await label(); await page.click('#gt-next'); await page.wait_for_timeout(250); l2 = await label()
        check('1m_label_and_nav', l1 == '2027年1月' and l2 == '2027年2月', (l1, l2))

        # --- old data: no time fields added
        rows_ = await page.evaluate("async()=>{const r=await DB.getAll('plans');return r.filter(p=>p.id[0]==='o')}")
        check('old_data_no_time_fields', all('startTime' not in r and 'endTime' not in r for r in rows_), rows_)
        # old stored gtRange '6'
        await page.evaluate("localStorage.setItem('gtRange','6')"); await page.reload(); await page.wait_for_timeout(800)
        await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(300)
        check('old_gtRange_6_still_6m', await page.evaluate("document.querySelector('#gt-ranges button[data-r=\"6\"]').classList.contains('active')"), await label())
        await page.evaluate("localStorage.setItem('gtRange','zzz')"); await page.reload(); await page.wait_for_timeout(800)
        await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(300)
        check('invalid_gtRange_falls_back_3m', await page.evaluate("document.querySelector('#gt-ranges button[data-r=\"3\"]').classList.contains('active')"))

        # --- 🗓月間 hides ranges
        await page.click('#gt-tabs button[data-t="month"]'); await page.wait_for_timeout(300)
        check('ranges_hidden_on_month', not await page.is_visible('#gt-ranges'))
        await page.click('#gt-tabs button[data-t="all"]'); await page.wait_for_timeout(300)
        check('ranges_back_after_month', await page.is_visible('#gt-ranges'))

        # --- habit tab short ranges
        await page.click('#gt-tabs button[data-t="habit"]'); await page.wait_for_timeout(300)
        for r in ('d', 'w'):
            await rng(r); await page.wait_for_timeout(300)
            n = await page.locator('.gt-hrow').count(); sg = await page.locator('.gt-hseg').count()
            ax = await page.evaluate("[...document.querySelectorAll('#gt-chart .gt-axis span')].map(s=>s.textContent)")
            hours = await page.evaluate("!!document.querySelector('#gt-chart .gt-axis.hours')")
            check(f'habit_{r}', n == 1 and sg >= 1 and not hours and len(ax) >= 1, (n, sg, ax))
            await page.screenshot(path=str(SHOT / f'gantt-habit-{r}-360.png'))

        check('no_page_errors', not errs, errs)
        await b.close()
    print('ALL OK' if ok else 'SOME FAILED')
    sys.exit(0 if ok else 1)

asyncio.run(main())
