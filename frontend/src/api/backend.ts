const API_BASE_URL = 'http://localhost:8000/api';

// --- Tipi di risposta del backend ---

export interface Project {
  id: number;
  name: string;
  project_path: string;
  user_id?: string;
  consent_granted: boolean;
}

export interface ProjectResponse {
  id: number;
  name: string;
  project_path: string;
  status: string;
  consent_required: boolean;
  consent_granted: boolean;
}

export interface ProjectUpdateResponse {
  id: number;
  name: string;
  project_path: string;
  user_id?: string;
  consent_granted: boolean;
  path_changed: boolean;
  status: string;
  message: string;
}

export interface ProjectPathInspectEntry {
  name: string;
  type: 'folder' | 'file';
}

export interface ProjectPathMarkdownFile {
  path: string;
  size: number;
  content: string;
  truncated: boolean;
}

export interface ProjectPathInspectResponse {
  project_id: number;
  input_path: string;
  resolved_path: string;
  exists: boolean;
  is_dir: boolean;
  is_empty: boolean;
  error: string | null;
  entries: ProjectPathInspectEntry[];
  entries_truncated: boolean;
  file_count: number;
  folder_count: number;
  markdown_files: ProjectPathMarkdownFile[];
  markdown_truncated: boolean;
}

export interface ConsentResponse {
  project_id: number;
  consent_granted: boolean;
  version?: string;
  status?: string;
}

interface VersionResponse {
  version: string;
}

interface ProjectListResponse {
  projects: Project[];
}

interface FileListResponse {
  files: string[];
}

interface FileContentResponse {
  filename: string;
  content: string;
}

export interface TreeEntry {
  name: string;
  path: string;
  type: 'folder' | 'file';
  children?: TreeEntry[];
}

interface TreeResponse {
  tree: TreeEntry[];
}

export type HistoryAction =
  | 'created'
  | 'modified'
  | 'deleted'
  | 'restored'
  | 'renamed'
  | 'folder_created'
  | 'folder_renamed'
  | 'folder_deleted';

export interface FileHistoryEntry {
  id: number;
  action: HistoryAction | string;
  path: string;
  new_path: string | null;
  source: string;
  detail: string;
  timestamp: string;
  can_restore?: boolean;
}

interface HistoryResponse {
  history: FileHistoryEntry[];
}

export interface PendingAction {
  id: number;
  tool: string;
  filename: string | null;
  arguments: Record<string, unknown>;
  diff: string;
  summary: string;
  status: string;
  created_at: string;
}

export interface PendingActionResult {
  ok: boolean;
  tool: string;
  filename?: string | null;
  message: string;
  created?: boolean;
  [key: string]: unknown;
}

export interface PendingApproveResponse {
  status: string;
  action_id: number;
  result: PendingActionResult;
}

export interface FileMatch {
  path: string;
  name: string;
  type: string;
}

export interface ContentMatch {
  path: string;
  line: number;
  text: string;
}

export interface SearchResponse {
  query: string;
  file_matches: FileMatch[];
  content_matches: ContentMatch[];
}

export interface AgentAction {
  tool: string;
  filename: string | null;
  ok: boolean;
  message: string;
  created?: boolean;
  pending?: boolean;
  action_id?: number | null;
}

export interface ChatResponse {
  query: string;
  response: string;
  actions?: AgentAction[];
  pending_actions?: PendingAction[];
  written_files?: string[];
  agent_source: string;
  agent_engine?: string;
  agent_model?: string | null;
  context_files: string[];
}

export interface ChatStreamMetrics {
  elapsed_ms?: number;
  first_token_ms?: number;
  chunks?: number;
  total_duration_ns?: number;
  load_duration_ns?: number;
  prompt_eval_count?: number;
  prompt_eval_duration_ns?: number;
  eval_count?: number;
  eval_duration_ns?: number;
  tokens_per_second?: number;
  prompt_tokens?: number;
  fallback?: boolean;
}

export type ChatStreamEvent =
  | { type: 'meta'; engine: string; model: string | null }
  | { type: 'token'; content: string }
  | { type: 'done'; metrics?: ChatStreamMetrics }
  | { type: 'error'; error: string };

