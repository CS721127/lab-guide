import { useCallback, useEffect, useRef, useState } from 'react';
import { api, RequestError } from './api';
import type { Exercise, LearningSession, Workspace } from './api';

const selection = new URLSearchParams(window.location.search);
const selectedId = selection.get('exercise') || 'c-file-001';
const selectedVersion = selection.get('version') || '1.0.0';
const exercisePath = `/exercises/${encodeURIComponent(selectedId)}/versions/${encodeURIComponent(selectedVersion)}`;
const storageKey = 'labguide.pending-intent.v1';
const draftKey = 'labguide.tab-draft.v1';
type Intent = { key: string; path: string; method: 'POST' | 'PUT'; body: Record<string, unknown> };
type Draft = { session_id: string; base_id: string; code: string };

function tabRead<T>(key: string): T | null {
  try { return JSON.parse(sessionStorage.getItem(key) ?? 'null') as T | null; }
  catch { return null; }
}

function tabWrite(key: string, value: unknown) {
  try {
    if (value === null) sessionStorage.removeItem(key);
    else sessionStorage.setItem(key, JSON.stringify(value));
  } catch { /* Database saves still work when browser storage is unavailable. */ }
}

function rememberSession(id: string) {
  const url = new URL(window.location.href);
  url.searchParams.set('session', id);
  window.history.replaceState(null, '', url);
  try { localStorage.setItem('labguide.latest-session', id); } catch { /* URL also restores it. */ }
}

function currentSessionId() {
  const fromURL = new URLSearchParams(window.location.search).get('session');
  if (fromURL) return fromURL;
  if (selection.has('exercise')) return null;
  try { return localStorage.getItem('labguide.latest-session'); } catch { return null; }
}

function explain(error: unknown) {
  if (!(error instanceof RequestError)) return '连接中断，暂时无法确认保存结果。请保留页面并重试同一次请求。';
  const messages: Record<string, string> = {
    database_unavailable: '本地数据库暂时不可用。恢复服务后可以重试，你的代码仍在编辑区。',
    request_in_progress: '上一次请求仍在处理，请稍后点击重试。',
    workspace_conflict: '另一个页面保存了新版本。请对照已保存代码，你的草稿还在。',
    idempotency_conflict: '这次请求的编号与内容不一致。草稿已保留，请重新保存。',
    session_not_found: '没有找到这次练习。请检查地址中的会话编号。',
    invalid_request: '代码需要是有效文本，大小不超过 64 KiB。',
  };
  return messages[error.code] ?? '本地服务暂时无法完成请求。请保留草稿并重试。';
}

export function useWorkspace() {
  const [exercise, setExercise] = useState<Exercise | null>(null);
  const [session, setSession] = useState<LearningSession | null>(null);
  const [code, setCode] = useState('');
  const [baseId, setBaseId] = useState('');
  const [pending, setPending] = useState<Intent | null>(() => tabRead<Intent>(storageKey));
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [conflict, setConflict] = useState(false);
  const [message, setMessage] = useState('');
  const inFlight = useRef(false);
  const dirty = session !== null && code !== session.workspace.code;

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const exercise = await api<Exercise>(exercisePath);
      setExercise(exercise);
      const id = currentSessionId();
      if (id) {
        const saved = await api<LearningSession>(`/sessions/${id}`);
        setSession(saved);
        setExercise(saved.exercise);
        const unfinished = tabRead<Intent>(storageKey);
        const draft = tabRead<Draft>(draftKey);
        if (unfinished?.method === 'PUT' && unfinished.path === `/sessions/${id}/workspace`) {
          setCode(unfinished.body.code as string);
          setBaseId(unfinished.body.expected_workspace_version_id as string);
          setMessage('上次保存的结果待确认，请重试保存。');
        } else if (draft?.session_id === id) {
          setCode(draft.code);
          setBaseId(draft.base_id);
          setConflict(draft.base_id !== saved.workspace.id);
          setMessage(draft.code === saved.workspace.code ? '已恢复上次保存。' : '已恢复本标签页的未保存草稿。');
        } else {
          setCode(saved.workspace.code);
          setBaseId(saved.workspace.id);
          setMessage('已恢复上次保存，可以继续编辑。');
        }
      } else setCode(exercise.starter_code);
    } catch (error) { setError(explain(error)); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (session) tabWrite(draftKey, { session_id: session.id, base_id: baseId, code });
  }, [session, baseId, code]);
  useEffect(() => {
    const protectDraft = (event: BeforeUnloadEvent) => {
      if (dirty || pending) event.preventDefault();
    };
    window.addEventListener('beforeunload', protectDraft);
    return () => window.removeEventListener('beforeunload', protectDraft);
  }, [dirty, pending]);

  async function submit(intent: Intent) {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError('');
    setPending(intent);
    tabWrite(storageKey, intent);
    try {
      const result = await api<LearningSession | Workspace>(intent.path, {
        method: intent.method,
        headers: { 'Content-Type': 'application/json', 'Idempotency-Key': intent.key },
        body: JSON.stringify(intent.body),
      });
      if (intent.method === 'POST') {
        const created = result as LearningSession;
        rememberSession(created.id);
        setSession(created);
        setCode(created.workspace.code);
        setBaseId(created.workspace.id);
        setMessage('练习已开始，起始代码保存为第 1 版。');
      } else {
        const workspace = result as Workspace;
        setSession(current => current ? { ...current, workspace, current_workspace_version_id: workspace.id } : current);
        setBaseId(workspace.id);
        setMessage(`第 ${workspace.sequence} 版已保存。刷新或重新打开这个地址都可以恢复。`);
      }
      setPending(null);
      tabWrite(storageKey, null);
      return result;
    } catch (error) {
      setError(explain(error));
      if (error instanceof RequestError && [401, 403, 404, 409, 422].includes(error.status) &&
          error.code !== 'request_in_progress') {
        setPending(null);
        tabWrite(storageKey, null);
      }
      if (error instanceof RequestError && error.code === 'workspace_conflict' && session) {
        setConflict(true);
        try { setSession(await api<LearningSession>(`/sessions/${session.id}`)); }
        catch { setError('检测到新版本，但暂时无法读取。请保留草稿并重试读取。'); }
      }
    } finally { setBusy(false); inFlight.current = false; }
  }

  function start() {
    void submit(pending ?? { key: crypto.randomUUID(), path: '/sessions', method: 'POST',
      body: { exercise_id: exercise?.exercise_id ?? selectedId, exercise_version: exercise?.version ?? selectedVersion } });
  }

  async function save() {
    if (!session) return;
    const result = await submit(pending ?? { key: crypto.randomUUID(), path: `/sessions/${session.id}/workspace`, method: 'PUT',
      body: { code, expected_workspace_version_id: baseId } });
    return result && 'sequence' in result ? result : undefined;
  }

  function continueDraft() {
    if (!session) return;
    setBaseId(session.workspace.id);
    setConflict(false);
    setError('');
    setMessage('草稿已保留。请合并需要的修改，再保存成新版本。');
  }

  return { exercise, session, code, setCode, pending, loading, busy, error, conflict, message,
    dirty, start, save, load, continueDraft };
}
