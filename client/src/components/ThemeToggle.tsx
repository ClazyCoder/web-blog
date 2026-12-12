import React from 'react';
import { useTheme } from '../context/useTheme';

const ThemeToggle: React.FC<{ className?: string }> = ({ className = '' }) => {
    const { theme, toggleTheme } = useTheme();
    const isDark = theme === 'dark';
    const label = isDark ? '라이트 모드로 전환' : '다크 모드로 전환';

    return (
        <button
            type="button"
            onClick={toggleTheme}
            className={`site-theme ${className}`}
            aria-label={label}
            aria-pressed={isDark}
            title={label}
        >
            {isDark ? (
                <svg className="h-[18px] w-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true">
                    <circle cx="12" cy="12" r="4" strokeWidth="1.8" />
                    <path d="M12 2.5v2M12 19.5v2M4.5 12h-2M21.5 12h-2M5.28 5.28l1.42 1.42M17.3 17.3l1.42 1.42M18.72 5.28 17.3 6.7M6.7 17.3l-1.42 1.42" strokeWidth="1.8" strokeLinecap="round" />
                </svg>
            ) : (
                <svg className="h-[18px] w-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true">
                    <path d="M20.2 15.35A8.5 8.5 0 0 1 8.65 3.8 8.5 8.5 0 1 0 20.2 15.35Z" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
            )}
        </button>
    );
};

export default ThemeToggle;
