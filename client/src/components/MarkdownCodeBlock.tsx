import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useTheme } from '../context/useTheme';
import { InCodeFenceContext } from '../context/codeFenceContext';
import './MarkdownCodeBlock.css';

const MERMAID_THEME_VARIABLES = {
    light: {
        darkMode: false,
        background: '#eef6f4',
        primaryColor: '#ffffff',
        primaryTextColor: '#0f172a',
        primaryBorderColor: '#0f766e',
        secondaryColor: '#dff7ee',
        secondaryTextColor: '#0f172a',
        secondaryBorderColor: '#0f766e',
        tertiaryColor: '#e8eef7',
        tertiaryTextColor: '#0f172a',
        tertiaryBorderColor: '#64748b',
        mainBkg: '#ffffff',
        nodeBkg: '#ffffff',
        nodeBorder: '#0f766e',
        nodeTextColor: '#0f172a',
        lineColor: '#334155',
        arrowheadColor: '#334155',
        textColor: '#0f172a',
        titleColor: '#0f172a',
        edgeLabelBackground: '#eef6f4',
        clusterBkg: '#f8fafc',
        clusterBorder: '#94a3b8',
        actorBkg: '#ffffff',
        actorBorder: '#0f766e',
        actorTextColor: '#0f172a',
        signalColor: '#334155',
        signalTextColor: '#0f172a',
        labelBoxBkgColor: '#ffffff',
        labelBoxBorderColor: '#64748b',
        labelTextColor: '#0f172a',
        loopTextColor: '#0f172a',
        noteBkgColor: '#fef3c7',
        noteTextColor: '#422006',
        noteBorderColor: '#d97706',
        fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
        fontSize: '16px',
    },
    dark: {
        darkMode: true,
        background: '#0b1320',
        primaryColor: '#132a2a',
        primaryTextColor: '#f8fafc',
        primaryBorderColor: '#34d399',
        secondaryColor: '#172554',
        secondaryTextColor: '#f8fafc',
        secondaryBorderColor: '#60a5fa',
        tertiaryColor: '#312e4f',
        tertiaryTextColor: '#f8fafc',
        tertiaryBorderColor: '#a78bfa',
        mainBkg: '#132a2a',
        nodeBkg: '#132a2a',
        nodeBorder: '#34d399',
        nodeTextColor: '#f8fafc',
        lineColor: '#cbd5e1',
        arrowheadColor: '#cbd5e1',
        textColor: '#f8fafc',
        titleColor: '#f8fafc',
        edgeLabelBackground: '#0b1320',
        clusterBkg: '#111c2d',
        clusterBorder: '#64748b',
        actorBkg: '#132a2a',
        actorBorder: '#34d399',
        actorTextColor: '#f8fafc',
        signalColor: '#cbd5e1',
        signalTextColor: '#f8fafc',
        labelBoxBkgColor: '#111c2d',
        labelBoxBorderColor: '#94a3b8',
        labelTextColor: '#f8fafc',
        loopTextColor: '#f8fafc',
        noteBkgColor: '#422006',
        noteTextColor: '#fef3c7',
        noteBorderColor: '#f59e0b',
        fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
        fontSize: '16px',
    },
} as const;

const MERMAID_THEME_CSS = `
    .nodeLabel, .edgeLabel, .label, .messageText, .loopText, .noteText, .taskText {
        font-weight: 600;
    }

    .nodeLabel p {
        line-height: 1.4;
    }

    .edgeLabel p {
        padding: 2px 5px;
        border-radius: 4px;
    }
`;

const extractCodeText = (node: React.ReactNode): string => {
    if (node == null) return '';
    if (typeof node === 'string' || typeof node === 'number') return String(node);
    if (Array.isArray(node)) return node.map(extractCodeText).join('');
    if (React.isValidElement(node)) {
        return extractCodeText((node.props as { children?: React.ReactNode }).children);
    }
    return '';
};

