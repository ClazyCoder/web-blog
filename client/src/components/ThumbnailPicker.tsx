import { useRef } from 'react';
import api from '../utils/api';
import { useIcons } from '../hooks/useIcons';
import { builtinIcons, chosenIcon, iconForTags, type PixelName } from '../utils/postIcons';
import { imageKey, type BodyImage } from '../utils/thumbnailImages';
import PixelIcon from './PixelIcon';

interface PickerProps {
    source: string | null;
    tags: string[];
    images: BodyImage[];
    uploaded: { url: string; uploadedAt: number }[];
    origins: string[];
    onSelect: (source: string | null) => void;
}

function Preview({ url, name }: { url?: string; name?: PixelName }) {
    return <span className="thumb-art">
        {url ? <img src={api.getUri({ url })} alt="" referrerPolicy="no-referrer" loading="lazy" />
            : name ? <PixelIcon name={name} /> : '…'}
    </span>;
}

export default function ThumbnailPicker({ source, tags, images, uploaded, origins, onSelect }: PickerProps) {
    const { icons, loading, error, refresh } = useIcons();
    const dialog = useRef<HTMLDialogElement>(null);
    const selectedIcon = icons.find(item => source === `icon:${item.id}`);
    const selectedImage = source?.startsWith('image:') ? source.slice(6) : undefined;
    const selectedKey = selectedImage && imageKey(selectedImage, origins);
    const bodyKeys = new Set(images.map(image => imageKey(image.url, origins)));
    const automatic = uploaded.filter(item => bodyKeys.has(imageKey(item.url, origins)))
        .sort((a, b) => a.uploadedAt - b.uploadedAt)[0];
    const autoArt = <Preview url={automatic?.url} name={iconForTags(tags)} />;
    const builtin = chosenIcon(source, tags);
    const label = !source ? '자동 선택' : selectedImage ? '본문 이미지'
        : source.startsWith('builtin:') ? builtinIcons[builtin] : selectedIcon?.name || (loading ? '불러오는 중…' : '아이콘 확인 필요');

    const select = (value: string | null) => {
        onSelect(value);
        dialog.current?.close();
    };

    return <>
        <button type="button" className="thumb-trigger" aria-haspopup="dialog" onClick={() => {
            dialog.current?.showModal();
            if (!loading) refresh();
        }}>
            {!source ? autoArt : <Preview url={selectedImage ?? selectedIcon?.url} name={source.startsWith('builtin:') ? builtin : undefined} />}
            <span>썸네일</span><strong>{label}</strong>
            <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
                <path d="M3 6L8 11L13 6" fill="none" stroke="currentColor" strokeWidth="1.6" />
            </svg>
        </button>
        <dialog className="thumb-dialog" ref={dialog} aria-labelledby="select-thumbnail">
            <header>
                <h2 id="select-thumbnail">썸네일 선택</h2>
                <button type="button" onClick={() => dialog.current?.close()}>닫기</button>
            </header>
            <div className="thumb-body">
                <button type="button" className="thumb-choice thumb-auto" aria-pressed={!source} onClick={() => select(null)}>
                    {autoArt}
                    <span><strong>자동 선택</strong><small>본문에 연결된 첫 업로드 이미지를 사용하고, 없으면 태그에 맞는 기본 아이콘을 표시합니다.</small></span>
                </button>
                <h3>본문 이미지 <span>{images.length}</span></h3>
                {images.length === 0 && <p>본문에 이미지를 추가하면 여기에서 선택할 수 있습니다.</p>}
                <div className="thumb-grid">
                    {images.map(({ url, alt }, i) => <button type="button" key={url} title={url} className="thumb-choice"
                        aria-pressed={imageKey(url, origins) === selectedKey} onClick={() => select('image:' + url)}>
                        <Preview url={url} /><span>{alt || `이미지 ${i + 1}`}</span>
                    </button>)}
                </div>
                <h3>기본 아이콘</h3>
                <div className="thumb-grid">
                    {(Object.keys(builtinIcons) as PixelName[]).map(key => <button type="button" key={key} className="thumb-choice"
                        aria-pressed={source === 'builtin:' + key} onClick={() => select('builtin:' + key)}>
                        <Preview name={key} /><span>{builtinIcons[key]}</span>
                    </button>)}
                </div>
                <div className="thumb-registered">
                    <h3>등록한 아이콘</h3>
                    <button type="button" disabled={loading} onClick={refresh}>새로고침</button>
                    <a href="/admin?tab=icons" target="_blank" rel="noopener noreferrer">아이콘 관리 ↗</a>
                </div>
                {error && <p role="alert">{error}</p>}
                {loading && <p role="status">불러오는 중…</p>}
                {!loading && !error && !icons.length && <p>관리 화면에서 아이콘을 등록한 뒤 새로고침해 주세요.</p>}
                <div className="thumb-grid">
                    {icons.map(icon => <button type="button" key={icon.id} className="thumb-choice" title={icon.name}
                        aria-pressed={source === 'icon:' + icon.id} onClick={() => select('icon:' + icon.id)}>
                        <Preview url={icon.url} /><span>{icon.name}</span>
                    </button>)}
                </div>
            </div>
        </dialog>
    </>;
}
