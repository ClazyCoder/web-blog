import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const cwd = fileURLToPath(new URL('../public/', import.meta.url));
const manifest = JSON.parse(readFileSync(new URL('../public/site.webmanifest', import.meta.url)));
const magick = (...args) => execFileSync('magick', args, { cwd, stdio: 'inherit' });

// Render the 19-unit SVG at 40x, then sample without blending neighboring pixels.
const source = ['-background', 'none', '-density', '3840', 'forest-cat.svg'];
function render(file, size, opaque = false) {
    const resize = size === '16x16'
        // Preserve the single-pixel nose and ear tips on the even favicon grid.
        ? ['-sample', '20x20', '-sample', '18x18']
        : ['-sample', size];
    const background = opaque
        ? ['-background', manifest.background_color, '-alpha', 'remove', '-alpha', 'off']
        : [];
    magick(...source, ...resize, ...background, '-gravity', 'center', '-extent', size,
        '-strip', '-depth', '8', file);
}

mkdirSync(new URL('../public/windows/', import.meta.url), { recursive: true });
for (const { src, sizes } of manifest.icons) {
    const file = src.slice(1).split('?')[0];
    render(file, sizes, /^windows\/(tile|splash)-/.test(file));
}
render('apple-touch-icon.png', '180x180', true);
render('favicon-16x16.png', '16x16');
render('favicon-32x32.png', '32x32');
magick('favicon-16x16.png', 'favicon-32x32.png', '(', ...source, '-sample', '48x48', ')',
    '-depth', '8', 'favicon.ico');