export interface BenchmarkHardware {
  platform: { system: string; release: string; machine: string; python: string };
  cpu: { model: string | null; logical_cores: number | null };
  memory: { total_gb: number | null };
  gpus: Array<{ name: string; vram_mb: number | null }>;
}

export interface BenchmarkMetrics {
  elapsed_ms: number;
  first_token_ms?: number;
  chunks?: number;
  response_chars?: number;
  eval_count?: number;
  eval_duration_ns?: number;
  total_duration_ns?: number;
  tokens_per_second?: number;
  tps_source?: 'provider' | 'estimated';
  prompt_tokens?: number;
  fallback?: boolean;
}

export interface BenchmarkRun {
  id: number;
  engine: string;
  model: string;
  status: 'ok' | 'error';
  prompt: string;
  metrics: BenchmarkMetrics | null;
  hardware: BenchmarkHardware | null;
  error: string | null;
  created_at: string;
}

export interface BenchmarkRunPayload {
  engine?: string;
  model?: string;
  prompt?: string;
  max_tokens?: number;
}

export interface SandboxToolchain {
  label: string;
  extensions: string[];
  available: boolean;
  binaries: Record<string, string | null>;
  source?: 'project' | 'localforge' | string;
}

export interface SandboxDetection {
  languages: Record<string, string[]>;
  build_files: string[];
}

export interface SandboxRunRequest {
  language: string;
  action: 'compile' | 'run' | 'test';
  file?: string;
  command?: string[];
  timeout?: number;
}

export interface SandboxProposal {
  status: 'pending' | 'blocked';
  action_id?: number;
  command: string[];
  error?: string;
  pending_action?: PendingAction;
}

export interface SandboxRunRecord {
  id: number;
  language: string | null;
  action: string;
  command: string[];
  status: 'ok' | 'failed' | 'timeout' | 'blocked';
  exit_code: number | null;
  stdout: string;
  stderr: string;
  truncated: boolean;
  duration_ms: number;
  created_at: string;
}

export type SandboxStreamEvent =
  | {
      type: 'meta';
      action_id: number;
      tool: string;
      filename?: string | null;
      arguments?: Record<string, unknown>;
    }
  | { type: 'stdout'; text: string }
  | { type: 'stderr'; text: string }
  | { type: 'done'; result: PendingActionResult }
  | { type: 'error'; error: string };

export type SandboxTerminalServerEvent =
  | {
      type: 'meta';
      session_id?: string;
      action_id: number;
      tool: string;
      filename?: string | null;
      arguments?: Record<string, unknown>;
      command?: string[];
      pty?: string;
    }
  | { type: 'stdout'; text: string }
  | { type: 'stderr'; text: string }
  | { type: 'done'; result: PendingActionResult }
  | { type: 'error'; error: string };

export interface SandboxTerminalCloseInfo {
  code: number;
  reason: string;
}

export interface SandboxTerminalConnection {
  sendInput(data: string): void;
  resize(cols: number, rows: number): void;
  stop(): void;
  close(): void;
}

export interface PluginCapabilities {
  tools: boolean;
  stream: boolean;
}

export interface PluginRecord {
  plugin_id: string;
  name: string;
  version: string;
  description: string;
  kind: 'openai_compatible' | 'ollama_compatible';
  base_url: string;
  model: string;
  capabilities: PluginCapabilities;
  timeout: number;
  enabled: boolean;
  has_api_key: boolean;
  api_key_masked: string;
  created_at: string;
  updated_at: string;
}

export interface PluginManifestPayload {
  plugin_id?: string;
  name: string;
  version?: string;
  description?: string;
  kind?: 'openai_compatible' | 'ollama_compatible';
  base_url: string;
  model: string;
  api_key?: string;
  capabilities?: string[];
  timeout?: number;
  enabled?: boolean;
}

export interface AgentModel {
  id: string;
  label: string;
}

export interface AgentModelsInfo {
  engine: string;
  name?: string;
  kind?: 'local' | 'cloud' | string;
  available: boolean;
  models: AgentModel[];
  error: string | null;
}

export interface AgentModelsResponse {
  agents: AgentModelsInfo[];
}

