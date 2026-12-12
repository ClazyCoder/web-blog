import { useEffect, useRef, useState } from 'react';
import type { TocItem } from '../utils/tocParser';

export function useArticleReading(headings: TocItem[], ready: boolean) {
    const articleRef = useRef<HTMLElement>(null);
    const [activeHeadingId, setActiveHeadingId] = useState('');
    const [progress, setProgress] = useState(0);

    useEffect(() => {
        const article = articleRef.current;
        if (!ready || !article) return;
        const sections = headings.map(item => document.getElementById(item.id))
            .filter((el): el is HTMLElement => el !== null && article.contains(el));
        const header = document.querySelector('.site-header');
        const outline = document.querySelector('.toc-trigger');
        let frame = 0;

        const measure = () => {
            frame = 0;
            // The last line of the post, not the recommendations or footer, ends the reading track.
            const bottom = article.getBoundingClientRect().bottom;
            const distance = bottom + window.scrollY - window.innerHeight;
            const fraction = distance > 0 ? window.scrollY / distance : 1;
            setProgress(Math.round(Math.min(1, Math.max(0, fraction)) * 100));

            if (!sections.length) return;
            const threshold = (header?.getBoundingClientRect().bottom ?? 76) + (outline?.clientHeight ?? 0) + 36;
            let low = 0;
            let high = sections.length;
            while (low + 1 < high) {
                const mid = Math.floor((low + high) / 2);
                if (sections[mid].getBoundingClientRect().top <= threshold) low = mid;
                else high = mid;
            }
            const atEnd = distance > 0 && bottom <= window.innerHeight + 1;
            setActiveHeadingId(sections[atEnd ? sections.length - 1 : low].id);
        };

        function schedule() {
            if (!frame) frame = requestAnimationFrame(measure);
        }

        // Images, diagrams, wrapping code or opening a details element can move later sections.
        const resize = new ResizeObserver(schedule);
        resize.observe(article);
        schedule();
        window.addEventListener('scroll', schedule, { passive: true });
        window.addEventListener('resize', schedule);

        return () => {
            window.removeEventListener('scroll', schedule);
            window.removeEventListener('resize', schedule);
            resize.disconnect();
            cancelAnimationFrame(frame);
        };
    }, [headings, ready]);

    return { articleRef, activeHeadingId, setActiveHeadingId, progress };
}
