import { useEffect, useState } from 'react';
import { api, RequestError } from './api';
import TeacherFeedback from './TeacherFeedback';
import EvaluationPanel from './EvaluationPanel';

type Package = { id: string; title: string; course_id: string; status: string; reviewed: boolean;
  public_snapshot: { exercise_id: string; version: string; statement: string; starter_code: string; materials: unknown[]; public_tests: unknown[] };
  private_cases: unknown[]; reference_code: string; content_sha256: string;
  material_index?: { status: string; indexed_chunks: number; total_chunks: number; error_code: string | null } | null;
  checks?: { id: string; status: string; result: { passed: boolean | null; outcome?: string; error_code?: string; report?: unknown } | null }[] };
type Source = { id: string; code: string; code_sha256: string; exercise_id: string; exercise_version: string };
type Summary = { id: string; title: string; status: string; exercise_id: string; exercise_version: string };
const statusLabels: Record<string,string> = {draft:'草稿',published:'已发布',queued:'排队中',running:'执行中',finished:'已完成',failed:'未完成'};
const sections = { courses: '课程发布', source: '代码审阅', feedback: '提示反馈', experiments: '开发实验' };
type Section = keyof typeof sections;

export default function TeacherPanel({ active }: { active: boolean }) {
  const [section, setSection] = useState<Section>('courses');
  const [teacher, setTeacher] = useState(false); const [items, setItems] = useState<Summary[]>([]);
  const [pack, setPack] = useState<Package | null>(null); const [reviewed, setReviewed] = useState(false);
  const [sourceId, setSourceId] = useState(''); const [source, setSource] = useState<Source | null>(null);
  const [sourceReviewed, setSourceReviewed] = useState(false); const [rollback, setRollback] = useState('');
  const [status, setStatus] = useState(''); const [busy, setBusy] = useState(false);
  useEffect(() => { void api<{ role: string }>('/auth/me').then(user => {
    if (user.role === 'teacher') { setTeacher(true); void refresh(); }
  }).catch(() => undefined); }, []);
  async function refresh(id?: string) {
    const list = await api<{ items: Summary[] }>('/teacher/packages'); setItems(list.items);
    if (id) { const current = await api<Package>(`/teacher/packages/${id}`); setPack(current); setReviewed(false); }
  }
  async function act(action: () => Promise<void>) {
    if (busy) return; setBusy(true); setStatus('');
    try { await action(); }
    catch (error) {
      const messages: Record<string, string> = { regression_required: '需要先得到通过的回归结果。', review_required: '请先阅读并确认审阅。',
        published_version_conflict: '该版本已冻结，请为修改后的内容使用新版本号。', course_forbidden: '不能修改不属于你的课程。',
        invalid_request: '课程包未被接受，请检查页面中的字段要求。' };
      setStatus(error instanceof RequestError ? messages[error.code] ?? '操作未完成，请刷新确认状态。' : '连接中断，请刷新确认状态。');
    } finally { setBusy(false); }
  }
  async function post(path: string, body?: object) {
    return api(path, { method: 'POST', ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}) });
  }
  if (!teacher) return null;
  return <section className="panel teacher-panel" id="teacher" aria-labelledby="teacher-title">
    <div className="panel-heading"><h2 id="teacher-title">教师课程管理</h2><button hidden={section !== 'courses'} disabled={busy} onClick={() => void act(() => refresh(pack?.id))}>刷新状态</button></div>
    <nav className="section-nav" aria-label="教师任务">{(Object.keys(sections) as Section[]).map(name => <button key={name} disabled={busy}
      aria-pressed={section === name} aria-controls={`teacher-${name}`} onClick={() => { setSection(name); setStatus(''); }}>{sections[name]}</button>)}</nav>
    <div id="teacher-courses" hidden={section !== 'courses'}>
    <div className="panel-body history-grid">
      <div><p>先从列表选择课程包查看。发布新内容时，按“导入 → 审阅 → 回归 → 发布”操作。</p>
        <details className="import-package"><summary>导入新课程包</summary>
        <details><summary>课程包字段说明</summary><p>JSON中的 public_snapshot 为学生资料，reference_code 为参考实现，private_cases 为隐藏验收用例。私有内容不会进入学生资料检索。</p></details>
        <label htmlFor="package-file">课程包文件（最多 4 MiB）</label><input id="package-file" type="file" accept=".json,application/json" disabled={busy} onChange={event => {
          const file = event.target.files?.[0]; if (!file) return;
          void act(async () => { if (file.size > 4 * 1024 * 1024) { setStatus('文件超过 4 MiB。'); return; }
            const uploaded = await post('/teacher/packages', JSON.parse(await file.text())) as Package;
            await refresh(uploaded.id); setStatus('已导入草稿，尚未发布。'); });
        }} />
        </details><h3>已有课程版本</h3>
        {!items.length && <p className="quiet">还没有课程包，可以先导入一个自编示例。</p>}
        <ul className="package-list">{items.map(item => <li key={item.id}><button aria-pressed={pack?.id === item.id} disabled={busy} onClick={() => void act(() => refresh(item.id))}>{item.title} · v{item.exercise_version} · {statusLabels[item.status] ?? item.status}</button></li>)}</ul>
      </div>
      <div>{pack ? <><h3>{pack.title}</h3><p>{pack.public_snapshot.exercise_id} · v{pack.public_snapshot.version} · {pack.content_sha256.slice(0, 12)}</p>
        {pack.material_index && <div><p>公开资料索引：{({queued:'排队中',running:'构建中',finished:'已就绪',failed:'未完成',incomplete:'需要补建',not_queued:'待建立'} as Record<string,string>)[pack.material_index.status] ?? pack.material_index.status} · {pack.material_index.indexed_chunks}/{pack.material_index.total_chunks} 段</p>
          {['failed','incomplete'].includes(pack.material_index.status) && <><p className="quiet">向量服务暂未完成，关键词检索仍可使用。重试会创建新的模型请求，并计入开发预算。</p>
            <button disabled={busy} onClick={() => void act(async () => { await post(`/teacher/packages/${pack.id}/material-index`); await refresh(pack.id); setStatus('已重新排队，原失败记录保留。'); })}>重试资料索引</button></>}
        </div>}
        <details><summary>学生公开题目与资料</summary><pre className="prose-text">{JSON.stringify(pack.public_snapshot, null, 2)}</pre></details>
        <details><summary>教师私有参考实现与验收用例</summary><pre className="prose-text">{pack.reference_code}</pre><pre className="prose-text">{JSON.stringify(pack.private_cases, null, 2)}</pre></details>
        <label className="check-label"><input type="checkbox" checked={reviewed} onChange={event => setReviewed(event.target.checked)} />我已审阅公开起始代码、私有参考代码和测试，可以进行本地回归。</label>
        <div className="action-group"><button disabled={busy || !reviewed} onClick={() => void act(async () => { await post(`/teacher/packages/${pack.id}/review`, { reviewed: true }); await refresh(pack.id); setStatus('审阅已记录。'); })}>记录课程审阅</button>
          <button disabled={busy || !pack.reviewed} onClick={() => void act(async () => { await post(`/teacher/packages/${pack.id}/checks`); await refresh(pack.id); setStatus('回归任务已入队；稍后刷新查看。'); })}>运行参考回归</button></div>
        {pack.checks?.map(check => <details key={check.id}><summary>回归：{statusLabels[check.status] ?? check.status} {check.result?.passed === true ? '· 通过' : check.result?.passed === false ? '· 未通过' : ''}</summary><pre className="prose-text">{JSON.stringify(check.result, null, 2)}</pre></details>)}
        <button className="primary" disabled={busy || !pack.checks?.some(check => check.result?.passed === true)} onClick={() => void act(async () => { await post(`/teacher/packages/${pack.id}/publish`); await refresh(pack.id); setStatus('已发布，学生目录刷新后可见；此版本内容已冻结。'); })}>发布这个版本</button>
        <details><summary>切换已发布版本（回滚）</summary><p className="quiet">只切换新建练习使用的版本；已开始的学习保留原来的课程快照。</p>
        <label htmlFor="rollback-version">已发布的目标版本号</label><input id="rollback-version" value={rollback} onChange={event => setRollback(event.target.value)} />
        <button disabled={busy || !rollback.trim()} onClick={() => void act(async () => { await post(`/teacher/courses/${encodeURIComponent(pack.course_id)}/exercises/${encodeURIComponent(pack.public_snapshot.exercise_id)}/rollback`, { version: rollback.trim() }); setStatus(`活动版本已切换到 ${rollback.trim()}。`); })}>切换到目标版本</button></details>
      </> : <p>选择或导入一个课程包，查看发布前检查。</p>}
      </div>
    </div>
    </div>
    <div id="teacher-source" className="panel-body source-review" hidden={section !== 'source'}>
      <h3>审阅学生修改</h3><p>取得代码版本编号 → 阅读源码 → 确认审阅。授权只对应这一份源码。</p>
      <label htmlFor="source-version">学生提供的代码版本编号</label><input id="source-version" value={sourceId} onChange={event => { setSourceId(event.target.value); setSource(null); setSourceReviewed(false); }} />
      <button disabled={busy || !sourceId.trim()} onClick={() => void act(async () => { setSource(await api<Source>(`/teacher/workspace-versions/${encodeURIComponent(sourceId.trim())}`)); })}>读取待审代码</button>
      {source && <><p>{source.exercise_id} · v{source.exercise_version} · {source.code_sha256.slice(0, 12)}</p><pre className="prose-text">{source.code}</pre>
        <label className="check-label"><input type="checkbox" checked={sourceReviewed} onChange={event => setSourceReviewed(event.target.checked)} />我已审阅此版本，允许在本地受限容器中执行。</label>
        <button disabled={busy || !sourceReviewed} onClick={() => void act(async () => { await post(`/teacher/workspace-versions/${source.id}/review`, { reviewed: true }); setStatus('该代码指纹已获准执行；后续修改仍需重新审阅。'); })}>记录审阅</button></>}
    </div>
    <div id="teacher-feedback" hidden={section !== 'feedback'}><TeacherFeedback active={active && section === 'feedback'} /></div>
    <div id="teacher-experiments" hidden={section !== 'experiments'}><EvaluationPanel active={active && section === 'experiments'} /></div>
    {status && <p className="panel-body" role="status">{status}</p>}
  </section>;
}
