import { useEffect, useRef, useState } from 'react';
import axios from 'axios';
import api from '../utils/api';
import { useIcons, type LibraryIcon } from '../hooks/useIcons';
import { builtinIcons, type PixelName } from '../utils/postIcons';
import PixelIcon from './PixelIcon';

type Action = { kind: 'create' } | { kind: 'rename' | 'remove'; icon: LibraryIcon };
const titles = { create: '아이콘 등록', rename: '이름 변경', remove: '아이콘 삭제' };
const maxSize = 2 * 1024 * 1024;

function IconDialog({ action, onClose }: { action: Action; onClose: (message?: string) => void }) {
    const dialog = useRef<HTMLDialogElement>(null);
    const icon = action.kind === 'create' ? null : action.icon;
    const [name, setName] = useState(icon?.name ?? '');
    const [file, setFile] = useState<File | null>(null);
    const [preview, setPreview] = useState(icon ? api.getUri({ url: icon.url }) : '');
    const [error, setError] = useState('');
    const [busy, setBusy] = useState(false);

    useEffect(() => { dialog.current?.showModal(); }, []);
    useEffect(() => () => {
        if (preview.startsWith('blob:')) URL.revokeObjectURL(preview);
    }, [preview]);

    const selectFile = (next: File | null) => {
        const tooLarge = next && next.size > maxSize;
        setError(tooLarge ? '2MiB 이하의 파일을 선택해 주세요.' : '');
        setFile(tooLarge ? null : next);
        setPreview(!tooLarge && next ? URL.createObjectURL(next) : '');
        if (next && !name.trim()) setName(next.name.replace(/\.[^.]+$/, '').slice(0, 80));
    };

    const save = async () => {
        if (busy) return;
        setBusy(true);
        setError('');
        try {
            if (action.kind === 'create') {
                if (!file) return;
                const data = new FormData();
                data.append('name', name.trim());
                data.append('file', file);
                await api.post('/api/icons', data, { headers: { 'Content-Type': 'multipart/form-data' } });
                onClose('아이콘을 등록했습니다.');
            } else if (action.kind === 'rename') {
                await api.patch(`/api/icons/${action.icon.id}`, { name: name.trim() });
                onClose('아이콘 이름을 변경했습니다.');
            } else {
                await api.delete(`/api/icons/${action.icon.id}`);
                onClose('아이콘을 삭제했습니다.');
            }
        } catch (e) {
            const response = axios.isAxiosError(e) ? e.response : undefined;
            const detail = response?.data?.detail;
            if (response?.status === 409 && action.kind === 'remove') {
                setError('사용 중인 아이콘입니다. 연결된 글에서 썸네일을 변경한 뒤 삭제해 주세요.');
            } else {
                setError(typeof detail === 'string' ? detail : '작업에 실패했습니다. 입력을 확인하고 다시 시도해 주세요.');
            }
        } finally { setBusy(false); }
    };

    return <dialog ref={dialog} className="admin-dialog icon-dialog" aria-labelledby="icon-title"
        onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}>
        <form onSubmit={event => { event.preventDefault(); void save(); }}>
            <h2 id="icon-title">{titles[action.kind]}</h2>
            {preview && <div className="icon-sample"><img src={preview} alt="아이콘 미리보기" /></div>}
            {action.kind === 'create' && <>
                <label>아이콘 파일<input type="file" required accept=".svg,.png,.jpg,.jpeg,.webp,.gif" disabled={busy}
                    onChange={e => selectFile(e.target.files?.[0] ?? null)} /></label>
                <p>기본 도형과 그룹으로 만든 정적 SVG는 128 KiB까지 등록할 수 있습니다. PNG, JPEG, WebP, GIF는 최대 2 MiB, 2048 × 2048px까지 지원합니다.</p>
                <p>애니메이션은 GIF만 지원합니다. 최대 120프레임이며 전체 프레임의 픽셀 수 합계가 1,600만 이하여야 합니다.</p>
            </>}
            {action.kind === 'remove'
                ? <p>‘{name}’ 아이콘을 삭제하시겠습니까? 삭제한 파일은 복구할 수 없습니다.</p>
                : <label>아이콘 이름<input type="text" required maxLength={80} value={name}
                    placeholder="예) 홈랩 서버" disabled={busy} onChange={e => setName(e.target.value)} /></label>}
            {error && <p role="alert" className="admin-alert">{error}</p>}
            <div className="admin-dialog-actions">
                <button type="button" disabled={busy} onClick={() => onClose()}>취소</button>
                <button type="submit" className={action.kind === 'remove' ? 'admin-danger' : 'icon-primary'}
                    disabled={busy || !name.trim() || (action.kind === 'create' && !file)}>
                    {busy ? '처리 중…' : titles[action.kind]}
                </button>
            </div>
        </form>
    </dialog>;
}

export default function IconLibrary() {
    const { icons, error, loading, refresh } = useIcons();
    const [action, setAction] = useState<Action | null>(null);
    const [message, setMessage] = useState('');

    return <section aria-label="아이콘 관리" className="icon-library">
        <div className="admin-toolbar">
            <div><h2>등록한 아이콘</h2><p>여러 글에서 같은 아이콘을 썸네일로 사용할 수 있습니다. 글에 사용 중인 아이콘은 삭제할 수 없습니다.</p></div>
            <div className="icon-actions">
                <button onClick={refresh} disabled={loading}>새로고침</button>
                <button className="icon-primary" onClick={() => setAction({ kind: 'create' })}>아이콘 등록</button>
            </div>
        </div>
        {error && <p role="alert" className="admin-alert">{error}</p>}
        {message && <p role="status" className="admin-notice">{message}</p>}
        {loading && <p role="status">아이콘을 불러오는 중…</p>}
        {!loading && !error && !icons.length && <div className="admin-empty">등록한 아이콘이 없습니다. SVG, PNG, JPEG, WebP 또는 GIF 파일을 등록해 보세요.</div>}
        <div className="icon-catalogue">
            {icons.map(icon => <article key={icon.id}>
                <div className="icon-sample"><img src={api.getUri({ url: icon.url })} alt="" loading="lazy" /></div>
                <div>
                    <h3>{icon.name}</h3>
                    <p>{icon.mime_type.slice(6).replace('+xml', '').toUpperCase()} · {icon.usage_count}개 글에서 사용</p>
                    <div className="icon-actions">
                        <button onClick={() => setAction({ kind: 'rename', icon })}>이름 변경</button>
                        <button className="admin-danger" disabled={icon.usage_count > 0} onClick={() => setAction({ kind: 'remove', icon })}>삭제</button>
                    </div>
                </div>
            </article>)}
        </div>
        <div className="admin-toolbar"><h2>기본 아이콘</h2></div>
        <div className="icon-defaults">
            {(Object.keys(builtinIcons) as PixelName[]).map(key =>
                <figure key={key}><div className="icon-sample"><PixelIcon name={key} /></div><figcaption>{builtinIcons[key]}</figcaption></figure>
            )}
        </div>
        {action && <IconDialog action={action} onClose={success => {
            setAction(null);
            if (success) { setMessage(success); refresh(); }
        }} />}
    </section>;
}
