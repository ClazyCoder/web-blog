import { useEffect, useRef } from 'react';
import api from '../utils/api';

interface EditorSidebarProps {
    isOpen: boolean;
    onClose: () => void;
    uploadedImages: { url: string; filename: string; uploadedAt: number }[];
    onImageSelect: (url: string, filename: string) => void;
    onImageDelete: (url: string) => void;
}

export default function EditorSidebar({ isOpen, onClose, uploadedImages, onImageSelect, onImageDelete }: EditorSidebarProps) {
    const dialog = useRef<HTMLDialogElement>(null);
    useEffect(() => {
        if (isOpen) dialog.current?.showModal();
        else dialog.current?.close();
    }, [isOpen]);

    return <dialog ref={dialog} className="editor-sidebar" aria-labelledby="editor-images-title"
        onCancel={onClose} onClick={event => {
            if (event.target === event.currentTarget && event.clientX < event.currentTarget.getBoundingClientRect().left) onClose();
        }}>
        <header>
            <h2 id="editor-images-title">이미지 보관함</h2>
            <button onClick={onClose}>닫기</button>
        </header>
        {!uploadedImages.length && <p>업로드한 이미지가 없습니다.</p>}
        {uploadedImages.map(image => <article key={image.url}>
            <button onClick={() => onImageSelect(image.url, image.filename)}>
                <img src={api.getUri({ url: image.url })} alt="" loading="lazy" />
                <strong>{image.filename}</strong><span>본문에 삽입</span>
            </button>
            <footer>
                <time>{new Date(image.uploadedAt).toLocaleString('ko-KR')}</time>
                <button onClick={() => {
                    if (confirm('이 이미지를 보관함에서 제거하시겠습니까? 본문은 변경되지 않습니다.')) onImageDelete(image.url);
                }}>목록에서 제거</button>
            </footer>
        </article>)}
    </dialog>;
}
