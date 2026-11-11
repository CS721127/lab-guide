import { useEffect, useState } from 'react';
import { api } from './api';
import type { Workspace } from './api';
import type { ExecutionRun, Hint } from './runtime-types';

type Session = { id: string; exercise_id: string; exercise_version: string; created_at: string };
type Event = { id: string; kind: string; payload: { message?: string; outcome?: string; kind?: string; goal?: string; current_work?: string; blocker?: string }; correction_of: string | null; created_at: string };
type Page<T> = { items: T[]; next_cursor: string | number | null };
type Lesson = { exercise_id: string; version: string; title: string; recommendation_reason?: string; previously_verified?: boolean };
const lessonTitle = (item: Lesson) => item.exercise_id === 'c-file-001' ? '统计文件中的行数' : item.title;
const runResult: Record<string, string> = {
  passed: '通过', test_failed: '用例未通过', compile_error: '编译失败', runtime_error: '运行出错',
  time_limit_exceeded: '运行超时', memory_limit_exceeded: '超出内存限制',
  output_limit_exceeded: '输出过长', infrastructure_error: '运行服务不可用',
  queued: '排队中', running: '运行中', cancelled: '已取消',
};

export default function HistoryPanel({ sessionId, onRestore, active }: { sessionId?: string; onRestore: (code: string) => void; active: boolean }) {
  const [sessions, setSessions] = useState<Page<Session>>({ items: [], next_cursor: null });
  const [events, setEvents] = useState<Page<Event>>({ items: [], next_cursor: null });
  const [versions, setVersions] = useState<Page<Workspace>>({ items: [], next_cursor: null });
  const [runs, setRuns] = useState<ExecutionRun[]>([]);
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [recommendations, setRecommendations] = useState<{ items: Lesson[]; reason: string }>({ items: [], reason: '' });
  const [message, setMessage] = useState(''); const [correction, setCorrection] = useState('');
  const [status, setStatus] = useState(''); const [busy, setBusy] = useState(false);
  async function refresh() {
    const [list, catalog] = await Promise.all([api<Page<Session>>('/sessions?limit=5'), api<{ items: Lesson[] }>('/exercises')]);
    setSessions(list); setLessons(catalog.items);
    if (sessionId) {
      const [history, code, next, results] = await Promise.all([api<Page<Event>>(`/sessions/${sessionId}/history?limit=5`),
        api<Page<Workspace>>(`/sessions/${sessionId}/workspace-versions?limit=5`),
        api<{ items: Lesson[]; reason: string }>(`/sessions/${sessionId}/recommendations`),
        api<Page<ExecutionRun>>(`/sessions/${sessionId}/runs?limit=100`)]);
      setEvents(history); setVersions(code); setRecommendations(next);
      setRuns(results.items.filter(run => run.kind === 'public'));
    }
  }
  useEffect(() => { if (active) void refresh().catch(() => setStatus('历史暂时无法读取，可稍后刷新。')); }, [sessionId, active]);
  async function loadMore<T>(path: string, current: Page<T>, setter: (value: Page<T>) => void) {
    try { const next = await api<Page<T>>(`${path}?before=${current.next_cursor}&limit=5`); setter({ items: [...current.items, ...next.items], next_cursor: next.next_cursor }); }
    catch { setStatus('未能加载更多记录，请重试。'); }
  }
  async function feedback() {
    if (!sessionId || !message.trim() || busy) return;
    setBusy(true);
    try {
      await api(`/sessions/${sessionId}/feedback`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': crypto.randomUUID() },
        body: JSON.stringify({ message: message.trim(), correction_of: correction || null }) });
      setMessage(''); setCorrection(''); setStatus('说明已追加，原记录保留，纠正关系可查看。'); await refresh();
    } catch { setStatus('未能确认保存说明，请刷新历史后再决定是否重试。'); }
    finally { setBusy(false); }
  }
  async function download() {
    if (!sessionId) return;
    try {
      const [results, hints, history] = await Promise.all([
        api<Page<ExecutionRun>>(`/sessions/${sessionId}/runs?limit=100`),
        api<Page<Hint>>(`/sessions/${sessionId}/hints?limit=100`),
        api(`/sessions/${sessionId}/history?limit=100`),
      ]);
      const url = URL.createObjectURL(new Blob([JSON.stringify({
        session_id: sessionId,
        runs: results.items.filter(run => run.kind === 'public'),
        hints: hints.items.map(({ id, workspace_version_id, message, result }) => ({ id, workspace_version_id, message, result })),
        history,
      }, null, 2)], { type: 'application/json' }));
      const link = document.createElement('a'); link.href = url; link.download = `labguide-${sessionId}.json`; link.click(); URL.revokeObjectURL(url);
    } catch { setStatus('导出失败，请稍后重试。'); }
  }
  const labels: Record<string, string> = { execution_observed: '执行观察', hint_delivered: '已提供提示', feedback: '学习说明', correction: '纠正说明', hint_feedback: '提示质量反馈', feedback_review: '教师复核回复', project_context: '项目说明修订' };
  return <section className="panel history-panel" aria-labelledby="history-title">
    <div className="panel-heading"><h2 id="history-title">版本与结果</h2><button onClick={() => void refresh().catch(() => setStatus('暂时无法刷新。'))}>刷新</button></div>
    <div className="panel-body history-grid">
      <div>
        {sessionId && <details open><summary>代码版本</summary>{versions.items.map(item => {
          const run = runs.find(result => result.workspace_version_id === item.id);
          return <details key={item.id}><summary>第 {item.sequence} 版 · {run ? runResult[run.outcome ?? run.status] ?? '未完成' : '—'}
            {' · '}{new Date(item.created_at).toLocaleString('zh-CN')}</summary>
            <pre className="prose-text">{item.code}</pre><button onClick={() => onRestore(item.code)}>载入编辑区</button>
          </details>;
        })}
          {versions.next_cursor && <button onClick={() => void loadMore(`/sessions/${sessionId}/workspace-versions`, versions, setVersions)}>更多代码版本</button>}</details>}
        <details><summary>其他练习记录</summary><ul>{sessions.items.map(item => { const lesson = lessons.find(lesson => lesson.exercise_id === item.exercise_id); return <li key={item.id}><a href={`/?session=${item.id}`}>{lesson ? lessonTitle(lesson) : item.exercise_id} · {new Date(item.created_at).toLocaleString('zh-CN')}</a></li>; })}</ul>
          {sessions.next_cursor && <button onClick={() => void loadMore('/sessions', sessions, setSessions)}>更多会话</button>}</details>
        {sessionId && <details><summary>更多</summary>{recommendations.items.map(item => <p key={item.exercise_id}><a href={`/?exercise=${encodeURIComponent(item.exercise_id)}&version=${encodeURIComponent(item.version)}`}>{lessonTitle(item)}</a></p>)}<button onClick={() => void download()}>导出记录</button></details>}
      </div>
      {sessionId && <details><summary>学习备注</summary>
        {events.items.map(item => <article className="history-event" key={item.id}><strong>{labels[item.kind] ?? item.kind}</strong><time>{new Date(item.created_at).toLocaleString('zh-CN')}</time>
          <p>{item.kind === 'project_context' ? `目标：${item.payload.goal || '未填写'}；当前工作：${item.payload.current_work || '未填写'}；卡点：${item.payload.blocker || '未填写'}` : item.payload.message || (item.payload.outcome ? `检查结果：${item.payload.outcome}` : '已记录本次操作。')}</p>
          {item.correction_of && <p className="quiet">{item.kind === 'feedback_review' ? '关联反馈' : '纠正记录'} {item.correction_of.slice(0, 8)}</p>}<button onClick={() => setCorrection(item.id)}>补充或纠正这条</button></article>)}
        {events.next_cursor && <button onClick={() => void loadMore(`/sessions/${sessionId}/history`, events, setEvents)}>更多学习事件</button>}
        {sessionId && <form onSubmit={event => { event.preventDefault(); void feedback(); }}>
          <label htmlFor="learning-note">{correction ? '对所选记录的纠正说明' : '给未来自己的学习说明'}</label>
          <textarea id="learning-note" maxLength={2000} value={message} onChange={event => setMessage(event.target.value)} />
          <button disabled={busy || !message.trim()}>保存说明</button>{correction && <button type="button" onClick={() => setCorrection('')}>取消关联</button>}
        </form>}
      </details>}
      {status && <p role="status">{status}</p>}
    </div>
  </section>;
}
