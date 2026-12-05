/* Real-service Beta checks. Clock control is a private file in the disposable runner. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { randomUUID } = require('node:crypto');
const { chromium } = require('playwright');

const base = process.env.STUDYSEAT_TEST_URL;
const clockFile = process.env.STUDYSEAT_TEST_CLOCK;
const output = process.env.STUDYSEAT_EVIDENCE_DIR;
assert(base && clockFile && output, 'Run this suite through scripts/verify_beta_day2.py');
fs.mkdirSync(output, { recursive: true });
const checks = [], errors = [], screenshots = [];
const click = (page, selector) => page.locator(selector).click();
const visibleText = (page, selector, text) => page.locator(selector).filter({ hasText: text }).waitFor();
const deferred = () => { let resolve; const promise = new Promise(done => { resolve = done; }); return { promise, resolve }; };
const setClock = value => {
  fs.writeFileSync(clockFile + '.new', value);
  fs.renameSync(clockFile + '.new', clockFile);
};
const card = (page, record) => page.locator(`[data-record="${record.id}"]`);
let browser;

async function check(name, work) {
  try {
    await work();
    checks.push({ name, result: 'passed' });
    console.log('PASS ' + name);
  } catch (error) {
    checks.push({ name, result: 'failed', error: error.message });
    throw error;
  }
}
async function screenshot(page, name) {
  await page.screenshot({ path: path.join(output, name + '.png') });
  screenshots.push(name + '.png');
}
async function pageFor(username, password, admin = false, width = 1280) {
  const context = await browser.newContext({ viewport: { width, height: 900 }, timezoneId: 'America/Los_Angeles' });
  const page = await context.newPage();
  page.setDefaultTimeout(12000);
  page.on('pageerror', error => errors.push(error.message));
  await page.addInitScript(() => {
    const fetch = window.fetch.bind(window);
    window.__jsonSettled = 0;
    window.fetch = async (...args) => {
      const response = await fetch(...args);
      const json = response.json.bind(response);
      response.json = async () => {
        try { return await json(); }
        finally { setTimeout(() => { ++window.__jsonSettled; }, 0); }
      };
      return response;
    };
  });
  await page.goto(base);
  if (admin) await click(page, '#admin-login');
  await page.locator('#account').fill(username);
  await page.locator('#password').fill(password);
  await click(page, '#sign-in');
  await page.locator(admin ? '#admin-reload' : '#pick-now').waitFor();
  return page;
}
async function read(page, endpoint) {
  const response = await page.request.get(base + '/api/v1' + endpoint);
  assert.equal(response.status(), 200, endpoint);
  return (await response.json()).data;
}
async function post(page, endpoint, body) {
  const { csrf_token } = await read(page, '/auth/session');
  return page.request.post(base + '/api/v1' + endpoint, {
    headers: { 'X-CSRF-Token': csrf_token }, data: body,
  });
}
const waitPost = (page, endpoint) => page.waitForResponse(response =>
  new URL(response.url()).pathname === '/api/v1' + endpoint && response.request().method() === 'POST');
async function prepare(page, start = '09:00', end = '10:00', seat = 'A01') {
  await page.goto(base + '#room/lib-a101');
  await page.locator('#query-start').fill(start);
  await page.locator('#query-end').fill(end);
  await click(page, '#find-seats');
  await click(page, `[data-seat="lib-a101:${seat}"]`);
  await click(page, '#next-confirm');
  await page.locator('#agreement').check();
}
async function reserve(page, seat, start, end) {
  const response = await post(page, '/reservations', {
    seat_id: 'lib-a101:' + seat, start_at: start, end_at: end, idempotency_key: randomUUID(),
  });
  assert.equal(response.status(), 201, JSON.stringify(await response.json()));
  return (await response.json()).data;
}
async function act(page, record, action) {
  const response = await post(page, `/reservations/${record.id}/${action}`, {
    idempotency_key: randomUUID(), ...(['leave', 'return'].includes(action) ? { expected_version: record.state_version } : {}),
  });
  assert.equal(response.status(), 200);
  return (await response.json()).data;
}

async function main() {
  browser = await chromium.launch({ channel: process.env.STUDYSEAT_BROWSER_CHANNEL || 'chrome', headless: true });
  try {
    const a = await pageFor('832402116', '123456');
    const b = await pageFor('student02', 'Study1234');
    const admin = await pageFor('admin01', 'Admin1234', true);
    await check('first-use-guide-and-next-actions', async () => {
      await click(a, '#first-use-guide summary');
      const guide = await a.locator('#first-use-guide').innerText();
      for (const text of ['北京时间', '查询可预约座位', '暂离', '取消', '断网']) assert(guide.includes(text));
      await screenshot(a, 'student-guide-desktop');
      await click(a, '#guide-bookings');
      await a.locator('#reload-bookings').waitFor();
      await click(a, '[data-nav="home"]');
      await click(a, '#first-use-guide summary');
      await click(a, '#guide-pick-seat');
      await a.locator('#find-seats').waitFor();
    });
    await check('competing-booking-shows-requery-and-personal-records', async () => {
      await prepare(a);
      assert((await a.locator('.notice').innerText()).includes('预约结束时不能再签到'));
      await prepare(b);
      const saved = waitPost(a, '/reservations');
      await click(a, '#confirm-booking');
      assert.equal((await saved).status(), 201);
      await visibleText(a, '#sheet-title', '预约成功');
      await click(a, '#sheet-cancel');
      const conflict = waitPost(b, '/reservations');
      await click(b, '#confirm-booking');
      assert.equal((await conflict).status(), 409);
      await visibleText(b, '#feedback', '请重新查询座位');
      assert((await b.locator('#feedback').innerText()).includes('到“预约”查看'));
      await screenshot(b, 'booking-conflict-next-action');
      await click(b, '#find-seats');
      await b.locator('[data-seat="lib-a101:A01"]').waitFor();
      assert(await b.locator('[data-seat="lib-a101:A01"]').isDisabled());
    });
    await check('lost-success-receipt-retries-original-key-with-one-booking-and-audit', async () => {
      await prepare(a, '11:00', '12:00', 'A02');
      const done = deferred();
      let saved, originalKey;
      const pattern = url => new URL(url).pathname === '/api/v1/reservations';
      const handler = async route => {
        if (route.request().method() !== 'POST') return route.fallback();
        originalKey = route.request().postDataJSON().idempotency_key;
        const response = await route.fetch();
        assert.equal(response.status(), 201);
        saved = (await response.json()).data;
        await route.abort();
        done.resolve();
      };
      await a.route(pattern, handler);
      await click(a, '#confirm-booking');
      await done.promise;
      await visibleText(a, '#feedback', '操作结果尚未确认');
      await screenshot(a, 'lost-receipt-retry-guidance');
      await a.unroute(pattern, handler);
      const replay = waitPost(a, '/reservations');
      await click(a, '#confirm-booking');
      const response = await replay;
      assert.equal(response.status(), 200);
      assert.equal(response.request().postDataJSON().idempotency_key, originalKey);
      assert.equal((await response.json()).data.id, saved.id);
      await visibleText(a, '#sheet-title', '预约成功');
      await click(a, '#sheet-cancel');
      assert.equal((await read(a, '/reservations')).filter(row => row.id === saved.id).length, 1);
      assert.equal((await read(admin, '/admin/audit-events')).filter(row => row.reservation_id === saved.id && row.action === 'RESERVATION_CREATED').length, 1);
    });
    await check('late-conflict-cannot-overwrite-new-route-or-guide', async () => {
      await prepare(b, '13:00', '14:00', 'A03');
      await reserve(a, 'A03', '2026-12-06T13:00:00+08:00', '2026-12-06T14:00:00+08:00');
      const ready = deferred(), release = deferred();
      const pattern = url => new URL(url).pathname === '/api/v1/reservations';
      const handler = async route => {
        if (route.request().method() !== 'POST') return route.fallback();
        const response = await route.fetch();
        assert.equal(response.status(), 409);
        ready.resolve();
        await release.promise;
        await route.fulfill({ response });
      };
      await b.route(pattern, handler);
      try {
        await click(b, '#confirm-booking');
        await ready.promise;
        await click(b, '[data-nav="home"]');
        await b.locator('#first-use-guide').waitFor();
        const previous = await b.evaluate(() => window.__jsonSettled);
        release.resolve();
        await b.waitForFunction(previous => window.__jsonSettled > previous, previous);
        assert.equal(new URL(b.url()).hash, '#home');
        assert(await b.locator('#feedback').isHidden());
      } finally { release.resolve(); await b.unroute(pattern, handler); }
    });
    const activeA = await reserve(a, 'A03', '2026-12-05T09:00:00+08:00', '2026-12-05T10:00:00+08:00');
    const activeB = await reserve(b, 'A04', '2026-12-05T09:00:00+08:00', '2026-12-05T10:00:00+08:00');
    const pendingA = await reserve(a, 'A03', '2026-12-05T10:00:00+08:00', '2026-12-05T11:00:00+08:00');
    const pendingB = await reserve(b, 'A04', '2026-12-05T10:00:00+08:00', '2026-12-05T11:00:00+08:00');
    setClock('2026-12-05T01:00:00+00:00');
    await act(a, activeA, 'check-in');
    const checkedB = await act(b, activeB, 'check-in');
    await act(b, checkedB, 'leave');
    for (const [seat, status, pending] of [['A03', 'IN_USE', pendingA], ['A04', 'ON_LEAVE', pendingB]]) {
      await check('closure-blocked-' + status.toLowerCase(), async () => {
        await admin.goto(base + '#resources');
        await click(admin, '#new-closure');
        await admin.locator('#close-room').selectOption('lib-a101');
        await admin.locator('#close-scope').selectOption('seat');
        await admin.locator('#close-seat').selectOption('lib-a101:' + seat);
        await admin.locator('#close-start').fill('2026-12-05T09:00');
        await admin.locator('#close-end').fill('2026-12-05T11:00');
        await admin.locator('#close-reason').fill('Beta 关闭边界验收');
        const before = await read(admin, '/admin/audit-events');
        const resources = await read(admin, '/admin/resources');
        const preview = waitPost(admin, '/admin/closures/preview');
        await click(admin, '#sheet-confirm');
        const data = (await (await preview).json()).data;
        assert.equal(data.blockers[0].status, status);
        await visibleText(admin, '#sheet-content', '整次关闭不会保存');
        assert.equal(await admin.locator('#sheet-confirm').count(), 0);
        const refused = await post(admin, '/admin/closures', { preview_token: data.preview_token, idempotency_key: randomUUID() });
        assert.equal(refused.status(), 409);
        assert.equal((await refused.json()).error.code, 'RESOURCE_IN_USE');
        assert.deepEqual(await read(admin, '/admin/audit-events'), before);
        assert.deepEqual(await read(admin, '/admin/resources'), resources);
        assert.equal((await read(admin, '/admin/reservations')).find(row => row.id === pending.id).status, 'PENDING_CHECKIN');
        await screenshot(admin, 'blocked-closure-' + status.toLowerCase());
      });
    }
    await act(a, activeA, 'finish');
    await act(b, activeB, 'finish');
    setClock('2026-12-05T00:00:00+00:00');
    const shortA = await reserve(a, 'A05', '2026-12-05T09:00:00+08:00', '2026-12-05T09:15:00+08:00');
    const shortB = await reserve(b, 'A06', '2026-12-05T09:00:00+08:00', '2026-12-05T09:15:00+08:00');
    setClock('2026-12-05T01:14:59.999999+00:00');
    await check('short-booking-checkin-one-microsecond-before-end', async () => {
      await a.goto(base + '#bookings');
      await card(a, shortA).locator('[data-booking-action="check-in"]').click();
      await visibleText(a, '#sheet-content', '结束时不能再签到');
      const response = waitPost(a, `/reservations/${shortA.id}/check-in`);
      await click(a, '#sheet-confirm');
      const result = await response;
      assert.equal(result.status(), 200);
      assert.equal((await result.json()).data.checked_in_at, '2026-12-05T01:14:59.999999Z');
      await card(a, shortA).filter({ hasText: '使用中' }).waitFor();
      await screenshot(a, 'checkin-before-end');
    });
    await check('short-booking-at-end-rejects-and-guides-refresh-with-one-expiry', async () => {
      await b.goto(base + '#bookings');
      await card(b, shortB).locator('[data-booking-action="check-in"]').click();
      setClock('2026-12-05T01:15:00+00:00');
      const response = waitPost(b, `/reservations/${shortB.id}/check-in`);
      await click(b, '#sheet-confirm');
      assert.equal((await response).status(), 409);
      await visibleText(b, '#sheet-error', '点击“查看最新预约”');
      assert(!(await b.locator('#sheet-confirm').isVisible()));
      assert.equal(await b.locator('#sheet-cancel').innerText(), '查看最新预约');
      await screenshot(b, 'checkin-at-end-recovery');
      await click(b, '#sheet-cancel');
      await click(b, '#reload-bookings');
      await card(b, shortB).filter({ hasText: '已超时' }).waitFor();
      const retry = await post(b, `/reservations/${shortB.id}/check-in`, { idempotency_key: randomUUID() });
      assert.equal(retry.status(), 409);
      const events = (await read(admin, '/admin/audit-events')).filter(row => row.reservation_id === shortB.id);
      assert.equal(events.filter(row => row.action === 'CHECKIN_EXPIRED').length, 1);
      assert.equal(events.filter(row => row.action === 'CHECKED_IN').length, 0);
    });
    for (const width of [375, 390]) await check('guide-layout-' + width, async () => {
      const page = await pageFor('832402116', '123456', false, width);
      await click(page, '#first-use-guide summary');
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth && document.querySelector('main').scrollWidth <= document.querySelector('main').clientWidth));
      await screenshot(page, 'student-guide-' + width);
      await page.context().close();
    });
    assert.deepEqual(errors, []);
  } finally { await browser.close(); }
}

main().catch(error => { console.error(error); process.exitCode = 1; }).finally(() => {
  fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify({
    result: process.exitCode ? 'failed' : 'passed', browser: browser?.version(), checks, page_errors: errors, screenshots,
  }, null, 2) + '\n');
});
