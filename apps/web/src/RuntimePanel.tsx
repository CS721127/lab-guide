import { Fragment, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import type { LearningSession, Workspace } from './api';
import type { useLearningActions } from './useLearningActions';
import type { ExecutionRun, Hint } from './runtime-types';
import HintFeedback from './HintFeedback';
import ProjectContextPanel from './ProjectContextPanel';
import SplitPane, { useLayoutChoice } from './SplitPane';
import { useQuestionDraft } from './useQuestionDraft';
import MarkdownContent from './MarkdownContent';

const runLabels: Record<string, string> = {
  queued: '排队中', running: '运行中', finished: '已完成', cancelled: '已取消',
  passed: '通过', compile_error: '编译失败', runtime_error: '运行出错', test_failed: '用例未通过',
  time_limit_exceeded: '运行超时', output_limit_exceeded: '输出过长', infrastructure_error: '运行服务不可用',
  memory_limit_exceeded: '超出内存限制',
};
const caseNames: Record<string, string> = {
  empty_file: '空文件', unterminated_line: '末尾无换行', terminated_line: '末尾有换行',
  two_lines: '两行文本', blank_line: '空白行',
};
const activeStatuses = ['queued', 'running', 'waiting_tool'];
const positions = ['below', 'right'] as const;
const hintErrors: Record<string, string> = {
  model_timeout: '回答超时，请再试一次。',
  student_model_budget_exhausted: '今日提问额度已用完。',
  model_budget_exhausted: '今日提问额度已用完。',
  model_safety_refusal: '这条问题无法处理，请换个问法。',
  hint_invalid_citation: '这次回复的课程引用未能校对，请重新提问。',
  hint_missing_citation: '这次回复缺少课程依据，请重新提问。',
  hint_invalid_format: '这次回复未能完整读取，请重新提问。',
  hint_boundary_exceeded: '这次回复超出了提示范围，请换成一个具体卡点。',
  hint_unverified_completion: '这次回复的结论缺少运行依据，请重新提问。',
  model_output_incomplete: '这次回复被截断，请缩小问题范围后重试。',
  model_rate_limited: 'AI 服务正忙，请稍后重试。',
  provider_cooling_down: 'AI 服务正在恢复，请稍后重试。',
  provider_minute_limit: '提问较密集，请稍后再试。',
  gateway_no_provider_available: 'AI 服务暂未就绪，请稍后重试。',
  agent_internal_error: '这次辅导处理出错，请重新提问。',
  workspace_changed: '代码已更新，请针对新版本重新提问。',
};

// 与题目说明一致：↵ 表示一个换行符，空内容明确写出。
function visible(text: string, empty: string) {
  return text === '' ? empty : text.replaceAll('\n', '↵\n').replace(/\n$/, '');
}

function RunResult({ run, version, inputs, onCancel, onAsk }: {
  run: ExecutionRun; version: number | null; inputs: Record<string, string>;
  onCancel: () => void; onAsk?: (name: string) => void;
}) {
  const tests = run.result?.tests ?? [];
  const running = activeStatuses.includes(run.status);
  const compiler = run.result?.compile?.stderr;
  return <article className="result-card">
    <div className="result-heading" role="status">
      <strong>{version === null ? '旧版' : '第 ' + version + ' 版'}
        {run.result?.compile?.toolchain && <span className="toolchain-tag"
          title={run.result.compile.toolchain.version}> · {run.result.compile.toolchain.label}</span>}</strong>
      <span>{runLabels[run.outcome ?? run.status] ?? '未完成'}</span>
    </div>
    {running && <button onClick={onCancel}>取消</button>}
    {run.error_code === 'code_review_required' && <p>此环境需要审核代码后才能运行。</p>}
    {compiler && <details open={run.outcome === 'compile_error' || undefined}>
      <summary>编译输出</summary><pre className="prose-text">{compiler}</pre>
    </details>}
    {tests.length > 0 && <p className="quiet">{tests.filter(test => test.passed).length} / {tests.length} 通过</p>}
    {Boolean(run.insights?.length) && <div className="run-insights" role="note">
      <strong>可能的问题</strong>
      <ul>{run.insights!.map((item, index) => <li key={index}>{item.message}
        {item.code !== 'pattern' && Boolean(item.cases?.length) && <span className="quiet">
          {' '}（{item.cases!.map(name => caseNames[name] ?? name).join('、')}）</span>}
      </li>)}</ul>
    </div>}
    {tests.map(test => {
      const name = caseNames[test.name] ?? test.name;
      return <details key={test.name} className="test-row">
        <summary>{test.passed ? '✓' : '×'} {name}</summary>
        <dl className="case-output">
          {test.name in inputs && <><dt>输入文件</dt><dd><pre>{visible(inputs[test.name], '（空文件）')}</pre></dd></>}
          <dt>期望输出</dt><dd><pre>{visible(test.expected_stdout, '（无输出）')}</pre></dd>
          <dt>你的输出</dt><dd><pre>{visible(test.stdout, '（无输出）')}{test.output_truncated ? '（截断）' : ''}</pre></dd>
          {test.stderr && <><dt>错误输出</dt><dd><pre>{test.stderr}</pre></dd></>}
          {test.timed_out ? <><dt>状态</dt><dd>运行超时</dd></>
            : test.exit_code !== 0 && <><dt>退出码</dt><dd>{test.exit_code}（题目要求成功时返回 0）</dd></>}
        </dl>
        {!test.passed && onAsk && <button type="button" onClick={() => onAsk(name)}>问 AI</button>}
      </details>;
    })}
    {run.result?.probes_pending && <p className="quiet" role="status">公开用例全部通过，正在用额外输入探测…</p>}
    {Boolean(run.result?.probes?.length) && <details className="probe-results">
      <summary>额外探测 · {run.result!.probes!.length} 个输入（没有标准答案，请按题目要求核对输出）</summary>
      <dl className="case-output">{run.result!.probes!.map(probe => <Fragment key={probe.name}>
        <dt>输入</dt><dd><pre>{visible(probe.input_file, '（空文件）')}</pre></dd>
        <dt>输出</dt><dd><pre>{visible(probe.stdout, '（无输出）')}
          {probe.timed_out ? ' · 超时' : probe.exit_code ? ' · 返回 ' + probe.exit_code : ''}</pre></dd>
      </Fragment>)}</dl>
    </details>}
  </article>;
}

function HintResult({ hint, sessionId, currentId, onRetry }: {
  hint: Hint; sessionId: string; currentId: string; onRetry: (hint: Hint) => void;
}) {
  return <div className="conversation-turn">
    {hint.origin === 'auto_review'
      ? <p className="auto-review-label">AI 自动检查 · 根据运行结果</p>
      : <div className="user-message"><span className="visually-hidden">你的问题：</span>{hint.message}</div>}
    <article className="assistant-message"><div className="assistant-content">
      {activeStatuses.includes(hint.status) && <p className="quiet" role="status">
        {hint.status === 'waiting_tool' ? '正在运行代码，核对结果…' : '正在结合课程和你的回答分析…'}
      </p>}
      {hint.error_code && <div className="hint-error">
        <p role="status">{hintErrors[hint.error_code] ?? '这次回复未完成，请重新提问。'}</p>
        <button type="button" onClick={() => onRetry(hint)}>{hint.origin === 'auto_review' ? '重新检查' : '重新提问'}</button>
      </div>}
      {hint.result && <>
        {hint.workspace_version_id !== currentId && <p className="quiet">基于旧版代码</p>}
        {hint.result.hypothesis && <p className="hypothesis-note">含推测：其中对代码的判断还需要用运行结果核对。</p>}
        <MarkdownContent>{hint.result.message}</MarkdownContent>
        {hint.result.learning?.next_question && <div className="learning-question">
          <MarkdownContent>{hint.result.learning.next_question}</MarkdownContent>
        </div>}
        {hint.result.sources.length > 0 && <details><summary>参考资料</summary>
          {hint.result.sources.map(source => <details key={source.id}><summary>{source.ref ? source.ref+' · ' : ''}{source.section}</summary>
            <MarkdownContent>{source.content}</MarkdownContent>
          </details>)}
        </details>}
        <HintFeedback sessionId={sessionId} hintId={hint.id} />
      </>}
    </div></article>
  </div>;
}

const consentKey = 'labguide.model-consent.v1';
function readConsent() {
  try { return localStorage.getItem(consentKey) ?? ''; } catch { return ''; }
}
const autoReviewKey = 'labguide.auto-review.v1';
const toolchainKey = 'labguide.toolchain.v1';
function readToolchain() {
  try { return localStorage.getItem(toolchainKey) ?? ''; } catch { return ''; }
}
function readAutoReview() {
  try { return localStorage.getItem(autoReviewKey) !== 'off'; } catch { return true; }
}
// 只对刚完成的运行自动检查；打开旧练习时不会因为历史结果消耗额度。
const AUTO_REVIEW_WINDOW_MS = 120_000;

export default function RuntimePanel({ session, dirty, blocked, canSave, learning, codePane, onSave }: {
  session: LearningSession | null; dirty: boolean; blocked: boolean; canSave: boolean;
  learning: ReturnType<typeof useLearningActions>; codePane: ReactNode;
  onSave: () => Promise<Workspace | undefined>;
}) {
  const [position, setPosition] = useLayoutChoice('results', 'below', positions);
  const [question, setQuestion] = useQuestionDraft(session?.id);
  const [level, setLevel] = useState('conceptual');
  const [contextBlocked, setContextBlocked] = useState(false);
  const [consentPool, setConsentPool] = useState(readConsent);
  const [autoReview, setAutoReview] = useState(readAutoReview);
  const [toolchainChoice, setToolchainChoice] = useState(readToolchain);
  const toolchains = learning.capabilities?.toolchains ?? [];
  // 记住的选择不可用（未安装或已移除）时回到默认工具链。
  const toolchain = toolchains.find(item => item.id === toolchainChoice && item.available)
    ?? toolchains.find(item => item.default);
  const [draftNotice, setDraftNotice] = useState('');
  const questionInput = useRef<HTMLTextAreaElement>(null);
  const feed = useRef<HTMLDivElement>(null);
  const current = session?.workspace;
  const pool = learning.model?.allowed_providers.join(',') ?? '';
  const consented = Boolean(pool && consentPool === pool);
  const ready = Boolean(session && !blocked && !learning.busy && !learning.hasPending);
  const boundApproval = learning.capabilities?.workspace_version_id === current?.id
    && learning.capabilities?.current_code_approved;
  const reviewedSample = learning.capabilities?.reviewed_samples.some(item => item.sha256 === current?.code_sha256);
  const localRuns = Boolean(learning.capabilities?.arbitrary_execution_enabled);
  const activeHint = learning.hints.some(hint => activeStatuses.includes(hint.status));
  const publicRuns = learning.runs.filter(run => run.kind === 'public');
  const latestRun = publicRuns.find(run => run.workspace_version_id === current?.id);
  const running = Boolean(latestRun && activeStatuses.includes(latestRun.status));
  const canRun = ready && !running && (localRuns ? !dirty || canSave : !dirty && Boolean(boundApproval || reviewedSample));
  const budgetReached = Boolean(learning.model &&
    (learning.model.daily_used >= learning.model.daily_limit || learning.model.personal_used >= learning.model.personal_limit));
  const synced = Boolean(learning.projectContext && learning.projectContext.workspace.id === current?.id);
  const canAsk = ready && !dirty && synced && !contextBlocked && !activeHint && !budgetReached && consented;
  const canSend = canAsk && Boolean(question.trim());
  const askedThisVersion = learning.hints.some(hint => hint.workspace_version_id === current?.id
    && !(hint.origin === 'auto_review' && hint.status === 'failed'));

  const latestHint = learning.hints[0];
  useEffect(() => {
    if (feed.current) feed.current.scrollTop = feed.current.scrollHeight;
  }, [latestHint?.id, latestHint?.status]);

  async function runCode() {
    if (!session || !current || !canRun) return;
    const version = dirty ? await onSave() : current;
    if (version) await learning.submit('/sessions/' + session.id + '/runs', {
      workspace_version_id: version.id, ...(toolchain ? { toolchain_id: toolchain.id } : {}),
    });
  }

  function askAboutCase(name: string) {
    const context = '我想了解「' + name + '」用例失败的原因。';
    const draft = question.trim() ? question + '\n\n' + context : context + '应该先检查哪里？';
    if (question.includes(context)) setDraftNotice('已在草稿中。');
    else if (draft.length > 2000) setDraftNotice('问题超过 2,000 字。');
    else { setQuestion(draft); setDraftNotice('已加入草稿。'); }
    questionInput.current?.focus();
  }

  async function requestReview() {
    if (!canAsk || !session) return;
    await learning.submit('/sessions/' + session.id + '/agent-turns', {
      workspace_version_id: session.workspace.id, origin: 'auto_review', hint_level: level,
      expected_project_context_id: learning.projectContext?.declaration?.id ?? null,
      allowed_providers: learning.model?.allowed_providers,
    });
  }

  // 运行未通过后，AI 主动检查一次（每个代码版本一次），学生不必先想好怎么提问。
  useEffect(() => {
    if (!autoReview || !latestRun || latestRun.status !== 'finished' || latestRun.outcome === 'passed') return;
    if (!canAsk || askedThisVersion) return;
    const finished = Date.parse(latestRun.finished_at ?? '');
    if (!finished || Date.now() - finished > AUTO_REVIEW_WINDOW_MS) return;
    const key = 'labguide.auto-reviewed:' + latestRun.id;
    try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, '1'); } catch { /* 服务端同样只允许一次。 */ }
    void requestReview();
  }, [latestRun?.id, latestRun?.status, canAsk, askedThisVersion, autoReview]);

  function changeAutoReview(checked: boolean) {
    setAutoReview(checked);
    try { localStorage.setItem(autoReviewKey, checked ? 'on' : 'off'); } catch { /* 本次页面内仍有效。 */ }
  }

  async function sendQuestion() {
    if (!canSend || !session) return;
    const accepted = await learning.submit('/sessions/' + session.id + '/agent-turns', {
      workspace_version_id: session.workspace.id, message: question, hint_level: level,
      expected_project_context_id: learning.projectContext?.declaration?.id ?? null,
      allowed_providers: learning.model?.allowed_providers,
    });
    if (accepted) { setQuestion(''); setDraftNotice(''); }
  }

  // 同意只对同一组 AI 服务有效；服务组变化后需要重新勾选。
  function changeConsent(checked: boolean) {
    const value = checked ? pool : '';
    setConsentPool(value);
    try { if (value) localStorage.setItem(consentKey, value); else localStorage.removeItem(consentKey); }
    catch { /* 无法保存时本次页面内仍有效。 */ }
  }

  let sendNote = '';
  if (!session) sendNote = '点击「开始练习」后可以提问。';
  else if (dirty) sendNote = '保存代码后即可提问。';
  else if (contextBlocked) sendNote = '请先保存项目说明。';
  else if (budgetReached) sendNote = '今日提问额度已用完。';
  else if (learning.model && !learning.model.configured) sendNote = 'AI 暂不可用。';
  else if (activeHint) sendNote = '上一条回复还在生成，完成后可以继续提问。';
  else if (pool && !consented) sendNote = '勾选下方的同意后即可发送。';
  else if (learning.projectContext && !synced) sendNote = '正在同步当前代码版本…';

  const inputs = Object.fromEntries((session?.exercise.public_tests ?? []).map(test => [test.name, test.input_file]));
  const olderRuns = publicRuns.filter(run => run.id !== latestRun?.id);
  const results = <section className="work-pane results-pane" aria-label="测试结果">
    <div className="pane-bar">
      <h2>结果</h2>
      <div className="pane-actions">
        {toolchains.length > 1 && <select className="dock-picker toolchain-picker" aria-label="编译器与 C 标准"
          title={'运行时使用的编译器与 C 标准；独立验收固定使用默认的 ' + (toolchains.find(item => item.default)?.label ?? '')}
          value={toolchain?.id ?? ''}
          onChange={event => {
            setToolchainChoice(event.target.value);
            try { localStorage.setItem(toolchainKey, event.target.value); } catch { /* 本次页面内仍有效。 */ }
          }}>
          {toolchains.map(item => <option key={item.id} value={item.id} disabled={!item.available}>
            {item.label}{item.available ? '' : '（未安装）'}</option>)}
        </select>}
        <select className="dock-picker" aria-label="结果位置" value={position}
          onChange={event => setPosition(event.target.value === 'right' ? 'right' : 'below')}>
          <option value="below">下方</option>
          <option value="right">右侧</option>
        </select>
        <button className="primary" disabled={!canRun} onClick={() => void runCode()}>
          {running ? '运行中…' : '运行'}
        </button>
      </div>
    </div>
    <div className="results-body">
      {!latestRun && <p className="quiet">
        {!session ? '开始练习后可以运行代码。' : dirty ? '运行时会先保存。' : '暂无运行结果。'}
      </p>}
      {session && !dirty && learning.capabilities && !localRuns && !boundApproval && !reviewedSample
        && <p className="quiet">此环境只运行已审核代码。</p>}
      {latestRun && <RunResult key={latestRun.id} run={latestRun} version={current!.sequence} inputs={inputs}
        onCancel={() => void learning.submit('/runs/' + latestRun.id + '/cancellation', {})}
        onAsk={!dirty && !running ? askAboutCase : undefined} />}
      {olderRuns.length > 0 && <details className="older-results"><summary>运行记录</summary>
        {olderRuns.map(run => <RunResult key={run.id} run={run} inputs={inputs}
          version={run.workspace_version_id === current?.id ? current.sequence : null}
          onCancel={() => void learning.submit('/runs/' + run.id + '/cancellation', {})} />)}
      </details>}
    </div>
  </section>;

  const chat = <section className="work-pane chat-pane" aria-label="问 AI">
    <div className="pane-bar"><h2>问 AI</h2></div>
    <div className="conversation-feed" ref={feed}>
      {!session && <p className="quiet feed-empty">开始练习后，可以在这里结合你的代码和运行结果向 AI 提问。</p>}
      {session && !learning.hints.length && !learning.loading &&
        <button type="button" className="suggestion" disabled={!canAsk} onClick={() => void requestReview()}>
          让 AI 检查当前代码
        </button>}
      {session && [...learning.hints].reverse().map(hint =>
        <HintResult key={hint.id} hint={hint} sessionId={session.id} currentId={session.workspace.id}
          onRetry={item => {
            if (item.origin === 'auto_review') void requestReview();
            else { setQuestion(item.message); questionInput.current?.focus(); }
          }} />)}
    </div>
    <div className="composer-area">
      {session && <ProjectContextPanel key={session.id} sessionId={session.id} basis={learning.projectContext}
        disabled={blocked || learning.busy || learning.hasPending}
        onSaved={learning.refresh} onBlocked={setContextBlocked} />}
      <form className="question-composer" onSubmit={event => { event.preventDefault(); void sendQuestion(); }}>
        <label className="visually-hidden" htmlFor="hint-question">问题</label>
        <textarea ref={questionInput} id="hint-question" placeholder="你卡在哪里？" value={question}
          maxLength={2000} disabled={!session || learning.busy}
          onChange={event => { setQuestion(event.target.value); setDraftNotice(''); }}
          onKeyDown={event => {
            if ((event.ctrlKey || event.metaKey) && event.key === 'Enter' && !event.nativeEvent.isComposing) {
              event.preventDefault(); void sendQuestion();
            }
          }} />
        <div className="composer-toolbar">
          <select aria-label="回复深入程度" title="回复深入程度" value={level} onChange={event => setLevel(event.target.value)}>
            <option value="conceptual">讲清概念</option><option value="location">指出问题位置</option>
            <option value="guided_next_step">带我做下一步</option>
          </select>
          <button type="button" className="review-button" disabled={!canAsk} onClick={() => void requestReview()}
            title="不用输入问题，让 AI 根据题目、代码和运行结果找出最需要先解决的问题">AI 检查</button>
          <button className="send-button" aria-label="发送问题" disabled={!canSend}>↑</button>
        </div>
      </form>
      {session && pool && <label className="model-consent">
        <input type="checkbox" checked={consented} onChange={event => changeConsent(event.target.checked)} />
        同意发送问题、已保存代码和相关资料给 AI 服务{consented ? '（本浏览器已记住，可随时取消）' : ''}
      </label>}
      {session && pool && consented && <label className="model-consent">
        <input type="checkbox" checked={autoReview} onChange={event => changeAutoReview(event.target.checked)} />
        运行未通过时自动请 AI 检查（每个代码版本一次）
      </label>}
      {(sendNote || draftNotice) && <p className="composer-status" role="status">{draftNotice || sendNote}</p>}
    </div>
  </section>;

  return <>
    {learning.error && <p className="notice error" role="alert">{learning.error}</p>}
    {learning.hasPending && <button disabled={learning.busy}
      onClick={() => void learning.submit('', {})}>重试上次操作</button>}
    <SplitPane name="workspace" label="调整代码区和对话宽度" initial={66} className="workbench"
      first={<SplitPane name="results" label="调整编辑器和结果大小"
        vertical={position === 'below'} initial={64} className="code-and-results"
        first={codePane} second={results} />}
      second={chat} />
  </>;
}
