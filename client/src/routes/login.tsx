import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import axios from 'axios';
import { useAuth } from '../context/useAuth';
import PixelIcon from '../components/PixelIcon';

interface LoginLocationState {
    from?: { pathname?: string };
}

const Login: React.FC = () => {
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const [rememberMe, setRememberMe] = useState(false);
    const [error, setError] = useState('');
    const [isLoading, setIsLoading] = useState(false);

    const { login, isAuthenticated } = useAuth();
    const navigate = useNavigate();
    const location = useLocation();

    // 이전 페이지 경로를 가져옵니다 (없으면 홈으로)
    const requested = new URLSearchParams(location.search).get('redirect')
        || (location.state as LoginLocationState | null)?.from?.pathname || '/';
    // Only same-origin paths. OAuth review routes need a full document load.
    const from = requested.startsWith('/') && !requested.startsWith('//') && !requested.includes('\\') ? requested : '/';

    // 이미 로그인된 경우 리다이렉트
    useEffect(() => {
        if (isAuthenticated) {
            if (from.startsWith('/api/mcp/')) window.location.replace(from);
            else navigate(from, { replace: true });
        }
    }, [isAuthenticated, navigate, from]);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError('');

        if (!username.trim() || !password.trim()) {
            setError('사용자명과 비밀번호를 입력해주세요.');
            return;
        }

        setIsLoading(true);

        try {
            const success = await login(username, password, rememberMe);

            if (success) {
                // 로그인 성공 시 이전 페이지로 이동
                if (from.startsWith('/api/mcp/')) window.location.replace(from);
                else navigate(from, { replace: true });
            } else {
                setError('로그인에 실패했습니다. 사용자명과 비밀번호를 확인해주세요.');
            }
        } catch (error: unknown) {
            // XSS 방지: 서버 에러 메시지를 직접 사용하지 않고 안전한 메시지 매핑
            const status = axios.isAxiosError(error) ? error.response?.status : undefined;
            if (status === 401) {
                setError('사용자명 또는 비밀번호가 올바르지 않습니다.');
            } else if (status === 400) {
                setError('잘못된 요청입니다. 입력 정보를 확인해주세요.');
            } else if (status && status >= 500) {
                setError('서버 오류가 발생했습니다. 잠시 후 다시 시도해주세요.');
            } else {
                setError('로그인 중 오류가 발생했습니다.');
            }
            console.error('Login error:', error);
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="min-h-[calc(100vh-4rem)] flex items-center justify-center bg-gray-50 dark:bg-gray-900 py-12 px-4 sm:px-6 lg:px-8">
            <div className="forest-login max-w-md w-full space-y-8">
                <div>
                    <PixelIcon name="cat" className="mx-auto h-12 w-12" />
                    <h2 className="pixel-heading mt-6 text-center">
                        로그인
                    </h2>
                    <p className="mt-2 text-center text-sm text-gray-600 dark:text-gray-400">
                        {import.meta.env.VITE_SITE_NAME || 'YSG Blog'}에 오신 것을 환영합니다
                    </p>
                </div>

                <form className="mt-8 space-y-6" onSubmit={handleSubmit}>
                    <div className="rounded-md shadow-sm -space-y-px">
                        <div>
                            <label htmlFor="username" className="sr-only">
                                사용자명
                            </label>
                            <input
                                id="username"
                                name="username"
                                type="text"
                                autoComplete="username"
                                required
                                className="appearance-none rounded-none relative block w-full px-3 py-2 border border-gray-300 dark:border-gray-600 placeholder-gray-500 dark:placeholder-gray-400 text-gray-900 dark:text-white bg-white dark:bg-gray-800 rounded-t-md focus:outline-none focus:ring-emerald-500 focus:border-emerald-500 focus:z-10 sm:text-sm"
                                placeholder="사용자명"
                                value={username}
                                onChange={(e) => setUsername(e.target.value)}
                                disabled={isLoading}
                            />
                        </div>
                        <div>
                            <label htmlFor="password" className="sr-only">
                                비밀번호
                            </label>
                            <input
                                id="password"
                                name="password"
                                type="password"
                                autoComplete="current-password"
                                required
                                className="appearance-none rounded-none relative block w-full px-3 py-2 border border-gray-300 dark:border-gray-600 placeholder-gray-500 dark:placeholder-gray-400 text-gray-900 dark:text-white bg-white dark:bg-gray-800 rounded-b-md focus:outline-none focus:ring-emerald-500 focus:border-emerald-500 focus:z-10 sm:text-sm"
                                placeholder="비밀번호"
                                value={password}
                                onChange={(e) => setPassword(e.target.value)}
                                disabled={isLoading}
                            />
                        </div>
                    </div>

                    <div className="flex items-center">
                        <input
                            id="remember-me"
                            name="remember-me"
                            type="checkbox"
                            checked={rememberMe}
                            onChange={(e) => setRememberMe(e.target.checked)}
                            disabled={isLoading}
                            className="h-4 w-4 text-emerald-600 focus:ring-emerald-500 border-gray-300 dark:border-gray-600 rounded cursor-pointer"
                        />
                        <label
                            htmlFor="remember-me"
                            className="ml-2 block text-sm text-gray-700 dark:text-gray-300 cursor-pointer select-none"
                        >
                            로그인 유지
                        </label>
                    </div>

                    {error && (
                        <div className="rounded-md bg-red-50 dark:bg-red-900/30 p-4">
                            <div className="flex">
                                <div className="ml-3">
                                    <h3 className="text-sm font-medium text-red-800 dark:text-red-400">
                                        {error}
                                    </h3>
                                </div>
                            </div>
                        </div>
                    )}

                    <div>
                        <button
                            type="submit"
                            disabled={isLoading}
                            className="group relative w-full flex justify-center py-2 px-4 border border-transparent text-sm font-medium rounded-md text-white bg-emerald-600 hover:bg-emerald-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-emerald-500 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                        >
                            {isLoading ? '로그인 중...' : '로그인'}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
};

export default Login;
