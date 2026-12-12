export const builtinIcons = {
    server: '서버', monitor: '모니터', kubernetes: '쿠버네티스',
    camera: '카메라', chip: '칩', bot: '로봇', cat: '고양이',
} as const;

export type PixelName = keyof typeof builtinIcons;

const tagGroups: [PixelName, string[]][] = [
    ['server', ['cephadm', 'storage', 'ceph']],
    ['monitor', ['hyper-v', 'kubeadm']],
    ['kubernetes', ['kubernetes', 'k8s', 'helm']],
    ['camera', ['webrtc', 'video']],
    ['chip', ['mlops', 'tensorrt', 'gpu']],
    ['bot', ['llm', 'langchain', 'ai']],
    ['server', ['homelab']],
    ['monitor', ['dev']],
];

export function iconForTags(tags: string[]): PixelName {
    const keys = new Set(tags.map(tag => tag.toLowerCase()));
    return tagGroups.find(([, options]) => options.some(tag => keys.has(tag)))?.[0] ?? 'cat';
}

export function chosenIcon(source: string | null | undefined, tags: string[]): PixelName {
    const name = source?.startsWith('builtin:') && source.slice(8);
    return name && Object.hasOwn(builtinIcons, name) ? name as PixelName : iconForTags(tags);
}