export type AppLanguage = 'en' | 'it';

export interface CloudAI {
  id: number;
  name: string;
  provider: string;
  base_url: string;
  model: string;
  enabled: boolean;
  has_api_key: boolean;
  api_key_masked: string;
  created_at: string;
  updated_at: string;
}

export interface AppSettings {
  language: AppLanguage | string;
  default_local_ai: string;
  cloud_ais: CloudAI[];
}

export interface CloudAIPayload {
  name: string;
  provider?: string;
  base_url: string;
  model: string;
  api_key?: string;
  enabled?: boolean;
}

interface ClipboardResponse {
  query: string;
  response: string;
  actions?: AgentAction[];
  pending_actions?: PendingAction[];
  written_files?: string[];
  input_source: string;
}

interface StatusMessageResponse {
  status: string;
  message: string;
}

// --- Helper per chiamate HTTP con gestione errori ---

async function parseError(response: Response): Promise<string> {
  try {
    const data = await response.json();
    if (typeof data.detail === 'string') {
      return data.detail;
    }
    if (Array.isArray(data.detail)) {
      return data.detail
        .map((item: { msg?: string }) => item.msg ?? JSON.stringify(item))
        .join('; ');
    }
    return JSON.stringify(data);
  } catch {
    return `Errore HTTP ${response.status}`;
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, options);

  if (!response.ok) {
    const detail = await parseError(response);
    throw new Error(detail);
  }

  return response.json() as Promise<T>;
}

// --- Progetti e consenso ---

export const getVersionApi = async (): Promise<string> => {
  const data = await request<VersionResponse>('/version');
  return data.version;
};

export interface BrowseFolderEntry {
  name: string;
  path: string;
}

export interface BrowseFoldersResponse {
  root: string;
  current: string;
  current_absolute: string;
  parent: string | null;
  folders: BrowseFolderEntry[];
  created?: string;
}

export const listBrowseFoldersApi = async (path: string = ''): Promise<BrowseFoldersResponse> => {
  return request<BrowseFoldersResponse>(
    `/browse-folders${path ? `?path=${encodeURIComponent(path)}` : ''}`
  );
};

export const createBrowseFolderApi = async (
  path: string,
  name: string
): Promise<BrowseFoldersResponse> => {
  return request<BrowseFoldersResponse>('/browse-folders/create', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path, name }),
  });
};

export const listProjectsApi = async (): Promise<Project[]> => {
  const data = await request<ProjectListResponse>('/projects');
  return data.projects;
};

export const createProjectApi = async (
  projectName: string,
  projectPath: string,
  userId: string
): Promise<ProjectResponse> => {
  return request<ProjectResponse>('/project/create', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      project_name: projectName,
      project_path: projectPath,
      user_id: userId,
    }),
  });
};

export const grantConsentApi = async (
  projectId: number,
  userId?: string
): Promise<{ status: string; consent_granted: boolean; version?: string }> => {
  return request(`/project/${projectId}/consent`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(userId ? { user_id: userId } : {}),
  });
};

export const deleteProjectApi = async (
  projectId: number,
  deleteFiles: boolean = false
): Promise<{ status: string; id: number; files_deleted: boolean; message: string }> => {
  return request(`/project/${projectId}?delete_files=${deleteFiles ? 'true' : 'false'}`, {
    method: 'DELETE',
  });
};

export const getConsentStatusApi = async (
  projectId: number
): Promise<ConsentResponse> => {
  return request<ConsentResponse>(`/project/${projectId}/consent_status`);
};

// --- Filesystem ---

const encodeFilePath = (filename: string): string =>
  filename
    .split('/')
    .map((segment) => encodeURIComponent(segment))
    .join('/');

export const listFilesApi = async (projectId: number): Promise<string[]> => {
  const data = await request<FileListResponse>(`/project/${projectId}/files`);
  return data.files;
};

export const getProjectTreeApi = async (projectId: number): Promise<TreeEntry[]> => {
  const data = await request<TreeResponse>(`/project/${projectId}/tree`);
  return data.tree;
};

export const getProjectHistoryApi = async (projectId: number): Promise<FileHistoryEntry[]> => {
  const data = await request<HistoryResponse>(`/project/${projectId}/history`);
  return data.history;
};

