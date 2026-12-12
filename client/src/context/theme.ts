import { createContext } from 'react';

export type Theme = 'light' | 'dark';

export interface ThemeContextValue {
    theme: Theme;
    toggleTheme: () => void;
}

export const THEME_STORAGE_KEY = 'ysg-blog-theme';
export const ThemeContext = createContext<ThemeContextValue | null>(null);

export function getInitialTheme(): Theme {
    if (typeof window === 'undefined') return 'dark';

    try {
        const savedTheme = window.localStorage.getItem(THEME_STORAGE_KEY);
        if (savedTheme === 'light' || savedTheme === 'dark') return savedTheme;
    } catch {
        // 저장소를 사용할 수 없는 환경에서도 기본 포레스트 테마를 적용한다.
    }

    return 'dark';
}

