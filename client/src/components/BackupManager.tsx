import { useEffect, useRef, useState } from 'react';
import axios from 'axios';
import api from '../utils/api';
import PixelIcon from './PixelIcon';
import './BackupManager.css';

interface Settings {
    enabled: boolean;
    frequency: 'hourly' | 'daily' | 'weekly';
    hour: number;
    minute: number;
    weekday: number;
    keep_last: number | null;
}
type Trigger = 'manual' | 'scheduled';
interface Snapshot {
    filename: string;
    created_at: string;
    size_bytes: number;
    trigger: Trigger | null;
    database: 'postgresql' | 'sqlite' | null;
    post_count: number | null;
    image_count: number | null;
    icon_count: number | null;
    site_name: string | null;
    valid: boolean;
}
interface Overview {
    settings: Settings;
    timezone: string;
    running: boolean;
    next_run_at: string | null;
    last_run: { at: string; trigger: Trigger; success: boolean; message: string } | null;
    snapshots: Snapshot[];
}
type Action = { type: 'save'; settings: Settings } | { type: 'start' }
    | { type: 'verify' | 'delete'; filename: string };

const endpoint = '/api/backups';
const snapshotUrl = (filename: string) => `${endpoint}/${encodeURIComponent(filename)}`;
const triggers = { scheduled: '자동', manual: '수동' };
const databases = { postgresql: 'PostgreSQL', sqlite: 'SQLite' };
const weekdays = ['월', '화', '수', '목', '금', '토', '일'];

function size(bytes: number) {
    const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
    let unit = 0;
    while (bytes >= 1024 && unit < units.length - 1) { bytes /= 1024; unit++; }
    return `${bytes.toLocaleString('ko-KR', { maximumFractionDigits: 1 })} ${units[unit]}`;
}

function dateLabel(value: string, timeZone: string) {
    const date = new Date(value);
    try {
        return date.toLocaleString('ko-KR', {
            timeZone, year: 'numeric', month: '2-digit', day: '2-digit',
            hourCycle: 'h23', hour: '2-digit', minute: '2-digit',
        });
    } catch {
        // Older browsers may lack a time zone supported by the server.
        return date.toUTCString();
    }
}

function failure(error: unknown, fallback: string) {
    const detail = axios.isAxiosError(error) && error.response?.data?.detail;
    return typeof detail === 'string' ? detail : fallback;
}

function Schedule({ settings, timezone, busy, saving, onSave }: {
    settings: Settings;
    timezone: string;
    busy: boolean;
    saving: boolean;
    onSave: (settings: Settings) => void;
}) {
    const [draft, setDraft] = useState(settings);
    const changed = Object.keys(settings).some(key => draft[key as keyof Settings] !== settings[key as keyof Settings]);
    const update = (change: Partial<Settings>) => setDraft(current => ({ ...current, ...change }));
    const limited = draft.keep_last !== null;

    return (
        <form className="backup-schedule" aria-label="자동 백업 설정" onSubmit={event => {
            event.preventDefault();
            if (!busy && changed) onSave(draft);
        }}>
            <div className="backup-line">
                <h3>자동 백업</h3>
                <label className="backup-switch">
                    <input type="checkbox" role="switch" aria-label="자동 백업" checked={draft.enabled}
                        disabled={busy} onChange={event => update({ enabled: event.target.checked })} />
                    {draft.enabled ? '사용' : '꺼짐'}
                </label>
            </div>
            <fieldset disabled={busy} className="backup-fields">
                <label>주기
                    <select value={draft.frequency} onChange={event => update({ frequency: event.target.value as Settings['frequency'] })}>
                        <option value="hourly">매시간</option>
                        <option value="daily">매일</option>
                        <option value="weekly">매주</option>
                    </select>
                </label>
                {draft.frequency === 'weekly' && <label>요일
                    <select value={draft.weekday} onChange={event => update({ weekday: Number(event.target.value) })}>
                        {weekdays.map((day, index) => <option key={day} value={index}>{day}요일</option>)}
                    </select>
                </label>}
                {draft.frequency !== 'hourly' && <label>시
                    <select value={draft.hour} onChange={event => update({ hour: Number(event.target.value) })}>
                        {Array.from({ length: 24 }, (_, i) => <option key={i} value={i}>{String(i).padStart(2, '0')}시</option>)}
                    </select>
                </label>}
                <label>분
                    <select value={draft.minute} onChange={event => update({ minute: Number(event.target.value) })}>
                        {Array.from({ length: 60 }, (_, i) => <option key={i} value={i}>{String(i).padStart(2, '0')}분</option>)}
                    </select>
                </label>
            </fieldset>
            <div className="backup-retention">
                <label><input type="checkbox" checked={limited} disabled={busy}
                    onChange={event => update({ keep_last: event.target.checked ? 30 : null })} />자동 백업 보관 개수 제한</label>
                {limited && <label>최근
                    <input type="number" aria-label="자동 백업 보관 개수" inputMode="numeric" min="1" max="365"
                        required value={draft.keep_last || ''} disabled={busy}
                        onChange={event => update({ keep_last: Number(event.target.value) })} />개
                </label>}
            </div>
            <p>{limited
                ? '1~365개까지 보관할 수 있습니다. 자동 백업에 성공하면 한도를 넘긴 오래된 자동 백업부터 삭제합니다. 수동 백업은 유지됩니다.'
                : '보관 개수를 제한하지 않으면 모든 백업이 유지됩니다.'}</p>
            <div className="backup-line">
                <small>{timezone} 기준</small>
                <button disabled={busy || !changed}>{saving ? '저장 중…' : '설정 저장'}</button>
            </div>
        </form>
    );
}

