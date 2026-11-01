import { useState } from 'react';
import { useWorkspace } from './useWorkspace';
import RuntimePanel from './RuntimePanel';
import AccountPanel from './AccountPanel';
import HistoryPanel from './HistoryPanel';
import TeacherPanel from './TeacherPanel';

const panelNames = { task: '题目与资料', code: '编写代码', evidence: '保存与反馈' };
type Panel = keyof typeof panelNames;

export default function App() {
  const work = useWorkspace();
  const [panel, setPanel] = useState<Panel>('code');
  const size = new TextEncoder().encode(work.code).length;
  const tooLarge = size > 65536;
  const workspace = work.session?.workspace;

  return <>
    <a className="skip" href="#code-editor">跳到代码编辑区</a>
    <header className="topbar">
      <a className="brand" href="/" aria-label="LabGuide 首页">Lab<span>Guide</span><span className="brand-mark">/</span></a>
      <div className="local-tag"><span aria-hidden="true">●</span> 本地学习工作区</div>
    </header>
    <main>
      <AccountPanel />
      <div className="intro">
        <div><p className="eyebrow">C FOUNDATIONS <span>/</span> EXERCISE 01</p>
          <h1>{work.exercise?.exercise_id === 'c-file-001' ? '统计文件中的行数' : work.exercise?.title ?? 'C 文件操作练习'}</h1>
          <p className="subtitle">阅读任务，观察运行证据，再逐步理解和修改。</p></div>
        <div className="lesson-meta"><span>C 语言 · 文件操作</span><span>练习版本 {work.exercise?.version ?? '1.0.0'}</span></div>
      </div>

      {work.loading && <div className="notice" role="status">正在读取练习和上次保存的代码…</div>}
      {work.error && <div className="notice error" role="alert"><span>{work.error}</span>
        {!work.session && <button onClick={() => void work.load()} disabled={work.loading}>重新连接</button>}</div>}

      <nav className="mobile-nav" aria-label="选择工作面板">
        {(Object.keys(panelNames) as Panel[]).map(name => <button key={name}
          aria-controls={`${name}-panel`} aria-pressed={panel === name}
          onClick={() => setPanel(name)}>{panelNames[name]}</button>)}
      </nav>

      <div className="workspace" aria-busy={work.loading}>
        <section className={`panel ${panel === 'task' ? 'active' : ''}`} id="task-panel" aria-labelledby="task-title">
          <div className="panel-heading"><h2 id="task-title"><span className="step">01</span> 理解任务</h2><span className="small-label">READ</span></div>
          <div className="panel-body task-body">
            {work.exercise?.exercise_id === 'c-file-001' ? <><p className="task-lead">读取指定的文本文件，<br />输出它包含多少行。</p>
            <div className="example"><span>运行形式</span><pre>./main input.txt</pre><span>输出示例</span><pre>lines=2</pre></div>
            <h3>写之前，想一想</h3>
            <ul className="requirements"><li>空文件有 <code>0</code> 行。</li><li>最后一行可以没有换行符。</li>
              <li>空白行也算一行。</li><li>文件打不开时，要报告错误。</li></ul></> : <p>请阅读下方完整题目。当前课程使用 main.c，从命令行参数读取输入文件。</p>}
            <details><summary>完整题目与输入要求</summary><pre className="prose-text">{work.exercise?.statement ?? '正在加载…'}</pre></details>
            <h3>随时查阅的资料</h3>
            {work.exercise?.materials.map((material, index) => <details className="material" key={material.id}>
              <summary>{index === 0 ? 'C 文件操作' : 'EOF 与行的边界'} <span>v{material.version}</span></summary>
              <pre className="prose-text">{material.content}</pre></details>)}
          </div>
        </section>

        <section className={`panel code-panel ${panel === 'code' ? 'active' : ''}`} id="code-panel" aria-labelledby="code-title">
          <div className="panel-heading"><h2 id="code-title"><span className="step">02</span> 编写与修改</h2>
            <span className="small-label">{work.pending ? '待确认' : work.dirty ? '未保存' : workspace ? `第 ${workspace.sequence} 版` : '待开始'}</span></div>
          <div className="editor-bar"><label htmlFor="code-editor"><span aria-hidden="true">C</span> main.c</label><span>UTF-8</span></div>
          <textarea id="code-editor" aria-describedby="editor-status" spellCheck={false} autoCapitalize="off" autoCorrect="off"
            readOnly={!work.session || work.busy || Boolean(work.pending)} value={work.code}
            onChange={event => work.setCode(event.target.value)} />
          <div className="editor-footer" id="editor-status"><span>{work.code.split('\n').length} 行</span>
            <span className={tooLarge ? 'size-error' : ''}>{size.toLocaleString()} / 65,536 字节</span></div>
          <div className="editor-actions">
            {!work.session ? <button className="primary" onClick={work.start}
              disabled={work.loading || work.busy || !work.exercise || work.pending?.method === 'PUT'}>
              {work.busy ? '正在开始…' : work.pending?.method === 'PUT' ? '请先重新连接' : work.pending ? '重试开始练习' : '开始这道练习'} <span aria-hidden="true">→</span></button>
              : <button className="primary" onClick={work.save} disabled={work.busy || work.loading || work.conflict || tooLarge || (!work.dirty && !work.pending)}>
                {work.busy ? '正在保存…' : work.pending ? '重试同一次保存' : '保存代码'} <span aria-hidden="true">↗</span></button>}
            <span className="save-help">{work.session ? '每次保存，保留一个独立版本。' : '开始后即可编辑，起始代码会自动保存。'}</span>
          </div>
          <p className="save-status" role="status">{work.message || '先读题，再开始。按自己的节奏完成练习。'}</p>
        </section>

        <section className={`panel ${panel === 'evidence' ? 'active' : ''}`} id="evidence-panel" aria-labelledby="evidence-title">
          <div className="panel-heading"><h2 id="evidence-title"><span className="step">03</span> 保存与反馈</h2><span className="small-label">REFLECT</span></div>
          <div className="panel-body">
            <div className="saved-state"><div className="state-icon" aria-hidden="true">{workspace ? '✓' : '○'}</div>
              <p className="eyebrow">{workspace ? '已保存的代码' : '准备好再开始'}</p>
              <h3>{workspace ? `第 ${workspace.sequence} 版，已留存。` : '每一步，都可以接着来。'}</h3>
              <p>{workspace ? '保存成功后，重新打开当前地址即可继续。' : '开始练习后，你的代码会随这次练习保存。'}</p>
            </div>
            {workspace && <div className="version-detail"><div><span>保存时间</span><time dateTime={workspace.created_at}>
              {new Date(workspace.created_at).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</time></div>
              <div><span>代码指纹</span><code title={workspace.code_sha256}>{workspace.code_sha256.slice(0, 12)}</code></div>
              <details open={work.conflict}><summary>查看已保存的代码</summary><pre className="prose-text">{workspace.code}</pre></details>
            </div>}
            {work.conflict && <div className="conflict"><h3>先对照，再继续</h3><p>编辑区保留了你的草稿。请对照上方新版本，合并需要的修改。</p>
              <button onClick={work.continueDraft}>已对照，保留草稿继续编辑</button></div>}
            <div className="next-capability"><h3>下一步：观察与理解</h3><p>保存后，在下方运行公开测试、获取有来源的提示，再独立验收。</p>
              <p className="quiet">每个结果只属于实际检查的代码版本。</p></div>
          </div>
        </section>
      </div>
      <RuntimePanel session={work.session} dirty={work.dirty} blocked={work.busy || work.loading || Boolean(work.pending)} onLoadSample={work.setCode} />
      <HistoryPanel sessionId={work.session?.id} onRestore={work.setCode} />
      <TeacherPanel />
      <div className="bottom-note"><span>先观察 <i>→</i> 再理解 <i>→</i> 修改 <i>→</i> 复验</span><span>本地开发版本 · 数据保存在这台 Mac</span></div>
    </main>
    <footer>LABGUIDE <span>让每次修改都有依据。</span></footer>
  </>;
}
