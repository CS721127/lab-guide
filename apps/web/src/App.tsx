import { lazy, Suspense, useRef, useState } from 'react';
import { useWorkspace } from './useWorkspace';
import RuntimePanel from './RuntimePanel';
import AccountPanel from './AccountPanel';
import HistoryPanel from './HistoryPanel';
import TeacherPanel from './TeacherPanel';
import { useLearningActions } from './useLearningActions';
import StudySidebar from './StudySidebar';
import MarkdownContent from './MarkdownContent';
import { exerciseName } from './labels';

const CodeEditor = lazy(() => import('./CodeEditor'));
const views = { learn: '学习工作区', history: '学习记录', teacher: '教师工具' };
const exampleNames: Record<string, string> = {
  empty_file:'空文件', unterminated_line:'末尾无换行', terminated_line:'末尾有换行',
  two_lines:'两行文本', blank_line:'空白行',
};
type View = keyof typeof views;

export default function App() {
  const work = useWorkspace();
  const learning = useLearningActions(work.session?.id);
  const [view, setView] = useState<View>('learn');
  const [teacher, setTeacher] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const task = useRef<HTMLDialogElement>(null);
  const title = exerciseName(work.exercise?.exercise_id, work.exercise?.title);
  const workspace = work.session?.workspace;
  const statement = work.exercise?.exercise_id === 'c-file-001'
    ? work.exercise.statement.split('## 建议的学习顺序')[0]
      .replace(/^#.*\n+练习编号[^\n]+\n+/, '').trim()
    : work.exercise?.statement;
  const tooLarge = new TextEncoder().encode(work.code).length > 65536;
  const canSave = Boolean(workspace && !work.loading && !work.busy && !work.conflict && !tooLarge
    && (work.dirty || work.pending));
  // 本机可运行自写代码时不需要已审核示例；示例只在「只运行已审核代码」的环境出现。
  const samples = work.exercise?.exercise_id === 'c-file-001' && learning.capabilities
    && !learning.capabilities.arbitrary_execution_enabled ? learning.capabilities.reviewed_samples : undefined;

  function closeSidebar() {
    setSidebarOpen(false);
    document.getElementById('nav-toggle')?.focus();
  }
  function navigate(next: View) {
    setView(next);
    if (sidebarOpen) closeSidebar();
  }
  function save() {
    if (canSave) void work.save();
  }

  const codePane = <section className="work-pane code-pane" aria-label="代码">
    <div className="pane-bar">
      <h2>main.c</h2>
      <span className="version-label" role="status">
        {work.dirty ? '未保存' : workspace ? '第 ' + workspace.sequence + ' 版' : ''}
      </span>
      <div className="pane-actions">
        {samples && samples.length > 0 && workspace && <select aria-label="载入示例" value=""
          disabled={work.busy || work.loading || Boolean(work.pending)}
          onChange={event => {
            const sample = samples.find(item => item.sha256 === event.target.value);
            if (sample && (!work.dirty || window.confirm('载入示例会替换编辑器里尚未保存的修改，继续吗？'))) work.setCode(sample.code);
          }}>
          <option value="" disabled>示例</option>
          {samples.map(sample => <option key={sample.sha256} value={sample.sha256}>{sample.title}</option>)}
        </select>}
        {workspace ? <button type="button" disabled={!canSave} onClick={save}>
          {work.busy ? '保存中…' : work.pending ? '重试保存' : '保存'}
        </button> : <button className="primary" onClick={work.start}
          disabled={work.loading || work.busy || !work.exercise || work.pending?.method === 'PUT'}>
          {work.busy ? '开始中…' : '开始练习'}
        </button>}
      </div>
    </div>
    {!workspace && !work.loading && work.exercise && <p className="editor-note start-note">这是起始代码，点击「开始练习」后即可编辑、保存和运行。</p>}
    {tooLarge && <p className="editor-note error" role="alert">代码不能超过 64 KiB。</p>}
    <Suspense fallback={<p className="editor-note" role="status">正在打开编辑器…</p>}>
      <CodeEditor code={work.code} readOnly={!workspace || work.loading || work.busy || Boolean(work.pending)}
        readOnlyMessage={!workspace ? '点击右上方「开始练习」后即可编辑。' : '正在保存或读取，请稍候。'}
        onChange={work.setCode} onSave={save} />
    </Suspense>
    {work.conflict && <div className="conflict">
      <details open><summary>最新保存的代码</summary><pre className="prose-text">{workspace?.code}</pre></details>
      <button onClick={work.continueDraft}>保留草稿，继续编辑</button>
    </div>}
  </section>;

  return <div className="study-app" onKeyDown={event => { if (event.key === 'Escape' && sidebarOpen) closeSidebar(); }}>
    <a className="skip" href="#main-content">跳到工作区</a>
    <StudySidebar sessionId={work.session?.id} teacher={teacher} view={view}
      open={sidebarOpen} navigate={navigate} onClose={closeSidebar} />
    <div className="study-main">
      <header className="topbar">
        <div className="topbar-title">
          <button id="nav-toggle" className="sidebar-toggle" aria-label="学习导航" aria-controls="study-sidebar"
            aria-expanded={sidebarOpen} onClick={() => sidebarOpen ? closeSidebar() : setSidebarOpen(true)}>☰</button>
          <h1>{view === 'learn' ? title : views[view]}</h1>
        </div>
        <div className="header-actions">
          {view === 'learn' && <button onClick={() => task.current?.showModal()}>题目</button>}
          <AccountPanel onTeacherChange={setTeacher} />
        </div>
      </header>
      <main id="main-content" tabIndex={-1}>
        {work.error && <div className="notice error" role="alert">{work.error}
          {!work.session && <button onClick={() => void work.load()} disabled={work.loading}>重连</button>}
        </div>}
        <div id="learn-view" hidden={view !== 'learn'}>
          <RuntimePanel session={work.session} dirty={work.dirty}
            blocked={work.busy || work.loading || Boolean(work.pending) || work.conflict}
            canSave={canSave} learning={learning} codePane={codePane} onSave={work.save} />
        </div>
        <div hidden={view !== 'history'}>
          <HistoryPanel active={view === 'history'} sessionId={work.session?.id}
            onRestore={code => { work.setCode(code); navigate('learn'); }} />
        </div>
        <div hidden={view !== 'teacher' || !teacher}>{teacher && <TeacherPanel active={view === 'teacher'} />}</div>
      </main>
    </div>

    <dialog ref={task} className="task-dialog" aria-labelledby="task-title">
      <div className="pane-bar"><h2 id="task-title">题目与资料</h2>
        <form method="dialog"><button aria-label="关闭题目">关闭</button></form>
      </div>
      <div className="panel-body">
        <MarkdownContent>{statement ?? '正在读取题目…'}</MarkdownContent>
        {Boolean(work.exercise?.public_tests.length) && <section className="task-examples" aria-label="输入输出示例">
          <h3>输入与输出示例</h3><p className="quiet">↵ 表示文件中的一个换行符。</p>
          <div className="example-table"><table>
            <thead><tr><th scope="col">情况</th><th scope="col">文件内容</th><th scope="col">输出</th></tr></thead>
            <tbody>{work.exercise?.public_tests.slice(0,5).map(test => <tr key={test.name}>
              <th scope="row">{exampleNames[test.name] ?? test.name}</th>
              <td><pre>{test.input_file.replaceAll('\n','↵\n') || '（空文件）'}</pre></td>
              <td><pre>{test.expected_stdout}</pre></td>
            </tr>)}</tbody>
          </table></div>
        </section>}
        {work.exercise?.materials.map(material => <details className="material" key={material.id}>
          <summary>{material.content.split('\n').find(line => line.startsWith('# '))?.replace(/^#\s+/, '') ?? material.id}</summary>
          <MarkdownContent>{material.content}</MarkdownContent>
        </details>)}
      </div>
    </dialog>
  </div>;
}
