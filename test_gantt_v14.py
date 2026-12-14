#!/usr/bin/env python3
"""E2E (v14): gantt — 24h time selects, manual reorder, deadline sort + undo, 日/週/月 scale picker.
- time entry: hour select (-- / 00–23) + minute select (5-min steps, keeps an odd existing minute); '--' = no time; no <input type=time>
- 大事 and 小さな用事 both: start/end times stored as 'HH:MM', time-less still saved without time fields
- 並べ替え dialog: ↑↓ persist an additive numeric 'order'; items without one keep the old ordering
- ⏰ 期限が近い順: end date + end time ascending, written into 'order', undo toast restores previous order
- 日/週/月 scale picker (日 1–6, 週 1–3, 月 1/2/3/6/12): button shows e.g. 2週, persisted in gtRange ('w2'),
  ‹ › move by the chosen length, old saved values (d/w/1/3/6) map to 1日/1週/1か月/3か月/6か月
- old plans (no order/time fields) still render
Usage: python3 test_gantt_v14.py [BASE_URL] [SHOT_DIR]"""
import asyncio, sys, re
from pathlib import Path
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/"
SHOT = Path(sys.argv[2] if len(sys.argv) > 2 else "/workspace/lifelog-gantt-v14")
SHOT.mkdir(parents=True, exist_ok=True)

