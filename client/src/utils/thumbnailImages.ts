import { fromMarkdown } from 'mdast-util-from-markdown';
import { parseFragment, type DefaultTreeAdapterTypes } from 'parse5';

export interface BodyImage { url: string; alt: string }

function isThumbnailUrl(url: string) {
    if (!url || url.length > 2048 || /[\s<>"'\\\x7f]/.test(url)) return false;
    if (/^\/uploads\/images\/[A-Za-z0-9_.-]+(?:[?#].*)?$/.test(url)) return true;
    if (!/^https?:\/\/[^/?#@]+(?:[/?#]|$)/.test(url)) return false;
    try {
        const parsed = new URL(url);
        return !!parsed.hostname && parsed.port !== '0' && !parsed.username && !parsed.password;
    } catch { return false; }
}

// Parse actual image nodes. Code samples, comments, links and text do not become thumbnails.
export function collectBodyImages(markdown: string): BodyImage[] {
    if (!markdown.includes('![') && !/<img\b/i.test(markdown)) return [];
    const definitions = new Map<string, string>();
    const references: { url?: string; identifier?: string; alt?: string | null }[] = [];
    const visitHtml = (node: DefaultTreeAdapterTypes.Node) => {
        if ('tagName' in node && node.tagName === 'img') {
            const attr = (name: string) => node.attrs.find(a => a.name === name)?.value;
            references.push({ url: attr('src'), alt: attr('alt') });
        }
        if ('childNodes' in node) node.childNodes.forEach(visitHtml);
    };
    const visitMarkdown = (node: ReturnType<typeof fromMarkdown>['children'][number]) => {
        if (node.type === 'definition' && !definitions.has(node.identifier)) {
            definitions.set(node.identifier, node.url);
        }
        if (node.type === 'image' || node.type === 'imageReference') references.push(node);
        if (node.type === 'html' && /<img\b/i.test(node.value)) visitHtml(parseFragment(node.value));
        if ('children' in node) node.children.forEach(visitMarkdown);
    };
    fromMarkdown(markdown).children.forEach(visitMarkdown);
    // Definitions can follow their references. Resolve after traversal to preserve document order.
    const images = new Map<string, BodyImage>();
    for (const { url: inline, identifier, alt } of references) {
        const url = identifier ? definitions.get(identifier) : inline;
        if (url && isThumbnailUrl(url) && !images.has(url)) images.set(url, { url, alt: alt || '' });
    }
    return [...images.values()];
}

// A server-side attachment may appear with an absolute API URL or its relative path.
export function imageKey(url: string, origins: string[]) {
    if (!url.startsWith('/uploads/images/') && !/^https?:\/\//.test(url)) return url;
    try {
        const parsed = new URL(url, origins[0]);
        if (origins.includes(parsed.origin) && /^\/uploads\/images\/[A-Za-z0-9_.-]+$/.test(parsed.pathname)) {
            return parsed.pathname;
        }
    } catch { /* Preserve unrelated URLs verbatim. */ }
    return url;
}

export function resolveEditorThumbnail(source: string | null, images: BodyImage[], origins: string[]) {
    if (!source?.startsWith('image:')) return source;
    const key = imageKey(source.slice(6), origins);
    return images.some(({ url }) => imageKey(url, origins) === key) ? source : null;
}
