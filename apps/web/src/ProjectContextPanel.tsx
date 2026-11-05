import { useEffect, useRef, useState } from 'react';
import { api, RequestError } from './api';
import type { ProjectBasis, ProjectDeclaration } from './runtime-types';

type Fields = { goal: string; current_work: string; blocker: string };
type Pending = { key: string; body: Fields & { expected_context_id: string | null } };
const empty: Fields = { goal: '', current_work: '', blocker: '' };
const fieldLabels = { goal: '想完成什么？', current_work: '现在正在做什么？', blocker: '卡在哪里？' };
const editable = (value: Fields | null): Fields => ({ goal: value?.goal ?? '', current_work: value?.current_work ?? '', blocker: value?.blocker ?? '' });
function readPending(sessionId: string): Pending | null {
  try { return JSON.parse(sessionStorage.getItem(`labguide.project-pending:${sessionId}`) ?? 'null'); }
  catch { return null; }
}

export default function ProjectContextPanel({ sessionId, basis, disabled, onSaved, onBlocked }: {
  sessionId: string; basis: ProjectBasis | null; disabled: boolean;
  onSaved: () => Promise<void>; onBlocked: (value: boolean) => void;
}) {
  const pending = useRef(readPending(sessionId));
  const [fields, setFields] = useState<Fields>(editable(pending.current?.body ?? null));
  const [base, setBase] = useState<ProjectDeclaration | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const dirty = (Object.keys(empty) as (keyof Fields)[]).some(key => fields[key] !== (base?.[key] ?? ''));
  const savedId = basis?.declaration?.id ?? null;
  const stale = savedId !== (base?.id ?? null);
  const hasPending = pending.current !== null;
  useEffect(() => {
    if (!dirty && !pending.current && basis) { setBase(basis.declaration); setFields(editable(basis.declaration)); }
  }, [savedId]);
  useEffect(() => { onBlocked(dirty || busy || hasPending || stale); }, [dirty, busy, hasPending, stale, onBlocked]);
  function compareSaved() {
    if (!basis) return;
    setBase(basis.declaration); setFields(editable(basis.declaration)); setMessage('已载入服务器保存的项目说明。');
  }
  async function save() {
    if (busy || !basis) return;
    const intent = pending.current ?? { key: crypto.randomUUID(), body: { ...editable(fields), expected_context_id: base?.id ?? null } };
    pending.current = intent; setBusy(true); setMessage('');
    try { sessionStorage.setItem(`labguide.project-pending:${sessionId}`, JSON.stringify(intent)); } catch { /* 数据库仍提供幂等保护。 */ }
    try {
      const saved = await api<ProjectDeclaration>(`/sessions/${sessionId}/project-context`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': intent.key }, body: JSON.stringify(intent.body),
      });
      pending.current = null;
      try { sessionStorage.removeItem(`labguide.project-pending:${sessionId}`); } catch { /* 不阻止显示已确认结果。 */ }
      setBase(saved); setFields(editable(saved)); setMessage('项目说明已保存，下次提问会使用这份说明。');
      await onSaved();
    } catch (error) {
      if (error instanceof RequestError && [401,403,404,409,422].includes(error.status) && error.code !== 'request_in_progress') {
        pending.current = null;
        try { sessionStorage.removeItem(`labguide.project-pending:${sessionId}`); } catch { /* 不阻止错误反馈。 */ }
        setMessage(error.code === 'project_context_conflict' ? '别处保存了新说明。请先对照服务器版本，再决定如何修改；你的输入仍在。' : '说明未保存，请检查内容或重新连接。');
        await onSaved().catch(() => undefined);
      } else setMessage('保存结果尚未确认；请重试同一次保存。');
    } finally { setBusy(false); }
  }
  return <div className="project-context">
    <p className="quiet">AI 将依据：{basis ? `题目 v${basis.task.version} · 第 ${basis.workspace.sequence} 版已保存代码` : '正在读取项目依据…'}{basis?.declaration ? ' · 已保存项目说明' : ' · 尚未补充项目说明'}</p>
    <details open={hasPending || undefined}><summary>补充项目说明（可选）{dirty ? ' · 未保存' : ''}</summary>
      <p className="quiet">告诉 AI 你的目标和卡点。说明会随这次练习保存；不要填写个人信息或密钥。留空也能提问。</p>
      <form onSubmit={event => { event.preventDefault(); void save(); }}>
        {(Object.keys(empty) as (keyof Fields)[]).map(key => <label key={key} htmlFor={`project-${key}`}>{fieldLabels[key]}
          <textarea id={`project-${key}`} rows={2} maxLength={800} value={fields[key]} disabled={busy || hasPending || disabled}
            onChange={event => setFields({ ...fields, [key]: event.target.value })} /></label>)}
        <button disabled={busy || disabled || !basis || (!dirty && !hasPending)}>{busy ? '保存中…' : hasPending ? '重试同一次保存说明' : '保存项目说明'}</button>
        {stale && !hasPending && <details><summary>服务器保存的说明已更新，点此对照</summary><p>目标：{basis?.declaration?.goal || '未填写'}</p><p>当前工作：{basis?.declaration?.current_work || '未填写'}</p><p>卡点：{basis?.declaration?.blocker || '未填写'}</p><button type="button" disabled={busy} onClick={compareSaved}>载入此版本（替换上方输入）</button></details>}
      </form>
      {message && <p role="status">{message}</p>}
    </details>
    {basis && <details><summary>查看 AI 能看到的项目范围</summary><p>题目：{basis.task.title} · {basis.task.language} / {basis.task.entrypoint}</p>
      <p>包括题目要求、已保存代码、当前代码的公开运行结果、相关课程章节、近期提示和学习说明。未保存的编辑不会发送。</p>
      <p>项目说明属于你的自述；AI 会与题目和运行证据对照。它看不到你电脑上的其他文件、完整外部仓库、私有验收用例或参考答案。</p></details>}
  </div>;
}
