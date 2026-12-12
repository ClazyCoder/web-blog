import { memo, useId } from 'react';
import './ReadingTrail.css';

// Each pair places a pine by its trunk and height in the 256 × 74 landscape.
const farPines = [
    [4, 34], [18, 28], [35, 37], [46, 29], [55, 23], [66, 26], [75, 19], [81, 22],
    [92, 18], [101, 15], [111, 13], [120, 11], [129, 15], [135, 12], [142, 19],
    [151, 17], [163, 23], [172, 32], [183, 26], [197, 30], [207, 38], [222, 31], [248, 33],
];
const nearPines = [
    [2, 54], [15, 43], [26, 29], [37, 25], [50, 34], [63, 18], [74, 21], [87, 15],
    [97, 11], [143, 12], [154, 18], [161, 15], [172, 24], [181, 19], [194, 33], [205, 23], [254, 46],
];

function ReadingTrail() {
    const id = useId();
    const pines = (trees: number[][]) => trees.map(([x, height]) => (
        <use key={x} href={`#${id}-pine`} transform={`translate(${x} 58) scale(${height / 32})`} />
    ));

    return (
        <svg className="reading-trail" viewBox="0 0 256 74" shapeRendering="crispEdges" aria-hidden="true">
            <defs>
                <radialGradient id={`${id}-sky`} cx="47%" cy="71%" r="76%" gradientTransform="translate(0 .09) scale(1 .78)">
                    <stop stopColor="#ffe2a2" />
                    <stop offset=".27" stopColor="#85cb78" />
                    <stop offset=".62" stopColor="#237456" />
                    <stop offset="1" stopColor="#092824" />
                </radialGradient>
                <radialGradient id={`${id}-glow`}>
                    <stop stopColor="#ffdc99" stopOpacity=".8" />
                    <stop offset="1" stopColor="#ffce77" stopOpacity="0" />
                </radialGradient>
                <path id={`${id}-pine`} d="M-1 0v-6h-8v-2h2v-2h2v-3h-2v-2h2v-2h2v-2h-2v-2h2v-3h1v-4h1v-4h2v4h1v4h1v3h2v2h-2v2h2v2h2v2h-2v3h2v2h2v2H1v6Z" />
            </defs>
            <path fill={`url(#${id}-sky)`} d="M0 0h256v74H0z" />
            <path fill="#b0fdd7" d="M8 5h1v1H8zM24 14h1v1h-1zM53 9h1v1h-1zM63 15h1v1h-1zM101 4h1v1h-1zM121 13h1v1h-1zM134 7h1v1h-1zM156 17h1v1h-1zM189 4h1v1h-1zM204 9h1v1h-1zM240 14h1v1h-1zM229 6h1v1h-1z" />
            <g fill="#fff2c6" className="trail-stars">
                <path d="M36 10h2V8h1v2h2v1h-2v2h-1v-2h-2zM107 17h2v-2h1v2h2v1h-2v2h-1v-2h-2zM174 10h2V8h1v2h2v1h-2v2h-1v-2h-2z" />
            </g>
            <circle fill={`url(#${id}-glow)`} cx="82" cy="15" r="16" opacity=".65" />
            <path fill="#fff2c6" d="M81 8h2v1h-2v2h-1v4h1v2h2v1h5v1h-2v1h-2v1h-5v-1h-2v-2h-1v-6h1v-2h2V9h2z" />
            <path fill="#baf4af" opacity=".55" d="M33 22h12v-1h13v1h10v1H33zM121 24h8v-1h6v-1h24v1h-9v1h-11v1h-18zM163 19h19v1h-19zM87 29h19v1H87z" />

            <path fill="#458563" d="M0 33h46v-5h6v-2h6v2h5v2h5v2h8v3h8v2h6v-2h8v-2h5v2h6v2h4v2h11v-2h6v-2h6v-2h6v-2h6v-2h6v2h6v2h7v-3h7v-3h6v-2h8v2h8v3h60v29H0z" />
            <path fill="#214e40" d="M0 32h48v3h13v2h8v2h10v2h13v2h12v2h17v-2h13v-2h11v-2h13v-2h8v-2h9v-2h81v26H0z" />
            <path fill="#54896b" d="M81 46h70v12H81z" />
            <path fill="#acd68a" d="M108 46h14v1h-14zM114 48h5v1h-5zM103 50h19v1h-19zM124 49h5v1h-5zM116 53h11v1h-11z" />
            <g fill="#173d33">{pines(farPines)}</g>
            <g fill="#08211f">{pines(nearPines)}</g>
            <path fill="#08211f" d="M0 49h31v2h21v1h34v2h17v1h9v2h24v-3h18v-3h25v-1h77v24H0z" />

            {/* The warm doorway marks the end of the walk. */}
            <g transform="translate(206 31)">
                <path fill="#b2e0c6" opacity=".46" d="M30 6V3h-3V1h-2v-3h4v-2h6v-2h-5v-2h8v3h-2v3h-6v2h-2v1h4v5z" />
                <path fill="#122520" d="M28 12V5h6v7zM3 13h39v16H3z" />
                <path fill="#693c29" d="M5 15L16 5l11 10v12H5z" />
                <path fill="#273f34" d="M0 15 15 1h17l13 14v2H28L16 6 3 17H0z" />
                <path fill="#66a17a" d="M0 14 14 0h19v2H16L2 16H0z" />
                <path fill="#46705a" d="M19 3h7v1h-7zM29 6h7v1h-7zM25 9h6v1h-6zM33 12h5v1h-5z" />
                <path fill="#eb984c" d="M3 16 16 3l13 13h-3L16 6 6 16z" />
                <path fill="#231e19" d="M12 27V16h8v11z" />
                <circle cx="20" cy="21" r="20" fill={`url(#${id}-glow)`} opacity=".52" />
                <path fill="#ffbc5c" d="M14 27V17h5v10zM31 19h3v5h-3zM35 19h3v5h-3z" />
                <path fill="#ffe9a4" d="M14 17h5v5h-5zM31 19h3v2h-3zM35 19h3v2h-3zM15 11h3v2h-3z" />
                <path fill="#ab6a40" d="M11 27h10v1H11zM8 29h15v1H8z" />
            </g>
            <path fill="#486c4e" d="M0 62h256v2H0z" />
            <path fill="#234b39" d="M0 64h256v2h-12v1h-10v-1h-49v1h-24v-1h-48v1h-11v-1H61v1H42v-1H0z" />
            <path fill="#a4cf84" d="M5 61h6v1H5zM25 63h16v1H25zM65 62h13v1H65zM110 61h11v1h-11zM123 62h6v1h-6zM159 62h7v1h-7zM188 63h11v1h-11z" />
            <path fill="#dfa960" d="M216 60h12v1h-12zM211 62h22v1h-22zM218 65h9v1h-9zM209 68h8v1h-8z" />
            <path fill="#081b19" d="M0 74V64h3v2h3v-3h1v2h2v2h12v2h10v-2h1v3h22v4zM157 74v-3h16v-3h1v2h2v-4h1v3h3v-1h14v6zM240 74v-5h6v-3h2v-3h1v2h3v-2h4v11z" />
            <g className="trail-lights">
                <g fill={`url(#${id}-glow)`} opacity=".55">
                    <circle cx="34" cy="42" r="5" />
                    <circle cx="99" cy="54" r="4" />
                    <circle cx="178" cy="55" r="5" />
                </g>
                <path fill="#ffdc79" d="M33 41h2v2h-2zM54 55h1v1h-1zM82 44h1v1h-1zM98 53h2v2h-2zM149 48h1v1h-1zM177 54h2v2h-2zM199 42h1v1h-1zM247 53h1v1h-1z" />
            </g>

            <g className="trail-cat">
                <g transform="translate(5 47)">
                    <path fill="#061711" d="M1 15h20v1H1z" />
                    <path fill="#55ba81" d="M6 10v5h2v-3h6v3h2v-5z" />
                    <path fill="#90efaf" stroke="#081b19" strokeWidth="2" paintOrder="stroke" d="M6 12H3V9H1V4h2v4h2v2h1V8h2V7h3V0h1v1h1v1h1v1h4V2h1V1h1V0h1v9h-1v1h-3v4h1v1h-3v-3H9v2h1v1H7v-2H6z" />
                    <path fill="#e1ffdd" d="M12 8h8v1h-8zM16 7h2v2h-2zM1 4h2v2H1z" />
                    <path fill="#122520" d="M14 5h1v2h-1zM19 5h1v2h-1zM16 7h2v1h-2z" />
                    <path fill="#ffb466" d="M11 10h6v1h-6zM11 11h2v2h-2z" />
                </g>
            </g>
        </svg>
    );
}

export default memo(ReadingTrail);
