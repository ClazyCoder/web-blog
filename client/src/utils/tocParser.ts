import { isValidElement } from 'react';
import type { ReactNode } from 'react';

export interface TocItem {
    id: string;
    text: string;
    level: number;
    sourceLine?: number;
}

/**
 * 헤딩 텍스트를 slug 기본 형태로 정규화
 * 한글/영문/숫자를 지원하고 특수문자를 제거한다.
 */
export function slugifyHeadingText(text: string): string {
    const base = text
        .toLowerCase()
        .trim()
        .replace(/[^\w\s\uAC00-\uD7AF\u3131-\u3163\u314F-\u3163-]/g, '')
        .replace(/[\s]+/g, '-')
        .replace(/-+/g, '-')
        .replace(/^-|-$/g, '');

    return base || 'heading';
}

/**
 * 텍스트를 URL-safe slug로 변환
 * 중복 slug 처리를 위해 slugCount를 사용
 */
export function generateSlug(text: string, slugCount: Map<string, number>): string {
    const slug = slugifyHeadingText(text);
    const count = slugCount.get(slug) || 0;
    slugCount.set(slug, count + 1);

    return count === 0 ? slug : `${slug}-${count}`;
}

/**
 * React children에서 순수 텍스트를 추출
 * ReactMarkdown이 넘겨주는 children (string | ReactNode[])를 처리
 */
export function extractTextFromChildren(children: ReactNode): string {
    if (typeof children === 'string') return children;
    if (typeof children === 'number') return String(children);
    if (Array.isArray(children)) {
        return children.map(extractTextFromChildren).join('');
    }
    if (isValidElement<{ children?: ReactNode }>(children)) {
        return extractTextFromChildren(children.props.children);
    }
    return '';
}

/**
 * 마크다운 원본 문자열에서 헤딩(#, ##, ###)을 파싱하여 TocItem 배열로 반환
 * 코드 블록 내부의 #은 무시
 */
export function parseMarkdownHeadings(markdown: string): TocItem[] {
    const lines = markdown.split('\n');
    const headings: TocItem[] = [];
    const slugCount = new Map<string, number>();
    let fence = '';

    for (const [lineIndex, line] of lines.entries()) {
        // A shorter delimiter or a different marker inside a fence is code, not its end.
        const marker = line.trim().match(/^(`{3,}|~{3,})(.*)$/);
        if (fence) {
            if (marker && marker[1].startsWith(fence) && !marker[2].trim()) fence = '';
            continue;
        }
        if (marker && !(marker[1][0] === '`' && marker[2].includes('`'))) {
            fence = marker[1];
            continue;
        }

        // ATX 스타일 헤딩 매칭 (# ~ ###)
        const match = line.match(/^(#{1,3})\s+(.+)$/);
        if (match) {
            const level = match[1].length;
            const text = match[2].replace(/\*\*(.+?)\*\*/g, '$1') // bold 제거
                .replace(/\*(.+?)\*/g, '$1')     // italic 제거
                .replace(/`(.+?)`/g, '$1')        // inline code 제거
                .replace(/\[(.+?)\]\(.+?\)/g, '$1') // link 텍스트만 추출
                .trim();
            const id = generateSlug(text, slugCount);

            headings.push({ id, text, level, sourceLine: lineIndex + 1 });
        }
    }

    return headings;
}

/** Resolve from source position, so repeated React renders do not consume IDs. */
export function resolveHeadingId(text: string, level: number, headings: TocItem[], sourceLine?: number): string {
    const byPosition = sourceLine === undefined ? undefined : headings.find(h => h.sourceLine === sourceLine && h.level === level);
    if (byPosition) return byPosition.id;
    const byText = headings.find(h => h.text === text && h.level === level);
    return byText?.id || `${slugifyHeadingText(text)}-${sourceLine ?? level}`;
}

/**
 * 이미 파싱된 헤딩 목록에서 텍스트 기반으로 slug를 생성
 * ReactMarkdown의 heading 컴포넌트에서 사용
 */
export function getHeadingSlug(text: string, allHeadings: TocItem[]): string {
    const item = allHeadings.find(h => h.text === text);
    return item?.id || slugifyHeadingText(text);
}

interface TocRow extends TocItem {
    ancestors: string[];
    hasChildren: boolean;
}

export function buildTocRows(headings: TocItem[]): TocRow[] {
    const stack: TocRow[] = [];
    return headings.map((heading, index) => {
        while (stack.length && stack[stack.length - 1].level >= heading.level) stack.pop();
        const row = {
            ...heading,
            ancestors: stack.map(parent => parent.id),
            hasChildren: headings[index + 1]?.level > heading.level,
        };
        stack.push(row);
        return row;
    });
}
