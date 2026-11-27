import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { createServer } from 'node:net';
import { mkdirSync, existsSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import assert from 'node:assert/strict';

const require = createRequire(import.meta.url);
const playwrightPath = process.env.PLAYWRIGHT_CORE_PATH || resolve('.preview/p2-browser/node_modules/playwright-core');
const playwright = require(playwrightPath);
const output = resolve('.preview/p3-route-checks'); mkdirSync(output, { recursive: true });
const edge = process.env.BROWSER_EXECUTABLE || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
if (!existsSync(edge)) throw new Error('Set BROWSER_EXECUTABLE to an installed Chromium/Edge binary.');
const browser = await playwright.chromium.launch({ executablePath: edge, headless: true });
const processes = [], logs = [], errors = [];
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
async function server(mode) {
  const probe = createServer(); await new Promise(resolve => probe.listen(0, '127.0.0.1', resolve)); const port = probe.address().port; await new Promise(resolve => probe.close(resolve));
  const child = spawn(process.execPath, [require.resolve('next/dist/bin/next'), 'start', '--hostname', '127.0.0.1', '--port', String(port)], { env: { ...process.env, NEXT_PUBLIC_DATA_SOURCE: mode }, stdio: ['ignore', 'pipe', 'pipe'] }); processes.push(child); let text = ''; child.stdout.on('data', chunk => text += chunk); child.stderr.on('data', chunk => text += chunk); const base = `http://127.0.0.1:${port}`;
  for (let i = 0; i < 60; i++) { try { if ((await fetch(base + '/login')).ok) return base; } catch {} await wait(300); } throw new Error(text);
}
async function login(page, base) { await page.goto(base + '/login'); await page.getByRole('button', { name: '登录', exact: true }).click(); await page.waitForURL('**/today'); await page.getByRole('heading', { name: '今天先做什么？' }).waitFor(); }
async function noOverflow(page) { const size = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: innerWidth })); assert.ok(size.scroll <= size.width + 1, JSON.stringify(size)); }
try {
  const base = await server('mock'); const context = await browser.newContext({ viewport: { width: 1280, height: 720 } }); const page = await context.newPage(); page.on('pageerror', error => errors.push(error.message)); page.on('dialog', dialog => dialog.accept());
  const apiRequests = []; page.on('request', request => { if (request.url().includes('/api/v1/')) apiRequests.push(request.url()); });
  await login(page, base); await page.goto(base + '/routes/generate'); await page.getByRole('heading', { name: '诊断与路线生成', exact: true }).waitFor();
  await page.getByRole('button', { name: '查看诊断与路线草案' }).click(); await page.getByText('请确认本次内容用于路线生成演示', { exact: false }).waitFor();
  await page.getByLabel('我确认上述示例内容用于路线生成演示。真实实现需要单独记录路线生成授权。').check(); await page.getByRole('button', { name: '查看诊断与路线草案' }).click(); await page.getByText('已保存输入，正在生成演示诊断与路线草案', { exact: false }).waitFor();
  await page.getByRole('heading', { name: '正在生成诊断与路线草案' }).waitFor(); await page.getByRole('heading', { name: '路线草案' }).waitFor({ timeout: 10000 }); await page.getByText('诊断摘要', { exact: true }).waitFor();
  assert.equal(await page.getByText('第 1 版', { exact: false }).count() > 0, true); await page.reload(); await page.getByRole('heading', { name: '路线草案' }).waitFor({ timeout: 10000 });
  await page.getByLabel('锁定此阶段').first().click(); await page.waitForTimeout(900); assert.equal(await page.getByLabel('锁定此阶段').first().isChecked(), true);
  await page.getByLabel('调整每日投入').selectOption('30'); await page.getByLabel('调整路线周期').selectOption('1'); await page.getByLabel('调整路线强度').selectOption('intense'); await page.getByRole('button', { name: '更新预览' }).click(); await page.getByText('预计工作量超出有效容量', { exact: false }).waitFor(); assert.equal(await page.getByRole('button', { name: '确认路线草案', exact: true }).isDisabled(), true);
  await page.getByLabel('调整每日投入').selectOption('120'); await page.getByLabel('调整路线周期').selectOption('12'); await page.getByLabel('调整路线强度').selectOption('standard'); await page.getByRole('button', { name: '更新预览' }).click(); await page.getByRole('button', { name: '确认路线草案', exact: true }).waitFor();
  await page.getByLabel('锁定此阶段').first().click(); await page.waitForTimeout(900); assert.equal(await page.getByLabel('锁定此阶段').first().isChecked(), false); await page.getByLabel('局部调整说明').fill('增加一次异常恢复演练'); await page.getByRole('button', { name: '仅调整此阶段' }).click(); await page.getByText('已生成局部调整预览', { exact: false }).waitFor();
  await page.getByRole('button', { name: '确认路线草案', exact: true }).click(); await page.getByRole('heading', { name: '确认新草案' }).waitFor(); await page.getByRole('button', { name: '创建路线草稿' }).click(); await page.getByText('已创建演示路线草稿', { exact: false }).waitFor(); await page.getByText('没有激活或覆盖当前路线', { exact: false }).waitFor();
  logs.push('input validation/authorization; async generation; refresh recovery; capacity blocking; stage lock and local adjustment; idempotent confirmation boundary');

  for (const [width, height] of [[1280, 720], [584, 761], [390, 844], [1100, 800], [860, 800], [640, 800], [420, 800]]) { await page.setViewportSize({ width, height }); await page.goto(base + '/routes/generate'); await page.getByRole('heading', { name: '诊断与路线生成', exact: true }).waitFor(); await noOverflow(page); if (width > 860) { const main = await page.locator('.app-main').boundingBox(); const sidebar = await page.locator('.sidebar').boundingBox(); assert.ok(main.x >= sidebar.width - 1); } else { assert.equal(await page.locator('.sidebar').isVisible(), false); assert.equal(await page.locator('.mobile-nav').isVisible(), true); } }
  await page.screenshot({ path: resolve(output, 'route-generate-390.png'), fullPage: true, animations: 'disabled' }); logs.push('responsive route generation page and desktop second-column/mobile navigation checks');

  const liveBase = await server('live'); const liveContext = await browser.newContext(); const livePage = await liveContext.newPage(); const livePaths = []; livePage.on('pageerror', error => errors.push(error.message)); await liveContext.route('**/api/v1/**', async route => { const path = new URL(route.request().url()).pathname; livePaths.push(path); const body = path.endsWith('/auth/refresh') ? { access_token: 'test-token' } : path.endsWith('/auth/me') ? { id: 'test-user', email: 'test@example.test', display_name: 'Test', timezone: 'Asia/Shanghai', created_at: new Date().toISOString() } : { error: { message: 'P3 route generation not connected' } }; await route.fulfill({ status: path.includes('/auth/') ? 200 : 503, contentType: 'application/json', body: JSON.stringify(body) }); }); await livePage.goto(liveBase + '/routes/generate'); await livePage.getByRole('heading', { name: '诊断与路线生成接口待接入', exact: true }).waitFor(); assert.equal(livePaths.some(path => /routes\/generate|routes\/generation|routes\/draft/.test(path)), false); await liveContext.close(); assert.deepEqual(apiRequests, []); assert.deepEqual(errors, []); logs.push('Live route-generation boundary fails closed; no P3 route API request; no browser errors');
  writeFileSync(resolve(output, 'result.json'), JSON.stringify({ passed: logs, errors, playwright: require(resolve(playwrightPath, 'package.json')).version }, null, 2)); console.log(logs.join('\n'));
} finally { await browser.close(); for (const child of processes) if (child.exitCode === null) { child.kill(); await new Promise(resolve => child.once('close', resolve)); } }

