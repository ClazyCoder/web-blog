import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/useAuth';
import ContentCard, { type PostSummary } from '../components/card';
import api from '../utils/api';
import night from '../assets/forest-night.png';

function HomeIntro() {
    return (
        <section className="forest-hero" aria-labelledby="home-title">
            <img src={night} className="forest-night" alt="" fetchPriority="high" />
            <div className="forest-wrap">
                <h1 id="home-title">
                    나중에 내가 다시<br /><span>찾아보려고</span> 쓰는 블로그
                </h1>
                <p>같은 삽질 두 번 하기 싫어서 씁니다.</p>
                <nav aria-label="주제별 글">
                    {['LLM', 'MLOps', 'Homelab', 'Dev'].map(tag => (
                        <Link key={tag} to={`/board?tags=${encodeURIComponent(tag)}`}>{tag}</Link>
                    ))}
                </nav>
            </div>
        </section>
    );
}

export default function BoardLayout() {
    const { isAuthenticated, isLoading: authLoading } = useAuth();
    const [posts, setPosts] = useState<PostSummary[] | null>(null);
    const [error, setError] = useState(false);
    const [attempt, setAttempt] = useState(0);

    useEffect(() => {
        if (authLoading) return;
        const controller = new AbortController();
        api.get<{ items: PostSummary[] }>('/api/posts', {
            params: { limit: 6, status: 'published' },
            signal: controller.signal,
        }).then(({ data }) => {
            if (!controller.signal.aborted) setPosts(data.items);
        }).catch(() => {
            if (!controller.signal.aborted) setError(true);
        });
        return () => controller.abort();
    }, [authLoading, isAuthenticated, attempt]);

    const visible = posts?.filter(post => isAuthenticated || !post.is_secret);

    return (
        <>
            <HomeIntro />
            <section className="forest-wrap" aria-labelledby="recent-title">
                <div className="feed-header">
                    <h2 id="recent-title" className="pixel-heading">최근 글</h2>
                    <Link to="/board">전체 글 보기 <span aria-hidden="true">→</span></Link>
                </div>
                {error ? (
                    <div className="feed-notice" role="alert">
                        글을 불러오지 못했습니다.
                        <button onClick={() => { setError(false); setAttempt(n => n + 1); }}>다시 시도</button>
                    </div>
                ) : !visible ? (
                    <div className="feed-notice" role="status">글을 불러오는 중…</div>
                ) : !visible.length ? (
                    <p className="feed-notice">아직 게시글이 없습니다.</p>
                ) : visible.map(post => <ContentCard key={post.id} post={post} />)}
            </section>
        </>
    );
}
