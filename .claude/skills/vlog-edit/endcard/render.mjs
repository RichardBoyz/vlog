// node render.mjs <out.mp4>                          the end card, 4K 59.94 fps
// node render.mjs <out folder> stills '{"font":…}'   check frames, optionally with other props
// Run "npm install" in this folder first.
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { bundle } from '@remotion/bundler';
import { renderMedia, renderStill, selectComposition } from '@remotion/renderer';

const here = path.dirname(fileURLToPath(import.meta.url));
const [given, stills, props = '{}'] = process.argv.slice(2);
if (!given) throw new Error('usage: node render.mjs <out>');
const target = path.resolve(given);
process.chdir(here); // keeps the downloaded browser and the cache in this folder's node_modules
const serveUrl = await bundle({ entryPoint: path.join(here, 'index.jsx') });
const inputProps = JSON.parse(props);
const composition = await selectComposition({ serveUrl, id: 'endcard', inputProps });
if (stills) {
  for (const s of [1.2, 2.3, 3.2, 3.75, 5.5]) {
    await renderStill({ composition, serveUrl, inputProps, frame: Math.round(s * composition.fps), output: path.join(target, `${s}.png`) });
  }
} else {
  await renderMedia({ composition, serveUrl, inputProps, codec: 'h264', crf: 14, scale: 2, muted: true, colorSpace: 'bt709', pixelFormat: 'yuv420p', outputLocation: target });
}
