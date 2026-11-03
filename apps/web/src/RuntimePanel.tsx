import { useState } from 'react';
import type { LearningSession } from './api';
import { useLearningActions } from './useLearningActions';
import type { ExecutionRun } from './runtime-types';
import HintFeedback from './HintFeedback';

const labels: Record<string, string> = {
  queued: '排队中', running: '执行中', waiting_tool: '等待运行证据', finished: '已完成', failed: '服务未完成', cancelled: '已取消',
  passed: '检查通过', compile_error: '编译错误', runtime_error: '程序运行错误', test_failed: '有用例未通过',
  time_limit_exceeded: '超过时间限制', output_limit_exceeded: '输出超过限制', infrastructure_error: '执行服务未给出结论',
  memory_limit_exceeded: '超过内存限制',
  code_review_required: '当前代码不在已审核执行清单中', model_budget_exhausted: '今日模型请求上限已到',
  hint_invalid_format: '模型回答格式未通过检查', hint_invalid_citation: '模型引用未通过检查',
  model_rate_limited: 'NVIDIA 暂时限流', model_timeout: '模型请求超时，未自动重试',
  model_not_approved_free: '该模型尚未核对免费端点，已停止调用',
  workspace_changed: '代码已更新，这个回合未继续运行旧版本；请针对新版本重新提问',
  turn_tool_budget_exhausted: '本回合工具次数已达上限，未继续追加请求',
  hint_boundary_exceeded: '提示超出允许范围，未向你展示', hint_unverified_completion: '模型声称通过但缺少验收证据，已拦截',
};

function RunResult({ run, currentId, cancel }: { run: ExecutionRun; currentId: string; cancel: () => void }) {
  const current = run.workspace_version_id === currentId;
  return <article className="result-card">
    <div className="result-heading"><strong>{run.kind === 'verification' ? '独立验收' : '公开运行'} · {current ? '当前已保存版本' : '历史版本'}</strong>
      <span>{labels[run.outcome ?? run.status] ?? run.outcome}</span></div>
    <p className="quiet">指纹 {run.code_sha256.slice(0, 12)} · {new Date(run.created_at).toLocaleTimeString('zh-CN')}</p>
    {['queued', 'running'].includes(run.status) && <button onClick={cancel}>取消这次运行</button>}
    {run.error_code && <p role="status">{labels[run.error_code] ?? `本次没有得到程序结论（${run.error_code}）。`}</p>}
    {run.result?.summary && <p>{run.result.summary}</p>}
    {run.result?.compile?.stderr && <details><summary>编译器输出</summary><pre className="prose-text">{run.result.compile.stderr}</pre></details>}
    {run.result?.tests?.map(test => <details key={test.name} className="test-row">
      <summary>{test.passed ? '✓' : '○'} {test.name} · {test.passed ? '通过' : '未通过'} · 退出码 {test.exit_code}</summary>
      <p>期望输出</p><pre className="prose-text">{JSON.stringify(test.expected_stdout)}</pre>
      <p>实际输出{test.output_truncated ? '（已截断）' : ''}</p><pre className="prose-text">{test.stdout || '（空）'}</pre>
      {test.stderr && <pre className="prose-text">{test.stderr}</pre>}
    </details>)}
    {run.outcome === 'passed' && run.kind === 'public' && <p>这些公开用例通过了；仍需独立验收当前版本。</p>}
  </article>;
}

