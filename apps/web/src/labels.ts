// 侧栏、标题与学习记录共用的中文名称，避免同一道题出现多个名字。
const exerciseNames: Record<string, string> = { 'c-file-001': '统计文件中的行数' };

export function exerciseName(id: string | undefined, title?: string) {
  return (id && exerciseNames[id]) ?? title ?? id ?? 'C 编程练习';
}

export const runResult: Record<string, string> = {
  passed: '通过', test_failed: '用例未通过', compile_error: '编译失败', runtime_error: '运行出错',
  time_limit_exceeded: '运行超时', memory_limit_exceeded: '超出内存限制',
  output_limit_exceeded: '输出过长', infrastructure_error: '运行服务不可用',
  queued: '排队中', running: '运行中', cancelled: '已取消', failed: '运行服务不可用',
};

export function shortTime(value: string) {
  return new Date(value).toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}
