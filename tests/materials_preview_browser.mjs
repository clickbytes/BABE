import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const browser = process.env.BABE_CHROMIUM || (process.platform === 'win32'
  ? join(process.env['ProgramFiles(x86)'] || 'C:/Program Files (x86)', 'Microsoft/Edge/Application/msedge.exe')
  : 'chromium');
const source = readFileSync(process.argv[2] || 'docs/materials-preview.html', 'utf8');
const tempRoot = realpathSync(tmpdir());
const temp = mkdtempSync(join(tempRoot, 'babe-materials-ui-'));
const harness = `<script>
  window.addEventListener('load', () => {
    try {
      const projection = document.querySelector('#projection');
      const variants = document.querySelector('#variants');
      const geometry = JSON.parse(document.querySelector('#materials-data').textContent).geometry;
      const snapshot = () => {
        const cards = [...variants.querySelectorAll('svg')].filter(s => s.querySelector('circle[data-element]'));
        if (cards.length !== 2) throw Error('Expected two plotted variants');
        return cards.map(card => {
          const circles = [...card.querySelectorAll('circle[data-element][data-layer]')];
          if (circles.length !== 16) throw Error('Expected 16 sites per variant');
          for (const layer of ['lower', 'upper']) {
            for (const [element, count] of [['Cr',2], ['I',6]]) {
              if (circles.filter(c => c.dataset.element === element && c.dataset.layer === layer).length !== count)
                throw Error('Incorrect layer composition');
            }
          }
          if (!card.querySelector('title')?.textContent || !card.querySelector('desc')?.textContent)
            throw Error('Missing accessible plot name or description');
          return circles.map(c => [Number(c.getAttribute('cx')), Number(c.getAttribute('cy'))]);
        });
      };
      const projections = ['top', 'side', 'oblique'].map(value => {
        projection.value = value;
        if (projection.value !== value) throw Error('Missing projection '+value);
        projection.dispatchEvent(new Event('change', {bubbles:true}));
        const [p0, p1] = snapshot();
        const points = [p0, p1].flat();
        const elevation = 26 * Math.PI / 180;
        const [a1, a2] = geometry.common_cell_angstrom;
        const physical = geometry.anchors.flatMap(v => v.atoms.map(atom => {
          const [u,v] = atom.fractional.map(t => t - Math.floor(t));
          const x = u * a1[0] + v * a2[0];
          const y = u * a1[1] + v * a2[1];
          const z = atom.cartesian_angstrom[2];
          if (value === 'top') return [x, -y];
          if (value === 'side') return [x, -z];
          const horizontal = Math.sqrt(3) / 2 * x - y / 2;
          const depth = x / 2 + Math.sqrt(3) / 2 * y;
          return [horizontal, -Math.cos(elevation) * z - Math.sin(elevation) * depth];
        }));
        const comp = physical.findIndex(p => Math.abs(p[0] - physical[0][0]) > 1);
        const scale = (points[comp][0] - points[0][0]) / (physical[comp][0] - physical[0][0]);
        if (!(scale > 0) || points.some((p,i) => p.some((v,j) =>
          Math.abs(v - points[0][j] - scale * (physical[i][j] - physical[0][j])) > 1e-5)))
          throw Error('Inconsistent scale or coordinates in '+value);
        return JSON.stringify([p0,p1]);
      });
      if (new Set(projections).size !== 3) throw Error('Projection did not change the rendered points');
      const azimuth = document.querySelector('#azimuth');
      const elevation = document.querySelector('#elevation');
      const orbit = document.querySelector('#orbit');
      if (orbit.hidden) throw Error('Orbit controls not available in 3D');
      azimuth.value = '71';
      azimuth.dispatchEvent(new Event('input', {bubbles:true}));
      if (JSON.stringify(snapshot()) === projections[2]) throw Error('Orbit does not move atoms');
      elevation.value = '42';
      elevation.dispatchEvent(new Event('input', {bubbles:true}));
      document.querySelector('#reset-camera').click();
      if (JSON.stringify(snapshot()) !== projections[2]) throw Error('Reset does not restore the shared view');
      projection.value = 'top';
      projection.dispatchEvent(new Event('change', {bubbles:true}));
      if (!orbit.hidden) throw Error('Orbit controls must be hidden in top view');
      if (document.querySelectorAll('#references a[href^="https://doi.org/"]').length !== 4)
        throw Error('Missing source links');
      if (document.documentElement.scrollWidth > window.innerWidth + 1)
        throw Error('Preview causes horizontal overflow');
      document.body.dataset.smokeResult = 'pass';
    } catch (error) {
      document.body.dataset.smokeResult = 'fail';
      document.body.dataset.smokeError = String(error);
    }
  });
</script>`;

try {
  const file = join(temp, 'smoke.html');
  if (!/<\/body>/i.test(source)) throw Error('Expected HTML body');
  writeFileSync(file, source.replace(/<\/body>/i, harness + '</body>'));
  for (const width of [620, 1360]) {
    const result = spawnSync(browser, [
      '--headless', '--disable-gpu', '--disable-extensions', '--no-first-run',
      '--disable-background-networking', '--dump-dom', `--window-size=${width},900`,
      `--user-data-dir=${join(temp, 'profile-' + width)}`, pathToFileURL(file).href,
    ], { encoding: 'utf8', windowsHide: true, timeout: 20000, maxBuffer: 4 * 1024 * 1024 });
    if (result.error) throw result.error;
    if (result.status !== 0 || !result.stdout.includes('data-smoke-result="pass"')) {
      const failure = result.stdout.match(/data-smoke-error="[^"]+"/)?.[0];
      throw Error(`Browser check failed at width ${width}: ${failure || result.stderr}`);
    }
    console.log(`Rendered CrI3 preview passed at width ${width}.`);
  }
} finally {
  const resolved = realpathSync(temp);
  if (dirname(resolved) !== tempRoot || !basename(resolved).startsWith('babe-materials-ui-'))
    throw Error('Refusing to remove a browser profile outside the test directory');
  rmSync(resolved, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
}
