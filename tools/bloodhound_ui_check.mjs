#!/usr/bin/env node
// Drives the dashboard in a real headless Chrome (Node 22+ and Chrome, no packages).
//
//   node tools/bloodhound_ui_check.mjs ./target/bloodhound [screenshot-dir]
//
// Covers the tabs, trace list, search, waterfall, span inspector and links with an 18-span
// trace over 4 services, and with names, ids and attributes that try to inject HTML and script.
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [bin = './target/bloodhound', shots = ''] = process.argv.slice(2);
const chrome = [process.env.CHROME, '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome', '/usr/bin/chromium'].find(p => p && existsSync(p));
if (!chrome) throw new Error('Chrome not found; set CHROME');
const dir = mkdtempSync(join(tmpdir(), 'bh_ui_'));
if (shots) mkdirSync(shots, { recursive: true });
const procs = [];
const sleep = ms => new Promise(r => setTimeout(r, ms));
const freePort = () => new Promise(r => { const s = createServer().listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => r(port)); }); });
let passed = 0;
const check = (ok, what, got) => { if (!ok) throw new Error(`FAILED: ${what}${got === undefined ? '' : ' — got ' + JSON.stringify(got)}`); passed++; console.log(`[PASS] ${what}`); };

async function startServer(...flags) {
  const port = await freePort();
  // A later --data in flags wins.
  procs.push(spawn(bin, ['server', '--listen', `127.0.0.1:${port}`, '--data', join(dir, String(port)), ...flags], { stdio: 'ignore' }));
  for (let i = 0; i < 100; i++) { try { if ((await fetch(`http://127.0.0.1:${port}/health`)).ok) return `http://127.0.0.1:${port}`; } catch {} await sleep(50); }
  throw new Error('server did not start');
}

const kv = o => Object.entries(o).map(([key, v]) => ({ key, value: { stringValue: String(v) } }));
const T = '0af7651916cd43dd8448eb211c80319c', SHARED = 'b'.repeat(32);
const EVIL = `');window.__pwned=1;//"><img src=x onerror="window.__pwned=1"><script>window.__pwned=1</script>`;
const now = BigInt(Date.now()) * 1000000n;
const span = (traceId, i, parent, o = {}) => ({ traceId, spanId: `s${i}`, parentSpanId: parent < 0 ? '' : `s${parent}`, name: `op-${i}`, kind: 2,
  startTimeUnixNano: String(now + BigInt(i) * 1000000n), endTimeUnixNano: String(now + BigInt(60 - i) * 1000000n), ...o });

async function seed(base, headers = {}) {
  const services = ['gateway', 'orders', 'billing', 'worker'];
  const spans = Array.from({ length: 18 }, (_, i) => span(T, i, i ? Math.floor((i - 1) / 2) : -1, {
    attributes: kv({ 'app.org.id': 'org-7', 'app.workflow.id': 'wf 1 "x"', 'server.port': 8381, 'span.no': i }),
    ...(i === 3 && { links: [{ traceId: SHARED, spanId: 's0', attributes: kv({ 'link.kind': 'shared-upstream' }) }, { traceId: 'gone' + EVIL, spanId: EVIL }] }),
    ...(i === 9 && { status: { code: 2, message: 'card <b>declined</b>' } }) }));
  const rs = services.map((s, k) => ({ resource: { attributes: kv({ 'service.name': s, 'deployment.environment.name': 'dev' }) }, scopeSpans: [{ spans: spans.filter((_, i) => i % 4 === k) }] }));
  const one = (name, sp) => ({ resource: { attributes: kv({ 'service.name': name, [EVIL]: EVIL }) }, scopeSpans: [{ spans: sp }] });
  rs.push(one('upstream', [span(SHARED, 0, -1)]));
  rs.push(one(EVIL, [span('evil' + EVIL, 0, -1, { name: EVIL, attributes: kv({ [EVIL]: EVIL }), status: { code: 2, message: EVIL } })]));
  // Parents in a circle, a span that is its own parent, repeated ids, and times at the limits.
  rs.push(one('odd', [span('odd', 1, 2), span('odd', 2, 1), span('odd', 3, 3), ...Array.from({ length: 40 }, () => span('odd', 4, 4)),
    ...Array.from({ length: 60 }, (_, i) => span('odd', 100 + (i >> 1), i < 2 ? 1 : 99 + (i >> 1))), { ...span('odd', 5, -1), startTimeUnixNano: '-9223372036854775808', endTimeUnixNano: '9223372036854775807' }]));
  const post = (path, body) => fetch(base + path, { method: 'POST', headers: { 'content-type': 'application/json', ...headers }, body: JSON.stringify(body) }).then(r => { if (!r.ok) throw new Error(path + ' ' + r.status); });
  await post('/v1/traces', { resourceSpans: rs });
  await post('/v1/metrics', { resourceMetrics: [{ resource: { attributes: kv({ 'service.name': EVIL }) }, scopeMetrics: [{ metrics: [{ name: EVIL, gauge: { dataPoints: [{ timeUnixNano: String(now), asDouble: 1.5 }] } }] }] }] });
  await post('/v1/logs', { service: EVIL, level: EVIL, msg: EVIL, trace_id: 'evil' + EVIL, ts_ms: 9e18 });
}

