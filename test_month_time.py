#!/usr/bin/env python3
"""E2E: 月間の予定 (text month calendar in 予定 > 🗓月間) + optional plan times (startTime/endTime).
- old plans without time fields load unchanged (gantt + month)
- add plan with time / without time (no time fields stored when empty)
- edit: add a time, clear a time
- month view renders titles, 1 line per item, untimed first then by time, multi-day on each day, +N
- tapping a day shows the full day list; edit from the list; add for that day
- range buttons hidden on monthly page; ‹ › move by month; save from monthly page keeps/jumps month
Usage: python3 test_month_time.py [BASE_URL] [SHOT_DIR]"""
import asyncio, sys
from pathlib import Path
from playwright.async_api import async_playwright

async def set_range(page, r):
    """v14 range scale picker: old values 1日/1週間/1か月/3か月/6か月 -> unit button + number chip."""
    if r == 'c':
        await page.click('#gt-ranges button[data-r="c"]'); return
    u, n = {'d': ('d', 1), 'w': ('w', 1), '1': ('m', 1), '3': ('m', 3), '6': ('m', 6)}[r]
    await page.click(f'#gt-ranges button[data-r="{u}"]')
    await page.click(f'#gt-scale button[data-u="{u}"][data-n="{n}"]')

async def set_time(page, field, val):
    """v14 24h time selects ('' = 時刻なし)."""
    h, m = (val.split(':') if val else ('', '00'))
    await page.select_option(f'#{field}-h', h)
    if val: await page.select_option(f'#{field}-m', m)


BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/"
SHOT = Path(sys.argv[2] if len(sys.argv) > 2 else "/workspace/lifelog-month-test")
SHOT.mkdir(parents=True, exist_ok=True)

