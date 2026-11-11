import { useEffect, useRef, useState } from 'react';
import { api } from './api';
import { exerciseName, runResult, shortTime } from './labels';

type Recent = { id: string; exercise_id: string; created_at: string;
  version_sequence?: number; updated_at?: string; latest_outcome?: string | null };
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
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    let cancelled = false;
    void Promise.all([api<{ items: Recent[] }>('/sessions?limit=5'), api<{ items: Lesson[] }>('/exercises')])
      .then(([sessions, courses]) => { if (!cancelled) { setRecent(sessions.items); setLessons(courses.items); setError(''); setLoaded(true); } })
      .catch(() => { if (!cancelled) { setError('最近学习暂时无法读取，可在学习记录中刷新。'); setLoaded(true); } });
    return () => { cancelled = true; };
  }, [sessionId]);
  const name = (id: string) => exerciseName(id, lessons.find(item => item.exercise_id === id)?.title);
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
      {!loaded && <p className="quiet">正在读取…</p>}
      {loaded && !error && !recent.length && <p className="quiet">开始练习后，记录会出现在这里。</p>}
      {recent.map(item => <a key={item.id} href={`/?session=${item.id}`} aria-current={item.id === sessionId ? 'page' : undefined}>
        <span>{name(item.exercise_id)}</span>
        <small>{[item.version_sequence ? '第 ' + item.version_sequence + ' 版' : '',
          // 旧版 API 不返回该字段时不显示，避免把“未知”写成“未运行”。
          item.latest_outcome ? runResult[item.latest_outcome] ?? '' : item.latest_outcome === null ? '未运行' : '',
          shortTime(item.updated_at ?? item.created_at)].filter(Boolean).join(' · ')}</small></a>)}
    </nav>
    <nav className="sidebar-bottom" aria-label="管理与记录"><button aria-current={view === 'history' ? 'page' : undefined} onClick={() => navigate('history')}>学习记录</button>
      {teacher && <button aria-current={view === 'teacher' ? 'page' : undefined} onClick={() => navigate('teacher')}>教师工具</button>}</nav>
  </aside>;
}
