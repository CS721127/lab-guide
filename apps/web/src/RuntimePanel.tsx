import { useEffect, useRef, useState } from 'react';
import type { LearningSession } from './api';
import type { useLearningActions } from './useLearningActions';
import type { ExecutionRun, Hint } from './runtime-types';
import HintFeedback from './HintFeedback';
import ProjectContextPanel from './ProjectContextPanel';
import type { StudyPanel } from './StudySidebar';
import { useQuestionDraft } from './useQuestionDraft';

const labels: Record<string, string> = {
  queued: '排队中', running: '执行中', waiting_tool: '等待运行证据', finished: '已完成', failed: '服务未完成', cancelled: '已取消',
  passed: '检查通过', compile_error: '编译错误', runtime_error: '程序运行错误', test_failed: '有用例未通过',
  time_limit_exceeded: '超过时间限制', output_limit_exceeded: '输出超过限制', infrastructure_error: '执行服务未给出结论',
  memory_limit_exceeded: '超过内存限制',
  code_review_required: '当前代码不在已审核执行清单中', model_budget_exhausted: '今日模型请求上限已到',
  hint_invalid_format: '模型回答格式未通过检查', hint_invalid_citation: '模型引用未通过检查',
  model_rate_limited: '模型服务暂时限流', model_timeout: '模型请求超时，未自动重试',
  model_not_approved_free: '该模型尚未核对免费端点，已停止调用',
  gateway_no_provider_available: '所有允许的服务商暂不可用，代码保存和公开运行仍可继续',
  student_model_budget_exhausted: '你今日的模型请求上限已到，代码运行仍可使用',
  provider_cooling_down: '模型服务正在限流冷却，请稍后重新提问', provider_disabled: '模型凭据已停用，请维护者检查',
  provider_daily_limit: '服务商本地日额度已到', provider_minute_limit: '服务商本地每分钟额度已到，请稍后提问',
  provider_token_limit: '本次输入超出当前服务商的保守 token 额度',
  model_safety_refusal: '模型拒绝处理此请求，未切换服务商重试',
  model_transport_unknown: '网络中断，结果未知，未自动重发',
  workspace_changed: '代码已更新，这个回合未继续运行旧版本；请针对新版本重新提问',
  turn_tool_budget_exhausted: '本回合工具次数已达上限，未继续追加请求',
  hint_boundary_exceeded: '提示超出允许范围，未向你展示', hint_unverified_completion: '模型声称通过但缺少验收证据，已拦截',
};
const caseNames: Record<string, string> = { empty_file: '空文件', unterminated_line: '末尾无换行', terminated_line: '末尾有换行', two_lines: '两行文本', blank_line: '空白行' };

function RunResult({ run, currentId, cancel, onAsk }: {
  run: ExecutionRun;
  currentId: string;
  cancel: () => void;
  onAsk?: (caseName: string) => void;
}) {
  const current = run.workspace_version_id === currentId;
  const tests = run.result?.tests ?? [];
  const passed = tests.filter(test => test.passed).length;
  return <article className="result-card">
    <div className="result-heading"><strong>{run.kind === 'verification' ? '独立验收' : '公开运行'} · {current ? '当前已保存版本' : '历史版本'}</strong>
      <span>{labels[run.outcome ?? run.status] ?? run.outcome}</span></div>
    <details><summary>运行详情 · {new Date(run.created_at).toLocaleTimeString('zh-CN')}</summary><p>代码指纹 {run.code_sha256.slice(0, 12)}</p></details>
    {['queued', 'running'].includes(run.status) && <button onClick={cancel}>取消这次运行</button>}
    {run.error_code && <p role="status">{labels[run.error_code] ?? `本次没有得到程序结论（${run.error_code}）。`}</p>}
    {run.result?.summary && <p>{run.result.summary}</p>}
    {tests.length > 0 && <p className="quiet">{passed} 项通过 · {tests.length - passed} 项未通过</p>}
    {run.result?.compile?.stderr && <details><summary>编译器输出</summary><pre className="prose-text">{run.result.compile.stderr}</pre></details>}
    {run.result?.tests?.map(test => <details key={test.name} className="test-row">
      <summary>{test.passed ? '✓' : '○'} {caseNames[test.name] ?? test.name} · {test.passed ? '通过' : '未通过'}</summary>
      <p>期望输出</p><pre className="prose-text">{JSON.stringify(test.expected_stdout)}</pre>
      <p>实际输出{test.output_truncated ? '（已截断）' : ''}</p><pre className="prose-text">{test.stdout ? JSON.stringify(test.stdout) : '（空，没有标准输出）'}</pre>
      <p className="quiet">两边使用相同的文本表示，\n 表示换行。</p>
      {test.stderr && <pre className="prose-text">{test.stderr}</pre>}
      <p className="quiet">退出码：{test.exit_code}</p>
      {!test.passed && onAsk && <button type="button" onClick={() => onAsk(caseNames[test.name] ?? test.name)}>围绕这个用例提问</button>}
    </details>)}
    {run.outcome === 'passed' && run.kind === 'public' && <p>这些公开用例通过了；仍需独立验收当前版本。</p>}
  </article>;
}

