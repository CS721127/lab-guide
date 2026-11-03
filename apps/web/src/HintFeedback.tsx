import { useRef, useState } from 'react';
import { api, RequestError } from './api';

export default function HintFeedback({ sessionId, hintId }: { sessionId: string; hintId: string }) {
  const [category, setCategory] = useState('invalid_hint');
  const [message, setMessage] = useState(''); const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const pending = useRef<{ key: string; body: string } | null>(null);
  async function send() {
    if (busy || !message.trim()) return;
    const intent = pending.current ?? { key: crypto.randomUUID(), body: JSON.stringify({ category, message: message.trim(), hint_id: hintId }) };
    pending.current = intent; setBusy(true); setStatus('');
    try {
      await api(`/sessions/${sessionId}/feedback`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': intent.key }, body: intent.body });
      pending.current = null; setMessage(''); setStatus('已提交给课程维护者，原提示和代码版本均保留。可在学习记录查看复核回复。');
    } catch (error) {
      if (error instanceof RequestError && [401, 403, 404, 422].includes(error.status)) pending.current = null;
      setStatus(pending.current ? '尚未确认提交结果，请重试同一次反馈。' : '未能提交，请刷新账户和提示后重试。');
    } finally { setBusy(false); }
  }
  return <details className="hint-feedback"><summary>这条提示需要改进</summary>
    <p className="quiet">提交的说明会提供给这门课程的维护者；请勿填写个人身份或其他敏感信息。</p>
    <form onSubmit={event => { event.preventDefault(); void send(); }}>
      <label>反馈类型<select value={category} disabled={busy || Boolean(pending.current)} onChange={event => setCategory(event.target.value)}>
        <option value="invalid_hint">没有帮助或重复</option><option value="wrong_citation">引用不支持结论</option><option value="misdiagnosis">可能误诊</option>
      </select></label>
      <label>具体问题<textarea value={message} maxLength={2000} readOnly={busy || Boolean(pending.current)} onChange={event => setMessage(event.target.value)} /></label>
      <button disabled={busy || !message.trim()}>{pending.current ? '重试同一次反馈' : '提交给课程维护者'}</button>
    </form>{status && <p role="status">{status}</p>}
  </details>;
}