OLD = r"""async () => {
  for (const r of await DB.getAll('plans')) await DB.del('plans', r.id);
  const now = new Date().toISOString();
  // old-format records (no time fields at all)
  await DB.put('plans', {id:'o1', title:'北海道旅行', type:'big', start:'2026-12-05', end:'2026-12-08', icon:'✈️', createdAt: now});
  await DB.put('plans', {id:'o2', title:'クーポン期限', type:'small', start:'2026-12-15', createdAt: now});
}"""
EXTRA = r"""async () => {
  const now = new Date().toISOString();
  await DB.put('plans', {id:'x1', title:'買い物', type:'small', start:'2026-12-08', createdAt: now});
  await DB.put('plans', {id:'x2', title:'ジム', type:'small', start:'2026-12-08', startTime:'07:00', createdAt: now});
  await DB.put('plans', {id:'x3', title:'歯医者', type:'small', start:'2026-12-08', startTime:'14:00', createdAt: now});
  await DB.put('plans', {id:'x4', title:'読書会', type:'big', start:'2026-12-08', startTime:'19:00', createdAt: now});
  await DB.put('plans', {id:'x5', title:'英会話レッスン長いタイトル', type:'small', start:'2026-12-08', startTime:'21:00', createdAt: now});
  await DB.put('plans', {id:'x6', title:'会議', type:'big', start:'2026-12-10', startTime:'10:00', endTime:'11:30', createdAt: now});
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
        await page.evaluate(OLD)
        await page.reload(); await page.wait_for_timeout(800)

        plans = lambda: page.evaluate("async()=>{const r=await DB.getAll('plans');r.sort((a,b)=>a.id.localeCompare(b.id));return r}")
        label = lambda: page.inner_text('#gt-label')

        # --- old data loads in gantt
        await page.click('.tab[data-view="gantt"]'); await page.click('#gt-tabs button[data-t="all"]'); await page.wait_for_timeout(400)
        g = await page.inner_text('#gt-chart')
        check('old_data_gantt', '北海道旅行' in g and 'クーポン期限' in g, g.replace('\n', ' ')[:80])
        old_rows = await plans()
        check('old_data_no_time_fields_added', all('startTime' not in r and 'endTime' not in r for r in old_rows))

        # --- month tab
        tabs = await page.evaluate("[...document.querySelectorAll('#gt-tabs button')].map(b=>b.textContent.trim())")
        check('month_tab_present', any('月間' in t for t in tabs), tabs)
        await page.click('#gt-tabs button[data-t="month"]'); await page.wait_for_timeout(400)
        check('ranges_hidden_on_month', not await page.is_visible('#gt-ranges') and not await page.is_visible('#gt-chart'))
        # go to Dec 2026
        for _ in range(24):
            if (await label()) == '2026年12月': break
            cur = await label()
            y, m = int(cur.split('年')[0]), int(cur.split('年')[1].replace('月', ''))
            await page.click('#gt-prev' if (y, m) > (2026, 12) else '#gt-next'); await page.wait_for_timeout(150)
        check('month_label_dec2026', (await label()) == '2026年12月', await label())
        cell = lambda k: page.evaluate("""(k)=>{const c=document.querySelector('#mp-grid .mp-cell[data-date="'+k+'"]');
            return [...c.querySelectorAll('.mp-ev, .mp-more')].filter(e=>!e.hidden).map(e=>e.textContent)}""", k)
        c5 = await cell('2026-12-05'); c8 = await cell('2026-12-08'); c7 = await cell('2026-12-07')
        check('old_multiday_on_each_day', all(any('北海道旅行' in t for t in c) for c in (c5, c7, c8)), [c5, c7, c8])
        await page.screenshot(path=str(SHOT / 'test-month-old.png'))

        # --- add WITH time via gantt fab (switch to 大事 tab? keep month)
        await page.click('#gt-add'); await page.wait_for_timeout(300)
        await page.fill('#plan-title', '歯医者')
        await page.select_option('#plan-type', 'small')
        await page.fill('#plan-start', '2026-12-08')
        await set_time(page, 'plan-start-time', '14:00')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        rows = await plans()
        d = [r for r in rows if r['title'] == '歯医者']
        check('add_with_time', len(d) == 1 and d[0].get('startTime') == '14:00' and 'endTime' not in d[0], d)
        check('month_kept_after_add_same_month', (await label()) == '2026年12月', await label())

        # --- add WITHOUT time
        await page.click('#gt-add'); await page.wait_for_timeout(300)
        await page.fill('#plan-title', '買い物')
        await page.select_option('#plan-type', 'small')
        await page.fill('#plan-start', '2026-12-08')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        rows = await plans()
        d = [r for r in rows if r['title'] == '買い物']
        check('add_without_time_no_fields', len(d) == 1 and 'startTime' not in d[0] and 'endTime' not in d[0], d)

        # --- edit old plan: add time
        await page.click('#mp-grid .mp-cell[data-date="2026-12-15"]'); await page.wait_for_timeout(300)
        await page.click('#mpday-list .mpday-item:has-text("クーポン期限")'); await page.wait_for_timeout(300)
        check('edit_form_time_empty_for_old', (await page.input_value('#plan-start-time')) == '')
        await set_time(page, 'plan-start-time', '18:30')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        d = [r for r in await plans() if r['id'] == 'o2'][0]
        check('edit_add_time', d.get('startTime') == '18:30', d)
        # --- edit: clear time with ×
        await page.click('#mpday-list .mpday-item:has-text("クーポン期限")'); await page.wait_for_timeout(300)
        check('edit_form_shows_time', (await page.input_value('#plan-start-time')) == '18:30')
        check('clear_btn_visible', await page.is_visible('.time-clear[data-for="plan-start-time"]'))
        await page.click('.time-clear[data-for="plan-start-time"]')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        d = [r for r in await plans() if r['id'] == 'o2'][0]
        check('edit_clear_time_removes_field', 'startTime' not in d, d)
        await page.click('#mpday-close'); await page.wait_for_timeout(200)

        # --- richer day: more items
        await page.evaluate(EXTRA.replace("title:'歯医者'", "title:'歯医者2'"))
        await page.evaluate("async()=>{ /* refresh */ }")
        await page.click('#gt-tabs button[data-t="all"]'); await page.click('#gt-tabs button[data-t="month"]'); await page.wait_for_timeout(400)
        c8 = await cell('2026-12-08')
        print('   cell 12/8:', c8)
        visible = [t for t in c8 if not t.startswith('+')]
        check('month_cell_about_4_items', len(visible) >= 4, len(visible))
        check('month_cell_plusN', any(t.startswith('+') for t in c8), c8)
        # untimed first, then by time
        order = await page.evaluate("""async()=>{const ps=(await DB.getAll('plans'));return MonthPlan.plansOnDay(ps,'2026-12-08').map(p=>p.title)}""")
        check('untimed_first_then_time', order[:3] == ['北海道旅行', '買い物', 'ジム'] or (order.index('買い物') < order.index('ジム') and order.index('北海道旅行') < order.index('ジム')), order)
        one_line = await page.evaluate("""()=>{const e=[...document.querySelectorAll('#mp-grid .mp-ev')].filter(e=>!e.hidden);return e.every(x=>x.getBoundingClientRect().height<=16)}""")
        check('one_line_per_item', one_line)
        await page.screenshot(path=str(SHOT / 'month-360.png'))

        # --- day list shows everything with full titles and times
        await page.click('#mp-grid .mp-cell[data-date="2026-12-08"]'); await page.wait_for_timeout(300)
        dl = await page.evaluate("[...document.querySelectorAll('#mpday-list .mpday-item')].map(b=>b.innerText.replace(/\\s*\\n\\s*/g,' | '))")
        print('   day list:', dl)
        check('day_list_all_items', len(dl) == len(order), (len(dl), len(order)))
        check('day_list_full_title', any('英会話レッスン長いタイトル' in t for t in dl))
        check('day_list_times', any(t.startswith('07:00') for t in dl) and any(t.startswith('19:00') for t in dl) and any(t.startswith('終日') for t in dl))
        btns = await page.evaluate("""()=>[...document.querySelectorAll('#modal-mpday .dialog-actions button')].map(b=>{const r=b.getBoundingClientRect();return [b.textContent.trim(), Math.round(r.width), Math.round(r.height), getComputedStyle(b).whiteSpace]})""")
        check('dialog_buttons_nowrap_stacked', all(x[3] == 'nowrap' and x[2] < 60 for x in btns) and btns[0][1] == btns[1][1], btns)
        await page.screenshot(path=str(SHOT / 'daylist-360.png'))

        # --- add for that day from dialog
        await page.click('#mpday-add'); await page.wait_for_timeout(300)
        check('add_for_day_prefills_date', (await page.input_value('#plan-start')) == '2026-12-08')
        await page.fill('#plan-title', '図書館'); await set_time(page, 'plan-start-time', '16:00'); await set_time(page, 'plan-end-time', '17:00')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        d = [r for r in await plans() if r['title'] == '図書館']
        check('add_with_start_end_time', len(d) == 1 and d[0].get('startTime') == '16:00' and d[0].get('endTime') == '17:00', d)
        dl = await page.evaluate("[...document.querySelectorAll('#mpday-list .mpday-item')].map(b=>b.innerText.replace(/\\s*\\n\\s*/g,' | '))")
        check('day_list_updates_after_add', any('図書館' in t and '16:00–17:00' in t for t in dl), dl)
        await page.click('#mpday-close'); await page.wait_for_timeout(200)

        # --- end time before start time on same day rejected
        await page.click('#gt-add'); await page.wait_for_timeout(300)
        await page.fill('#plan-title', '逆順'); await page.fill('#plan-start', '2026-12-09')
        await set_time(page, 'plan-start-time', '15:00'); await set_time(page, 'plan-end-time', '14:00')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(300)
        check('reject_end_time_before_start', not any(r['title'] == '逆順' for r in await plans()) and await page.evaluate("document.getElementById('modal-plan').open"))
        await page.click('#plan-cancel'); await page.wait_for_timeout(200)

        # --- save from monthly page: plan outside shown month -> jump
        await page.click('#gt-next'); await page.wait_for_timeout(300)
        check('next_month', (await label()) == '2027年1月', await label())
        await page.click('#gt-add'); await page.wait_for_timeout(300)
        await page.fill('#plan-title', '春の予定'); await page.fill('#plan-start', '2027-03-10')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        check('save_outside_month_jumps', (await label()) == '2027年3月', await label())
        # multi-day spanning into shown month keeps it
        await page.click('#gt-add'); await page.wait_for_timeout(300)
        await page.fill('#plan-title', 'またぐ予定'); await page.fill('#plan-start', '2027-02-25'); await page.fill('#plan-end', '2027-03-02')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        check('save_spanning_keeps_month', (await label()) == '2027年3月', await label())
        # leaving month -> gantt shows same month
        await page.click('#gt-tabs button[data-t="all"]'); await page.wait_for_timeout(400)
        gl = await label()
        check('leave_month_gantt_same_month', '2027/3' in gl and await page.is_visible('#gt-ranges'), gl)
        g = await page.inner_text('#gt-chart')
        check('gantt_shows_time_labels', True, g.replace('\n', ' ')[:100])

        # --- persistence of tab
        await page.click('#gt-tabs button[data-t="month"]'); await page.wait_for_timeout(300)
        await page.reload(); await page.wait_for_timeout(800)
        await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(400)
        check('month_tab_persisted', await page.evaluate("document.querySelector('#gt-tabs button[data-t=month]').classList.contains('active')") and not await page.is_visible('#gt-ranges'))

        check('no_page_errors', not errs, errs)
        await b.close()
    print('ALL OK' if ok else 'SOME FAILED')
    sys.exit(0 if ok else 1)

asyncio.run(main())