function HintResult({ hint, sessionId, currentId, currentContextId }: { hint: Hint; sessionId: string; currentId: string; currentContextId: string | null }) {
  const basis = hint.trace.find(step => step.action === 'project_context')?.basis;
  const modelSteps = hint.trace.filter(step => step.action === 'model');
  return <div className="conversation-turn"><div className="user-message"><span className="visually-hidden">你的问题：</span>{hint.message}</div><article className="assistant-message">
    <div className="assistant-avatar" aria-hidden="true">L</div><div className="assistant-content">
    <div className="result-heading"><strong>{hint.workspace_version_id === currentId ? '当前版本' : '历史版本'}的提示</strong><span>{labels[hint.status] ?? hint.status}</span></div>
    {hint.error_code && <p>{labels[hint.error_code] ?? `提示未完成（${hint.error_code}），没有生成成功结论。`}</p>}
    {(hint.project_context?.id ?? null) !== currentContextId && <p className="quiet">项目说明后来已更新；这条提示保留原说明，具体内容见下方“项目依据”。</p>}
    {modelSteps.length > 0 && <p className="quiet">实际模型：{[...new Set(modelSteps.map(step => `${step.provider ?? 'nvidia'} / ${step.model}`))].join('；')}</p>}
    {hint.result && <><p>{hint.result.message}</p>{hint.result.hypothesis && <p className="quiet">这是待你结合代码验证的诊断思路。</p>}
      {hint.result.sources.map(source => <details key={source.id}><summary>参考：{source.section} · v{source.version}</summary><pre className="prose-text">{source.content}</pre></details>)}</>}
    <details><summary>本次提示使用的项目依据</summary>
      <p>{basis ? `题目 v${basis.task.version} · 第 ${basis.workspace.sequence} 版代码 · 指纹 ${basis.workspace.code_sha256.slice(0,12)}` : '这条历史提示未记录完整项目依据摘要。'}</p>
      <p>目标：{hint.project_context?.goal || '未填写'}</p><p>当前工作：{hint.project_context?.current_work || '未填写'}</p><p>卡点：{hint.project_context?.blocker || '未填写'}</p>
      <p className="quiet">这里保留提问时的说明，之后的修改不会覆盖它。</p></details>
    <details><summary>查看本回合动作记录</summary><ol>{hint.trace.map((step, index) => <li key={index}>{step.action}{step.name ? ` · ${step.name}` : ''}{step.model ? ` · ${step.model}` : ''}{step.duration_ms ? ` · ${step.duration_ms}ms` : ''}
      {step.routing?.map((route,number) => <p key={number} className="quiet">{route.provider}：{route.reason === 'completed' ? '返回结果' : route.reason === 'legacy_replay' ? '恢复旧请求结果，未重新调用' : labels[route.reason] ?? route.reason}</p>)}</li>)}</ol></details>
    <HintFeedback sessionId={sessionId} hintId={hint.id} />
    </div></article></div>;
}