export const restoreHistoryEntryApi = async (
  projectId: number,
  historyId: number
): Promise<{ status: string; path: string; message: string }> => {
  return request(`/project/${projectId}/history/${historyId}/restore`, {
    method: 'POST',
  });
};

export const createFileApi = async (
  projectId: number,
  folder: string,
  filename: string,
  content: string = ''
): Promise<{ status: string; path: string; message: string }> => {
  return request(`/project/${projectId}/files/create`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ folder, filename, content }),
  });
};

export const createFolderApi = async (
  projectId: number,
  parent: string,
  name: string
): Promise<{ status: string; path: string; message: string }> => {
  return request(`/project/${projectId}/folders/create`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ parent, name }),
  });
};

export const renameFileApi = async (
  projectId: number,
  filePath: string,
  newName: string
): Promise<{ status: string; old_path: string; new_path: string; message: string }> => {
  return request(`/project/${projectId}/files/rename`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: filePath, new_name: newName }),
  });
};

export const deleteFileApi = async (
  projectId: number,
  filePath: string
): Promise<{ status: string; path: string; message: string }> => {
  return request(`/project/${projectId}/files/delete`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: filePath }),
  });
};

export const searchProjectApi = async (
  projectId: number,
  query: string
): Promise<SearchResponse> => {
  return request<SearchResponse>(
    `/project/${projectId}/search?q=${encodeURIComponent(query)}`
  );
};

export const getPendingActionsApi = async (projectId: number): Promise<PendingAction[]> => {
  const data = await request<{ pending_actions: PendingAction[] }>(
    `/project/${projectId}/pending_actions`
  );
  return data.pending_actions;
};

export const approvePendingActionApi = async (
  projectId: number,
  actionId: number
): Promise<PendingApproveResponse> => {
  return request<PendingApproveResponse>(
    `/project/${projectId}/pending_actions/${actionId}/approve`,
    { method: 'POST' }
  );
};

export const rejectPendingActionApi = async (
  projectId: number,
  actionId: number
): Promise<{ status: string; action_id: number; message: string }> => {
  return request(`/project/${projectId}/pending_actions/${actionId}/reject`, {
    method: 'POST',
  });
};

export const renameFolderApi = async (
  projectId: number,
  folderPath: string,
  newName: string
): Promise<{ status: string; old_path: string; new_path: string; message: string }> => {
  return request(`/project/${projectId}/folders/rename`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: folderPath, new_name: newName }),
  });
};

export const deleteFolderApi = async (
  projectId: number,
  folderPath: string
): Promise<{ status: string; path: string; message: string }> => {
  return request(`/project/${projectId}/folders/delete`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: folderPath }),
  });
};

export const readFileContentApi = async (
  projectId: number,
  filename: string
): Promise<string> => {
  const data = await request<FileContentResponse>(
    `/project/${projectId}/files/${encodeFilePath(filename)}`
  );
  return data.content;
};

export const writeFileContentApi = async (
  projectId: number,
  filename: string,
  content: string
): Promise<StatusMessageResponse> => {
  // Il backend si aspetta una stringa JSON raw come body (parametro Body singolo)
  return request<StatusMessageResponse>(
    `/project/${projectId}/files/${encodeFilePath(filename)}/write`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(content),
    }
  );
};

export const editFileContentApi = async (
  projectId: number,
  filename: string,
  oldString: string,
  newString: string
): Promise<StatusMessageResponse> => {
  return request<StatusMessageResponse>(
    `/project/${projectId}/files/${encodeFilePath(filename)}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ old_string: oldString, new_string: newString }),
    }
  );
};

// --- Input: allegati e clipboard ---

export const uploadAttachmentApi = async (
  projectId: number,
  file: File
): Promise<StatusMessageResponse> => {
  const formData = new FormData();
  formData.append('file', file);

  return request<StatusMessageResponse>(`/input/attach/${projectId}`, {
    method: 'POST',
    body: formData,
  });
};

export const sendClipboardApi = async (
  projectId: number,
  clipboardText: string
): Promise<ClipboardResponse> => {
  // Il backend si aspetta una stringa JSON raw come body (parametro Body singolo)
  return request<ClipboardResponse>(`/input/clipboard/${projectId}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(clipboardText),
  });
};

