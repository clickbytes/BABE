import { execFile, spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { basename, dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { promisify } from 'node:util';

const browser = process.env.BABE_CHROMIUM || (process.platform === 'win32'
  ? join(process.env['ProgramFiles(x86)'] || 'C:/Program Files (x86)', 'Microsoft/Edge/Application/msedge.exe')
  : 'chromium');
const source = readFileSync(process.argv[2] || 'build/graph-plans/T-0017.html', 'utf8');
const python = process.env.BABE_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const run = promisify(execFile);
const tempRoot = realpathSync(tmpdir());
const temp = mkdtempSync(join(tempRoot, 'babe-plan-ui-'));
let safeToRemove = true;

async function waitClosed(closed, label) {
  let deadline;
  try {
    await Promise.race([closed, new Promise((_, reject) => {
      deadline = setTimeout(() => {
        safeToRemove = false;
        reject(Error(label + ' did not close; retained test directory ' + temp));
      }, 5000);
    })]);
  } finally {
    clearTimeout(deadline);
  }
}

function chrome(url, label, width, budget) {
  return new Promise((resolve, reject) => {
    const process = spawn(browser, [
      '--headless', '--disable-gpu', '--disable-extensions', '--no-first-run',
      '--disable-background-networking', '--dump-dom', `--window-size=${width},900`,
      `--user-data-dir=${join(temp, label)}`, `--virtual-time-budget=${budget}`, url,
    ], { windowsHide: true });
    let output = '', failures = '';
    let timedOut = false;
    let killDeadline;
    const deadline = setTimeout(() => {
      timedOut = true;
      process.kill();
      killDeadline = setTimeout(() => {
        safeToRemove = false;
        reject(Error('Browser did not close; retained test directory ' + temp));
      }, 5000);
    }, 25000);
    process.stdout.on('data', chunk => { output += chunk; });
    process.stderr.on('data', chunk => { failures += chunk; });
    process.on('error', error => { clearTimeout(deadline); reject(error); });
    process.on('close', code => {
      clearTimeout(deadline);
      clearTimeout(killDeadline);
      if (timedOut) {
        reject(Error('Browser timed out: '+label));
      } else if (code !== 0 || !output.includes('data-plan-smoke="pass"')) {
        reject(Error(label + ': ' + (output.match(/data-plan-error="[^"]+"/)?.[0] || failures)));
      } else {
        console.log('Iteration graph browser check passed: '+label);
        resolve();
      }
    });
  });
}

function harness(check) {
  return `<script>
    const selectNode = key => [...document.querySelectorAll('.node-button')].find(n => n.dataset.nodeId === key);
    const report = error => {
      document.body.dataset.planSmoke = error ? 'fail' : 'pass';
      if (error) document.body.dataset.planError = String(error);
    };
    window.addEventListener('load', () => {
      try { ${check} } catch (error) { report(error); }
    });
  </script>`;
}

const mainCheck = `
  const model = JSON.parse(document.querySelector('#plan-data').textContent);
  const recordType = model.record.startsWith('T-') ? 'Task' : 'Iteration';
  if (!document.querySelector('#plan-record-label').textContent.startsWith(recordType)) throw Error('Wrong source record type');
  const node = model.nodes.find(n => n.requires.length);
  const buttons = document.querySelectorAll('.node-button');
  if (buttons.length !== model.nodes.length) throw Error('Node count differs from replay');
  const edges = [...document.querySelectorAll('.edge[data-from][data-to]')];
  if (edges.length !== model.nodes.reduce((n,x) => n+x.requires.length, 0)) throw Error('Wrong edge count');
  for (const dep of node.requires)
    if (!edges.some(e => e.dataset.from === dep && e.dataset.to === node.id)) throw Error('Edge reversed or missing');
  selectNode(node.id).click();
  if (!document.querySelector('#details-content').textContent.includes(node.title)) throw Error('Missing selected details');
  if (selectNode(node.id).getAttribute('aria-pressed') !== 'true') throw Error('Selection not accessible');
  const q = document.querySelector('#search');
  q.value = '__nothing_can_match__';
  q.dispatchEvent(new Event('input'));
  if ([...buttons].some(n => !n.classList.contains('filtered-out'))) throw Error('Search did not filter');
  document.querySelector('#clear-filters').click();
  if ([...buttons].some(n => n.classList.contains('filtered-out'))) throw Error('Clear did not restore nodes');
  if (document.documentElement.scrollWidth > window.innerWidth + 1) throw Error('Page overflows horizontally');
  report(window.__offlineFetch ? 'Offline page called fetch' : null);
`;

const liveCheck = `
  const key = 'measure';
  selectNode(key).click();
  const q = document.querySelector('#search');
  q.value = key;
  q.dispatchEvent(new Event('input'));
  const probe = () => {
    if (!document.querySelector('#details-content').textContent.includes('New live evidence from the test server')) return;
    const expected = JSON.parse(document.querySelector('#plan-data').textContent).nodes.filter(n => n.status === 'review').length + 1;
    if (!selectNode(key).classList.contains('status-review') ||
        Number(document.querySelector('#summary .count-chip.review strong').textContent) !== expected)
      report('Live refresh did not recompute node status and review count');
    else if (q.value !== key || selectNode(key).getAttribute('aria-pressed') !== 'true') report('Live refresh lost filter or selection');
    else report(null);
    observer.disconnect();
  };
  const observer = new MutationObserver(probe);
  observer.observe(document.querySelector('#details-content'), {childList:true, subtree:true});
  probe();
  setTimeout(() => { if (!document.body.dataset.planSmoke) report('No live state update'); }, 6500);
`;

try {
  const offline = source.replace('<head>', '<head><script>window.fetch=()=>{window.__offlineFetch=true;throw Error("offline fetch");};</script>')
    .replace('</body>', harness(mainCheck) + '</body>');
  const file = join(temp, 'offline.html');
  writeFileSync(file, offline);
  await chrome(pathToFileURL(file).href, 'offline-desktop', 1360, 1000);
  await chrome(pathToFileURL(file).href, 'offline-narrow', 620, 1000);

  // Proxy only to add the test harness and advance the actual plan after its
  // first state read. The page and all state are produced by the real CLI.
  const packet = join(temp, 'T-9998.json');
  writeFileSync(packet, JSON.stringify({
    schema: 'babe-iteration-plan/1', name: 'browser-fixture', record: 'T-9998',
    title: 'Disposable browser fixture',
    nodes: [{id: 'measure', title: 'Exercise a live transition', kind: 'work', requires: [],
             owner: 'operator', reviewer: 'reviewer'}],
    events: [{node: 'measure', actor: 'operator', action: 'start', note: 'Before review'}],
  }));
  const tool = 'tools/iteration_plan.py';
  const backend = spawn(python, [tool, packet, 'serve'], {windowsHide: true});
  const backendClosed = new Promise(resolve => backend.once('close', resolve));
  try {
    const url = await new Promise((resolve, reject) => {
      let output = '';
      const deadline = setTimeout(() => reject(Error('Python live server did not start')), 8000);
      backend.stdout.on('data', chunk => {
        output += chunk;
        const address = output.match(/^http:\/\/127\.0\.0\.1:\d+\/\r?\n/);
        if (address) { clearTimeout(deadline); resolve(address[0].trim()); }
      });
      backend.on('error', error => { clearTimeout(deadline); reject(error); });
      backend.on('close', code => { clearTimeout(deadline); reject(Error('Live server exited '+code)); });
    });
    const response = await fetch(url);
    if (!response.ok) throw Error('Python live page could not be loaded');
    const live = (await response.text()).replace('</body>', harness(liveCheck) + '</body>');
    let polls = 0, transition;
    const proxy = createServer(async (request, res) => {
      try {
        if (request.url === '/') {
          res.writeHead(200, {'Content-Type': 'text/html'}).end(live);
        } else if (request.url === '/state') {
          if (transition) await transition;
          const current = await fetch(url + 'state');
          res.writeHead(current.status, {'Content-Type': 'application/json'}).end(await current.text());
          if (++polls === 1) {
            transition = run(python, [tool, packet, 'event', 'measure', 'operator', 'submit',
                                      'New live evidence from the test server']);
            // Report the error on the next request without an unhandled rejection.
            void transition.catch(() => {});
          }
        } else res.writeHead(404).end();
      } catch {
        if (!res.headersSent) res.writeHead(502);
        res.end();
      }
    });
    await new Promise(resolve => proxy.listen(0, '127.0.0.1', resolve));
    try {
      await chrome(`http://127.0.0.1:${proxy.address().port}/`, 'real-loopback-refresh', 1360, 10000);
      if (polls < 2) throw Error('Expected at least two live requests');
      await transition;
    } finally {
      const proxyClosed = new Promise(resolve => proxy.close(resolve));
      proxy.closeAllConnections();
      await waitClosed(proxyClosed, 'Browser test proxy');
    }
  } finally {
    backend.kill();
    await waitClosed(backendClosed, 'Python live server');
  }
} finally {
  const resolved = realpathSync(temp);
  if (dirname(resolved) !== tempRoot || !basename(resolved).startsWith('babe-plan-ui-')) throw Error('Unsafe test cleanup');
  if (safeToRemove) rmSync(resolved, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
}
