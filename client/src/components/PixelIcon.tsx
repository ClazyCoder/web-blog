import sprite from '../assets/pixel-icons.svg?no-inline';
import type { PixelName } from '../utils/postIcons';

export default function PixelIcon({ name, className }: { name: PixelName; className?: string }) {
    return (
        <svg aria-hidden="true" width="32" height="32" shapeRendering="crispEdges" className={className}>
            <use href={`${sprite}#${name}`} width="100%" height="100%" />
        </svg>
    );
}
