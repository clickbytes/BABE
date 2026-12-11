import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { basename, dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const browser = process.env.BABE_CHROMIUM || (process.platform === 'win32'
  ? join(process.env['ProgramFiles(x86)'] || 'C:/Program Files (x86)', 'Microsoft/Edge/Application/msedge.exe')
  : 'chromium');
const source = readFileSync(process.argv[2] || 'build/graph-plans/T-0017.html', 'utf8');
const marker = /(<script type="application\/json" id="plan-data">)([^]*?)(<\/script>)/;
const data = JSON.parse(source.match(marker)[2]);
const tempRoot = realpathSync(tmpdir());
const temp = mkdtempSync(join(tempRoot, 'babe-plan-ui-'));

function chrome(url, label, width, budget) {
  return new Promise((resolve, reject) => {
    const process = spawn(browser, [
      '--headless', '--disable-gpu', '--disable-extensions', '--no-first-run',
      '--disable-background-networking', '--dump-dom', `--window-size=${width},900`,
      `--user-data-dir=${join(temp, label)}`, `--virtual-time-budget=${budget}`, url,
    ], { windowsHide: true });
    let output = '', failures = '';
    const deadline = setTimeout(() => {
      process.kill();
      reject(Error('Browser timed out: '+label));
    }, 25000);
    process.stdout.on('data', chunk => { output += chunk; });
    process.stderr.on('data', chunk => { failures += chunk; });
    process.on('error', error => { clearTimeout(deadline); reject(error); });
    process.on('close', code => {
      clearTimeout(deadline);
      if (code !== 0 || !output.includes('data-plan-smoke="pass"')) {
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

const liveNode = data.nodes.find(n => n.requires.length);
const liveCheck = `
  const key = ${JSON.stringify(liveNode.id)};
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
    else if (q.value !== key || selectNode(key).getAttribute('aria-pressed') !== 'true') report('Live refresh lost focus context');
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

  const initial = {...structuredClone(data), live: true};
  initial.nodes.find(n => n.id === liveNode.id).status = 'active';
  const next = structuredClone(initial);
  Object.assign(next.nodes.find(n => n.id === liveNode.id), {
    status: 'review', note: 'New live evidence from the test server',
  });
  const live = source.replace(marker, (_, open, _raw, close) =>
    open + JSON.stringify(initial).replaceAll('<', '\\u003c') + close
  ).replace('</body>', harness(liveCheck) + '</body>');
  let polls = 0;
  const server = createServer((request, response) => {
    if (request.url === '/') response.writeHead(200, {'Content-Type': 'text/html'}).end(live);
    else if (request.url === '/state') response.writeHead(200, {'Content-Type': 'application/json'})
      .end(JSON.stringify(++polls === 1 ? initial : next));
    else response.writeHead(404).end();
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  try {
    await chrome(`http://127.0.0.1:${server.address().port}/`, 'loopback-refresh', 1360, 7200);
    if (polls < 2) throw Error('Expected at least two live requests');
  } finally {
    server.close();
  }
} finally {
  const resolved = realpathSync(temp);
  if (dirname(resolved) !== tempRoot || !basename(resolved).startsWith('babe-plan-ui-')) throw Error('Unsafe test cleanup');
  rmSync(resolved, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
}
