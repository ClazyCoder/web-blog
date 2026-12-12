import { memo, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { buildTocRows, type TocItem } from '../utils/tocParser';

interface TableOfContentsProps {
    headings: TocItem[];
    activeId: string;
    onItemClick: (id: string) => void;
    onTopClick: () => void;
}

const TableOfContents = memo(function TableOfContents({
    headings, activeId, onItemClick, onTopClick,
}: TableOfContentsProps) {
    const rows = useMemo(() => buildTocRows(headings), [headings]);
    const groups = useMemo(() => rows.filter(row => row.hasChildren).map(row => row.id), [rows]);
    const [expanded, setExpanded] = useState(() => new Set(
        rows.filter((row, i) => row.hasChildren && rows[i + 1].level < 3).map(row => row.id)
    ));
    const allOpen = groups.every(id => expanded.has(id));
    const current = rows.find(row => row.id === activeId);
    const visibleId = current?.ancestors.find(id => !expanded.has(id)) ?? activeId;
    const listRef = useRef<HTMLOListElement>(null);

    useLayoutEffect(() => {
        const list = listRef.current;
        if (!list) return;
        const sync = () => {
            const link = list.querySelector<HTMLAnchorElement>('[aria-current]');
            if (!link) return;
            const top = link.offsetTop;
            const bottom = top + link.offsetHeight;
            list.style.setProperty('--toc-top', top + 'px');
            list.style.setProperty('--toc-height', link.offsetHeight + 'px');

            // Scroll only the outline. scrollIntoView would also move the article behind it.
            if (top < list.scrollTop || bottom > list.scrollTop + list.clientHeight) {
                const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
                list.scrollTo({
                    top: top < list.scrollTop ? top : bottom - list.clientHeight,
                    behavior: reduced ? 'instant' : 'smooth',
                });
            }
        };
        sync();
        const resize = new ResizeObserver(sync);
        resize.observe(list);
        return () => resize.disconnect();
    }, [visibleId, expanded]);

    return (
        <nav className="toc-outline" aria-label="목차">
            <ol ref={listRef}>
                {rows.map(row => {
                    if (!row.ancestors.every(id => expanded.has(id))) return null;
                    const open = expanded.has(row.id);
                    return (
                        <li key={row.id} style={{ paddingInlineStart: row.ancestors.length * 14 }}>
                            <a href={`#${encodeURIComponent(row.id)}`}
                                aria-current={row.id === visibleId ? 'location' : undefined}
                                title={row.text}
                                onClick={event => {
                                    if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
                                    event.preventDefault();
                                    onItemClick(row.id);
                                }}>
                                <span className="line-clamp-2">{row.text}</span>
                            </a>
                            {row.hasChildren && (
                                <button type="button" aria-expanded={open} title={row.text}
                                    aria-label={`${row.text} 하위 목차 ${open ? '접기' : '펼치기'}`}
                                    onClick={() => setExpanded(previous => {
                                        const next = new Set(previous);
                                        if (open) next.delete(row.id);
                                        else next.add(row.id);
                                        return next;
                                    })}>
                                    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                                        <path d="M6 3l5 5-5 5" stroke="currentColor" strokeWidth="1.6" />
                                    </svg>
                                </button>
                            )}
                        </li>
                    );
                })}
            </ol>
            <div className="toc-tools">
                {groups.length > 0 && (
                    <button type="button" aria-pressed={allOpen}
                        onClick={() => setExpanded(new Set(allOpen ? [] : groups))}>
                        {allOpen ? '세부 목차 접기' : '세부 목차 펼치기'}
                    </button>
                )}
                <button type="button" onClick={onTopClick}>맨 위로 <span aria-hidden="true">↑</span></button>
            </div>
        </nav>
    );
});

export default TableOfContents;
