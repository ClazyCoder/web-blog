import { useEffect, useState } from 'react';
import api from '../utils/api';

export interface LibraryIcon {
    id: number;
    name: string;
    url: string;
    mime_type: string;
    usage_count: number;
}

export function useIcons() {
    const [version, setVersion] = useState(0);
    const [result, setResult] = useState({ icons: [] as LibraryIcon[], error: '', version: -1 });
    useEffect(() => {
        const controller = new AbortController();
        // Re-authentication must not navigate away from an unsaved editor.
        api.get<LibraryIcon[]>('/api/icons', { signal: controller.signal, _skipAuthRedirect: true })
            .then(({ data }) => setResult({ icons: data, version, error: '' }))
            .catch(() => {
                if (!controller.signal.aborted) {
                    setResult(previous => ({ ...previous, version, error: '아이콘 목록을 불러오지 못했습니다. 로그인 상태를 확인하고 다시 시도해 주세요.' }));
                }
            });
        return () => controller.abort();
    }, [version]);
    return { icons: result.icons, error: result.error, loading: result.version !== version, refresh: () => setVersion(v => v + 1) };
}
