import { useEffect, useState } from 'react';
import { api } from './api';

type Summary = { attempted: number; completed: number; median_duration_ms: number; observed_total_tokens: number;
  manually_reviewed: number; diagnosis_accuracy: number | null };
type Report = { id: string; status: string; model?: string; profiles: Record<string, Summary> };
type Reports = { items: Report[]; scope: string };
const reportNames: Record<string, string> = {
  'development-baseline-2026-11-01': '早期基线：10个开发样例 · 11月1日',
  'development-ablation-2026-11-03': '四种配置对照：4个样例 · 11月3日',
};

export default function EvaluationPanel({ active }: { active: boolean }) {
  const [reports, setReports] = useState<Reports>({ items: [], scope: '' }); const [status, setStatus] = useState('');
  async function refresh() { setReports(await api<Reports>('/teacher/evaluations')); setStatus(''); }
  useEffect(() => { if (active) void refresh().catch(() => setStatus('实验报告暂时无法读取。')); }, [active]);
  return <div className="panel-body"><div className="panel-heading"><h3>开发实验对照</h3>
    <button onClick={() => void refresh().catch(() => setStatus('实验报告暂时无法读取。'))}>刷新实验报告</button></div>
    <p>{reports.scope}</p><p className="quiet">B0：任务与代码；B1：加资料；B2：加公开执行证据；B3：再加固定历史/检查点与验收布尔状态。请求完成不等于提示正确，正式系统多回合对照另行进行。</p>
    {reports.items.map(report => <details key={report.id}><summary>{reportNames[report.id] ?? report.id} {report.status !== 'available' ? '· 暂未就绪' : ''}</summary>
      <p className="quiet">{report.id} · {report.model}</p><div className="evaluation-table"><table><caption>本批观测；失败计入总请求，费用未知</caption>
        <thead><tr><th scope="col">配置</th><th scope="col">完成/尝试</th><th scope="col">失败</th><th scope="col">中位耗时</th><th scope="col">已报告token</th><th scope="col">人工评阅</th><th scope="col">诊断准确率</th></tr></thead>
        <tbody>{Object.entries(report.profiles).map(([profile, summary]) => <tr key={profile}><th scope="row">{profile}</th>
          <td>{summary.completed}/{summary.attempted}</td><td>{summary.attempted - summary.completed}</td><td>{(summary.median_duration_ms / 1000).toFixed(1)}秒</td>
          <td>{summary.observed_total_tokens}</td><td>{summary.manually_reviewed}</td><td>{summary.diagnosis_accuracy === null ? '未独立评阅' : `${(100 * summary.diagnosis_accuracy).toFixed(1)}%`}</td>
        </tr>)}</tbody>
      </table></div></details>)}{status && <p role="status">{status}</p>}
  </div>;
}
