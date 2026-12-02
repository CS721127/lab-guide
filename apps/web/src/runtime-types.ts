export interface TestResult { name: string; passed: boolean; stdout: string; stderr: string; expected_stdout: string; exit_code: number; timed_out: boolean; output_truncated: boolean }
export interface ExecutionRun {
  id: string; workspace_version_id: string; kind: 'public' | 'verification'; status: string;
  outcome: string | null; error_code: string | null; code_sha256: string; created_at: string; finished_at?: string | null;
  insights?: { code: string; message: string; cases?: string[]; line?: number }[];
  toolchain_id?: string | null;
  result: { compile?: { stderr: string; toolchain?: { id: string; label: string; version: string } };
    tests?: TestResult[]; passed?: boolean | null; summary?: string; probes_pending?: boolean;
    probes?: { name: string; input_file: string; stdout: string; stderr: string; exit_code: number; timed_out: boolean }[] } | null;
}
export interface Hint {
  id: string; workspace_version_id: string; status: string; message: string; error_code: string | null;
  origin?: 'question' | 'auto_review';
  project_context: ProjectDeclaration | null;
  hint_level: string; trace: { action: string; name?: string; model?: string; provider?: string; duration_ms?: number; basis?: ProjectBasis; routing?: { provider: string; reason: string }[] }[];
  result: {
    message: string; hypothesis: boolean;
    learning?: { stage: string; focus: string; next_question: string };
    sources: { id: string; ref?: string; source_id: string; version: string; section: string; content: string }[];
  } | null;
}
export interface Toolchain { id: string; label: string; compiler: string; standard: string; default: boolean; available: boolean }
export interface Capabilities { arbitrary_execution_enabled: boolean; current_code_approved: boolean; workspace_version_id: string | null; reviewed_samples: { title: string; sha256: string; code: string }[]; toolchains?: Toolchain[] }
export interface ModelStatus {
  configured: boolean; model: string; daily_used: number; daily_limit: number;
  personal_used: number; personal_limit: number; allowed_providers: string[]; notice: string;
  providers: { id: string; model: string; state: string; quality: string; daily_used: number; local_rpd: number; cooldown_until: string | null; latency_ms: number | null }[];
}
export interface ProjectDeclaration { id: string; created_at: string; goal: string; current_work: string; blocker: string }
export interface ProjectBasis {
  task: { exercise_id: string; version: string; title: string; language: string; entrypoint: string };
  workspace: { id: string; sequence: number; code_sha256: string };
  declaration: ProjectDeclaration | null;
  public_execution: { id: string; status: string; outcome: string | null } | null;
  independent_verification_passed: boolean;
}