async function openPage() {
  const port = await freePort();
  procs.push(spawn(chrome, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${join(dir, 'chrome' + port)}`, '--no-first-run', '--window-size=1280,1000', ...(process.env.CI ? ['--no-sandbox'] : []), 'about:blank'], { stdio: 'ignore' }));
  let target;
  for (let i = 0; i < 200 && !target; i++) { try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page'); } catch {} await sleep(50); }
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((ok, no) => { ws.onopen = ok; ws.onerror = no; });
  let id = 0; const wait = new Map(), errors = [];
  ws.onmessage = m => { const d = JSON.parse(m.data);
    if (d.id) { wait.get(d.id)(d); wait.delete(d.id); }
    else if (d.method === 'Runtime.exceptionThrown') errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
    else if (d.method === 'Runtime.consoleAPICalled' && d.params.type === 'error') errors.push(d.params.args.map(a => a.description || a.value).join(' ')); };
  const send = (method, params = {}) => new Promise(r => { wait.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
  await send('Runtime.enable'); await send('Page.enable');
  const run = async expression => { const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true }); if (r.result.exceptionDetails) throw new Error(expression + ': ' + r.result.exceptionDetails.exception.description); return r.result.result.value; };
  const until = async (expr, what) => { for (let i = 0; i < 100; i++) { if (await run(expr)) { check(true, what); return; } await sleep(50); } await shot('failed'); check(false, what); };
  // A real mouse click in the middle of the element.
  const click = async sel => {
    const at = await run(`(()=>{const e=${sel.startsWith('(') ? sel : `document.querySelector(${JSON.stringify(sel)})`};if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getClientRects()[0];return {x:r.x+Math.min(r.width/2,60),y:r.y+r.height/2};})()`);
    if (!at) throw new Error('nothing to click: ' + sel);
    for (const type of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, ...at, button: 'left', clickCount: 1 });
  };
  const type = async (sel, text) => { await run(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});e.focus();e.select();})()`); await send('Input.insertText', { text }); for (const t of ['keyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type: t, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 }); };
  const shot = async name => { if (shots) writeFileSync(join(shots, name + '.png'), Buffer.from((await send('Page.captureScreenshot', { captureBeyondViewport: true })).result.data, 'base64')); };
  const goto = async url => { await send('Page.navigate', { url }); await sleep(300); };
  return { run, until, click, type, shot, goto, errors };
}

const row = (sel, text) => `([...document.querySelectorAll(${JSON.stringify(sel)})].find(e=>e.textContent.includes(${JSON.stringify(text)})))`;

async function main() {
  const [base, safe, p] = await Promise.all([startServer(), startServer('--redact', '--readonly-ui', '--ingest-token', 'tok'), openPage()]);
  await Promise.all([seed(base), seed(safe, { authorization: 'Bearer tok' })]);

  await p.goto(base + '/');
  await p.until(`document.querySelectorAll('#svc-grid .card').length===7`, 'services tab lists the 7 services');
  await p.shot('1-services');
  await p.click(row('#svc-grid .card', "window.__pwned"));
  await p.until(`document.querySelector('#ts-svc').value.includes('__pwned')`, 'a service with a hostile name can be selected');
  await p.run(`selectService(curSvc)`);

  await p.click('.tab[data-tab=traces]');
  await p.until(`document.querySelectorAll('#trace-rows tr[data-act]').length===4`, 'trace list shows the 4 traces that start in the last hour');
  await p.click(row('#trace-rows tr', T.slice(0, 16)));
  await p.until(`document.querySelectorAll('.wf-row').length===18`, 'waterfall shows all 18 spans');
  const head = await p.run(`document.querySelector('#waterfall strong').textContent`);
  check(head.includes('18 spans, 4 services'), 'waterfall title counts spans and services', head);
  check(await p.run(`document.querySelector('.wf-row').textContent.includes('gateway op-0')`), 'the root span comes first');
  check(await p.run(`document.querySelectorAll('.wf-bar.err').length===1`), 'the failed span is marked');
  const rowText = await p.run(`${row('#trace-rows tr', T.slice(0, 16))}.textContent`);
  check(rowText.includes('gateway') && rowText.includes('op-0') && rowText.includes('1 ERROR'), 'the list names the root span and the error', rowText);
  await p.click(row('.wf-row', 'op-3'));
  await p.until(`document.querySelector('#span-attrs').innerText.includes('deployment.environment.name')`, 'inspector shows resource attributes');
  const insp = await p.run(`document.querySelector('#span-attrs').innerText`);
  check(insp.includes('org-7') && insp.includes('link.kind=shared-upstream'), 'inspector shows attributes and links', insp);
  await p.shot('2-waterfall-links');

  await p.click(`#span-attrs a[href^="#trace=b"]`);
  await p.until(`document.querySelector('#waterfall strong').textContent.includes(${JSON.stringify(SHARED)})`, 'a link opens the other trace');
  check((await p.run(`location.hash`)) === '#trace=' + SHARED, 'the open trace is in the address');
  await p.run(`history.back()`);
  await p.until(`document.querySelectorAll('.wf-row').length===18`, 'Back returns to the first trace');
  await p.click(row('.wf-row', 'op-3'));
  await p.click(row('#span-attrs a[href]', 'trace gone'));
  await p.until(`document.querySelector('#waterfall').textContent.includes('not stored here')`, 'a link to a trace that is gone says so');
  await p.goto(base + '/#trace=' + T);
  await p.until(`document.querySelectorAll('.wf-row').length===18`, 'an address with a trace id opens that trace');

  const listed = n => `document.querySelectorAll('#trace-rows tr[data-act]').length===${n}`;
  await p.click(row('.wf-row', 'op-3'));
  await p.click(row('#span-attrs a[data-act=filter]', 'wf 1 "x"'));
  await p.until(listed(1) + `&&document.querySelector('#trace-attr').value.length>0`, 'clicking a value searches for it: ' + await p.run(`document.querySelector('#trace-attr').value`));
  await p.type('#trace-attr', 'app.org.id=org-7 deployment.environment.name=dev');
  await p.until(listed(1), 'search by a span and a resource attribute');
  await p.shot('3-search');
  await p.type('#trace-attr', 'app.org.id=org-8');
  await p.until(`document.querySelector('#trace-rows').textContent.includes('No trace in this time range matches')`, 'a search without a match says so');
  await p.type('#trace-attr', 'nonsense');
  await p.until(`document.querySelector('#trace-rows').textContent.includes('key=value')`, 'a malformed search explains the format');
  await p.type('#trace-attr', '');
  await p.until(listed(4), 'an empty search lists all');
  await p.click('#trace-err');
  await p.until(listed(2), 'errors only');
  await p.click(row('#trace-rows tr', 'evil'));
  await p.until(`document.querySelectorAll('.wf-row').length===1&&document.querySelector('.wf-row').textContent.includes('onerror')`, 'a hostile trace is shown as text');
  await p.click('.wf-row');
  await p.click('#span-attrs h4');
  await p.click('#waterfall button');
  await p.until(`document.querySelector('#log-rows').textContent.includes('invalid time')`, 'correlated logs open, also with an impossible time');
  await p.click('#log-rows a');
  await p.until(`document.querySelector('#pane-traces').classList.contains('active')&&document.querySelectorAll('.wf-row').length===1`, 'the trace link in a log line opens the trace');
  await p.run(`location.hash='trace=odd'`);
  await p.until(`document.querySelectorAll('.wf-row').length===104`, 'circular and repeated parents are all shown once');
  await p.click('.tab[data-tab=metrics]');
  await p.until(`document.querySelectorAll('#metric-rows tr[data-act]').length===1`, 'metrics tab');
  await p.click('#metric-rows tr');
  await p.until(`document.querySelector('#metric-chart-title').textContent.includes('__pwned')`, 'a metric with a hostile name can be selected');
  for (const t of ['monitors', 'federation', 'services']) { await p.click(`.tab[data-tab=${t}]`); await p.until(`document.querySelector('#pane-${t}').classList.contains('active')`, t + ' tab opens'); }
  await sleep(300);

  await p.goto(safe + '/#trace=' + T);
  await p.until(`document.querySelectorAll('.wf-row').length===18`, 'redacted, read-only: waterfall');
  await p.click(row('.wf-row', 'op-3'));
  await p.until(`document.querySelector('#span-attrs').innerText.includes('link.kind=shared-upstream')`, 'redacted, read-only: links');
  await p.shot('4-redacted');
  await p.type('#trace-attr', 'app.org.id=org-7');
  await p.until(listed(1), 'redacted, read-only: search by a visible value');
  await p.type('#trace-attr', 'server.port=8381');
  await p.until(`document.querySelector('#trace-rows').textContent.includes('redacted and cannot be searched')`, 'redacted, read-only: a hidden value cannot be searched');

  // The numbers at the top, on a server that was restarted with data in its database.
  const data = join(dir, 'restarted');
  const first = await startServer('--data', data), proc = procs.at(-1);
  await seed(first);
  const cards = `['spans','metrics','logs'].map(k=>document.querySelector('#st-'+k).textContent).join()`;
  await p.goto(first + '/');
  await p.until(`${cards}==='124,1,1'`, 'the cards count spans, metrics and logs');
  await new Promise(r => { proc.on('exit', r); proc.kill(); });
  const restarted = await startServer('--data', data);
  await p.goto(restarted + '/#trace=' + T);
  await p.until(`document.querySelectorAll('.wf-row').length===18&&${cards}==='124,1,1'`, 'a trace link opened after a restart shows the trace and the same cards');
  await p.goto('about:blank');
  await p.goto(restarted + '/');
  await p.until(`${cards}==='124,1,1'`, 'the plain page shows the same cards');

  check(await p.run(`window.__pwned===undefined&&!document.querySelector('img,.wrap script')`), 'no injected script or element');
  check(p.errors.length === 0, 'no script errors', p.errors);
  console.log(`[ALL PASS] ${passed} UI checks`);
}

try { await main(); } catch (e) { console.error(e.message); process.exitCode = 1; } finally {
  await Promise.all(procs.map(c => new Promise(r => { if (c.exitCode !== null) return r(); c.on('exit', r); c.kill(); setTimeout(() => c.kill('SIGKILL'), 2000); })));
  rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
}