function normalizeClassName(className: unknown): string {
    if (className == null) return '';
    if (Array.isArray(className)) return className.map(String).join(' ');
    return String(className);
}

function getFenceLanguage(children: React.ReactNode): string | null {
    let language: string | null = null;
    const visit = (node: React.ReactNode): void => {
        if (language) return;
        if (React.isValidElement(node)) {
            const className = normalizeClassName((node.props as { className?: unknown }).className);
            const match = className.match(/language-([^\s]+)/);
            if (match) {
                language = match[1].toLowerCase();
                return;
            }
            visit((node.props as { children?: React.ReactNode }).children);
        } else if (Array.isArray(node)) {
            node.forEach(visit);
        }
    };
    visit(children);
    return language;
}

function CopyButton({ code }: { code: string }) {
    const [state, setState] = useState<'idle' | 'copied' | 'error'>('idle');
    const timer = useRef<number | undefined>(undefined);
    useEffect(() => () => window.clearTimeout(timer.current), []);

    const copy = async () => {
        try {
            await navigator.clipboard.writeText(code);
            setState('copied');
        } catch {
            setState('error');
        }
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => setState('idle'), 2200);
    };

    const label = { idle: '복사', copied: '복사됨', error: '복사 실패' }[state];
    return (
        <button
            type="button"
            onClick={copy}
            disabled={!code}
            data-state={state}
            aria-label={state === 'copied' ? '코드 복사 완료' : `코드 ${label}`}
            title={state === 'error' ? '클립보드에 접근할 수 없습니다. 코드를 직접 선택해 복사해 주세요.' : '코드 복사'}
        >
            <svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true">
                {state === 'copied' ? (
                    <path d="m3 10 4.5 4.5L17 5" pathLength="1" />
                ) : state === 'error' ? (
                    <path d="m5 5 10 10M15 5 5 15" />
                ) : (
                    <>
                        <rect x="7" y="7" width="10" height="10" rx="2" />
                        <path d="M13 4.5A1.5 1.5 0 0 0 11.5 3H5a2 2 0 0 0-2 2v6.5A1.5 1.5 0 0 0 4.5 13" />
                    </>
                )}
            </svg>
            <span aria-live="polite">{label}</span>
        </button>
    );
}

/** Mermaid는 현재 페이지 테마와 함께 다시 렌더링한다. */
const MermaidDiagram: React.FC<{ code: string }> = ({ code }) => {
    const hostRef = useRef<HTMLDivElement>(null);
    const runGenerationRef = useRef(0);
    const [error, setError] = useState<string | null>(null);
    const { theme } = useTheme();

    useEffect(() => {
        const element = hostRef.current;
        if (!element) return undefined;

        runGenerationRef.current += 1;
        const generation = runGenerationRef.current;
        let cancelled = false;

        element.classList.add('mermaid');
        element.removeAttribute('data-processed');
        element.textContent = code.trim();

        void (async () => {
            try {
                const mermaid = (await import('mermaid')).default;
                mermaid.initialize({
                    startOnLoad: false,
                    theme: 'base',
                    themeVariables: MERMAID_THEME_VARIABLES[theme],
                    themeCSS: MERMAID_THEME_CSS,
                    securityLevel: 'strict',
                });
                if (cancelled || generation !== runGenerationRef.current) return;
                await mermaid.run({ nodes: [element] });
                if (cancelled || generation !== runGenerationRef.current) return;

                // Mermaid의 기본 width: 100%는 모바일에서 글자까지 축소한다.
                // viewBox의 자연 너비를 유지하고 컨테이너에서 가로 탐색하도록 한다.
                const svg = element.querySelector<SVGSVGElement>('svg');
                const naturalWidth = svg?.viewBox.baseVal.width ?? 0;
                if (svg && naturalWidth > 0) {
                    svg.style.width = `${Math.ceil(naturalWidth)}px`;
                    svg.style.maxWidth = 'none';
                    svg.style.height = 'auto';
                }

                setError(null);
            } catch (renderError) {
                if (!cancelled && generation === runGenerationRef.current) {
                    const message = renderError instanceof Error ? renderError.message : String(renderError);
                    setError(message);
                    element.innerHTML = '';
                    element.removeAttribute('data-processed');
                }
            }
        })();

        return () => {
            cancelled = true;
            element.removeAttribute('data-processed');
            element.classList.remove('mermaid');
            element.innerHTML = '';
        };
    }, [code, theme]);

    return (
        <div>
            {error ? (
                <div className="border-b border-red-400/20 bg-red-950/40 px-4 py-3 text-sm text-red-200" role="alert">
                    Mermaid 렌더 오류: {error}
                </div>
            ) : null}
            <div
                ref={hostRef}
                className={`mermaid-surface min-h-28 overflow-x-auto p-4 sm:p-7 ${error ? 'hidden' : ''}`}
                tabIndex={error ? -1 : 0}
                aria-label="Mermaid 다이어그램. 넓은 다이어그램은 가로로 스크롤해서 확인하세요."
                aria-hidden={error ? true : undefined}
            />
            {error ? (
                <pre className="code-block__source" data-wrapped="true">
                    {code}
                </pre>
            ) : null}
        </div>
    );
};

