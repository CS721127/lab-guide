export interface Workspace {
  id: string;
  session_id: string;
  sequence: number;
  code: string;
  code_sha256: string;
  created_at: string;
}

export interface Exercise {
  exercise_id: string;
  version: string;
  title: string;
  statement: string;
  starter_code: string;
  materials: { id: string; version: string; content: string }[];
  public_tests: { name: string; input_file: string; expected_stdout: string }[];
}

export interface LearningSession {
  id: string;
  exercise_id: string;
  exercise_version: string;
  current_workspace_version_id: string;
  exercise: Exercise;
  workspace: Workspace;
}

export class RequestError extends Error {
  constructor(public code: string, public status: number) {
    super(code);
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, { ...init, cache: 'no-store' });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new RequestError(body?.error?.code ?? 'service_unavailable', response.status);
  }
  return response.json() as Promise<T>;
}
