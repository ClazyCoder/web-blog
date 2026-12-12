import { memo, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import 'katex/dist/katex.min.css';
import rehypeHighlight from 'rehype-highlight';
import rehypeRaw from 'rehype-raw';
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize';
import 'highlight.js/styles/github-dark-dimmed.css';
import { extractTextFromChildren, resolveHeadingId, type TocItem } from '../utils/tocParser';
import MarkdownCodeBlock from './MarkdownCodeBlock';
import MarkdownCode from './MarkdownCode';

interface PostMarkdownContentProps {
    content: string;
    headings: TocItem[];
}

function makeHeading(level: 1 | 2 | 3, headings: TocItem[]): Components['h2'] {
    const Tag = `h${level}` as const;
    return function ArticleHeading({ children, node }) {
        const text = extractTextFromChildren(children);
        const id = resolveHeadingId(text, level, headings, node?.position?.start.line);
        return (
            <Tag id={id} tabIndex={-1}>
                <Link to={`#${encodeURIComponent(id)}`} preventScrollReset
                    className="heading-anchor" aria-label={`${text} 섹션 링크`}>#</Link>
                {children}
            </Tag>
        );
    };
}

const PostMarkdownContent = memo(function PostMarkdownContent({ content, headings }: PostMarkdownContentProps) {
    const prose = useRef<HTMLDivElement>(null);

    useEffect(() => {
        const root = prose.current;
        if (!root || !('IntersectionObserver' in window)) return;
        const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
        if (reduced.matches) return;
        // Only animate new blocks at the bottom edge. Fast jumps and deep links stay immediately readable.
        const observer = new IntersectionObserver(entries => {
            for (const { target, isIntersecting, boundingClientRect } of entries) {
                if (!isIntersecting) continue;
                observer.unobserve(target);
                if (boundingClientRect.top > window.innerHeight * .78) target.classList.add('article-arrive');
            }
        });
        root.querySelectorAll(':scope > :is(h1,h2,h3,.code-block,.article-table,blockquote)').forEach(
            block => observer.observe(block)
        );
        return () => observer.disconnect();
    }, [content]);

    return (
        <div ref={prose} className="markdown-content article-prose">
            <ReactMarkdown
                remarkPlugins={[remarkMath, remarkGfm]}
                rehypePlugins={[rehypeRaw, [rehypeSanitize, {
                    ...defaultSchema,
                    tagNames: [...(defaultSchema.tagNames || []), 'br', 'hr', 'sub', 'sup', 'mark', 'abbr', 'details', 'summary'],
                    attributes: {
                        ...defaultSchema.attributes,
                        code: [['className', /^language-/, /^hljs$/]],
                        '*': [...(defaultSchema.attributes?.['*'] || []), 'className', 'class', 'id'],
                    },
                }], rehypeKatex, [rehypeHighlight, { plainText: ['mermaid'] }]]}
                components={{
                    h1: makeHeading(1, headings),
                    h2: makeHeading(2, headings),
                    h3: makeHeading(3, headings),
                    a: ({ href, children, title }) => {
                        if (!href || /^(?:javascript|data|vbscript):/i.test(href)) return <>{children}</>;
                        if (href.startsWith('#')) return <Link to={href} title={title} preventScrollReset>{children}</Link>;
                        return <a href={href} title={title} target="_blank" rel="noopener noreferrer">{children}</a>;
                    },
                    code: MarkdownCode,
                    pre: ({ children }) => <MarkdownCodeBlock>{children}</MarkdownCodeBlock>,
                    table: ({ children }) => (
                        <div className="article-table" tabIndex={0} role="region" aria-label="표">
                            <table>{children}</table>
                        </div>
                    ),
                    img: ({ src, alt, title }) => <img src={src} alt={alt ?? ''} title={title} loading="lazy" />,
                }}
            >
                {content}
            </ReactMarkdown>
        </div>
    );
});

export default PostMarkdownContent;
