import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { createServer } from 'node:net';
import { mkdirSync, writeFileSync, existsSync } from 'node:fs';
import { resolve } from 'node:path';
import assert from 'node:assert/strict';

const require = createRequire(import.meta.url);
const playwrightPath = process.env.PLAYWRIGHT_CORE_PATH || resolve('.preview/p2-browser/node_modules/playwright-core');
const playwright = require(playwrightPath);
const output = resolve('.preview/p3-checks'); mkdirSync(output, { recursive: true });
const edge = process.env.BROWSER_EXECUTABLE || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
if (!existsSync(edge)) throw new Error('Set BROWSER_EXECUTABLE to an installed Chromium/Edge binary.');
const browser = await playwright.chromium.launch({ executablePath: edge, headless: true });
const logs = [], errors = [], processes = [];
const wait = ms => new Promise(r => setTimeout(r, ms));
const key = 'persistlog:mock:quiz:v1';
async function server(mode) {
  const probe = createServer(); await new Promise(r => probe.listen(0, '127.0.0.1', r));
  const port = probe.address().port; await new Promise(r => probe.close(r));
  const child = spawn(process.execPath, [require.resolve('next/dist/bin/next'), 'start', '--hostname', '127.0.0.1', '--port', String(port)], {
    env: { ...process.env, NEXT_PUBLIC_DATA_SOURCE: mode }, stdio: ['ignore', 'pipe', 'pipe'],
  });
  processes.push(child); let log = ''; child.stdout.on('data', b => log += b); child.stderr.on('data', b => log += b);
  const base = 'http://127.0.0.1:' + port;
  for (let i = 0; i < 60; i++) { try { if ((await fetch(base + '/login')).ok) return base; } catch {} await wait(300); }
  throw new Error(log);
}
async function currentPanel(page) { return page.getByRole('region', { name: /^第 \d+ 题$/ }).filter({ visible: true }); }
async function choose(page, number) {
  await page.getByRole('navigation', { name: '每日提问题目' }).getByRole('button').nth(number - 1).click();
  await page.getByRole('region', { name: `第 ${number} 题`, exact: true }).waitFor();
}
async function updateFixture(page, change) {
  await page.evaluate(({ key, body }) => {
    const db = JSON.parse(sessionStorage.getItem(key));
    // Test-only fixture injection. No application URL or runtime selector exposes these states.
    const change = new Function('db', body); change(db);
    sessionStorage.setItem(key, JSON.stringify(db));
  }, { key, body: change });
}
async function layout(page, width) {
  const sizes = await page.evaluate(() => ({ width: innerWidth, scroll: document.documentElement.scrollWidth }));
  assert.ok(sizes.scroll <= sizes.width + 1, JSON.stringify(sizes));
  const main = await page.locator('.app-main').boundingBox();
  const panel = await (await currentPanel(page)).boundingBox();
  assert.ok(panel && panel.width > 200 && panel.x >= 0 && panel.x + panel.width <= width + 1);
  if (width > 860) {
    const sidebar = await page.locator('.sidebar').boundingBox(); assert.ok(main.x >= sidebar.width - 1);
    const nav = await page.getByRole('navigation', { name: '每日提问题目' }).boundingBox(); assert.ok(panel.x >= nav.x + nav.width);
    await page.evaluate(() => scrollTo(0, document.body.scrollHeight));
    const fixed = await page.locator('.sidebar').boundingBox(); assert.equal(Math.round(fixed.y), 0);
  } else {
    assert.equal(await page.locator('.sidebar').isVisible(), false);
    assert.equal(await page.locator('.mobile-nav').getByRole('link').count(), 4);
  }
}
try {
  const base = await server('mock');
  const context = await browser.newContext({ viewport: { width: 1280, height: 720 } });
  const page = await context.newPage(); page.on('pageerror', e => errors.push(e.message)); page.on('dialog', d => d.accept());
  const requests = []; page.on('request', r => { if (r.url().includes('/api/v1/')) requests.push(r.url()); });
  await page.goto(base + '/quiz'); await page.waitForURL('**/login');
  await page.getByRole('button', { name: '登录', exact: true }).click(); await page.waitForURL('**/today');
  await page.getByRole('heading', { name: '今天先做什么？' }).waitFor();
  const p1Before = await page.evaluate(() => JSON.parse(sessionStorage.getItem('persistlog:mock:p1:v1')).items.filter(i => i.status === 'completed').length);
  await page.locator('.sidebar').getByRole('link', { name: '每日提问', exact: true }).click();
  await page.getByRole('heading', { name: '强缓存和协商缓存的区别是什么？' }).waitFor();
  for (const [width,height] of [[1280,720],[584,761]]) {
    await page.setViewportSize({width,height});
    await page.screenshot({path:resolve(output,'quiz-form-'+width+'.png'),fullPage:true,animations:'disabled'});
  }
  await page.setViewportSize({width:1280,height:720});
  let panel = await currentPanel(page);
  await panel.getByRole('button', { name: '完成本题，查看示例反馈' }).click();
  await panel.getByText('请先写下你的回答，再提交。', { exact: true }).waitFor();
  await panel.getByText('请确认本次回答反馈用途后再提交。', { exact: true }).waitFor();
  const firstText = '先判断缓存有效期，再携带验证器协商。<img src=x onerror=alert(1)>';
  await panel.getByLabel('你的回答', { exact: true }).fill(firstText);
  await panel.getByRole('button', { name: '保存草稿', exact: true }).click();
  await panel.getByText('演示草稿已保存，刷新可恢复。', { exact: true }).waitFor();
  await page.reload(); panel = await currentPanel(page); await panel.getByLabel('你的回答', { exact: true }).waitFor();
  assert.equal(await panel.getByLabel('你的回答', { exact: true }).inputValue(), firstText);
  assert.equal(await page.getByRole('progressbar', { name: '提问作答进度' }).getAttribute('value'), '0');
  await choose(page, 2); panel = await currentPanel(page); await panel.getByLabel('你的回答', { exact: true }).fill('第二题未保存输入');
  await choose(page, 1); await choose(page, 2); panel = await currentPanel(page);
  assert.equal(await panel.getByLabel('你的回答', { exact: true }).inputValue(), '第二题未保存输入');
  await panel.getByRole('button', { name: '保存草稿', exact: true }).click();
  await panel.getByText('演示草稿已保存，刷新可恢复。', { exact: true }).waitFor();
  await page.reload(); panel = await currentPanel(page);
  await panel.getByLabel('你的回答', { exact: true }).waitFor();
  assert.equal(await panel.getByLabel('你的回答', { exact: true }).inputValue(), '第二题未保存输入');
  logs.push('protected route; empty/consent validation; draft refresh; question locator; unsaved input survives question switching');

  await panel.getByLabel('你的回答', { exact: true }).fill('本地冲突输入保留');
  await updateFixture(page, "const d=db.sessions[0].drafts['jvm-pool']; d.version++; d.text='外部新草稿';");
  await panel.getByRole('button', { name: '保存草稿', exact: true }).click();
  await panel.getByRole('button', { name: '读取最新版本并保留本地输入' }).click();
  assert.equal(await panel.getByLabel('你的回答', { exact: true }).inputValue(), '本地冲突输入保留');
  await panel.getByText('已读取最新版本；本地输入保留，请检查后重新保存。', { exact: true }).waitFor();
  await panel.getByRole('button', { name: '保存草稿', exact: true }).click();
  await panel.getByText('演示草稿已保存，刷新可恢复。', { exact: true }).waitFor();
  await page.evaluate(() => {
    window.__originalSetItem = Storage.prototype.setItem;
    Storage.prototype.setItem = function(k,v) { if (k === 'persistlog:mock:quiz:v1') throw new Error('test quota'); return window.__originalSetItem.call(this,k,v); };
  });
  await panel.getByLabel('你的回答', { exact: true }).fill('存储失败时仍保留');
  await panel.getByRole('button', { name: '保存草稿', exact: true }).click();
  await panel.getByText('无法保存演示数据，请检查会话存储权限或空间；输入仍保留在页面。', { exact: true }).waitFor();
  assert.equal(await panel.getByLabel('你的回答', { exact: true }).inputValue(), '存储失败时仍保留');
  await page.evaluate(() => { Storage.prototype.setItem = window.__originalSetItem; delete window.__originalSetItem; });
  await panel.getByRole('button', { name: '保存草稿', exact: true }).click();
  await panel.getByText('演示草稿已保存，刷新可恢复。', { exact: true }).waitFor();
  logs.push('optimistic draft conflict requires explicit reload; storage failures preserve input and retry');

  await page.getByRole('button', { name: '开启 10 分钟计时' }).click();
  await page.getByRole('button', { name: '暂停计时' }).click();
  const remaining = await page.getByLabel('剩余作答时间').textContent(); await wait(1100);
  assert.equal(await page.getByLabel('剩余作答时间').textContent(), remaining);
  await page.reload(); await page.getByRole('button', { name: '继续计时' }).waitFor();
  assert.equal(await page.getByLabel('剩余作答时间').textContent(), remaining);
  await page.getByRole('button', { name: '继续计时' }).click(); await page.getByRole('button', { name: '暂停计时' }).waitFor();
  await updateFixture(page, 'db.sessions[0].timer.runningSince=new Date(Date.now()-601000).toISOString();');
  await page.reload(); await page.getByText('时间已到，仍可继续作答与提交。', { exact: true }).waitFor();
  assert.equal(await page.getByRole('progressbar', { name: '提问作答进度' }).getAttribute('value'), '0');
  panel = await currentPanel(page); assert.equal(await panel.getByLabel('你的回答', { exact: true }).isEnabled(), true);
  logs.push('timer start/pause/resume/reload/expiry; no auto-submit or locked input');

  await choose(page, 1); panel = await currentPanel(page);
  await panel.getByRole('checkbox').check(); await panel.getByRole('button', { name: '完成本题，查看示例反馈' }).click();
  await panel.getByRole('heading', { name: '示例反馈', exact: true }).waitFor();
  assert.equal(await panel.locator('img').count(), 0);
  await panel.getByText(firstText, { exact: true }).waitFor();
  const follow = panel.getByText('继续回答一个追问', { exact: true }); await follow.focus(); await page.keyboard.press('Enter');
  await panel.getByLabel('追问回答', { exact: true }).fill('观察错误率，限制重试并记录恢复结果。');
  await panel.getByRole('button', { name: '保存追问草稿' }).click(); await panel.getByText('演示草稿已保存，刷新可恢复。', { exact: true }).waitFor();
  await page.reload(); panel = await currentPanel(page); await panel.getByText('继续回答一个追问', { exact: true }).click();
  assert.equal(await panel.getByLabel('追问回答', { exact: true }).inputValue(), '观察错误率，限制重试并记录恢复结果。');
  await panel.getByRole('checkbox').check(); await panel.getByRole('button', { name: '提交追问，查看示例反馈' }).click();
  await panel.getByRole('heading', { name: '已提交的追问回答', exact: true }).waitFor();
  assert.equal(await page.getByRole('progressbar', { name: '提问作答进度' }).getAttribute('value'), '1');
  logs.push('immutable submitted answer; React text escaping; keyboard followup; followup draft/submission restore without daily overcount');

  // Concurrent-submit recovery must not unmount the editor and silently lose local text.
  await choose(page,2); panel=await currentPanel(page);
  await panel.getByLabel('你的回答',{exact:true}).fill('先复制保留，再查看外部提交');
  const originalDatabase=await page.evaluate(k=>sessionStorage.getItem(k),key);
  await updateFixture(page,"const s=db.sessions[0];const a=JSON.parse(JSON.stringify(s.answers[0]));a.id='remote-answer';a.questionId='jvm-pool';a.text='已在别处提交';a.feedback.answerId=a.id;s.answers.push(a);");
  await panel.getByRole('button',{name:'保存草稿',exact:true}).click();
  await panel.getByRole('button',{name:'读取最新版本并保留本地输入'}).click();
  await panel.getByRole('button',{name:'查看已提交记录'}).waitFor();
  assert.equal(await panel.getByLabel('你的回答',{exact:true}).inputValue(),'先复制保留，再查看外部提交');
  await panel.getByRole('button',{name:'查看已提交记录'}).click();await panel.getByText('已在别处提交',{exact:true}).waitFor();
  await page.evaluate(({key,value})=>sessionStorage.setItem(key,value),{key,value:originalDatabase});
  await page.reload();await choose(page,1);panel=await currentPanel(page);
  await panel.getByText('继续回答一个追问',{exact:true}).click();
  logs.push('concurrent submitted-answer conflict preserves local input until explicit confirmed view switch');

  for (const [width,height] of [[1280,720],[584,761],[1440,900],[390,844],[1101,800],[1100,800],[861,800],[860,800],[641,800],[640,800],[421,800],[420,800]]) {
    await page.setViewportSize({ width, height }); await layout(page,width);
    if ([1280,584,1440,390].includes(width)) {
      await page.evaluate(() => scrollTo({top:0,behavior:'instant'}));
      await page.screenshot({ path: resolve(output, 'quiz-' + width + '.png'), fullPage: true, animations: 'disabled' });
    }
  }
  await page.emulateMedia({ reducedMotion: 'reduce' }); await page.setViewportSize({ width: 390,height:844 });
  await page.getByText('功能目录', { exact: true }).click();
  const directory = page.getByRole('navigation', { name: '窄屏功能入口' });
  for (const href of ['/quiz','/mistakes','/settings/review','/routes/generate']) assert.equal(await directory.locator(`a[href="${href}"]`).count(),1);
  await directory.getByRole('link', { name: '复习设置（待开放）', exact: true }).click();
  await page.getByRole('heading', { name: '复习设置', exact: true }).waitFor();
  assert.equal(await page.getByRole('button', { name: '保存设置', exact: true }).count(),1);
  await page.goto(base + '/routes/generate'); await page.getByRole('heading', { name: '诊断与路线生成', exact: true }).waitFor();
  assert.equal(await page.locator('.breadcrumb').textContent(),'工作台/诊断与路线生成');
  await page.goto(base + '/mistakes'); await page.getByRole('heading', { name: '错题与复习', exact: true }).waitFor();
  logs.push('12 viewports; desktop second column/fixed sidebar; mobile four-tab nav + all P3 directory entries; reduced motion; explicit scaffold/tab dispatch');

  await page.goto(base + '/quiz'); await page.getByRole('heading', { name: '强缓存和协商缓存的区别是什么？' }).waitFor();
  for (const number of [2,3,4]) {
    await choose(page,number); panel = await currentPanel(page);
    await panel.getByLabel('你的回答', { exact: true }).fill('说明关键条件、失败分支与验证方法。');
    await panel.getByRole('checkbox').check(); await panel.getByRole('button', { name: '完成本题，查看示例反馈' }).click();
    await panel.getByRole('heading', { name: '示例反馈', exact: true }).waitFor();
  }
  await page.getByRole('heading', { name: '本次提问已完成' }).waitFor();
  await page.reload(); await page.getByRole('heading', { name: '本次提问已完成' }).waitFor();
  assert.equal(await page.getByRole('progressbar', { name: '提问作答进度' }).getAttribute('value'),'4');
  await page.screenshot({ path:resolve(output,'quiz-complete-390.png'),fullPage:true,animations:'disabled' });
  const db = await page.evaluate(k => JSON.parse(sessionStorage.getItem(k)), key);
  assert.equal(db.sessions[0].answers.length,4); assert.equal(db.mistakes.length,2);
  const p1After = await page.evaluate(() => JSON.parse(sessionStorage.getItem('persistlog:mock:p1:v1')).items.filter(i=>i.status==='completed').length);
  assert.equal(p1Before,p1After);
  await page.goto(base + '/practice/04'); await page.getByRole('heading', { name: '评分结果', exact:true }).waitFor();
  await page.goto(base + '/dashboard'); await page.getByRole('heading', { name: '代码评分趋势', exact:true }).waitFor();
  logs.push('complete/revisit all questions; deduplicated source records; P1 completion unchanged; P2 review/dashboard regression');

  await page.goto(base + '/quiz?session=unknown'); await page.getByText('找不到这次提问，可能已重置演示或切换了账户。', { exact:false }).waitFor();
  await updateFixture(page, 'db.sessions[0].questions=[];db.sessions[0].answers=[];');
  await page.goto(base + '/quiz'); await page.getByRole('heading', { name: '暂无提问题目' }).waitFor();
  await page.getByRole('button',{name:'重置演示',exact:true}).click(); await page.waitForURL('**/login');
  assert.equal(await page.evaluate(k=>sessionStorage.getItem(k),key),null);
  assert.deepEqual(requests,[]);
  logs.push('missing session and empty result; global demo reset clears P3; zero Mock /api/v1 requests');

  const liveBase = await server('live'); const liveContext = await browser.newContext();
  const livePage = await liveContext.newPage(); const livePaths = []; livePage.on('pageerror',e=>errors.push(e.message));
  await liveContext.route('**/api/v1/**',async route=>{
    const path=new URL(route.request().url()).pathname;livePaths.push(path);
    const body=path.endsWith('/auth/refresh')?{access_token:'test-token'}:path.endsWith('/auth/me')?{id:'test-user',email:'test@example.test',display_name:'Test',timezone:'Asia/Shanghai',created_at:new Date().toISOString()}:path.endsWith('/consents')?[]:{error:{message:'测试中未启动P1后端'}};
    await route.fulfill({status:path.includes('/auth/')||path.endsWith('/consents')?200:503,contentType:'application/json',body:JSON.stringify(body)});
  });
  await livePage.goto(liveBase+'/quiz'); await livePage.getByRole('heading', { name: '每日提问', exact: true }).waitFor(); assert.equal(await livePage.getByText('当前为 Live 模式', { exact: false }).count() + await livePage.getByRole('alert').count() > 0, true);
  await livePage.goto(liveBase+'/routes/generate'); await livePage.getByRole('heading',{name:'诊断与路线生成',exact:true}).waitFor();
  assert.equal(livePaths.some(p=>p.endsWith('/quizzes/today')),false);
  await liveContext.close(); assert.deepEqual(errors,[]);
  logs.push('Live fail-closed boundaries; no P3 HTTP requests (P1 auth intercepted in test only); no browser errors');
  writeFileSync(resolve(output,'result.json'),JSON.stringify({passed:logs,errors,playwright:require(resolve(playwrightPath,'package.json')).version},null,2));
  console.log(logs.join('\n'));
} finally {
  await browser.close();
  for(const child of processes) if(child.exitCode===null){child.kill();await new Promise(r=>child.once('close',r));}
}
