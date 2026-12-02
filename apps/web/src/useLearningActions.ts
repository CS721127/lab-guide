import { useEffect, useRef, useState } from 'react';
import { api, RequestError } from './api';
import type { Capabilities, ExecutionRun, Hint, ModelStatus, ProjectBasis } from './runtime-types';

type Pending = { path: string; body: object; key: string };
function readPending(sessionId?: string): Pending | null {
  try { return sessionId ? JSON.parse(sessionStorage.getItem(`labguide.runtime-pending.v1:${sessionId}`) ?? 'null') : null; }
  catch { return null; }
}

export function useLearningActions(sessionId: string | undefined) {
  const [runs, setRuns] = useState<ExecutionRun[]>([]);
  const [hints, setHints] = useState<Hint[]>([]);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [model, setModel] = useState<ModelStatus | null>(null);
  const [projectContext, setProjectContext] = useState<ProjectBasis | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const pending = useRef<Pending | null>(null);
  const inFlight = useRef(false);
  const activeSession = useRef(sessionId);
  activeSession.current = sessionId;

  async function refresh() {
    const [capabilities, model, runs, hints, context] = await Promise.all([
      api<Capabilities>(`/runtime/capabilities${sessionId ? `?session_id=${sessionId}` : ''}`),
      api<ModelStatus>('/model/status'),
      sessionId && api<{ items: ExecutionRun[] }>(`/sessions/${sessionId}/runs`),
      sessionId && api<{ items: Hint[] }>(`/sessions/${sessionId}/hints`),
      sessionId && api<ProjectBasis>(`/sessions/${sessionId}/project-context`),
    ]);
    if (activeSession.current !== sessionId) return;
    setCapabilities(capabilities); setModel(model);
    if (runs && hints && context) {
      setRuns(runs.items); setHints(hints.items); setProjectContext(context);
    }
    setLoading(false);
  }

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    setRuns([]); setHints([]); setProjectContext(null); pending.current = readPending(sessionId);
    setLoading(true);
    const poll = async () => {
      if (cancelled) return;
      try { await refresh(); }
      catch { if (!cancelled) { setLoading(false); setError('暂时无法刷新运行或提示记录，已有内容仍保留。'); } }
      if (!cancelled) timer = setTimeout(() => void poll(), 2000);
    };
    void poll();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [sessionId]);

  async function submit(path: string, body: object) {
    if (inFlight.current) return;
    const intent = pending.current ?? { path, body, key: crypto.randomUUID() };
    if (!intent.path || !sessionId) return;
    pending.current = intent; inFlight.current = true; setBusy(true); setError('');
    try { sessionStorage.setItem(`labguide.runtime-pending.v1:${sessionId}`,JSON.stringify(intent)); } catch { /* 服务端仍提供重复请求保护。 */ }
    try {
      await api(intent.path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': intent.key },
        body: JSON.stringify(intent.body) });
      pending.current = null;
      try { sessionStorage.removeItem(`labguide.runtime-pending.v1:${sessionId}`); } catch { /* 不阻止已确认结果。 */ }
      await refresh().catch(() => setError('操作已接受，记录暂时无法刷新。请稍后查看，勿重复提交。'));
      return true;
    } catch (error) {
      const code = error instanceof RequestError ? error.code : '';
      const messages: Record<string, string> = {
        workspace_conflict: '代码已更新，请保存并刷新当前版本。', hint_in_progress: '上一个提示仍在处理，请稍候。',
        project_context_conflict: '项目说明已在别处更新，请核对下方保存的说明后重新提问。',
        model_budget_exhausted: '今日模型请求上限已到，代码运行仍可使用。', execution_limit: '排队任务已达上限，请等待。',
        model_not_configured: 'AI 暂不可用。', request_in_progress: '正在处理，请稍后重试。',
        auto_review_done: '当前版本已经自动检查过，可以直接提问。',
        toolchain_unavailable: '所选编译器还没有安装，请换一个。', toolchain_unknown: '所选编译器已不在配置中，请重新选择。',
      };
      setError(messages[code] ?? '尚未确认请求结果。再次点击会重试同一次操作。');
      if (error instanceof RequestError && ([401, 403, 404, 409, 422, 429].includes(error.status) || code === 'model_not_configured') && code !== 'request_in_progress') {
        pending.current = null;
        try { sessionStorage.removeItem(`labguide.runtime-pending.v1:${sessionId}`); } catch { /* 不阻止错误反馈。 */ }
      }
    } finally { setBusy(false); inFlight.current = false; }
  }

  return { runs, hints, capabilities, model, projectContext, refresh, error, busy, loading, hasPending: pending.current !== null, submit };
}
