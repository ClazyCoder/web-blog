import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import axios from 'axios';
import { Link, useParams, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/useAuth';
import { useArticleReading } from '../hooks/useArticleReading';
import api from '../utils/api';
import { parseMarkdownHeadings } from '../utils/tocParser';
import TableOfContents from '../components/TableOfContents';
import ReadingTrail from '../components/ReadingTrail';
import PostMarkdownContent from '../components/PostMarkdownContent';
import PostTags from '../components/PostTags';
import RelatedPosts from '../components/RelatedPosts';
import './article.css';

interface PostData {
    id: number;
    title: string;
    content: string;
    slug: string;
    excerpt: string | null;
    tags: string[];
    category_slug: string | null;
    status: string;
    is_published: boolean;
    view_count: number;
    created_at: string;
    updated_at: string;
    published_at: string | null;
}

const PageLayout: React.FC = () => {
    const { id } = useParams<{ id: string }>();
    const navigate = useNavigate();
    const location = useLocation();
    const { isAuthenticated, isLoading: authLoading } = useAuth();
    const [pageData, setPageData] = useState<PostData | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);
    const [isDeleting, setIsDeleting] = useState(false);
    const viewCounted = useRef(false);
    const hasRedirectedAfterAccessLoss = useRef(false);
    const initialHashRef = useRef(location.hash);

    // TOC 상태
    const [isMobileTocOpen, setIsMobileTocOpen] = useState(false);
    const tocButtonRef = useRef<HTMLButtonElement>(null);
    const tocPanelRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        if (!isMobileTocOpen) return;
        const previousOverflow = document.body.style.overflow;
        document.body.style.overflow = 'hidden';
        tocPanelRef.current?.focus();
        const desktop = window.matchMedia('(min-width: 70rem)');
        const closeOnDesktop = () => {
            if (desktop.matches) setIsMobileTocOpen(false);
        };
        desktop.addEventListener('change', closeOnDesktop);
        const trigger = tocButtonRef.current;
        return () => {
            document.body.style.overflow = previousOverflow;
            desktop.removeEventListener('change', closeOnDesktop);
            if (!desktop.matches) trigger?.focus({ preventScroll: true });
        };
    }, [isMobileTocOpen]);

    const handleTocKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
        if (event.key === 'Escape') {
            event.preventDefault();
            setIsMobileTocOpen(false);
        }
        if (event.key !== 'Tab') return;
        const focusable = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('a[href], button:not([disabled])'));
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (!first || !last) return;
        if (event.shiftKey && (document.activeElement === first || document.activeElement === event.currentTarget)) {
            event.preventDefault();
            last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
        }
    };

    useEffect(() => {
        if (authLoading) return;
        const controller = new AbortController();
        viewCounted.current = false;
        hasRedirectedAfterAccessLoss.current = false;
        setError(null);
        setIsMobileTocOpen(false);
        if (!initialHashRef.current) window.scrollTo({ top: 0, behavior: 'instant' });

        const fetchPost = async () => {
            if (!id) {
                setError('잘못된 접근입니다.');
                setLoading(false);
                return;
            }

            try {
                setLoading(true);
                const response = await api.get(`/api/posts/${id}`, {
                    signal: controller.signal,
                });
                setPageData(response.data);

                // 조회수 증가 (한 번만 호출)
                if (!viewCounted.current) {
                    viewCounted.current = true;
                    api.post(`/api/posts/${id}/view`).catch(() => { });
                }
            } catch (error: unknown) {
                if (controller.signal.aborted) return;
                if (axios.isAxiosError(error) && error.response?.status === 404) {
                    if (!isAuthenticated && !hasRedirectedAfterAccessLoss.current) {
                        hasRedirectedAfterAccessLoss.current = true;
                        navigate('/board', { replace: true });
                        return;
                    }
                    setError('게시글을 찾을 수 없습니다.');
                } else {
                    setError('게시글을 불러오는데 실패했습니다.');
                }
            } finally {
                if (!controller.signal.aborted) {
                    setLoading(false);
                }
            }
        };

        fetchPost();

        return () => controller.abort();
    }, [authLoading, id, isAuthenticated, navigate]);

    // 마크다운에서 헤딩 파싱
    const headings = useMemo(() => {
        if (!pageData?.content) return [];
        return parseMarkdownHeadings(pageData.content);
    }, [pageData?.content]);

    const { articleRef, activeHeadingId, setActiveHeadingId, progress } =
        useArticleReading(headings, Boolean(pageData && !loading && !error));

    const scrollToHeading = useCallback((id: string) => {
        const target = document.getElementById(id);
        if (!target || !articleRef.current?.contains(target)) return;
        const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        target.focus({ preventScroll: true });
        target.scrollIntoView({ block: 'start', behavior: reduced ? 'instant' : 'smooth' });
        setActiveHeadingId(id);
        if (!reduced && target.matches('h1, h2, h3')) {
            target.animate([{ color: 'var(--forest-accent)' }, { color: 'var(--forest-text)' }],
                { duration: 850, delay: 200, easing: 'ease-out' });
        }
    }, [articleRef, setActiveHeadingId]);

    // Wait until the mobile drawer has released the body scroll lock.
    useEffect(() => {
        if (loading || !pageData || !location.hash) return;
        let hash = location.hash.slice(1);
        try { hash = decodeURIComponent(hash); } catch { /* Keep malformed hashes as text. */ }
        const frame = requestAnimationFrame(() => scrollToHeading(hash));
        return () => cancelAnimationFrame(frame);
    }, [location.hash, location.key, loading, pageData, scrollToHeading]);

    const handleTocItemClick = useCallback((headingId: string) => {
        setIsMobileTocOpen(false);
        navigate({ hash: encodeURIComponent(headingId) }, { replace: true, preventScrollReset: true });
    }, [navigate]);

    const handleTopClick = useCallback(() => {
        setIsMobileTocOpen(false);
        navigate({ hash: '' }, { replace: true, preventScrollReset: true });
        const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        requestAnimationFrame(() => window.scrollTo({ top: 0, behavior: reduced ? 'instant' : 'smooth' }));
    }, [navigate]);

    const handleEdit = () => {
        if (pageData) {
            navigate(`/editor/${pageData.id}`);
        }
    };

    const handleDelete = async () => {
        if (!pageData) return;

        if (!confirm('정말로 이 게시글을 삭제하시겠습니까?')) return;

        try {
            setIsDeleting(true);
            await api.delete(`/api/posts/${pageData.id}`);
            navigate('/board');
        } catch (err) {
            console.error('삭제 실패:', err);
            alert('게시글 삭제에 실패했습니다.');
        } finally {
            setIsDeleting(false);
        }
    };

    const formatDate = (dateStr: string) => {
        const date = new Date(dateStr);
        return date.toLocaleDateString('ko-KR', {
            year: 'numeric',
            month: 'long',
            day: 'numeric',
        });
    };

    // 사이트 이름 (환경변수 또는 기본값)
    const siteName = import.meta.env.VITE_SITE_NAME || 'YSG Blog';

    if (loading) {
        return (
            <div className="article-layout has-toc min-h-screen" role="status" aria-label="글을 불러오는 중">
                <div className="space-y-5">
                    <div className="h-4 w-20 rounded skeleton-shimmer" />
                    <div className="h-10 w-4/5 rounded skeleton-shimmer" />
                    <div className="h-4 w-1/2 rounded skeleton-shimmer" />
                    <div className="h-6 w-1/3 rounded skeleton-shimmer" />
                    <div className="h-4 rounded skeleton-shimmer mt-16" />
                    <div className="h-4 w-5/6 rounded skeleton-shimmer" />
                    <div className="h-4 w-3/4 rounded skeleton-shimmer" />
                    <div className="h-36 rounded-lg skeleton-shimmer" />
                </div>
            </div>
        );
    }

    if (error || !pageData) {
        return (
            <div className="flex flex-col justify-center items-center min-h-screen bg-gray-50 dark:bg-gray-900">
                <div className="text-xl text-gray-700 dark:text-gray-300 mb-4">{error || '페이지를 찾을 수 없습니다.'}</div>
                <button
                    onClick={() => navigate('/board')}
                    className="px-6 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg transition-colors"
                >
                    게시판으로 돌아가기
                </button>
            </div>
        );
    }

    return (
        <div className="article-page" style={{ '--read-progress': progress / 100 } as React.CSSProperties}>
            <title>{`${pageData.title} - ${siteName}`}</title>
            <div className="reading-bar" role="progressbar" aria-label="본문 읽기 진행률" aria-valuenow={progress} />

            {headings.length > 0 && (
                <button
                    ref={tocButtonRef}
                    onClick={() => setIsMobileTocOpen(true)}
                    className="toc-trigger"
                    aria-label="목차 열기"
                    aria-expanded={isMobileTocOpen}
                    aria-controls="mobile-toc"
                >
                    <svg width="18" height="18" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                        <path strokeLinecap="round" strokeWidth={2} d="M8 5h13M8 12h13M8 19h13M3 5h2M3 12h2M3 19h2" />
                    </svg>
                    목차
                    <span className="truncate">{headings.find(item => item.id === activeHeadingId)?.text}</span>
                    <span>{progress}%</span>
                </button>
            )}

            <div className={`article-layout${headings.length ? ' has-toc' : ''}`}>
                <div className="min-w-0">
                    <article ref={articleRef}>
                        <header className="article-heading">
                            <Link to="/board" className="article-back">
                                <svg viewBox="0 0 20 20" width="18" height="18" stroke="currentColor" strokeWidth="1.7" fill="none" aria-hidden="true">
                                    <path d="M17 10H3m6-6-6 6 6 6" />
                                </svg>
                                전체 글
                            </Link>
                            <h1>{pageData.title}</h1>
                            <div className="article-info">
                                <div className="article-meta">
                                    <span>
                                        <svg width="15" height="15" viewBox="0 0 20 20" stroke="currentColor" strokeWidth="1.5" fill="none" aria-hidden="true">
                                            <rect x="2" y="4" width="16" height="14" rx="2" /><path d="M2 8h16M6 2v4m8-4v4" />
                                        </svg>
                                        <time dateTime={pageData.created_at}>{formatDate(pageData.created_at)}</time>
                                    </span>
                                    {pageData.updated_at !== pageData.created_at && (
                                        <span><time dateTime={pageData.updated_at}>{formatDate(pageData.updated_at)} 수정</time></span>
                                    )}
                                    <span>
                                        <svg width="16" height="16" viewBox="0 0 20 20" stroke="currentColor" strokeWidth="1.5" fill="none" aria-hidden="true">
                                            <path d="M1 10Q10-3 19 10 10 23 1 10Z" /><circle cx="10" cy="10" r="2.8" />
                                        </svg>
                                        조회 {pageData.view_count.toLocaleString('ko-KR')}
                                    </span>
                                </div>
                                {/* 수정/삭제 버튼 (인증된 사용자만) */}
                                {isAuthenticated && (
                                    <div className="flex items-center gap-2">
                                        <button
                                            onClick={handleEdit}
                                            className="flex items-center gap-1.5 px-3 sm:px-4 py-2 text-sm font-medium text-emerald-700 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-900/30 hover:bg-emerald-100 dark:hover:bg-emerald-900/50 rounded-lg transition-colors"
                                        >
                                            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                                            </svg>
                                            수정
                                        </button>
                                        <button
                                            onClick={handleDelete}
                                            disabled={isDeleting}
                                            className="flex items-center gap-1.5 px-3 sm:px-4 py-2 text-sm font-medium text-red-700 dark:text-red-400 bg-red-50 dark:bg-red-900/30 hover:bg-red-100 dark:hover:bg-red-900/50 disabled:opacity-50 rounded-lg transition-colors"
                                        >
                                            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                                            </svg>
                                            {isDeleting ? '삭제 중...' : '삭제'}
                                        </button>
                                    </div>
                                )}
                            </div>

                            {pageData.tags.length > 0 && (
                                <div className="article-tags">
                                    <PostTags key={pageData.id} tags={pageData.tags} />
                                </div>
                            )}
                        </header>
                        <PostMarkdownContent content={pageData.content} headings={headings} />
                    </article>

                    <div className="article-end">
                        <RelatedPosts key={pageData.id} postId={pageData.id} />
                        <Link to="/board" className="article-back">← 전체 글 보기</Link>
                    </div>
                </div>

                {headings.length > 0 && (
                    <aside className="article-aside">
                        <div className="reading-guide">
                            <ReadingTrail />
                            <div className="guide-header">
                                <h2>목차</h2>
                                <span aria-hidden="true">{progress}%</span>
                            </div>
                            <TableOfContents headings={headings} activeId={activeHeadingId}
                                onItemClick={handleTocItemClick} onTopClick={handleTopClick} />
                        </div>
                    </aside>
                )}
            </div>

            {isMobileTocOpen && (
                <>
                    <div
                        className="toc-shade fixed inset-0 bg-black/50 backdrop-blur-sm z-50"
                        onClick={() => setIsMobileTocOpen(false)}
                    />
                    <div
                        id="mobile-toc"
                        ref={tocPanelRef}
                        role="dialog"
                        aria-modal="true"
                        aria-labelledby="mobile-toc-title"
                        tabIndex={-1}
                        onKeyDown={handleTocKeyDown}
                        className="toc-drawer fixed bottom-0 left-0 right-0 z-50 outline-none"
                    >
                        <div className="bg-white dark:bg-gray-800 rounded-t-2xl shadow-2xl border-t border-gray-200 dark:border-gray-700 max-h-[70dvh] flex flex-col pb-[env(safe-area-inset-bottom)]">
                            {/* 드로어 핸들 */}
                            <div className="flex items-center justify-center pt-3 pb-1">
                                <div className="w-10 h-1 bg-gray-300 dark:bg-gray-600 rounded-full" />
                            </div>

                            {/* 드로어 헤더 */}
                            <div className="flex items-center justify-between px-5 py-3 border-b border-gray-200 dark:border-gray-700">
                                <h2 id="mobile-toc-title" className="flex items-center gap-3 text-base font-semibold">
                                    목차 <span className="text-sm text-emerald-700 dark:text-emerald-300">{progress}%</span>
                                </h2>
                                <ReadingTrail />
                                <button
                                    onClick={() => setIsMobileTocOpen(false)}
                                    className="p-3 text-gray-600 hover:text-gray-900 dark:text-gray-300 dark:hover:text-white rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700"
                                    aria-label="목차 닫기"
                                >
                                    <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                                    </svg>
                                </button>
                            </div>

                            {/* 드로어 콘텐츠 */}
                            <div className="mobile-guide min-h-0 px-5 pb-5">
                                <TableOfContents
                                    headings={headings}
                                    activeId={activeHeadingId}
                                    onItemClick={handleTocItemClick}
                                    onTopClick={handleTopClick}
                                />
                            </div>
                        </div>
                    </div>
                </>
            )}
        </div>
    );
};

export default PageLayout;