// --- Agente / Chat ---

export const listAgentModelsApi = async (): Promise<AgentModelsResponse> => {
  return request<AgentModelsResponse>('/agents/models');
};

export const getSettingsApi = async (): Promise<AppSettings> => {
  return request<AppSettings>('/settings');
};

export const updateSettingsApi = async (payload: {
  language?: string;
  default_local_ai?: string;
}): Promise<AppSettings> => {
  return request<AppSettings>('/settings', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
};

export const createCloudAiApi = async (
  payload: CloudAIPayload
): Promise<{ status: string; cloud_ai: CloudAI; settings: AppSettings }> => {
  return request('/settings/cloud-ais', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
};

export const updateCloudAiApi = async (
  cloudId: number,
  payload: Partial<CloudAIPayload>
): Promise<{ status: string; cloud_ai: CloudAI; settings: AppSettings }> => {
  return request(`/settings/cloud-ais/${cloudId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
};

export const deleteCloudAiApi = async (
  cloudId: number
): Promise<{ status: string; id: number; settings: AppSettings }> => {
  return request(`/settings/cloud-ais/${cloudId}`, { method: 'DELETE' });
};

export const updateProjectSettingsApi = async (
  projectId: number,
  payload: { name?: string; project_path?: string }
): Promise<ProjectUpdateResponse> => {
  return request<ProjectUpdateResponse>(`/project/${projectId}/settings`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
};

export const inspectProjectPathApi = async (
  projectId: number,
  projectPath: string
): Promise<ProjectPathInspectResponse> => {
  return request<ProjectPathInspectResponse>(`/project/${projectId}/inspect-path`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ project_path: projectPath }),
  });
};

export const sendChatQueryApi = async (
  projectId: number,
  query: string,
  fileFilenames: string[],
  engine?: string,
  model?: string
): Promise<ChatResponse> => {
  const body: Record<string, unknown> = {
    query,
    file_filenames: fileFilenames,
  };
  if (engine) body.engine = engine;
  if (model) body.model = model;

  return request<ChatResponse>(`/project/${projectId}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
};

export const sendChatQueryStreamApi = async (
  projectId: number,
  query: string,
  fileFilenames: string[],
  engine?: string,
  model?: string,
  onEvent?: (event: ChatStreamEvent) => void,
  signal?: AbortSignal
): Promise<void> => {
  const body: Record<string, unknown> = {
    query,
    file_filenames: fileFilenames,
  };
  if (engine) body.engine = engine;
  if (model) body.model = model;

  const response = await fetch(`${API_BASE_URL}/project/${projectId}/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  });

  if (!response.ok) {
    const detail = await parseError(response);
    throw new Error(detail);
  }
  if (!response.body) {
    throw new Error('Streaming non supportato dal browser.');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const handleFrame = (frame: string) => {
    const dataLines = frame
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trim())
      .filter(Boolean);
    for (const payload of dataLines) {
      try {
        const event = JSON.parse(payload) as ChatStreamEvent;
        onEvent?.(event);
      } catch {
        onEvent?.({ type: 'error', error: 'Evento SSE non valido.' });
      }
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundary = buffer.indexOf('\n\n');
    while (boundary !== -1) {
      handleFrame(buffer.slice(0, boundary));
      buffer = buffer.slice(boundary + 2);
      boundary = buffer.indexOf('\n\n');
    }
  }
  buffer += decoder.decode();
  if (buffer.trim()) {
    handleFrame(buffer);
  }
};

// --- Benchmark (P3) ---

export const getBenchmarkHardwareApi = async (): Promise<BenchmarkHardware> => {
  return request<BenchmarkHardware>('/benchmark/hardware');
};

export const runBenchmarkApi = async (
  payload: BenchmarkRunPayload
): Promise<BenchmarkRun> => {
  return request<BenchmarkRun>('/benchmark/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
};

export const listBenchmarkRunsApi = async (limit: number = 50): Promise<BenchmarkRun[]> => {
  const data = await request<{ runs: BenchmarkRun[] }>(`/benchmark/runs?limit=${limit}`);
  return data.runs;
};

export const clearBenchmarkRunsApi = async (): Promise<{ status: string; deleted: number }> => {
  return request<{ status: string; deleted: number }>('/benchmark/runs', {
    method: 'DELETE',
  });
};

// --- Sandbox CLI (P5) ---

export const getSandboxToolchainsApi = async (
  projectId: number
): Promise<Record<string, SandboxToolchain>> => {
  const data = await request<{ toolchains: Record<string, SandboxToolchain> }>(
    `/project/${projectId}/sandbox/toolchains`
  );
  return data.toolchains;
};

export const detectSandboxProjectApi = async (
  projectId: number
): Promise<SandboxDetection> => {
  return request<SandboxDetection>(`/project/${projectId}/sandbox/detect`);
};

export const proposeSandboxRunApi = async (
  projectId: number,
  payload: SandboxRunRequest
): Promise<SandboxProposal> => {
  return request<SandboxProposal>(`/project/${projectId}/sandbox/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
};

export const getSandboxHistoryApi = async (
  projectId: number,
  limit: number = 50
): Promise<SandboxRunRecord[]> => {
  const data = await request<{ runs: SandboxRunRecord[] }>(
    `/project/${projectId}/sandbox/history?limit=${limit}`
  );
  return data.runs;
};

export const approvePendingActionStreamApi = async (
  projectId: number,
  actionId: number,
  onEvent?: (event: SandboxStreamEvent) => void,
  signal?: AbortSignal
): Promise<SandboxStreamEvent | null> => {
  const response = await fetch(
    `${API_BASE_URL}/project/${projectId}/pending_actions/${actionId}/approve/stream`,
    {
      method: 'POST',
      headers: { Accept: 'text/event-stream' },
      signal,
    }
  );

  if (!response.ok) {
    const detail = await parseError(response);
    throw new Error(detail);
  }
  if (!response.body) {
    throw new Error('Streaming non supportato dal browser.');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let finalEvent: SandboxStreamEvent | null = null;

  const handleFrame = (frame: string) => {
    const dataLines = frame
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trim())
      .filter(Boolean);
    for (const payload of dataLines) {
      try {
        const event = JSON.parse(payload) as SandboxStreamEvent;
        if (event.type === 'done' || event.type === 'error') {
          finalEvent = event;
        }
        onEvent?.(event);
      } catch {
        const errorEvent: SandboxStreamEvent = {
          type: 'error',
          error: 'Evento SSE non valido.',
        };
        finalEvent = errorEvent;
        onEvent?.(errorEvent);
      }
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundary = buffer.indexOf('\n\n');
    while (boundary !== -1) {
      handleFrame(buffer.slice(0, boundary));
      buffer = buffer.slice(boundary + 2);
      boundary = buffer.indexOf('\n\n');
    }
  }
  buffer += decoder.decode();
  if (buffer.trim()) {
    handleFrame(buffer);
  }
  return finalEvent;
};

export const connectSandboxTerminalApi = (
  projectId: number,
  actionId: number,
  onEvent: (event: SandboxTerminalServerEvent) => void,
  onClose?: (info: SandboxTerminalCloseInfo) => void
): SandboxTerminalConnection => {
  const wsBase = API_BASE_URL.replace(/^http/i, 'ws');
  const socket = new WebSocket(
    `${wsBase}/project/${projectId}/pending_actions/${actionId}/terminal`
  );
  const pendingFrames: string[] = [];
  let closed = false;
  let closeNotified = false;

  const notifyClose = (code: number, reason: string) => {
    if (closeNotified) return;
    closeNotified = true;
    onClose?.({ code, reason });
  };

  socket.onopen = () => {
    while (pendingFrames.length > 0 && socket.readyState === WebSocket.OPEN) {
      const frame = pendingFrames.shift();
      if (frame !== undefined) {
        socket.send(frame);
      }
    }
  };

  socket.onmessage = (messageEvent) => {
    if (typeof messageEvent.data !== 'string') return;
    try {
      const parsed = JSON.parse(messageEvent.data) as SandboxTerminalServerEvent;
      if (parsed && typeof parsed === 'object' && typeof parsed.type === 'string') {
        onEvent(parsed);
      }
    } catch {
      onEvent({ type: 'error', error: 'Evento terminale non valido.' });
    }
  };

  socket.onclose = (closeEvent) => {
    pendingFrames.length = 0;
    notifyClose(closeEvent.code, closeEvent.reason || '');
  };

  const send = (payload: Record<string, unknown>) => {
    if (closed) return;
    const raw = JSON.stringify(payload);
    if (socket.readyState === WebSocket.OPEN) {
      socket.send(raw);
    } else if (socket.readyState === WebSocket.CONNECTING) {
      pendingFrames.push(raw);
    }
  };

  return {
    sendInput: (data: string) => {
      if (data) send({ type: 'input', data });
    },
    resize: (cols: number, rows: number) => {
      send({ type: 'resize', cols, rows });
    },
    stop: () => {
      send({ type: 'stop' });
    },
    close: () => {
      if (closed) return;
      closed = true;
      pendingFrames.length = 0;
      try {
        if (
          socket.readyState === WebSocket.OPEN ||
          socket.readyState === WebSocket.CONNECTING
        ) {
          socket.close(1000);
        }
      } catch {
        // Socket already closed.
      }
    },
  };
};

// --- Plugin system (P6) ---

export const listPluginsApi = async (): Promise<PluginRecord[]> => {
  const data = await request<{ plugins: PluginRecord[] }>('/plugins');
  return data.plugins;
};

export const createPluginApi = async (
  payload: PluginManifestPayload
): Promise<{ status: string; plugin: PluginRecord }> => {
  return request('/plugins', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
};

export const updatePluginApi = async (
  pluginId: string,
  payload: PluginManifestPayload
): Promise<{ status: string; plugin: PluginRecord }> => {
  return request(`/plugins/${encodeURIComponent(pluginId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
};

export const togglePluginApi = async (
  pluginId: string,
  enabled: boolean
): Promise<{ status: string; plugin: PluginRecord }> => {
  return request(`/plugins/${encodeURIComponent(pluginId)}/toggle`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(enabled),
  });
};

export const deletePluginApi = async (
  pluginId: string
): Promise<{ status: string; plugin_id: string }> => {
  return request(`/plugins/${encodeURIComponent(pluginId)}`, { method: 'DELETE' });
};

export const pluginHealthApi = async (
  pluginId: string
): Promise<{ plugin_id: string; reachable: boolean; error: string | null }> => {
  return request(`/plugins/${encodeURIComponent(pluginId)}/health`);
};

const backendApi = {
  getVersionApi,
  listBrowseFoldersApi,
  createBrowseFolderApi,
  listProjectsApi,
  createProjectApi,
  grantConsentApi,
  deleteProjectApi,
  getConsentStatusApi,
  listFilesApi,
  getProjectTreeApi,
  getProjectHistoryApi,
  restoreHistoryEntryApi,
  createFileApi,
  createFolderApi,
  renameFileApi,
  deleteFileApi,
  searchProjectApi,
  getPendingActionsApi,
  approvePendingActionApi,
  rejectPendingActionApi,
  renameFolderApi,
  deleteFolderApi,
  readFileContentApi,
  writeFileContentApi,
  editFileContentApi,
  uploadAttachmentApi,
  sendClipboardApi,
  listAgentModelsApi,
  getSettingsApi,
  updateSettingsApi,
  createCloudAiApi,
  updateCloudAiApi,
  deleteCloudAiApi,
  updateProjectSettingsApi,
  inspectProjectPathApi,
  sendChatQueryApi,
  sendChatQueryStreamApi,
  getBenchmarkHardwareApi,
  runBenchmarkApi,
  listBenchmarkRunsApi,
  clearBenchmarkRunsApi,
  getSandboxToolchainsApi,
  detectSandboxProjectApi,
  proposeSandboxRunApi,
  getSandboxHistoryApi,
  approvePendingActionStreamApi,
  connectSandboxTerminalApi,
  listPluginsApi,
  createPluginApi,
  updatePluginApi,
  togglePluginApi,
  deletePluginApi,
  pluginHealthApi,
};

export default backendApi;
