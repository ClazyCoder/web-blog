import { useEffect, useRef, useState, type MouseEvent } from 'react';
import { Link, NavLink, useMatch, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/useAuth';
import { confirmNavigation } from '../utils/navigationGuard';
import PixelIcon from '../components/PixelIcon';
import ThemeToggle from '../components/ThemeToggle';

export default function Header() {
    const { user, isAuthenticated, logout } = useAuth();
    const [open, setOpen] = useState(false);
    const [pending, setPending] = useState(false);
    const [logoutError, setLogoutError] = useState(false);
    const logoutPending = useRef(false);
    const menu = useRef<HTMLDivElement>(null);
    const trigger = useRef<HTMLButtonElement>(null);
    const navigate = useNavigate();
    const editing = useMatch('/editor/*');

    useEffect(() => {
        if (!open) return;
        const dismiss = (event: Event) => {
            if (!menu.current?.contains(event.target as Node)) setOpen(false);
        };
        const escape = (event: KeyboardEvent) => {
            if (event.key === 'Escape') {
                setOpen(false);
                trigger.current?.focus();
            }
        };
        document.addEventListener('pointerdown', dismiss);
        document.addEventListener('focusin', dismiss);
        document.addEventListener('keydown', escape);
        return () => {
            document.removeEventListener('pointerdown', dismiss);
            document.removeEventListener('focusin', dismiss);
            document.removeEventListener('keydown', escape);
        };
    }, [open]);

    function follow(event: MouseEvent<HTMLAnchorElement>) {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        if (!confirmNavigation()) {
            event.preventDefault();
            return;
        }
        setOpen(false);
        window.scrollTo(0, 0);
    }

    const handleLogout = async () => {
        if (logoutPending.current || !confirmNavigation()) return;
        logoutPending.current = true;
        setPending(true);
        setLogoutError(false);
        try {
            await logout();
            setOpen(false);
            navigate('/');
        } catch {
            setLogoutError(true);
        } finally {
            logoutPending.current = false;
            setPending(false);
        }
    };

    return (
        <header className="site-header">
            <div className="forest-wrap site-bar">
                <Link to="/" onClick={follow} className="site-brand">
                    <PixelIcon name="cat" />
                    <span>{import.meta.env.VITE_SITE_NAME || 'YSG Blog'}</span>
                </Link>
                <nav aria-label="주 메뉴">
                    <NavLink to="/" end onClick={follow} className="wide-nav">홈</NavLink>
                    <NavLink to="/board" onClick={follow}>전체 글</NavLink>
                    {isAuthenticated && <NavLink to="/admin" onClick={follow} className="wide-nav">관리</NavLink>}
                </nav>
                <div className="site-tools">
                    <Link to="/board" state={{ focusSearch: true }} aria-label="글 검색" onClick={event => {
                        follow(event);
                        const input = document.getElementById('board-search');
                        if (input && !event.defaultPrevented && !event.ctrlKey && !event.metaKey) {
                            event.preventDefault();
                            input.focus();
                        }
                    }}>
                        <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                            <circle cx="10.5" cy="10.5" r="7.5" /><path d="M16 16l5.5 5.5" />
                        </svg>
                    </Link>
                    <ThemeToggle />
                    {!isAuthenticated && <Link className="site-login wide-nav" to="/login" onClick={follow}>로그인</Link>}
                    <div className={isAuthenticated ? 'account' : 'account compact-nav'} ref={menu}>
                        <button type="button" aria-expanded={open} aria-label="사용자 메뉴" className="site-login"
                            ref={trigger} onClick={() => setOpen(!open)}>
                            {isAuthenticated ? user?.username.charAt(0).toUpperCase() : (
                                <svg width="18" height="18" viewBox="0 0 20 20" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                                    <path d="M2 5h16M2 10h16M2 15h16" />
                                </svg>
                            )}
                        </button>
                        {open && (
                            <div className="account-panel">
                                {isAuthenticated && <div><strong>{user?.username}</strong><br />{user?.email}</div>}
                                <Link to="/" onClick={follow} className="compact-nav">홈</Link>
                                {isAuthenticated ? <>
                                    {!editing && <Link to="/editor" onClick={follow}>글쓰기</Link>}
                                    <Link to="/admin" onClick={follow}>블로그 관리</Link>
                                    <button type="button" onClick={handleLogout} disabled={pending}>
                                        {pending ? '로그아웃 중…' : '로그아웃'}
                                    </button>
                                </> : <Link to="/login" onClick={follow}>로그인</Link>}
                            </div>
                        )}
                    </div>
                </div>
            </div>
            {logoutError && (
                <div role="alert" className="forest-wrap flex flex-wrap justify-between gap-2 py-3 text-sm text-red-200">
                    <p>로그아웃을 확인하지 못했습니다. 로그인 상태가 남아 있을 수 있습니다.</p>
                    <button onClick={handleLogout} disabled={pending}>다시 시도</button>
                </div>
            )}
        </header>
    );
}