function BackupStatus({ data }: { data: Overview }) {
    const { running, next_run_at, last_run, timezone } = data;
    return (
        <aside className="backup-status" aria-label="백업 상태">
            <div className="backup-line">
                <h3>실행 상태</h3>
                <PixelIcon name="server" />
            </div>
            <dl>
                <dt>다음 자동 백업</dt>
                <dd>{next_run_at ? dateLabel(next_run_at, timezone) : '예약 없음'}</dd>
                <dt>최근 실행</dt>
                <dd role="status">{running ? <span className="backup-running">백업 생성 중…</span> : last_run
                    ? <><span className={last_run.success ? 'backup-ok' : 'backup-fail'}>
                        {triggers[last_run.trigger]} 백업 {last_run.success ? '완료' : '실패'}</span>
                        <small>{dateLabel(last_run.at, timezone)}</small></>
                    : '실행 기록 없음'}</dd>
            </dl>
            {!running && last_run?.message && <p>{last_run.message}</p>}
        </aside>
    );
}

function DeleteConfirmation({ snapshot, deleting, error, close, confirm }: {
    snapshot: Snapshot;
    deleting: boolean;
    error: string;
    close: () => void;
    confirm: () => void;
}) {
    const dialog = useRef<HTMLDialogElement>(null);
    useEffect(() => { dialog.current?.showModal(); }, []);
    return (
        <dialog ref={dialog} className="admin-dialog backup-dialog" aria-labelledby="backup-delete-title"
            onCancel={event => { event.preventDefault(); if (!deleting) close(); }}>
            <h2 id="backup-delete-title">백업을 영구 삭제하시겠습니까?</h2>
            <p>백업 폴더에서 이 ZIP 파일을 삭제하면 되돌릴 수 없습니다. 현재 블로그의 글과 이미지는 유지됩니다.</p>
            <code>{snapshot.filename}</code>
            {error && <p role="alert" className="admin-alert">{error}</p>}
            <div className="admin-dialog-actions">
                <button disabled={deleting} onClick={close}>취소</button>
                <button className="admin-danger" disabled={deleting} onClick={confirm}>
                    {deleting ? '삭제 중…' : '영구 삭제'}
                </button>
            </div>
        </dialog>
    );
}

