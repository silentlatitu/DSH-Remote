export interface PluginBundle {
  name?: string;
  title?: string;
  version?: string;
  description?: string;
  enabled?: boolean;
  installed?: boolean;
  optional?: boolean;
  removable?: boolean;
  official?: boolean;
  readOnlyReason?: string;
}

export interface PluginsResult {
  ok: boolean;
  bundles?: PluginBundle[];
  error?: string;
}

export interface PairPayload {
  type?: string;
  v?: number;
  token?: string;
  servers?: string[];
}

export interface ExportResult {
  ok: boolean;
  sid?: string;
  title?: string;
  markdown?: string;
  error?: string;
}

export interface PingResult {
  ok: boolean;
  time?: number;
  host?: string;
  clientPlatform?: string;
  error?: string;
}

export interface SessionInfo {
  id: string;
  title: string;
  cwd: string;
  running: boolean;
  updatedAt: number;
  model: string;
  permission: string;
  pinned: boolean;
  archived: boolean;
}

export interface SessionsResult {
  ok: boolean;
  sessions?: SessionInfo[];
  error?: string;
}

export interface ToolInfo {
  name?: string;
  args?: string;
  description?: string;
}

export interface ImageInfo {
  id?: string;
  mediaType?: string;
  name?: string;
}

export interface ModelEffort {
  id?: string;
  name?: string;
  description?: string;
}

export interface ModelReasoning {
  efforts?: ModelEffort[];
  defaultEffort?: string;
}

export interface ModelInfo {
  id?: string;
  name?: string;
  description?: string;
  reasoning?: ModelReasoning;
}

export interface ModelGroup {
  id?: string;
  name?: string;
  models?: ModelInfo[];
}

export interface ModelCurrent {
  provider?: string;
  model?: string;
  reasoningEffort?: string;
}

export interface ModelCatalog {
  default?: ModelCurrent;
  routableProviders?: string[];
  groups?: ModelGroup[];
}

export interface ModelInfoContainer {
  catalog?: ModelCatalog;
  current?: ModelCurrent;
}

export interface PermissionOption {
  value?: string;
  name?: string;
}

export interface PermissionCatalog {
  options?: PermissionOption[];
  defaultOptions?: PermissionOption[];
  defaultPreset?: string;
}

export interface PermissionInfo {
  catalog?: PermissionCatalog;
  current?: string;
}

export interface ContextResult {
  ok: boolean;
  model?: ModelInfoContainer;
  permission?: PermissionInfo;
  agentPreset?: string | null;
  error?: string;
}

export interface ModelOption {
  provider: string;
  providerName: string;
  modelId: string;
  modelName: string;
  efforts: ModelEffort[];
  defaultEffort: string;
}

export interface TrajectoryUsage {
  inputTokens?: number;
  outputTokens?: number;
  cacheReadTokens?: number;
  cacheWriteTokens?: number;
  totalTokens?: number;
}

export interface TrajectoryItem {
  kind?: string;
  time?: number;
  step?: number;
  text?: string;
  reasoning?: string;
  provider?: string;
  model?: string;
  usage?: TrajectoryUsage;
  name?: string;
  args?: string;
  result?: string;
  isError?: boolean;
  durationMs?: number;
  callId?: string;
}

export interface TrajectoryTurn {
  turn?: number;
  start?: number;
  end?: number;
  items?: TrajectoryItem[];
}

export interface TrajectoryResult {
  ok: boolean;
  sid?: string;
  cursor?: number;
  hasMore?: boolean;
  turns?: TrajectoryTurn[];
  error?: string;
}

export interface ShellOpenResult {
  ok: boolean;
  shell?: string;
  error?: string;
}

export interface ShellReadResult {
  ok: boolean;
  data?: string;
  pos?: number;
  shell?: string;
  gen?: number;
  running?: boolean;
  error?: string;
}

export interface FileEntry {
  name: string;
  type: string;
  size?: number;
}

export interface FilesResult {
  ok: boolean;
  sid?: string;
  path?: string;
  entries?: FileEntry[];
  truncated?: boolean;
  error?: string;
}

export interface FileReadResult {
  ok: boolean;
  path?: string;
  text?: string;
  lines?: number;
  bytes?: number;
  eof?: boolean;
  error?: string;
}

export interface ScreenInfo {
  index: number;
  name: string;
  width: number;
  height: number;
  x?: number;
  y?: number;
  primary: boolean;
}

export interface ScreensResult {
  ok: boolean;
  screens?: ScreenInfo[];
  error?: string;
}

export interface ImagePayload {
  mediaType: string;
  data: string;
  name?: string;
}

export interface FilePayload {
  name: string;
  data: string;
}

export interface MessageInfo {
  seq: number;
  role: string;
  text: string;
  reasoning?: string;
  tools?: ToolInfo[];
  images?: ImageInfo[];
  time?: number;
  messageId?: string;
}

export interface HistoryResult {
  ok: boolean;
  sid?: string;
  cursor?: number;
  hasMore?: boolean;
  messages?: MessageInfo[];
  error?: string;
}

export interface SendResult {
  ok: boolean;
  sid?: string;
  title?: string;
  cwd?: string;
  accepted?: boolean;
  mode?: string;
  error?: string;
}

export interface SimpleResult {
  ok: boolean;
  error?: string;
}

export interface SessionState {
  running?: boolean;
  active?: boolean;
  cursor?: number;
}

export interface StateResult {
  ok: boolean;
  state?: SessionState | null;
  error?: string;
}

export interface SessionStats {
  turns?: number;
  steps?: number;
  llmMs?: number;
  toolMs?: number;
  ttftMs?: number;
  decodeMs?: number;
  decodeTokens?: number;
}

export interface TokenUsage {
  uncachedInputTokens?: number;
  outputTokens?: number;
  cacheReadTokens?: number;
  cacheWriteTokens?: number;
}

export interface ContextPressure {
  pressureTokens?: number;
  projectedTokens?: number;
  contextWindow?: number;
}

export interface ContextBreakdown {
  systemTokens?: number;
  toolsTokens?: number;
  messageTokens?: number;
}

export interface StatsModel {
  provider?: string;
  model?: string;
  reasoningEffort?: string;
}

export interface StatsResult {
  ok: boolean;
  sid?: string;
  sessionStats?: SessionStats;
  tokenUsage?: TokenUsage;
  contextPressure?: ContextPressure;
  contextBreakdown?: ContextBreakdown;
  model?: StatsModel;
  cacheHitRate?: number | null;
  promptTokens?: number;
  error?: string;
}

export interface GeneratedResult {
  ok: boolean;
  sid?: string;
  files?: string[];
  error?: string;
}

export interface ToolEventData {
  callId?: string;
  name?: string;
  description?: string;
  command?: string;
  arguments?: string;
  args?: string;
}

export interface ToolArguments {
  description?: string;
  command?: string;
  cmd?: string;
  file_path?: string;
}

export interface StreamEvent {
  type?: string;
  data?: ToolEventData;
}

export interface StreamFrame {
  type?: string;
  text?: string;
  state?: string;
  error?: string;
  event?: StreamEvent;
}
