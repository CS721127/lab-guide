import { useState } from 'react';
import { useWorkspace } from './useWorkspace';
import RuntimePanel from './RuntimePanel';
import AccountPanel from './AccountPanel';
import HistoryPanel from './HistoryPanel';
import TeacherPanel from './TeacherPanel';
import { useLearningActions } from './useLearningActions';
import StudySidebar, { studyPanels } from './StudySidebar';
import type { StudyPanel } from './StudySidebar';

const views = { learn: '学习工作区', history: '学习记录', teacher: '教师工具' };
type View = keyof typeof views;

export default function App() {
  const work = useWorkspace();
  const learning = useLearningActions(work.session?.id);
  const [view, setView] = useState<View>('learn');
  const [teacher, setTeacher] = useState(false);
  const [panel, setPanel] = useState<StudyPanel>('chat');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const title = work.exercise?.exercise_id === 'c-file-001' ? '统计文件中的行数' : work.exercise?.title ?? 'C 编程练习';
  function navigate(next: View, section?: StudyPanel) { setView(next); if (section) setPanel(section); setSidebarOpen(false); }
  const size = new TextEncoder().encode(work.code).length;
  const tooLarge = size > 65536;
  const workspace = work.session?.workspace;
  const demo = work.exercise?.exercise_id === 'c-file-001' ? learning.capabilities?.reviewed_samples.find(item => item.title === '只统计换行符的示例') : undefined;
  const verified = !work.dirty && workspace && ((learning.capabilities?.workspace_version_id === workspace.id && learning.capabilities.verification_passed) || learning.runs.some(run => run.workspace_version_id === workspace.id && run.kind === 'verification' && run.status === 'finished' && run.outcome === 'passed'));
  const approvalBound = Boolean(workspace && learning.capabilities?.workspace_version_id === workspace.id);
  const codeApproved = (approvalBound && learning.capabilities?.current_code_approved) || learning.capabilities?.reviewed_samples.some(item => item.sha256 === workspace?.code_sha256);
  const publicRun = learning.runs.find(run => run.workspace_version_id === workspace?.id && run.kind === 'public');
  const verification = learning.runs.find(run => run.workspace_version_id === workspace?.id && run.kind === 'verification');
  let nextAction = '代码已保存，下一步点击“运行公开测试”。';
  if (work.loading) nextAction = '正在读取练习和已保存代码…';
  else if (work.busy) nextAction = '正在保存，请稍候…';
  else if (work.pending) nextAction = '先确认上次保存的结果。';
  else if (!work.session) nextAction = '第一步：点击“开始这道练习”。';
  else if (work.dirty) nextAction = '下一步：保存修改，再运行公开测试。';
  else if (learning.hasPending) nextAction = '上次操作结果待确认，请点击“重试上一次操作”。';
  else if (learning.loading) nextAction = '正在读取这个版本的运行和提示记录…';
  else if (verified) nextAction = '当前版本已验收，可在“学习记录”选择相关练习。';
  else if ([publicRun, verification].some(run => run && ['queued','running'].includes(run.status))) nextAction = '测试正在执行，可在运行结果中查看进度。';
  else if (!codeApproved && !approvalBound) nextAction = '正在确认当前版本的执行权限，请稍候…';
  else if (!codeApproved) nextAction = demo ? '这份代码尚待审阅；可载入演示错误体验，或在运行结果中查看待审编号。' : '这份代码尚待维护者审阅，请在运行结果中查看待审编号。';
  else if (verification?.outcome === 'infrastructure_error') nextAction = '验收服务暂未给出结论，请在运行结果中查看状态。';
  else if (verification?.status === 'finished' && verification.outcome !== 'passed') nextAction = '独立验收未通过，请检查边界情况，修改后重新运行。';
  else if (publicRun?.outcome === 'passed') nextAction = '公开用例已通过，下一步点击“独立验收”。';
  else if (publicRun?.outcome === 'infrastructure_error') nextAction = '执行服务暂未给出结论，请在运行结果中查看状态。';
  else if (publicRun?.status === 'finished') nextAction = '运行未通过：展开失败用例或编译输出，需要帮助时再提问。';

  return <div className="study-app" onKeyDown={event => { if (event.key === 'Escape' && sidebarOpen) { setSidebarOpen(false); document.getElementById('nav-toggle')?.focus(); } }}>
    <a className="skip" href="#main-content">跳到主要内容</a>
    <StudySidebar sessionId={work.session?.id} title={title} teacher={teacher} view={view} panel={panel} open={sidebarOpen} navigate={navigate} onClose={() => { setSidebarOpen(false); document.getElementById('nav-toggle')?.focus(); }} />
    <div className="study-main">
    <header className="topbar">
      <div className="topbar-title"><button id="nav-toggle" className="sidebar-toggle" aria-label="展开或收起学习导航" aria-controls="study-sidebar" aria-expanded={sidebarOpen} onClick={() => setSidebarOpen(!sidebarOpen)}>☰</button>
        <div><strong>{view === 'learn' ? title : views[view]}</strong><span className="header-caption">{view === 'learn' ? `C 语言 · 题目 v${work.exercise?.version ?? '1.0.0'}` : '你的学习工作区'}</span></div></div>
      <AccountPanel onTeacherChange={setTeacher} />
    </header>
    <main id="main-content" tabIndex={-1}>
      <h1 className="visually-hidden">{view === 'learn' ? title : views[view]}</h1>
      {work.loading && <div className="notice" role="status">正在读取练习和上次保存的代码…</div>}
      {work.error && <div className="notice error" role="alert"><span>{work.error}</span>
        {!work.session && <button onClick={() => void work.load()} disabled={work.loading}>重新连接</button>}</div>}

      <div id="learn-view" hidden={view !== 'learn'}>
      <nav className="workspace-tabs" aria-label="学习工作区标签">{(Object.keys(studyPanels) as StudyPanel[]).map(key => <button key={key} aria-pressed={panel === key} onClick={() => setPanel(key)}>{studyPanels[key]}</button>)}</nav>
      <div className="next-action" role="status"><span className="status-dot" aria-hidden="true" /><strong>{nextAction}</strong>{work.session && <button onClick={() => setPanel(work.dirty ? 'code' : 'tests')}>{work.dirty ? '去保存' : '查看运行'}</button>}</div>
      <div className="workspace" aria-busy={work.loading}>
        <section hidden={panel !== 'task'} className="panel" id="task-panel" aria-labelledby="task-title">
          <div className="panel-heading"><h2 id="task-title">题目与资料</h2></div>
          <div className="panel-body task-body">
            {work.exercise?.exercise_id === 'c-file-001' ? <><p className="task-lead">读取指定的文本文件，<br />输出它包含多少行。</p>
            <div className="example"><span>运行形式</span><pre>./main input.txt</pre><span>输出示例</span><pre>lines=2</pre></div>
            <h3>写之前，想一想</h3>
            <ul className="requirements"><li>空文件有 <code>0</code> 行。</li><li>最后一行可以没有换行符。</li>
              <li>空白行也算一行。</li><li>文件打不开时，要报告错误。</li></ul></> : <p>请阅读下方完整题目。当前课程使用 main.c，从命令行参数读取输入文件。</p>}
            <details><summary>完整题目与输入要求</summary><pre className="prose-text">{work.exercise?.statement ?? '正在加载…'}</pre></details>
            <h3>随时查阅的资料</h3>
            {work.exercise?.materials.map(material => <details className="material" key={material.id}>
              <summary>{material.content.split('\n').find(line => line.startsWith('# '))?.replace(/^#\s+/, '') ?? material.id} <span>v{material.version}</span></summary>
              <pre className="prose-text">{material.content}</pre></details>)}
          </div>
        </section>

        <section hidden={panel !== 'code'} className="panel code-panel" id="code-panel" aria-labelledby="code-title">
          <div className="panel-heading"><h2 id="code-title">main.c</h2>
            <span className="small-label">{work.pending ? '待确认' : work.dirty ? '未保存' : workspace ? `第 ${workspace.sequence} 版` : '待开始'}</span></div>
          <div className="editor-actions">
            {!work.session ? <button className="primary" onClick={work.start}
              disabled={work.loading || work.busy || !work.exercise || work.pending?.method === 'PUT'}>
              {work.busy ? '正在开始…' : work.pending?.method === 'PUT' ? '请先重新连接' : work.pending ? '重试开始练习' : '开始这道练习'} <span aria-hidden="true">→</span></button>
              : <button className="primary" onClick={work.save} disabled={work.busy || work.loading || work.conflict || tooLarge || (!work.dirty && !work.pending)}>
                {work.busy ? '正在保存…' : work.pending ? '重试同一次保存' : '保存代码'} <span aria-hidden="true">↗</span></button>}
            <span className="save-help">{work.session ? '每次保存，保留一个独立版本。' : '开始后即可编辑，起始代码会自动保存。'}</span>
            {demo && <button disabled={!work.session || work.busy || work.loading || Boolean(work.pending)} onClick={() => work.setCode(demo.code)}>载入演示错误</button>}
            {demo && <details className="sample-options"><summary>其他审核示例</summary>{learning.capabilities?.reviewed_samples.filter(item => item.sha256 !== demo.sha256).map(item => <button key={item.sha256} disabled={!work.session || work.busy || work.loading || Boolean(work.pending)} onClick={() => work.setCode(item.code)}>{item.title}</button>)}</details>}
          </div>
          <div className="editor-bar"><label htmlFor="code-editor"><span aria-hidden="true">C</span> main.c</label><span>UTF-8</span></div>
          <textarea id="code-editor" aria-describedby="editor-status" spellCheck={false} autoCapitalize="off" autoCorrect="off"
            readOnly={!work.session || work.busy || Boolean(work.pending)} value={work.code}
            onChange={event => work.setCode(event.target.value)} />
          <div className="editor-footer" id="editor-status"><span>{work.code.split('\n').length} 行</span>
            <span className={tooLarge ? 'size-error' : ''}>{size.toLocaleString()} / 65,536 字节</span></div>
          <p className="save-status" role="status">{work.message || '先读题，再开始。按自己的节奏完成练习。'}</p>
            {workspace && <details className="saved-details" open={work.conflict}><summary>保存详情 · 第 {workspace.sequence} 版</summary><div className="version-detail"><div><span>保存时间</span><time dateTime={workspace.created_at}>
              {new Date(workspace.created_at).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</time></div>
              <div><span>代码指纹</span><code title={workspace.code_sha256}>{workspace.code_sha256.slice(0, 12)}</code></div>
              <p>实际保存的代码：</p><pre className="prose-text">{workspace.code}</pre>
            </div></details>}
            {work.conflict && <div className="conflict"><h3>先对照，再继续</h3><p>编辑区保留了你的草稿。请对照上方新版本，合并需要的修改。</p>
              <button onClick={work.continueDraft}>已对照，保留草稿继续编辑</button></div>}
        </section>
      </div>
      <RuntimePanel session={work.session} dirty={work.dirty} blocked={work.busy || work.loading || Boolean(work.pending)} learning={learning} panel={panel} onStart={work.start} onOpenChat={() => setPanel('chat')} onOpenCode={() => setPanel('code')} onOpenTests={() => setPanel('tests')} />
      </div>
      <div id="history-view" hidden={view !== 'history'}><HistoryPanel active={view === 'history'} sessionId={work.session?.id} onRestore={code => { work.setCode(code); navigate('learn', 'code'); }} /></div>
      <div id="teacher-view" hidden={view !== 'teacher' || !teacher}>{teacher && <TeacherPanel active={view === 'teacher'} />}</div>
    </main>
    </div>
  </div>;
}
