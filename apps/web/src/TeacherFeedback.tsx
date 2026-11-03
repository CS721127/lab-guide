import { useEffect, useRef, useState } from 'react';
import { api, RequestError } from './api';

type Review = { disposition: string; message: string };
type Item = { id: string; exercise_id: string; exercise_version: string; code_sha256: string; workspace_version_id: string;
  message: string; category: string; hint: { message: string; sources?: { id: string; section: string; content: string }[] } | null;
  review: Review | null };
type Page = { items: Item[]; next_cursor: string | null };
type Observation = { exercise_id: string; exercise_version: string; kind: string; status: string; outcome: string | null; count: number };
const categories: Record<string, string> = { invalid_hint: '没有帮助或重复', wrong_citation: '引用不支持结论', misdiagnosis: '可能误诊' };
const dispositions: Record<string, string> = { confirmed: '确认存在问题', not_reproduced: '尚未复现', needs_information: '需要更多说明' };

function FeedbackItem({ item, onReviewed }: { item: Item; onReviewed: () => Promise<void> }) {
  const [message, setMessage] = useState(''); const [disposition, setDisposition] = useState('needs_information');
  const [busy, setBusy] = useState(false); const [status, setStatus] = useState('');
  const pending = useRef<{ key: string; body: string } | null>(null);
  async function submit() {
    if (busy || !message.trim()) return;
    const intent = pending.current ?? { key: crypto.randomUUID(), body: JSON.stringify({ disposition, message: message.trim() }) };
    pending.current = intent; setBusy(true);
    try {
      await api(`/teacher/feedback/${item.id}/reviews`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': intent.key }, body: intent.body });
      pending.current = null; setMessage(''); setStatus('复核已追加，学生学习记录可见。'); await onReviewed();
    } catch (error) {
      if (error instanceof RequestError && [401, 403, 404, 422].includes(error.status)) pending.current = null;
      setStatus(pending.current ? '未能确认结果，请重试同一次复核。' : '未能保存，请刷新后重试。');
    } finally { setBusy(false); }
  }
  return <article className="history-event"><h4>{categories[item.category] ?? item.category} · {item.exercise_id} v{item.exercise_version}</h4>
    <p>{item.message}</p><p className="quiet">代码指纹 {item.code_sha256.slice(0, 12)} · {item.workspace_version_id}</p>
    <details><summary>关联的原提示与引用</summary><p>{item.hint?.message ?? '该回合没有生成可展示提示。'}</p>
      {item.hint?.sources?.map(source => <details key={source.id}><summary>{source.section}</summary><pre className="prose-text">{source.content}</pre></details>)}</details>
    {item.review && <p>最近复核：{dispositions[item.review.disposition]} · {item.review.message}</p>}
    <form onSubmit={event => { event.preventDefault(); void submit(); }}>
      <label>复核结论<select disabled={busy || Boolean(pending.current)} value={disposition} onChange={event => setDisposition(event.target.value)}>
        {Object.entries(dispositions).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
      <label>给学习者的回复<textarea value={message} readOnly={busy || Boolean(pending.current)} maxLength={2000} onChange={event => setMessage(event.target.value)} /></label>
      <button disabled={busy || !message.trim()}>{pending.current ? '重试同一次复核' : '记录复核与回复'}</button>
    </form>{status && <p role="status">{status}</p>}
  </article>;
}

export default function TeacherFeedback({ active }: { active: boolean }) {
  const [page, setPage] = useState<Page>({ items: [], next_cursor: null }); const [status, setStatus] = useState('');
  const [observations, setObservations] = useState<{ items: Observation[]; scope: string }>({ items: [], scope: '' });
  async function refresh() {
    const [reports, counts] = await Promise.all([api<Page>('/teacher/feedback'), api<{ items: Observation[]; scope: string }>('/teacher/observations')]);
    setPage(reports); setObservations(counts);
  }
  useEffect(() => { if (active) void refresh().catch(() => setStatus('反馈暂时无法读取。')); }, [active]);
  return <div className="panel-body teacher-feedback"><div className="panel-heading"><h3>待复核的提示反馈</h3>
    <button onClick={() => void refresh().catch(() => setStatus('反馈暂时无法读取。'))}>刷新反馈</button></div>
    <p className="quiet">只展示学习者主动提交给课程维护者的质量反馈，普通学习说明不进入此队列。复核保留原提示与版本，不直接改写已发布课程。</p>
    {!page.items.length && <p>目前没有可查看的提示质量反馈。</p>}
    {page.items.map(item => <FeedbackItem key={item.id} item={item} onReviewed={refresh} />)}
    {page.next_cursor && <button onClick={() => void api<Page>(`/teacher/feedback?before=${page.next_cursor}`).then(next => setPage({ items: [...page.items, ...next.items], next_cursor: next.next_cursor })).catch(() => setStatus('无法加载更多反馈。'))}>更多反馈</button>}
    <details><summary>课程执行记录汇总</summary><p className="quiet">{observations.scope}</p>
      {observations.items.map(item => <p key={`${item.exercise_id}-${item.exercise_version}-${item.kind}-${item.status}-${item.outcome}`}>
        {item.exercise_id} v{item.exercise_version} · {item.kind === 'verification' ? '独立验收' : '公开运行'} · {item.outcome ?? item.status}：{item.count} 次
      </p>)}
    </details>
    {status && <p role="status">{status}</p>}
  </div>;
}
