export interface TestResult { name: string; passed: boolean; stdout: string; stderr: string; expected_stdout: string; exit_code: number; timed_out: boolean; output_truncated: boolean }
export interface ExecutionRun {
  id: string; workspace_version_id: string; kind: 'public' | 'verification'; status: string;
  outcome: string | null; error_code: string | null; code_sha256: string; created_at: string;
  result: { compile?: { stderr: string }; tests?: TestResult[]; passed?: boolean | null; summary?: string } | null;
}
export interface Hint {
  id: string; workspace_version_id: string; status: string; message: string; error_code: string | null;
  hint_level: string; trace: { action: string; name?: string; model?: string; duration_ms?: number }[];
  result: { message: string; hypothesis: boolean; sources: { id: string; source_id: string; version: string; section: string; content: string }[] } | null;
}
export interface Capabilities { notice: string; current_code_approved: boolean; workspace_version_id: string | null; verification_passed: boolean; reviewed_samples: { title: string; sha256: string; code: string }[] }
export interface ModelStatus { configured: boolean; model: string; daily_used: number; daily_limit: number }