export default function BackupManager() {
    const [data, setData] = useState<Overview | null>(null);
    const [version, setVersion] = useState(0);
    const [loading, setLoading] = useState(true);
    const [loadError, setLoadError] = useState('');
    const [error, setError] = useState('');
    const [notice, setNotice] = useState('');
    const [pending, setPending] = useState<Action | null>(null);
    const [deleting, setDeleting] = useState<Snapshot | null>(null);
    const [result, setResult] = useState<{ filename: string; message: string; success: boolean } | null>(null);
    const [limit, setLimit] = useState(20);
    const busy = pending !== null || loading || Boolean(data?.running);

    // Poll while a task runs. Stop stale reads before changing settings or confirming deletion.
    useEffect(() => {
        if (pending || deleting) return;
        const controller = new AbortController();
        let timer: number | undefined;
        const refresh = async () => {
            try {
                const { data: current } = await api.get<Overview>(endpoint, { signal: controller.signal });
                if (controller.signal.aborted) return;
                setData(current);
                setLoadError('');
                if (current.running || current.settings.enabled) {
                    timer = window.setTimeout(refresh, current.running ? 3000 : 60000);
                }
            } catch (cause) {
                if (!controller.signal.aborted) setLoadError(failure(cause, '백업 폴더를 읽지 못했습니다. 새로고침해 주세요.'));
            } finally {
                if (!controller.signal.aborted) setLoading(false);
            }
        };
        void refresh();
        return () => { controller.abort(); window.clearTimeout(timer); };
    }, [version, pending, deleting]);

    const execute = async (action: Action) => {
        if (busy) return;
        setPending(action);
        setError('');
        setNotice('');
        setResult(null);
        try {
            if (action.type === 'save') {
                const response = await api.put<Overview>(`${endpoint}/settings`, action.settings);
                setData(response.data);
                setNotice('자동 백업 설정을 저장했습니다.');
            } else if (action.type === 'start') {
                await api.post(endpoint);
                setLoading(true);
            } else if (action.type === 'verify') {
                const response = await api.post<{ valid: boolean }>(`${snapshotUrl(action.filename)}/verify`);
                const success = response.data.valid;
                setResult({ filename: action.filename, success, message: success ? '무결성 확인 완료' : '무결성 검사 실패' });
            } else {
                await api.delete(snapshotUrl(action.filename));
                setDeleting(null);
                setNotice('백업 파일을 삭제했습니다.');
                setLoading(true);
            }
        } catch (cause) {
            const message = failure(cause, '작업을 완료하지 못했습니다. 새로고침 후 다시 시도해 주세요.');
            if (action.type === 'verify') setResult({ filename: action.filename, success: false, message });
            else setError(message);
        } finally {
            setPending(null);
        }
    };

    const snapshots = data?.snapshots ?? [];
    return (
        <section className="backup-manager" aria-label="백업 관리">
            <div className="admin-toolbar">
                <div>
                    <h2>블로그 백업</h2>
                    <p>데이터베이스와 업로드 파일을 ZIP 하나에 저장합니다. 비공개 데이터가 포함되므로 안전하게 보관해 주세요.</p>
                </div>
                <div className="backup-actions">
                    <button disabled={loading || !!pending} onClick={() => {
                        setLoading(true); setVersion(value => value + 1); setNotice(''); setError(''); setResult(null);
                    }}>새로고침</button>
                    <button className="backup-primary" disabled={busy || !data || !!loadError}
                        onClick={() => void execute({ type: 'start' })}>
                        {pending?.type === 'start' ? '시작 중…' : data?.running ? '백업 중…' : '지금 백업'}
                    </button>
                </div>
            </div>
            {loadError && <p role="alert" className="admin-alert">{loadError}</p>}
            {error && !deleting && <p role="alert" className="admin-alert">{error}</p>}
            {notice && <p role="status" className="admin-notice">{notice}</p>}
            {loading && <p role="status" className="admin-muted">백업 폴더를 확인하는 중…</p>}
            {data && <>
                <div className="backup-summary">
                    <Schedule key={JSON.stringify(data.settings)} settings={data.settings} timezone={data.timezone}
                        busy={busy || !!loadError} saving={pending?.type === 'save'}
                        onSave={settings => void execute({ type: 'save', settings })} />
                    <BackupStatus data={data} />
                </div>
                <div className="backup-line backup-heading">
                    <h2>스냅샷</h2>
                    <small>{snapshots.length.toLocaleString('ko-KR')}개 · {size(snapshots.reduce((sum, item) => sum + item.size_bytes, 0))}</small>
                </div>
                <p>이 블로그에서 만든 ZIP을 원래 이름 그대로 백업 폴더에 넣고 새로고침하면 목록에 표시됩니다.</p>
                {snapshots.length === 0 && !loadError && <div className="admin-empty">
                    <h3>저장된 스냅샷이 없습니다.</h3>
                    <p>지금 백업을 실행하거나 자동 백업을 설정해 주세요.</p>
                </div>}
                <ul className="backup-list">
                    {snapshots.slice(0, limit).map(item => {
                        const { filename, valid } = item;
                        const verifying = pending?.type === 'verify' && pending.filename === filename;
                        return (
                            <li key={filename}>
                                <div>
                                    <div className="backup-info">
                                        <h3><time dateTime={item.created_at}>{dateLabel(item.created_at, data.timezone)}</time></h3>
                                        {item.trigger && <span className="admin-badge">{triggers[item.trigger]}</span>}
                                        <strong>{size(item.size_bytes)}</strong>
                                    </div>
                                    {valid ? <p className="backup-details">
                                        {item.site_name && <span>{item.site_name}</span>}
                                        {item.database && <span>{databases[item.database]}</span>}
                                        <span>글 {item.post_count}개</span>
                                        <span>이미지 {item.image_count}개</span>
                                        <span>아이콘 {item.icon_count}개</span>
                                    </p>
                                        : <p className="backup-fail">백업 정보를 읽을 수 없습니다.</p>}
                                    <code>{filename}</code>
                                    {result?.filename === filename && (
                                        <p role="status" className={result.success ? 'backup-ok' : 'backup-fail'}>{result.message}</p>
                                    )}
                                </div>
                                <div className="backup-actions" role="group" aria-label={filename}>
                                    <button disabled={!valid || busy || !!loadError}
                                        onClick={() => void execute({ type: 'verify', filename })}>
                                        {verifying ? '검사 중…' : '무결성 검사'}
                                    </button>
                                    {valid
                                        ? <a className="admin-button" href={api.getUri({ url: snapshotUrl(filename) + '/download' })}
                                            download={filename} target="_blank" rel="noopener noreferrer">다운로드</a>
                                        : <button disabled>다운로드</button>}
                                    <button className="admin-danger" disabled={busy || !!loadError}
                                        onClick={() => { setError(''); setDeleting(item); }}>삭제</button>
                                </div>
                            </li>
                        );
                    })}
                </ul>
                {limit < snapshots.length && (
                    <button className="backup-more" onClick={() => setLimit(last => last + 20)}>더 보기 ({snapshots.length - limit}개 남음)</button>
                )}
            </>}
            {deleting && <DeleteConfirmation snapshot={deleting} deleting={pending?.type === 'delete'} error={error}
                close={() => { setDeleting(null); setError(''); }}
                confirm={() => void execute({ type: 'delete', filename: deleting.filename })} />}
        </section>
    );
}