export default function RuntimePanel({ session, dirty, blocked, learning, panel, onStart, onOpenChat, onOpenCode, onOpenTests }: {
  session: LearningSession | null; dirty: boolean; blocked: boolean; learning: ReturnType<typeof useLearningActions>;
  panel: StudyPanel; onStart: () => void; onOpenChat: () => void; onOpenCode: () => void; onOpenTests: () => void;
}) {
  const [question, setQuestion] = useQuestionDraft(session?.id);
  const [level, setLevel] = useState('conceptual');
  const [contextBlocked, setContextBlocked] = useState(false);
  const [consentPool, setConsentPool] = useState('');
  const [draftNotice, setDraftNotice] = useState('');
  const questionInput = useRef<HTMLTextAreaElement>(null);
  const focusAfterNavigation = useRef(false);
  useEffect(() => {
    if (panel === 'chat' && focusAfterNavigation.current) {
      focusAfterNavigation.current = false;
      questionInput.current?.focus();
    }
  }, [panel]);
  const poolSignature = learning.model?.allowed_providers.join(',') ?? '';
  const consented = Boolean(poolSignature && consentPool === poolSignature);
  const bound = Boolean(session && learning.capabilities?.workspace_version_id === session.workspace.id);
  const approved = (bound && learning.capabilities?.current_code_approved) || learning.capabilities?.reviewed_samples.some(item => item.sha256 === session?.workspace.code_sha256);
  const ready = Boolean(session && !dirty && !blocked && !learning.busy && !learning.loading && !learning.hasPending);
  const verified = (bound && learning.capabilities?.verification_passed) || learning.runs.some(run => run.kind === 'verification' && run.status === 'finished' && run.outcome === 'passed' && run.workspace_version_id === session?.workspace.id);
  const activeHint = learning.hints.some(hint => ['queued', 'running', 'waiting_tool'].includes(hint.status));
  const currentRuns = learning.runs.filter(run => run.workspace_version_id === session?.workspace.id);
  const latestPublicRun = currentRuns.find(run => run.kind === 'public');
  const publicRunning = currentRuns.some(run => run.kind === 'public' && ['queued','running'].includes(run.status));
  const verificationRunning = currentRuns.some(run => run.kind === 'verification' && ['queued','running'].includes(run.status));
  const featuredRuns = [...learning.runs.filter(run => ['queued','running'].includes(run.status)), latestPublicRun, currentRuns.find(run => run.kind === 'verification')]
    .filter((run): run is ExecutionRun => Boolean(run)).filter((run, index, all) => all.findIndex(item => item.id === run.id) === index);
  const otherRuns = learning.runs.filter(run => !featuredRuns.some(item => item.id === run.id));
  const budgetReached = Boolean(learning.model && (learning.model.daily_used >= learning.model.daily_limit || learning.model.personal_used >= learning.model.personal_limit));
  let sendReason = '';
  if (!session) sendReason = '先开始这道练习，AI 才能关联你的代码与进度。';
  else if (blocked || learning.busy) sendReason = '正在确认操作，请稍候。';
  else if (dirty) sendReason = '代码有未保存修改，请先到代码工作区保存。';
  else if (learning.hasPending) sendReason = '上次操作结果待确认，请先重试同一次操作。';
  else if (learning.loading || !learning.projectContext || learning.projectContext.workspace.id !== session.workspace.id) sendReason = '正在同步当前代码版本与项目依据…';
  else if (contextBlocked) sendReason = '请先保存或核对项目说明。';
  else if (activeHint) sendReason = 'AI 正在处理上一个问题，你可以先写下一问。';
  else if (!learning.model?.configured) sendReason = '暂无已配置的合格模型；代码编辑和运行仍可使用。';
  else if (budgetReached) sendReason = '今日模型额度已到，仍可编辑代码和运行测试。';
  else if (!consented) sendReason = '发送前，请核对下方模型池与数据使用范围。';
  const canSend = ready && !sendReason && Boolean(question.trim());
  function askAboutCase(caseName: string) {
    const context = `我想了解「${caseName}」公开用例失败的原因。`;
    const draft = question.trim() ? `${question}\n\n${context}` : `${context}我应该先检查哪里？`;
    if (question.includes(context)) {
      setDraftNotice('这条用例已在你的问题草稿中。');
    } else if (draft.length > 2000) {
      setDraftNotice('草稿已接近 2000 字。原文已保留，你可以删减后加入用例。');
    } else {
      setQuestion(draft);
      setDraftNotice('已把公开用例加入问题草稿，请检查后发送。');
    }
    focusAfterNavigation.current = true;
    onOpenChat();
  }
  async function sendQuestion() {
    if (!canSend || !session) return;
    const accepted = await learning.submit(`/sessions/${session.id}/agent-turns`, {
      workspace_version_id: session.workspace.id, message: question, hint_level: level,
      expected_project_context_id: learning.projectContext?.declaration?.id ?? null,
      allowed_providers: learning.model?.allowed_providers,
    });
    if (accepted) {
      setQuestion('');
      setDraftNotice('');
    }
  }
  return <section className="runtime" hidden={panel !== 'chat' && panel !== 'tests'} aria-label="辅导与执行">
    {learning.error && <p className="notice error" role="alert">{learning.error}</p>}
    {learning.hasPending && <button disabled={learning.busy} onClick={() => void learning.submit('', {})}>重试上一次操作</button>}
    <div className="execution-view" hidden={panel !== 'tests'}>
      <div className="view-heading"><h2>运行结果</h2><span className="completion" role="status">{dirty ? '有未保存修改' : learning.loading ? '正在读取结果…' : verified ? '当前版本已验收' : '当前版本尚未验收'}</span></div>
      <div><h3>测试与验收</h3><div className="action-group"><button className="primary" disabled={!ready || !approved || publicRunning} onClick={() => void learning.submit(`/sessions/${session!.id}/runs`, { workspace_version_id: session!.workspace.id })}>{publicRunning ? '公开测试执行中…' : '运行公开测试'}</button>
        <button disabled={!ready || !approved || verificationRunning} onClick={() => void learning.submit(`/sessions/${session!.id}/verify`, { workspace_version_id: session!.workspace.id })}>{verificationRunning ? '独立验收执行中…' : '独立验收'}</button></div>
        <p className="quiet">公开用例通过后，再独立验收。每次结果只属于实际检查的代码版本。</p>
        {dirty && <p className="quiet">编辑区有修改，请先点击“保存代码”。</p>}
        {!approved && session && !dirty && <p className="quiet">这份代码需要维护者审阅后才能运行；可先用“载入演示错误”体验。</p>}
        {!approved && session && <details><summary>查看待审代码编号与执行说明</summary><p>{learning.capabilities?.notice}</p><code>{session.workspace.id}</code></details>}
        {!featuredRuns.length && <p className="empty">{learning.loading ? '正在读取运行记录…' : '当前保存版本还没有运行结果。'}</p>}
        {session && featuredRuns.map(run => <RunResult key={run.id} run={run} currentId={session.workspace.id}
          cancel={() => void learning.submit(`/runs/${run.id}/cancellation`, {})}
          onAsk={ready && run.id === latestPublicRun?.id && run.status === 'finished' ? askAboutCase : undefined} />)}
        {session && otherRuns.length > 0 && <details className="older-results"><summary>其他运行记录（{otherRuns.length}）</summary>{otherRuns.map(run => <RunResult key={run.id} run={run} currentId={session.workspace.id} cancel={() => void learning.submit(`/runs/${run.id}/cancellation`, {})} />)}</details>}
      </div>
    </div>
    <div className="chat-view" hidden={panel !== 'chat'}>
      {learning.hints.length > 0 && <div className="chat-tools"><span>最近的辅导对话</span><a href="#question-composer">继续提问 ↓</a></div>}
      <div className="conversation-feed" id="hint-results">
        {learning.loading ? <p className="empty" role="status">正在恢复辅导对话…</p> : !learning.hints.length && <div className="chat-welcome"><span className="welcome-mark" aria-hidden="true">L</span><h2>一起弄清楚，下一步怎么做。</h2><p>我会结合题目、已保存的代码与运行证据，给你逐步提示。</p>
          {!session ? <button className="primary" disabled={blocked} onClick={onStart}>开始这道练习</button> : !question.trim() && <div className="suggestions">{['先帮我理解这道题的要求','根据运行结果，我应该先检查哪里？','请给一个局部下一步，不给完整答案'].map(text => <button key={text} onClick={() => { setQuestion(text); questionInput.current?.focus(); }}>{text}</button>)}</div>}
          <p><button className="text-button" onClick={onOpenCode}>打开代码工作区 →</button></p>
        </div>}
        {session && [...learning.hints].reverse().map(hint => <HintResult key={hint.id} hint={hint} sessionId={session.id} currentId={session.workspace.id} currentContextId={learning.projectContext?.declaration?.id ?? null} />)}
        {learning.hints.length >= 20 && <p className="quiet">此处展示最近20个回合。更多原始记录可在学习记录中导出。</p>}
      </div>
      <div className="composer-area">
        {session && <ProjectContextPanel key={session.id} sessionId={session.id} basis={learning.projectContext} disabled={blocked || learning.busy || learning.hasPending} onSaved={learning.refresh} onBlocked={setContextBlocked} />}
        <form id="question-composer" tabIndex={-1} className="question-composer" onSubmit={event => { event.preventDefault(); void sendQuestion(); }}>
          <label className="visually-hidden" htmlFor="hint-question">向 LabGuide 提问</label>
          <textarea ref={questionInput} id="hint-question" placeholder="描述你卡住的地方，或问我下一步该检查什么…" value={question} maxLength={2000} disabled={!session || learning.busy}
            onChange={event => { setQuestion(event.target.value); setDraftNotice(''); }} onKeyDown={event => { if ((event.ctrlKey || event.metaKey) && event.key === 'Enter' && !event.nativeEvent.isComposing) { event.preventDefault(); void sendQuestion(); } }} />
          <div className="composer-toolbar"><select aria-label="提示层级" value={level} onChange={event => setLevel(event.target.value)}><option value="conceptual">概念提示</option><option value="location">问题位置</option><option value="guided_next_step">局部下一步</option></select>
            <button type="button" className="text-button" onClick={dirty ? onOpenCode : onOpenTests}>{dirty ? '去保存' : '查看运行'}</button>
            <button className="send-button" aria-label="发送问题" disabled={!canSend}>↑</button></div>
        </form>
        {draftNotice && <p className="composer-status" role="status">{draftNotice}</p>}
        <p className="composer-status" role="status">{sendReason || 'Enter 换行 · Ctrl / ⌘ + Enter 发送 · AI 提示仍需你结合代码验证。'}</p>
        {session && <label className="model-consent"><input type="checkbox" checked={consented} onChange={event => setConsentPool(event.target.checked ? poolSignature : '')} />
          同意把已保存代码、问题与必要资料发送至 {poolSignature || '暂无可用模型'}；NVIDIA也可能处理检索嵌入。</label>}
        <details><summary>模型用量与服务状态</summary><p className="quiet">{learning.model?.model ?? '读取模型配置…'} · 项目今日请求 {learning.model?.daily_used ?? '—'} / {learning.model?.daily_limit ?? '—'} · 个人 {learning.model?.personal_used ?? '—'} / {learning.model?.personal_limit ?? '—'}</p>
          <p className="quiet">{learning.model?.notice}</p>{learning.model?.providers.map(provider => <p key={provider.id}>{provider.id} / {provider.model}：{({ ready:'可参与调度',not_configured:'未配置密钥',free_tier_unconfirmed:'等待免费账户确认',quality_pending:'等待质量评审',cooling_down:'限流冷却中',model_authentication_failed:'凭据无效，已停用',model_access_denied:'访问被拒绝，已停用' } as Record<string,string>)[provider.state] ?? provider.state} · 今日 {provider.daily_used}/{provider.local_rpd}（项目保守上限）</p>)}</details>
      </div>
    </div>
  </section>;
}