const MarkdownCodeBlock: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const language = useMemo(() => getFenceLanguage(children), [children]);
    const codeText = useMemo(() => extractCodeText(children), [children]);
    const isDiagram = language === 'mermaid';
    const source = useRef<HTMLPreElement>(null);
    const [wrapped, setWrapped] = useState(false);
    const [overflowing, setOverflowing] = useState(false);
    const scrollable = overflowing && !wrapped;

    // 가로로 넘치는 코드에만 줄바꿈 도구와 키보드 스크롤을 제공한다.
    useEffect(() => {
        const element = source.current;
        if (!element || wrapped) return;
        const observer = new ResizeObserver(() => {
            setOverflowing(element.scrollWidth > element.clientWidth);
        });
        observer.observe(element);
        return () => observer.disconnect();
    }, [codeText, isDiagram, wrapped]);

    return (
        <div className="code-block">
            <div className="code-block__tools">
                <svg width="18" height="14" viewBox="0 0 18 14" fill="currentColor" aria-hidden="true">
                    <path d="M0 1h3v2h2v2h2v4H5v2H3v2H0v-2h2V9h2V5H2V3H0Z" />
                    <path d="M9 11h9v2H9Z" />
                </svg>
                <span className="code-block__language">{language || 'code'}</span>
                {!isDiagram && (overflowing || wrapped) && (
                    <button type="button" aria-label="긴 줄 자동 줄바꿈" aria-pressed={wrapped}
                        title={wrapped ? '줄바꿈 해제' : '긴 줄 자동 줄바꿈'}
                        onClick={() => setWrapped(value => !value)}>
                        <svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true">
                            <path d="M2 4h16M2 9h12a3 3 0 0 1 0 6h-4m2-2-2 2 2 2M2 15h4" />
                        </svg>
                        <span className="code-block__wrap-label">줄바꿈</span>
                    </button>
                )}
                <CopyButton code={codeText} />
            </div>
            <InCodeFenceContext.Provider value={true}>
                {isDiagram ? (
                    <MermaidDiagram code={codeText} />
                ) : (
                    <pre ref={source} className="code-block__source" data-wrapped={wrapped}
                        role={scrollable ? 'region' : undefined}
                        tabIndex={scrollable ? 0 : undefined}
                        aria-label={scrollable ? '코드. 방향키로 좌우 스크롤할 수 있습니다.' : undefined}>
                        {children}
                    </pre>
                )}
            </InCodeFenceContext.Provider>
        </div>
    );
};

export default MarkdownCodeBlock;
