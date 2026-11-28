import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { createServer } from 'node:net';
import { mkdirSync, existsSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import assert from 'node:assert/strict';

const require = createRequire(import.meta.url);
const playwrightPath = process.env.PLAYWRIGHT_CORE_PATH || resolve('.preview/p2-browser/node_modules/playwright-core');
const playwright = require(playwrightPath);
const output = resolve('.preview/p3-review-checks'); mkdirSync(output, { recursive: true });
const edge = process.env.BROWSER_EXECUTABLE || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
if (!existsSync(edge)) throw new Error('Set BROWSER_EXECUTABLE to an installed Chromium/Edge binary.');
const browser = await playwright.chromium.launch({ executablePath: edge, headless: true });
const processes = [], logs = [], errors = [];
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
async function server(mode) {
  const probe = createServer(); await new Promise(resolve => probe.listen(0, '127.0.0.1', resolve));
  const port = probe.address().port; await new Promise(resolve => probe.close(resolve));
  const child = spawn(process.execPath, [require.resolve('next/dist/bin/next'), 'start', '--hostname', '127.0.0.1', '--port', String(port)], { env: { ...process.env, NEXT_PUBLIC_DATA_SOURCE: mode }, stdio: ['ignore', 'pipe', 'pipe'] });
  processes.push(child); let outputText = ''; child.stdout.on('data', chunk => outputText += chunk); child.stderr.on('data', chunk => outputText += chunk);
  const base = `http://127.0.0.1:${port}`;
  for (let i = 0; i < 60; i++) { try { if ((await fetch(base + '/login')).ok) return base; } catch {} await wait(300); }
  throw new Error(outputText);
}
async function login(page, base) {
  await page.goto(base + '/login'); await page.getByRole('button', { name: '登录', exact: true }).click(); await page.waitForURL('**/today'); await page.getByRole('heading', { name: '今天先做什么？' }).waitFor();
}
async function noOverflow(page) {
  const sizes = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: innerWidth })); assert.ok(sizes.scroll <= sizes.width + 1, JSON.stringify(sizes));
}
try {
  const base = await server('mock'); const context = await browser.newContext({ viewport: { width: 1280, height: 720 } }); const page = await context.newPage(); page.on('pageerror', error => errors.push(error.message)); page.on('dialog', dialog => dialog.accept());
  const apiRequests = []; page.on('request', request => { if (request.url().includes('/api/v1/')) apiRequests.push(request.url()); });
  await login(page, base); await page.goto(base + '/mistakes'); await page.getByRole('heading', { name: '错题与复习', exact: true }).waitFor();
  assert.equal(await page.getByRole('link', { name: '查看详情' }).count(), 3);
  await page.getByLabel('按知识点筛选').selectOption('jvm'); await page.getByText('当前筛选可复习', { exact: true }).waitFor(); assert.equal(await page.getByRole('link', { name: '查看详情' }).count(), 1);
  await page.getByRole('link', { name: '查看详情' }).click(); await page.getByRole('heading', { name: '错题详情', exact: true }).waitFor(); await page.getByText('原始回答', { exact: true }).waitFor(); await page.getByText('参考要点', { exact: true }).waitFor();
  await page.goto(base + '/mistakes'); await page.getByRole('heading', { name: '错题与复习', exact: true }).waitFor(); await page.getByRole('button', { name: /开始复习/ }).click(); await page.waitForURL(/\/mistakes\?session=/); await page.getByRole('heading', { name: '错题复习', exact: true }).waitFor();
  const recall = page.getByLabel('先用自己的话回答', { exact: true }); await page.getByRole('button', { name: '展开原始回答与参考要点' }).click(); await page.getByText('请先保存本次回忆回答，再展开参考要点。', { exact: true }).waitFor();
  await recall.fill('先判断是否过期，再与服务端协商。'); await page.getByRole('button', { name: '保存本次回忆' }).click(); await page.getByText('本次回忆不会覆盖', { exact: false }).waitFor(); await page.getByRole('button', { name: '展开原始回答与参考要点' }).click(); await page.getByText('当时的回答', { exact: true }).waitFor();
  await page.getByRole('button', { name: /答错/ }).click(); await page.getByRole('heading', { name: '线程池的队列满且达到最大线程数后会发生什么？', exact: true }).waitFor(); await page.reload(); await page.getByRole('heading', { name: '错题复习', exact: true }).waitFor();
  assert.equal(await page.getByRole('heading', { name: '线程池的队列满且达到最大线程数后会发生什么？', exact: true }).count(), 1);
  logs.push('list/filter/detail; recall-before-reveal; rating advances; refresh resumes the review session');

  await page.goto(base + '/settings/review'); await page.getByRole('heading', { name: '复习设置', exact: true }).waitFor();
  await page.getByLabel('第 2 阶段').fill('2'); await page.getByRole('button', { name: '更新预览' }).click(); await page.getByText('复习间隔必须严格递增', { exact: false }).waitFor();
  await page.getByLabel('第 2 阶段').fill('3'); await page.getByRole('button', { name: '更新预览' }).click(); await page.getByText('预览已更新；尚未保存到账户。', { exact: true }).waitFor();
  assert.equal(await page.getByText('受影响记录', { exact: true }).count(), 1); await page.getByRole('button', { name: '保存设置' }).click(); await page.getByText('复习设置已保存到当前 Mock 会话。', { exact: true }).waitFor();
  await page.getByLabel('每日复习上限').fill('2'); await page.getByRole('button', { name: '恢复默认' }).click(); await page.getByText('已恢复默认设置并保存', { exact: false }).waitFor(); assert.equal(await page.getByLabel('每日复习上限').inputValue(), '10');
  logs.push('review settings validation; preview differs from save; persisted save and default restore');

  for (const [width, height] of [[1280, 720], [584, 761], [390, 844], [1100, 800], [860, 800], [640, 800], [420, 800]]) {
    await page.setViewportSize({ width, height }); await page.goto(base + '/mistakes'); await page.getByRole('heading', { name: '错题与复习', exact: true }).waitFor(); await noOverflow(page);
    if (width > 860) { const main = await page.locator('.app-main').boundingBox(); const sidebar = await page.locator('.sidebar').boundingBox(); assert.ok(main.x >= sidebar.width - 1); } else { assert.equal(await page.locator('.sidebar').isVisible(), false); assert.equal(await page.locator('.mobile-nav').isVisible(), true); }
  }
  await page.setViewportSize({ width: 390, height: 844 }); await page.getByText('功能目录', { exact: true }).click(); const directory = page.getByRole('navigation', { name: '窄屏功能入口' }); assert.equal(await directory.locator('a[href="/mistakes"]').count(), 1); assert.equal(await directory.locator('a[href="/settings/review"]').count(), 1); await page.screenshot({ path: resolve(output, 'mistakes-390.png'), fullPage: true, animations: 'disabled' });
  logs.push('responsive list/settings layout and mobile directory across 7 viewport widths');

  const liveBase = await server('live'); const liveContext = await browser.newContext(); const livePage = await liveContext.newPage(); const livePaths = []; livePage.on('pageerror', error => errors.push(error.message));
  await liveContext.route('**/api/v1/**', async route => { const path = new URL(route.request().url()).pathname; livePaths.push(path); const body = path.endsWith('/auth/refresh') ? { access_token: 'test-token' } : path.endsWith('/auth/me') ? { id: 'test-user', email: 'test@example.test', display_name: 'Test', timezone: 'Asia/Shanghai', created_at: new Date().toISOString() } : path.endsWith('/reviews/settings') ? { intervals: [2,3,7,14,28], daily_limit: 10, capacity_percent: 35, due_priority: 'due_first', version: 1, is_default: true, affected_mistakes: 0, clamped_mistakes: 0, updated_at: new Date().toISOString() } : path.endsWith('/reviews/overview') ? { date: '2026-11-28', due_total: 0, selectable: 0, completed: 0, remaining: 0, quota: { due_total: 0, selectable: 0, deferred: 0, daily_limit: 10, capacity_percent: 35, available_minutes: 120, capacity_minutes: 120, per_question_minutes: 5, deferred_reasons: [] }, settings_version: 1, intervals: [2,3,7,14,28], active_session_id: null } : path.endsWith('/mistakes') ? { items: [], total: 0, limit: 20, offset: 0 } : { error: { message: 'P3 not connected' } }; const status = path.includes('/auth/') || /reviews\/settings|reviews\/overview|\/mistakes$/.test(path) ? 200 : 503; await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) }); });
  await livePage.goto(liveBase + '/mistakes'); await livePage.getByRole('heading', { name: '错题与复习', exact: true }).waitFor();
  await livePage.goto(liveBase + '/settings/review'); await livePage.getByRole('heading', { name: '复习设置', exact: true }).waitFor();
  assert.equal(livePaths.some(path => /mistakes|reviews\/(overview|settings)/.test(path)), true); await liveContext.close(); assert.deepEqual(apiRequests, []); assert.deepEqual(errors, []);
  logs.push('Live review settings/overview/list response mapping; no browser errors');
  writeFileSync(resolve(output, 'result.json'), JSON.stringify({ passed: logs, errors, playwright: require(resolve(playwrightPath, 'package.json')).version }, null, 2)); console.log(logs.join('\n'));
} finally { await browser.close(); for (const child of processes) if (child.exitCode === null) { child.kill(); await new Promise(resolve => child.once('close', resolve)); } }
