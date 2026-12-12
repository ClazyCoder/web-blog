import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../utils/api';
import { chosenIcon } from '../utils/postIcons';
import PixelIcon from './PixelIcon';
import PostTags from './PostTags';

export interface PostSummary {
    id: number;
    title: string;
    tags: string[];
    excerpt: string | null;
    is_secret: boolean;
    view_count: number;
    created_at: string;
    thumbnail: string | null;
    thumbnail_source?: string | null;
}

export interface ContentCardProps {
    post: PostSummary;
    onSelectTag?: (tag: string) => void;
}

function thumbnailUrl(url: string | null) {
    if (!url) return null;
    if (/^https?:\/\//i.test(url)) return url;
    if (url.startsWith('/uploads/images/') || /^\/api\/icons\/\d+\/file$/.test(url)) {
        return api.getUri({ url });
    }
    return null;
}

function PostVisual({ post }: { post: PostSummary }) {
    const [failed, setFailed] = useState(false);
    const [vertical, setVertical] = useState(false);
    const [expanded, setExpanded] = useState(false);
    const dialog = useRef<HTMLDialogElement>(null);
    const url = thumbnailUrl(post.thumbnail);
    const source = post.thumbnail_source;

    if (!url || failed || source?.startsWith('builtin:')) {
        return (
            <div className="post-visual pixel-tile">
                <PixelIcon name={chosenIcon(source, post.tags)} />
            </div>
        );
    }

    const icon = source?.startsWith('icon:');
    const gif = /\.gif(?:[?#]|$)/i.test(url);
    return (
        <>
            <button type="button" className={`post-visual preview-tile${vertical ? ' pixel-tile' : ''}${icon ? ' icon-tile' : ''}`}
                onClick={() => { setExpanded(true); dialog.current?.showModal(); }} aria-label={`${post.title} 대표 이미지 확대`}>
                <img src={url} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer"
                    onLoad={({ currentTarget }) => setVertical(currentTarget.naturalWidth < currentTarget.naturalHeight)}
                    onError={() => setFailed(true)} />
                {gif && <span>GIF</span>}
            </button>
            <dialog className="visual-dialog" ref={dialog} onClose={() => setExpanded(false)} aria-label={`${post.title} 대표 이미지`}
                onClick={event => { if (event.target === event.currentTarget) event.currentTarget.close(); }}>
                <div>
                    <header><strong>{post.title}</strong>
                        <button type="button" onClick={() => dialog.current?.close()} aria-label="닫기">×</button>
                    </header>
                    {expanded && <img src={url} alt={post.title} referrerPolicy="no-referrer" />}
                </div>
            </dialog>
        </>
    );
}

export default function ContentCard({ post, onSelectTag }: ContentCardProps) {
    const date = post.created_at.slice(0, 10).replaceAll('-', '.');
    return (
        <article className="forest-post">
            <PostVisual key={post.thumbnail} post={post} />
            <div className="min-w-0">
                <h3>
                    {post.is_secret && <span className="secret-badge">비밀글</span>}
                    <Link to={`/board/${post.id}`} className="post-card-link">{post.title}</Link>
                </h3>
                {onSelectTag && post.excerpt && <p className="line-clamp-2">{post.excerpt}</p>}
                <div className="post-meta">
                    <time dateTime={post.created_at}>{date}</time>
                    {onSelectTag && <span>조회 {post.view_count}</span>}
                    <PostTags tags={post.tags} onSelect={onSelectTag} />
                </div>
            </div>
            <svg className="post-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
                <path d="M3 12h18m-7-7 7 7-7 7" />
            </svg>
        </article>
    );
}
