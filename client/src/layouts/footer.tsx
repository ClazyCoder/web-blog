import PixelIcon from '../components/PixelIcon';

export default function Footer() {
    const contactEmail = import.meta.env.VITE_ADMIN_EMAIL;
    const siteName = import.meta.env.VITE_SITE_NAME || 'YSG Blog';
    return (
        <footer className="forest-wrap site-footer">
            <span><PixelIcon name="cat" /> © {new Date().getFullYear()} {siteName}</span>
            {contactEmail && <a href={`mailto:${contactEmail}`}>{contactEmail}</a>}
            <a href="#root" aria-label="맨 위로 이동">맨 위로 ↑</a>
        </footer>
    );
}
