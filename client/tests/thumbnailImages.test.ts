import assert from 'node:assert/strict';
import { test } from 'node:test';
import { collectBodyImages, resolveEditorThumbnail } from '../src/utils/thumbnailImages.ts';

const origins = ['https://blog.example', 'https://api.example'];
const upload = '/uploads/images/cover.gif';
const photo = 'https://example.org/img.png?v=7&w=300';

test('editor collects distinct Markdown and HTML images in document order', () => {
    const text = [
        `![표지](<${upload}> "첫 이미지")`,
        '<div><IMG ALT="도식" src="https://example.org/img.png?v=7&amp;w=300"></div>',
        `![같은 이미지](${upload})`,
    ].join('\n\n');
    assert.deepEqual(collectBodyImages(text), [{ url: upload, alt: '표지' }, { url: photo, alt: '도식' }]);
});

test('code, comments, credentials, unknown schemes and non-upload paths are excluded', () => {
    const text = [
        '```md', `![](${upload})`, '```', `\`<img src="${photo}">\``,
        `<!-- <img src="${photo}"> -->`, '![](//example.net/img)', '![](data:image/gif;base64,x)',
        '![](/admin)', '![](https://someone@example.net/img)', '[link](https://example.net/test)',
    ].join('\n\n');
    assert.deepEqual(collectBodyImages(text), []);
});

test('inline, reference and HTML images resolve in order without offering unused definitions', () => {
    const text = [
        '![도식](https://example.org/result(1).png?v=2&amp;w=300)',
        '![참조][logo]',
        '<img src="/uploads/images/next.gif">',
        '[logo]: /uploads/images/logo.png',
        '[logo]: /uploads/images/ignored.png',
        '[unused]: /uploads/images/unused.png',
    ].join('\n\n');
    assert.deepEqual(collectBodyImages(text), [
        { url: 'https://example.org/result(1).png?v=2&w=300', alt: '도식' },
        { url: '/uploads/images/logo.png', alt: '참조' },
        { url: '/uploads/images/next.gif', alt: '' },
    ]);
});

test('deleted body image falls back to automatic, equivalent attachment URL stays selected', () => {
    const source = 'image:' + upload;
    assert.equal(resolveEditorThumbnail(source, [], origins), null);
    assert.equal(resolveEditorThumbnail(source, [{ url: origins[1] + upload, alt: '' }], origins), source);
    assert.equal(resolveEditorThumbnail(source, [{ url: 'https://other.example' + upload, alt: '' }], origins), null);
    for (const value of [null, 'builtin:server', 'icon:1']) {
        assert.equal(resolveEditorThumbnail(value, [], origins), value);
    }
});
