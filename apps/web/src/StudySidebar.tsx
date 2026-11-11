import { useEffect, useRef, useState } from 'react';
import { api } from './api';

type Recent = { id: string; exercise_id: string; created_at: string };
type Lesson = { exercise_id: string; version: string; title: string };
export default function StudySidebar({ sessionId, teacher, view, open, navigate, onClose }: {
  sessionId?: string; teacher: boolean; view: string; open: boolean;
  navigate: (view: 'learn' | 'history' | 'teacher') => void;
  onClose: () => void;
}) {
  const closeButton = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (open) closeButton.current?.focus(); }, [open]);
  const [recent, setRecent] = useState<Recent[]>([]);
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [error, setError] = useState('');
  useEffect(() => {
    let cancelled = false;
    void Promise.all([api<{ items: Recent[] }>('/sessions?limit=5'), api<{ items: Lesson[] }>('/exercises')])
      .then(([sessions, courses]) => { if (!cancelled) { setRecent(sessions.items); setLessons(courses.items); setError(''); } })
      .catch(() => { if (!cancelled) setError('最近学习暂时无法读取，可在学习记录中刷新。'); });
    return () => { cancelled = true; };
  }, [sessionId]);
  const name = (id: string) => id === 'c-file-001' ? '文件行数统计' : lessons.find(item => item.exercise_id === id)?.title ?? id;
  return <aside id="study-sidebar" className={`study-sidebar ${open ? 'is-open' : ''}`}>
    <button ref={closeButton} className="sidebar-close" onClick={onClose}>关闭导航 ×</button>
    <a className="sidebar-brand" href="/">LabGuide</a>
    <a className="new-study" href="/?exercise=c-file-001&version=1.0.0"><span aria-hidden="true">＋</span> 新练习</a>
    <nav aria-label="当前练习"><button aria-current={view === 'learn' ? 'page' : undefined}
      onClick={() => navigate('learn')}>工作区</button></nav>
    <nav aria-label="可选练习"><p className="sidebar-caption">练习</p>{lessons.map(item => <a key={item.exercise_id}
      href={`/?exercise=${encodeURIComponent(item.exercise_id)}&version=${encodeURIComponent(item.version)}`}>{name(item.exercise_id)}</a>)}</nav>
    <nav className="recent-studies" aria-label="最近学习"><p className="sidebar-caption">最近学习</p>
      {error && <p className="quiet">{error}</p>}
      {!error && !recent.length && <p className="quiet">开始练习后，记录会出现在这里。</p>}
      {recent.map(item => <a key={item.id} href={`/?session=${item.id}`} aria-current={item.id === sessionId ? 'page' : undefined}>
        <span>{name(item.exercise_id)}</span><small>{new Date(item.created_at).toLocaleString('zh-CN', { month:'numeric', day:'numeric', hour:'2-digit', minute:'2-digit' })}</small></a>)}
    </nav>
    <nav className="sidebar-bottom" aria-label="管理与记录"><button aria-current={view === 'history' ? 'page' : undefined} onClick={() => navigate('history')}>学习记录</button>
      {teacher && <button aria-current={view === 'teacher' ? 'page' : undefined} onClick={() => navigate('teacher')}>教师工具</button>}</nav>
  </aside>;
}