export default function RuntimePanel({ session, dirty, blocked, onLoadSample }: {
  session: LearningSession | null; dirty: boolean; blocked: boolean; onLoadSample: (code: string) => void;
}) {
  const learning = useLearningActions(session?.id);
  const [question, setQuestion] = useState('请结合当前代码和运行结果，给我一个概念提示。');
  const [level, setLevel] = useState('conceptual');
  const [sample, setSample] = useState('');
  const bound = Boolean(session && learning.capabilities?.workspace_version_id === session.workspace.id);
  const approved = (bound && learning.capabilities?.current_code_approved) || learning.capabilities?.reviewed_samples.some(item => item.sha256 === session?.workspace.code_sha256);
  const ready = Boolean(session && !dirty && !blocked && !learning.busy && !learning.hasPending);
  const verified = (bound && learning.capabilities?.verification_passed) || learning.runs.some(run => run.kind === 'verification' && run.status === 'finished' && run.outcome === 'passed' && run.workspace_version_id === session?.workspace.id);
  const activeHint = learning.hints.some(hint => ['queued', 'running', 'waiting_tool'].includes(hint.status));
  return <section className="runtime" aria-labelledby="runtime-title">
    <div className="runtime-heading"><div><p className="eyebrow">观察 · 解释 · 复验</p><h2 id="runtime-title">让下一次修改有证据</h2></div>
      <span className="completion" role="status">{dirty ? '有未保存修改' : verified ? '当前版本已通过独立验收' : '当前版本尚未完成验收'}</span></div>
    <p className="quiet">{learning.capabilities?.notice}</p>
    <div className="sample-picker"><label htmlFor="reviewed-sample">已审核演示</label>
      <select id="reviewed-sample" value={sample} onChange={event => setSample(event.target.value)}>
        <option value="">选择一个示例</option>{learning.capabilities?.reviewed_samples.map(item => <option key={item.sha256} value={item.sha256}>{item.title}</option>)}</select>
      <button disabled={!session || blocked || !sample} onClick={() => {
        const selected = learning.capabilities?.reviewed_samples.find(item => item.sha256 === sample);
        if (selected) onLoadSample(selected.code);
      }}>载入编辑区</button><span className="quiet">载入后先保存，再运行。</span></div>
    {learning.error && <p className="notice error" role="alert">{learning.error}</p>}
    {learning.hasPending && <button disabled={learning.busy} onClick={() => void learning.submit('', {})}>重试上一次操作</button>}
    <div className="runtime-grid">
      <div><div className="action-group"><button className="primary" disabled={!ready || !approved} onClick={() => void learning.submit(`/sessions/${session!.id}/runs`, { workspace_version_id: session!.workspace.id })}>运行公开测试</button>
        <button disabled={!ready || !approved} onClick={() => void learning.submit(`/sessions/${session!.id}/verify`, { workspace_version_id: session!.workspace.id })}>独立验收</button></div>
        {!approved && session && <p className="quiet">这份代码可以保存和获得提示，但执行前需要维护者审阅；可先选用上方审核示例。</p>}
        {!approved && session && <p className="quiet">交给维护者的代码版本编号：<code>{session.workspace.id}</code></p>}
        {!learning.runs.length && <p className="empty">运行后，编译器信息和每个公开用例的实际结果会显示在这里。</p>}
        {session && learning.runs.slice(0, 4).map(run => <RunResult key={run.id} run={run} currentId={session.workspace.id}
          cancel={() => void learning.submit(`/runs/${run.id}/cancellation`, {})} />)}
      </div>
      <div className="hint-column"><label htmlFor="hint-question">你希望理解什么？</label>
        <textarea id="hint-question" value={question} maxLength={2000} onChange={event => setQuestion(event.target.value)} />
        <div className="action-group"><select aria-label="提示层级" value={level} onChange={event => setLevel(event.target.value)}>
          <option value="conceptual">概念提示</option><option value="location">问题位置</option><option value="guided_next_step">局部下一步</option></select>
          <button disabled={!ready || !learning.model?.configured || activeHint || !question.trim()} onClick={() => void learning.submit(`/sessions/${session!.id}/agent-turns`, {
            workspace_version_id: session!.workspace.id, message: question, hint_level: level,
          })}>获取 NVIDIA 提示</button></div>
        <p className="quiet">{learning.model?.model ?? '读取模型配置…'} · 今日请求 {learning.model?.daily_used ?? '—'} / {learning.model?.daily_limit ?? '—'}</p>
        {!learning.hints.length && <p className="empty">提示会引用实际课程章节；没有证据时会说明不确定。</p>}
        {learning.hints.slice(0, 4).map(hint => <article className="result-card" key={hint.id}>
          <div className="result-heading"><strong>{hint.workspace_version_id === session?.workspace.id ? '当前版本' : '历史版本'}的提示</strong><span>{labels[hint.status] ?? hint.status}</span></div>
          {hint.error_code && <p>{labels[hint.error_code] ?? `提示未完成（${hint.error_code}），没有生成成功结论。`}</p>}
          {hint.result && <><p>{hint.result.message}</p>{hint.result.hypothesis && <p className="quiet">这是待你结合代码验证的诊断思路。</p>}
            {hint.result.sources.map(source => <details key={source.id}><summary>{source.source_id} · {source.section} · v{source.version}</summary><pre className="prose-text">{source.content}</pre></details>)}</>}
          <details><summary>查看本回合动作记录</summary><ol>{hint.trace.map((step, index) => <li key={index}>{step.action}{step.name ? ` · ${step.name}` : ''}{step.model ? ` · ${step.model}` : ''}{step.duration_ms ? ` · ${step.duration_ms}ms` : ''}</li>)}</ol></details>
          {session && <HintFeedback sessionId={session.id} hintId={hint.id} />}
        </article>)}
      </div>
    </div>
  </section>;
}