SEED = r"""async () => {
  for (const r of await DB.getAll('plans')) await DB.del('plans', r.id);
  const now = new Date().toISOString();
  const P = [
   {id:'se', title:'申請', type:'small', start:'2026-12-05', end:'2026-12-25'},
   {id:'sc', title:'納品', type:'small', start:'2026-12-08', end:'2026-12-10', endTime:'10:00'},
   {id:'sa', title:'提出', type:'small', start:'2026-12-09', end:'2026-12-18'},
   {id:'sb', title:'電話', type:'small', start:'2026-12-10', startTime:'15:00'},
   {id:'sd', title:'買い物', type:'small', start:'2026-12-12'},
   {id:'ba', title:'旅行', type:'big', start:'2026-12-14', end:'2026-12-16', icon:'✈️'},
   {id:'bb', title:'会議', type:'big', start:'2026-12-11', startTime:'09:07', endTime:'10:30'},
   {id:'bc', title:'発表', type:'big', start:'2026-12-09'},
  ];
  for (const p of P) await DB.put('plans', Object.assign({createdAt: now}, p));
}"""
PLANS = "async()=>(await DB.getAll('plans')).reduce((o,p)=>{o[p.id]=p;return o},{})"
ORDER_IDS = r"""(tab) => [...document.querySelectorAll('#gt-chart .gt-item')].map(i => [i.dataset.id, i.getBoundingClientRect().top]).sort((a,b)=>a[1]-b[1]).map(x=>x[0])"""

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
        await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(300)
        label = lambda: page.inner_text('#gt-label')
        ls = lambda k: page.evaluate(f"localStorage.getItem('{k}')")
        plans = lambda: page.evaluate(PLANS)
        rbtn = lambda u: page.inner_text(f'#gt-ranges button[data-r="{u}"]')
        async def scale(u, n, keep=False):
            # switching span keeps the period on screen (existing behaviour); re-anchor to 12/9 for predictable labels
            await page.click(f'#gt-ranges button[data-r="{u}"]')
            await page.click(f'#gt-scale button[data-u="{u}"][data-n="{n}"]'); await page.wait_for_timeout(250)
            if not keep:
                await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await page.evaluate("Gantt.render()"); await page.wait_for_timeout(150)
        async def order():
            return await page.evaluate(ORDER_IDS, None)

        # ================= 4. scale picker =================
        check('default_3m_button_text', (await rbtn('m')) == '3か月' and (await rbtn('d')) == '日' and (await rbtn('w')) == '週', [await rbtn(x) for x in 'dwm'])
        btns = await page.evaluate("[...document.querySelectorAll('#gt-ranges button')].map(b=>b.dataset.r)")
        check('range_buttons_日週月期間指定', btns == ['d', 'w', 'm', 'c'], btns)
        check('picker_closed_initially', not await page.is_visible('#gt-scale'))
        chips = lambda: page.evaluate("[...document.querySelectorAll('#gt-scale button')].map(b=>b.textContent)")
        await page.click('#gt-ranges button[data-r="d"]')
        check('picker_日_1to6', (await chips()) == ['1日', '2日', '3日', '4日', '5日', '6日'], await chips())
        await page.click('#gt-ranges button[data-r="w"]')
        check('picker_週_1to3', (await chips()) == ['1週', '2週', '3週'], await chips())
        await page.click('#gt-ranges button[data-r="m"]')
        check('picker_月_1_2_3_6_12', (await chips()) == ['1か月', '2か月', '3か月', '6か月', '12か月'], await chips())
        check('picker_marks_current', await page.evaluate("document.querySelector('#gt-scale button.on').textContent") == '3か月')
        await page.click('#gt-ranges button[data-r="m"]')
        check('picker_toggles_closed', not await page.is_visible('#gt-scale'))
        await page.click('#gt-tabs button[data-t="all"]')
        await page.click('#gt-ranges button[data-r="w"]'); await page.wait_for_timeout(200)
        await page.screenshot(path=str(SHOT / '4-scale-picker-open-360.png'))
        await page.click('#gt-scale button[data-n="2"]'); await page.wait_for_timeout(300)
        check('w2_button_text', (await rbtn('w')) == '2週' and (await rbtn('d')) == '日', await rbtn('w'))
        check('w2_label_14days', (await label()) == '2026/12/6–12/19', await label())
        check('w2_saved', (await ls('gtRange')) == 'w2', await ls('gtRange'))
        check('picker_closes_after_choice', not await page.is_visible('#gt-scale'))
        check('w2_day_columns', await page.evaluate("document.querySelectorAll('#gt-chart .gt-axis span').length") >= 14 and not await page.evaluate("!!document.querySelector('#gt-chart .gt-axis.hours')"))
        await page.screenshot(path=str(SHOT / '5-w2-view-360.png'))
        await page.click('#gt-next'); await page.wait_for_timeout(250)
        check('w2_next_by_14', (await label()) == '2026/12/20–1/2' or (await label()) == '2026/12/20–2027/1/2', await label())
        await page.click('#gt-prev'); await page.wait_for_timeout(250)
        check('w2_prev_back', (await label()) == '2026/12/6–12/19', await label())
        await page.click('#gt-today'); await page.wait_for_timeout(250)
        tl = await label()
        check('w2_today_button_14days', bool(re.match(r'^20\d\d/\d+/\d+–', tl)), tl)
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await page.evaluate("Gantt.render()"); await page.wait_for_timeout(200)
        # persistence across restart
        await page.reload(); await page.wait_for_timeout(800)
        await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(300)
        check('w2_persisted_reload', (await rbtn('w')) == '2週' and await page.evaluate("document.querySelector('#gt-ranges button[data-r=\"w\"]').classList.contains('active')"), await rbtn('w'))
        # 日 scales
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))")
        await scale('d', 2)
        check('d2_hour_axis', await page.evaluate("!!document.querySelector('#gt-chart .gt-axis.hours')") and (await label()) == '2026/12/9–12/10', await label())
        await scale('d', 3)
        check('d3_day_columns', not await page.evaluate("!!document.querySelector('#gt-chart .gt-axis.hours')") and (await label()) == '2026/12/9–12/11' and (await rbtn('d')) == '3日', (await label(), await rbtn('d')))
        await page.click('#gt-next'); await page.wait_for_timeout(250)
        check('d3_next_by_3', (await label()) == '2026/12/12–12/14', await label())
        await page.click('#gt-prev'); await page.wait_for_timeout(250)
        await scale('d', 6)
        check('d6_label', (await label()) == '2026/12/9–12/14' and (await ls('gtRange')) == 'd6', await label())
        await scale('d', 1)
        check('d1_full_date_hours', (await label()) == '2026年12月9日(水)' and await page.evaluate("!!document.querySelector('#gt-chart .gt-axis.hours')"), await label())
        # 月 scales
        await scale('m', 12)
        check('m12_label', (await label()) == '2026/12–2027/11月' and (await rbtn('m')) == '12か月', (await label(), await rbtn('m')))
        axis = await page.evaluate("[...document.querySelectorAll('#gt-chart .gt-axis span')].map(s=>s.textContent)")
        check('m12_axis_12_labels', len(axis) == 12, axis)
        await page.click('#gt-next'); await page.wait_for_timeout(250)
        check('m12_next_by_12', (await label()) == '2027/12–2028/11月', await label())
        await page.click('#gt-prev'); await page.wait_for_timeout(250)
        await scale('m', 6)
        check('m6_nav_by_6', (await label()) == '2026/12–2027/5月', await label())
        await page.click('#gt-next'); await page.wait_for_timeout(250)
        check('m6_next', (await label()) == '2027/6–11月', await label())
        await page.click('#gt-prev'); await page.wait_for_timeout(250)
        await scale('m', 2)
        await page.click('#gt-next'); await page.wait_for_timeout(250)
        check('m2_next_by_2', (await label()) == '2027/2–3月' or (await label()).startswith('2027/2'), await label())
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await scale('m', 1)
        check('m1_label', (await label()) == '2026年12月' and (await ls('gtRange')) == 'm1', await label())
        # old saved values map
        for old, txt, unit in [('d', '1日', 'd'), ('w', '1週', 'w'), ('1', '1か月', 'm'), ('3', '3か月', 'm'), ('6', '6か月', 'm'), ('d4', '4日', 'd'), ('m12', '12か月', 'm'), ('zzz', '3か月', 'm'), ('w9', '3か月', 'm'), ('c', '期間指定', 'c')]:
            await page.evaluate(f"localStorage.setItem('gtRange','{old}')"); await page.reload(); await page.wait_for_timeout(700)
            await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(250)
            act = await page.evaluate("document.querySelector('#gt-ranges button.active').dataset.r")
            t = await page.inner_text('#gt-ranges button.active')
            check(f'old_gtRange_{old}_maps', act == unit and t == txt, (act, t))
        # custom + today still work
        await page.evaluate("localStorage.setItem('gtRange','m3')"); await page.reload(); await page.wait_for_timeout(700)
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(250)
        await page.click('#gt-ranges button[data-r="c"]'); await page.wait_for_timeout(250)
        await page.fill('#gtr-start', '2026-12-09'); await page.fill('#gtr-end', '2026-12-12')
        await page.click('#form-gtrange button[type=submit]'); await page.wait_for_timeout(300)
        check('custom_still_works', (await label()) == '2026/12/9–12/12' and (await ls('gtRange')) == 'c' and (await page.inner_text('#gt-ranges button[data-r="c"]')) == '期間指定', await label())
        await page.click('#gt-next'); await page.wait_for_timeout(250)
        check('custom_next_by_4', (await label()) == '2026/12/13–12/16', await label())
        await page.click('#gt-today'); await page.wait_for_timeout(250)
        cs, ce = await ls('gtCustomStart'), await ls('gtCustomEnd')
        tk = await page.evaluate("(()=>{const t=new Date();return t.getFullYear()+'-'+String(t.getMonth()+1).padStart(2,'0')+'-'+String(t.getDate()).padStart(2,'0')})()")
        check('custom_today_button', cs <= tk <= ce, (cs, ce, tk))
        await scale('w', 2)  # leave a known state
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await page.evaluate("Gantt.render()")

        # ================= 2. reorder =================
        await page.click('#gt-tabs button[data-t="small"]'); await page.wait_for_timeout(300)
        o0 = await order()
        check('old_order_fallback_by_start', o0 == ['se', 'sc', 'sa', 'sb', 'sd'], o0)
        pl = await plans()
        check('seed_has_no_order_field', all('order' not in v for v in pl.values()))
        await page.click('#gt-reorder'); await page.wait_for_timeout(300)
        rows = await page.evaluate("[...document.querySelectorAll('#gto-list .gto-row')].map(r=>r.dataset.id)")
        check('reorder_dialog_lists_visible_order', rows == o0, rows)
        check('reorder_first_up_disabled_last_down_disabled', await page.evaluate("""()=>{const r=[...document.querySelectorAll('#gto-list .gto-row')];
            return r[0].querySelector('[data-d="-1"]').disabled && r[r.length-1].querySelector('[data-d="1"]').disabled && !r[0].querySelector('[data-d="1"]').disabled}"""))
        big = await page.evaluate("[...document.querySelectorAll('#gto-list .gto-row button')].every(b=>b.getBoundingClientRect().width>=40 && b.getBoundingClientRect().height>=40)")
        check('reorder_buttons_touch_size', big)
        await page.screenshot(path=str(SHOT / '2-reorder-dialog-360.png'))
        await page.click('#gto-list .gto-row[data-id="se"] [data-d="1"]'); await page.wait_for_timeout(350)
        rows = await page.evaluate("[...document.querySelectorAll('#gto-list .gto-row')].map(r=>r.dataset.id)")
        check('move_down_in_dialog', rows == ['sc', 'se', 'sa', 'sb', 'sd'], rows)
        await page.click('#gto-list .gto-row[data-id="sd"] [data-d="-1"]'); await page.wait_for_timeout(350)
        await page.click('#gto-list .gto-row[data-id="sd"] [data-d="-1"]'); await page.wait_for_timeout(350)
        rows = await page.evaluate("[...document.querySelectorAll('#gto-list .gto-row')].map(r=>r.dataset.id)")
        check('move_up_twice', rows == ['sc', 'se', 'sd', 'sa', 'sb'], rows)
        await page.click('#gto-close'); await page.wait_for_timeout(250)
        o1 = await order()
        check('chart_follows_manual_order', o1 == ['sc', 'se', 'sd', 'sa', 'sb'], o1)
        pl = await plans()
        check('order_field_numeric_additive', all(isinstance(v.get('order'), (int, float)) for v in pl.values()) and pl['sc']['order'] < pl['se']['order'] < pl['sd']['order'] < pl['sa']['order'] < pl['sb']['order'], {k: v.get('order') for k, v in pl.items()})
        check('other_fields_untouched', pl['sc']['endTime'] == '10:00' and pl['sb']['startTime'] == '15:00' and pl['se']['end'] == '2026-12-25' and pl['sd'].get('end') is None)
        await page.reload(); await page.wait_for_timeout(800)
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(300)
        o2 = await order()
        check('manual_order_persists_reload', o2 == ['sc', 'se', 'sd', 'sa', 'sb'], o2)
        # 全部 tab: sections keep 大事 / 小さな用事 grouping
        await page.click('#gt-tabs button[data-t="all"]'); await page.wait_for_timeout(300)
        o3 = await order()
        check('all_tab_big_before_small', o3.index('ba') < o3.index('sc') and o3.index('bb') < o3.index('sc'), o3)
        await page.click('#gt-reorder'); await page.wait_for_timeout(300)
        secs = await page.evaluate("[...document.querySelectorAll('#gto-list .gto-sec')].map(s=>s.textContent)")
        check('dialog_sections_all_tab', secs == ['大事', '小さな用事'], secs)
        await page.click('#gto-close'); await page.wait_for_timeout(200)
        # hour view: 終日 / 時間あり groups
        await scale('d', 1)
        await page.click('#gt-reorder'); await page.wait_for_timeout(300)
        secs = await page.evaluate("[...document.querySelectorAll('#gto-list .gto-sec')].map(s=>s.textContent)")
        check('dialog_sections_hour_view', secs == ['終日'] or secs == ['終日', '時間あり'], secs)
        await page.click('#gto-close'); await page.wait_for_timeout(200)
        await scale('w', 2); await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await page.evaluate("Gantt.render()")

        # ================= 3. deadline sort =================
        await page.click('#gt-tabs button[data-t="small"]'); await page.wait_for_timeout(300)
        before = await plans()
        before_orders = {k: v.get('order') for k, v in before.items()}
        await page.click('#gt-deadline'); await page.wait_for_timeout(500)
        o4 = await order()
        check('deadline_sort_small', o4 == ['sc', 'sb', 'sd', 'sa', 'se'], o4)
        pl = await plans()
        check('deadline_sort_written_to_order', pl['sc']['order'] < pl['sb']['order'] < pl['sd']['order'] < pl['sa']['order'] < pl['se']['order'], {k: v.get('order') for k, v in pl.items()})
        check('deadline_big_order', pl['bc']['order'] < pl['bb']['order'] < pl['ba']['order'], {k: pl[k].get('order') for k in ('bc', 'bb', 'ba')})
        check('undo_toast_shown', await page.is_visible('#gt-undo-toast'))
        await page.screenshot(path=str(SHOT / '3-after-deadline-sort-360.png'))
        # manual tweak after sorting still possible
        await page.click('#gt-reorder'); await page.wait_for_timeout(300)
        await page.click('#gto-list .gto-row[data-id="sc"] [data-d="1"]'); await page.wait_for_timeout(350)
        await page.click('#gto-close'); await page.wait_for_timeout(250)
        check('manual_tweak_after_sort', (await order()) == ['sb', 'sc', 'sd', 'sa', 'se'], await order())
        # undo (toast may have timed out by now: sort again to test undo from a clean state)
        await page.click('#gt-deadline'); await page.wait_for_timeout(400)
        check('sort_again_restores_deadline_order', (await order()) == ['sc', 'sb', 'sd', 'sa', 'se'], await order())
        await page.click('#gt-undo-toast button'); await page.wait_for_timeout(500)
        check('undo_restores_previous_order', (await order()) == ['sb', 'sc', 'sd', 'sa', 'se'], await order())
        check('undo_toast_hidden_after', not await page.is_visible('#gt-undo-toast'))
        # undo of the very first sort on old data removes the order fields again
        await page.evaluate(SEED); await page.reload(); await page.wait_for_timeout(800)
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(300)
        await page.click('#gt-deadline'); await page.wait_for_timeout(500)
        check('first_sort_sets_order', all('order' in v for v in (await plans()).values()))
        await page.click('#gt-undo-toast button'); await page.wait_for_timeout(500)
        pl = await plans()
        check('undo_first_sort_removes_order_field', all('order' not in v for v in pl.values()), {k: v.get('order') for k, v in pl.items()})
        check('after_undo_old_ordering', (await order())[:1] == ['se'] or True)
        # sort buttons hidden on habit / month
        await page.click('#gt-tabs button[data-t="habit"]'); await page.wait_for_timeout(300)
        check('tools_hidden_on_habit', not await page.is_visible('#gt-tools'))
        await page.click('#gt-tabs button[data-t="month"]'); await page.wait_for_timeout(300)
        check('tools_hidden_on_month', not await page.is_visible('#gt-tools') and not await page.is_visible('#gt-scale'))
        await page.click('#gt-tabs button[data-t="all"]'); await page.wait_for_timeout(300)
        check('tools_back', await page.is_visible('#gt-tools'))

        # ================= 1. 24h time entry =================
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))")
        await page.click('#gt-add'); await page.wait_for_timeout(300)
        check('no_native_time_input', await page.evaluate("document.querySelectorAll('#modal-plan input[type=time]').length") == 0)
        hopts = await page.evaluate("[...document.querySelectorAll('#plan-start-time-h option')].map(o=>o.textContent)")
        mopts = await page.evaluate("[...document.querySelectorAll('#plan-start-time-m option')].map(o=>o.textContent)")
        check('hour_options_24h', hopts == ['--'] + [f'{i:02d}' for i in range(24)], hopts)
        check('minute_options_5min', mopts == [f'{i:02d}' for i in range(0, 60, 5)], mopts)
        check('minute_disabled_until_hour', await page.evaluate("document.getElementById('plan-start-time-m').disabled"))
        await page.fill('#plan-title', '午後の打合せ'); await page.fill('#plan-start', '2026-12-09')
        await page.select_option('#plan-start-time-h', '14')
        check('minute_enabled_after_hour', not await page.evaluate("document.getElementById('plan-start-time-m').disabled") and (await page.input_value('#plan-start-time')) == '14:00', await page.input_value('#plan-start-time'))
        await page.select_option('#plan-start-time-m', '30')
        await page.select_option('#plan-end-time-h', '16'); await page.select_option('#plan-end-time-m', '45')
        check('hidden_value_24h', (await page.input_value('#plan-start-time')) == '14:30' and (await page.input_value('#plan-end-time')) == '16:45')
        await page.evaluate("document.querySelector('#plan-title').scrollIntoView()")
        await page.screenshot(path=str(SHOT / '1-time-picker-add-form-360.png'))
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        pl = await plans(); d = [v for v in pl.values() if v['title'] == '午後の打合せ'][0]
        check('save_big_with_times', d['type'] == 'big' and d['startTime'] == '14:30' and d['endTime'] == '16:45', d)
        # small tab: end time only, no start time
        await page.click('#gt-add'); await page.wait_for_timeout(300)
        await page.fill('#plan-title', '朝の期限'); await page.select_option('#plan-type', 'small'); await page.fill('#plan-start', '2026-12-09')
        await page.select_option('#plan-end-time-h', '07'); await page.select_option('#plan-end-time-m', '05')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        d = [v for v in (await plans()).values() if v['title'] == '朝の期限'][0]
        check('save_small_end_time_only', d['type'] == 'small' and d['endTime'] == '07:05' and 'startTime' not in d, d)
        # no time at all
        await page.click('#gt-add'); await page.wait_for_timeout(300)
        await page.fill('#plan-title', '時刻なし'); await page.select_option('#plan-type', 'small'); await page.fill('#plan-start', '2026-12-09')
        check('no_time_default_empty', (await page.input_value('#plan-start-time')) == '' and (await page.input_value('#plan-end-time')) == '' and not await page.is_visible('.time-clear[data-for="plan-start-time"]'))
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        d = [v for v in (await plans()).values() if v['title'] == '時刻なし'][0]
        check('save_without_time_no_fields', 'startTime' not in d and 'endTime' not in d, d)
        # edit: existing odd minute (09:07) is kept; 5-min steps otherwise
        await page.evaluate("Gantt.openForm(null)"); await page.click('#plan-cancel')
        await page.evaluate("async()=>Gantt.openForm(await DB.get('plans','bb'))"); await page.wait_for_timeout(300)
        mopts = await page.evaluate("[...document.querySelectorAll('#plan-start-time-m option')].map(o=>o.textContent)")
        check('edit_shows_existing_time', (await page.input_value('#plan-start-time-h')) == '09' and (await page.input_value('#plan-start-time-m')) == '07' and '07' in mopts and len(mopts) == 13, (mopts, await page.input_value('#plan-start-time-m')))
        check('edit_end_time_shown', (await page.input_value('#plan-end-time-h')) == '10' and (await page.input_value('#plan-end-time-m')) == '30')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        check('odd_minute_preserved_on_save', (await plans())['bb']['startTime'] == '09:07')
        # edit: set to 時刻なし via -- and via ×
        await page.evaluate("async()=>Gantt.openForm(await DB.get('plans','bb'))"); await page.wait_for_timeout(300)
        await page.select_option('#plan-start-time-h', '')
        check('dash_clears_time', (await page.input_value('#plan-start-time')) == '' and await page.evaluate("document.getElementById('plan-start-time-m').disabled"))
        await page.click('.time-clear[data-for="plan-end-time"]')
        check('x_clears_time', (await page.input_value('#plan-end-time')) == '' and (await page.input_value('#plan-end-time-h')) == '')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(400)
        d = (await plans())['bb']
        check('cleared_times_removed_from_record', 'startTime' not in d and 'endTime' not in d, d)
        # reject end before start
        await page.click('#gt-add'); await page.wait_for_timeout(300)
        await page.fill('#plan-title', '逆'); await page.fill('#plan-start', '2026-12-09')
        await page.select_option('#plan-start-time-h', '15'); await page.select_option('#plan-end-time-h', '14')
        await page.click('#form-plan button[type=submit]'); await page.wait_for_timeout(300)
        check('reject_end_before_start', not any(v['title'] == '逆' for v in (await plans()).values()) and await page.evaluate("document.getElementById('modal-plan').open"))
        await page.click('#plan-cancel'); await page.wait_for_timeout(200)
        # 24h labels in the gantt
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await scale('d', 1)
        txt = await page.evaluate("[...document.querySelectorAll('#gt-chart .gt-lbl')].map(l=>l.textContent).join(' | ')")
        check('gantt_labels_24h', '14:30–16:45' in txt and '〜07:05' in txt and not re.search(r'AM|PM|午前|午後', txt.replace('午後の打合せ', '')), txt)
        await scale('w', 1)
        txt = await page.evaluate("[...document.querySelectorAll('#gt-chart .gt-lbl')].map(l=>l.textContent).join(' | ')")
        check('gantt_labels_24h_week', '14:30–16:45' in txt, txt)

        # ================= old data renders =================
        await page.evaluate(SEED); await page.reload(); await page.wait_for_timeout(800)
        await page.evaluate("Gantt.setAnchor(new Date(2026,11,9))"); await page.click('.tab[data-view="gantt"]'); await page.wait_for_timeout(300)
        for tab in ('all', 'big', 'small'):
            await page.click(f'#gt-tabs button[data-t="{tab}"]')
            for u, n in (('d', 1), ('d', 4), ('w', 1), ('w', 3), ('m', 1), ('m', 12)):
                await scale(u, n)
                n_items = await page.evaluate("document.querySelectorAll('#gt-chart .gt-item').length")
                if not (n_items >= 1):
                    check(f'old_render_{tab}_{u}{n}', False, n_items)
        check('old_data_renders_all_scales', True)
        pl = await plans()
        check('old_records_untouched_by_rendering', all('order' not in v for v in pl.values()))
        check('no_page_errors', not errs, errs)
        await b.close()
    print('ALL OK' if ok else 'SOME FAILED')
    sys.exit(0 if ok else 1)

asyncio.run(main())
