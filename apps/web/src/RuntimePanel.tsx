import { useState } from 'react';
import type { LearningSession } from './api';
import type { useLearningActions } from './useLearningActions';
import type { ExecutionRun, Hint } from './runtime-types';
import HintFeedback from './HintFeedback';
import ProjectContextPanel from './ProjectContextPanel';

const labels: Record<string, string> = {
  queued: '排队中', running: '执行中', waiting_tool: '等待运行证据', finished: '已完成', failed: '服务未完成', cancelled: '已取消',
  passed: '检查通过', compile_error: '编译错误', runtime_error: '程序运行错误', test_failed: '有用例未通过',
  time_limit_exceeded: '超过时间限制', output_limit_exceeded: '输出超过限制', infrastructure_error: '执行服务未给出结论',
  memory_limit_exceeded: '超过内存限制',
  code_review_required: '当前代码不在已审核执行清单中', model_budget_exhausted: '今日模型请求上限已到',
  hint_invalid_format: '模型回答格式未通过检查', hint_invalid_citation: '模型引用未通过检查',
  model_rate_limited: 'NVIDIA 暂时限流', model_timeout: '模型请求超时，未自动重试',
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

function RunResult({ run, currentId, cancel }: { run: ExecutionRun; currentId: string; cancel: () => void }) {
  const current = run.workspace_version_id === currentId;
  return <article className="result-card">
    <div className="result-heading"><strong>{run.kind === 'verification' ? '独立验收' : '公开运行'} · {current ? '当前已保存版本' : '历史版本'}</strong>
      <span>{labels[run.outcome ?? run.status] ?? run.outcome}</span></div>
    <details><summary>运行详情 · {new Date(run.created_at).toLocaleTimeString('zh-CN')}</summary><p>代码指纹 {run.code_sha256.slice(0, 12)}</p></details>
    {['queued', 'running'].includes(run.status) && <button onClick={cancel}>取消这次运行</button>}
    {run.error_code && <p role="status">{labels[run.error_code] ?? `本次没有得到程序结论（${run.error_code}）。`}</p>}
    {run.result?.summary && <p>{run.result.summary}</p>}
    {run.result?.compile?.stderr && <details><summary>编译器输出</summary><pre className="prose-text">{run.result.compile.stderr}</pre></details>}
    {run.result?.tests?.map(test => <details key={test.name} className="test-row">
      <summary>{test.passed ? '✓' : '○'} {caseNames[test.name] ?? test.name} · {test.passed ? '通过' : '未通过'}</summary>
      <p>期望输出</p><pre className="prose-text">{JSON.stringify(test.expected_stdout)}</pre>
      <p>实际输出{test.output_truncated ? '（已截断）' : ''}</p><pre className="prose-text">{test.stdout ? JSON.stringify(test.stdout) : '（空，没有标准输出）'}</pre>
      <p className="quiet">两边使用相同的文本表示，\n 表示换行。</p>
      {test.stderr && <pre className="prose-text">{test.stderr}</pre>}
      <p className="quiet">退出码：{test.exit_code}</p>
    </details>)}
    {run.outcome === 'passed' && run.kind === 'public' && <p>这些公开用例通过了；仍需独立验收当前版本。</p>}
  </article>;
}

function HintResult({ hint, sessionId, currentId, currentContextId }: { hint: Hint; sessionId: string; currentId: string; currentContextId: string | null }) {
  const basis = hint.trace.find(step => step.action === 'project_context')?.basis;
  const modelSteps = hint.trace.filter(step => step.action === 'model');
  return <article className="result-card">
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
  </article>;
}

export default function RuntimePanel({ session, dirty, blocked, learning }: {
  session: LearningSession | null; dirty: boolean; blocked: boolean; learning: ReturnType<typeof useLearningActions>;
}) {
  const [question, setQuestion] = useState('请结合当前代码和运行结果，给我一个概念提示。');
  const [level, setLevel] = useState('conceptual');
  const [showOtherHints, setShowOtherHints] = useState(false);
  const [contextBlocked, setContextBlocked] = useState(false);
  const [consentPool, setConsentPool] = useState('');
  const poolSignature = learning.model?.allowed_providers.join(',') ?? '';
  const consented = Boolean(poolSignature && consentPool === poolSignature);
  const bound = Boolean(session && learning.capabilities?.workspace_version_id === session.workspace.id);
  const approved = (bound && learning.capabilities?.current_code_approved) || learning.capabilities?.reviewed_samples.some(item => item.sha256 === session?.workspace.code_sha256);
  const ready = Boolean(session && !dirty && !blocked && !learning.busy && !learning.loading && !learning.hasPending);
  const verified = (bound && learning.capabilities?.verification_passed) || learning.runs.some(run => run.kind === 'verification' && run.status === 'finished' && run.outcome === 'passed' && run.workspace_version_id === session?.workspace.id);
  const activeHint = learning.hints.some(hint => ['queued', 'running', 'waiting_tool'].includes(hint.status));
  const currentRuns = learning.runs.filter(run => run.workspace_version_id === session?.workspace.id);
  const featuredRuns = [...learning.runs.filter(run => ['queued','running'].includes(run.status)), currentRuns.find(run => run.kind === 'public'), currentRuns.find(run => run.kind === 'verification')]
    .filter((run): run is ExecutionRun => Boolean(run)).filter((run, index, all) => all.findIndex(item => item.id === run.id) === index);
  const otherRuns = learning.runs.filter(run => !featuredRuns.some(item => item.id === run.id));
  const featuredHint = learning.hints.find(hint => ['queued','running','waiting_tool'].includes(hint.status)) ?? learning.hints.find(hint => hint.workspace_version_id === session?.workspace.id);
  const otherHints = learning.hints.filter(hint => hint.id !== featuredHint?.id);
  return <section className="runtime" aria-labelledby="runtime-title">
    <div className="runtime-heading"><h2 id="runtime-title">运行与提示</h2>
      <span className="completion" role="status">{dirty ? '有未保存修改' : learning.loading ? '正在读取结果…' : verified ? '当前版本已通过独立验收' : '当前版本尚未完成验收'}</span></div>
    <p className="quiet">先运行当前保存的代码，观察失败用例；需要帮助时再提问。</p>
    {learning.error && <p className="notice error" role="alert">{learning.error}</p>}
    {learning.hasPending && <button disabled={learning.busy} onClick={() => void learning.submit('', {})}>重试上一次操作</button>}
    <div className="runtime-grid">
      <div><h3>3. 测试与验收</h3><div className="action-group"><button className="primary" disabled={!ready || !approved} onClick={() => void learning.submit(`/sessions/${session!.id}/runs`, { workspace_version_id: session!.workspace.id })}>运行公开测试</button>
        <button disabled={!ready || !approved} onClick={() => void learning.submit(`/sessions/${session!.id}/verify`, { workspace_version_id: session!.workspace.id })}>独立验收</button></div>
        <p className="quiet">公开用例通过后，再独立验收。每次结果只属于实际检查的代码版本。</p>
        {dirty && <p className="quiet">编辑区有修改，请先点击“保存代码”。</p>}
        {!approved && session && !dirty && <p className="quiet">这份代码需要维护者审阅后才能运行；可先用“载入演示错误”体验。</p>}
        {!approved && session && <details><summary>查看待审代码编号与执行说明</summary><p>{learning.capabilities?.notice}</p><code>{session.workspace.id}</code></details>}
        {!featuredRuns.length && <p className="empty">{learning.loading ? '正在读取运行记录…' : '当前保存版本还没有运行结果。'}</p>}
        {session && featuredRuns.map(run => <RunResult key={run.id} run={run} currentId={session.workspace.id}
          cancel={() => void learning.submit(`/runs/${run.id}/cancellation`, {})} />)}
        {session && otherRuns.length > 0 && <details className="older-results"><summary>其他运行记录（{otherRuns.length}）</summary>{otherRuns.map(run => <RunResult key={run.id} run={run} currentId={session.workspace.id} cancel={() => void learning.submit(`/runs/${run.id}/cancellation`, {})} />)}</details>}
      </div>
      <div className="hint-column"><h3>4. 需要帮助时提问</h3>
        {session && <ProjectContextPanel key={session.id} sessionId={session.id} basis={learning.projectContext} disabled={blocked || learning.busy || learning.hasPending} onSaved={learning.refresh} onBlocked={setContextBlocked} />}
        <label htmlFor="hint-question">你希望理解什么？</label>
        <textarea id="hint-question" value={question} maxLength={2000} onChange={event => setQuestion(event.target.value)} />
        <label className="model-consent"><input type="checkbox" checked={consented} onChange={event => setConsentPool(event.target.checked ? poolSignature : '')} />
          我同意将已保存代码、问题和必要课程片段发送至当前模型池（{poolSignature || '暂无可用服务商'}）；NVIDIA也可能处理检索嵌入。</label>
        <div className="action-group"><select aria-label="提示层级" value={level} onChange={event => setLevel(event.target.value)}>
          <option value="conceptual">概念提示</option><option value="location">问题位置</option><option value="guided_next_step">局部下一步</option></select>
          <button disabled={!ready || contextBlocked || !consented || !learning.projectContext || learning.projectContext.workspace.id !== session?.workspace.id || !learning.model?.configured || activeHint || !question.trim()} onClick={() => void learning.submit(`/sessions/${session!.id}/agent-turns`, {
            workspace_version_id: session!.workspace.id, message: question, hint_level: level,
            expected_project_context_id: learning.projectContext?.declaration?.id ?? null,
            allowed_providers: learning.model?.allowed_providers,
          })}>获取 AI 提示</button></div>
        {contextBlocked && <p className="quiet">请先保存或核对项目说明，再提问。</p>}
        <details><summary>模型用量与服务状态</summary><p className="quiet">{learning.model?.model ?? '读取模型配置…'} · 项目今日请求 {learning.model?.daily_used ?? '—'} / {learning.model?.daily_limit ?? '—'} · 个人 {learning.model?.personal_used ?? '—'} / {learning.model?.personal_limit ?? '—'}</p>
          <p className="quiet">{learning.model?.notice}</p>{learning.model?.providers.map(provider => <p key={provider.id}>{provider.id} / {provider.model}：{({ ready:'可参与调度',not_configured:'未配置密钥',free_tier_unconfirmed:'等待免费账户确认',quality_pending:'等待质量评审',cooling_down:'限流冷却中',model_authentication_failed:'凭据无效，已停用',model_access_denied:'访问被拒绝，已停用' } as Record<string,string>)[provider.state] ?? provider.state} · 今日 {provider.daily_used}/{provider.local_rpd}（项目保守上限）</p>)}</details>
        {!featuredHint && <p className="empty">{learning.loading ? '正在读取提示记录…' : '当前版本还没有提示。已有历史提示可在下方展开。'}</p>}
        <div id="hint-results">{session && [...(featuredHint ? [featuredHint] : []), ...otherHints].map(hint => <div key={hint.id} hidden={hint.id !== featuredHint?.id && !showOtherHints}>
          <HintResult hint={hint} sessionId={session.id} currentId={session.workspace.id} currentContextId={learning.projectContext?.declaration?.id ?? null} />
        </div>)}</div>
        {otherHints.length > 0 && <button className="older-results" aria-expanded={showOtherHints} aria-controls="hint-results" onClick={() => setShowOtherHints(!showOtherHints)}>{showOtherHints ? '收起' : '查看'}其他提示记录（{otherHints.length}）</button>}
      </div>
    </div>
  </section>;
}
