import { http } from '@kit.NetworkKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { util } from '@kit.ArkTS';
import { ContextResult, ExportResult, FilePayload, FileReadResult, FilesResult, GeneratedResult, HistoryResult, ImagePayload, PingResult, PluginsResult, ScreenInfo, ScreensResult, SendResult, SessionInfo, SessionsResult, ShellOpenResult, ShellReadResult, SimpleResult, StateResult, StatsResult, StreamFrame, TrajectoryResult } from './Models';

interface SendBody {
  sid?: string;
  text: string;
  mode: string;
  cwd?: string;
  images?: ImagePayload[];
  files?: FilePayload[];
  requestId?: string;
}

export function normalizeBaseUrl(raw: string): string {
  let s: string = raw.trim();
  if (s.length === 0) {
    return '';
  }
  if (!s.startsWith('http://') && !s.startsWith('https://')) {
    if (s.indexOf(':') >= 0) {
      s = 'http://' + s;
    } else if (s === 'localhost' || /^\d{1,3}(\.\d{1,3}){3}$/.test(s)) {
      s = 'http://' + s;
    } else {
      s = 'https://' + s;
    }
  }
  while (s.endsWith('/')) {
    s = s.substring(0, s.length - 1);
  }
  return s;
}

export class ApiClient {
  baseUrl: string;
  token: string;

  constructor(baseUrl: string, token: string) {
    this.baseUrl = baseUrl;
    this.token = token;
  }

  private async request(path: string, method: http.RequestMethod, body: string): Promise<string> {
    const req = http.createHttp();
    const header: Record<string, string> = {
      'X-Bridge-Token': this.token,
      'X-DSH-Client': 'harmony'
    };
    if (body.length > 0) {
      header['Content-Type'] = 'application/json';
    }
    const options: http.HttpRequestOptions = {
      method: method,
      header: header,
      expectDataType: http.HttpDataType.STRING,
      connectTimeout: 10000,
      readTimeout: 50000,
      extraData: body
    };
    try {
      const resp = await req.request(this.baseUrl + path, options);
      if (resp.responseCode !== 200) {
        throw new Error('HTTP ' + resp.responseCode);
      }
      return resp.result as string;
    } finally {
      req.destroy();
    }
  }

  async getText(path: string): Promise<string> {
    return await this.request(path, http.RequestMethod.GET, '');
  }

  async postText(path: string, body: string): Promise<string> {
    return await this.request(path, http.RequestMethod.POST, body);
  }

  async ping(): Promise<string> {
    const text = await this.getText('/api/ping');
    const result = JSON.parse(text) as PingResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'ping failed');
    }
    return result.clientPlatform ?? 'unknown';
  }

  async sessions(): Promise<SessionInfo[]> {
    const text = await this.getText('/api/dsh/sessions?limit=100');
    const result = JSON.parse(text) as SessionsResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'sessions failed');
    }
    return result.sessions ?? [];
  }

  async history(sid: string, limit: number): Promise<HistoryResult> {
    const text = await this.getText('/api/dsh/history?sid=' + encodeURIComponent(sid) + '&limit=' + limit);
    const result = JSON.parse(text) as HistoryResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'history failed');
    }
    return result;
  }

  async send(sid: string, text: string, cwd: string, images: ImagePayload[] = [], files: FilePayload[] = [], requestId: string = ''): Promise<SendResult> {
    const body: SendBody = {
      text: text,
      mode: 'auto'
    };
    if (sid.length > 0) {
      body.sid = sid;
    }
    if (cwd.length > 0) {
      body.cwd = cwd;
    }
    if (images.length > 0) {
      body.images = images;
    }
    if (files.length > 0) {
      body.files = files;
    }
    if (requestId.length > 0) {
      body.requestId = requestId;
    }
    const raw = await this.postText('/api/dsh/send', JSON.stringify(body));
    const result = JSON.parse(raw) as SendResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'send failed');
    }
    return result;
  }

  async cancel(sid: string): Promise<void> {
    const body: Record<string, string> = { sid: sid };
    const raw = await this.postText('/api/dsh/cancel', JSON.stringify(body));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'cancel failed');
    }
  }

  async running(sid: string): Promise<boolean> {
    const text = await this.getText('/api/dsh/state?sid=' + encodeURIComponent(sid));
    const result = JSON.parse(text) as StateResult;
    if (!result.ok || result.state === undefined || result.state === null) {
      throw new Error(result.error ?? 'state failed');
    }
    return result.state.running === true;
  }

  async rename(sid: string, title: string): Promise<void> {
    const raw = await this.postText('/api/dsh/rename', JSON.stringify({ sid: sid, title: title }));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'rename failed');
    }
  }

  async pin(sid: string, on: boolean): Promise<void> {
    const raw = await this.postText('/api/dsh/pin', JSON.stringify({ sid: sid, on: on }));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'pin failed');
    }
  }

  async archive(sid: string, on: boolean): Promise<void> {
    const raw = await this.postText('/api/dsh/archive', JSON.stringify({ sid: sid, on: on }));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'archive failed');
    }
  }

  async stats(sid: string): Promise<StatsResult> {
    const text = await this.getText('/api/dsh/stats?sid=' + encodeURIComponent(sid));
    const result = JSON.parse(text) as StatsResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'stats failed');
    }
    return result;
  }

  async generatedFiles(sid: string): Promise<string[]> {
    const text = await this.getText('/api/dsh/generated?sid=' + encodeURIComponent(sid));
    const result = JSON.parse(text) as GeneratedResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'generated failed');
    }
    return result.files ?? [];
  }

  async context(sid: string): Promise<ContextResult> {
    const text = await this.getText('/api/dsh/context?sid=' + encodeURIComponent(sid));
    const result = JSON.parse(text) as ContextResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'context failed');
    }
    return result;
  }

  async setModel(sid: string, provider: string, model: string, effort: string | null): Promise<void> {
    const body: Record<string, string> = { sid: sid, provider: provider, model: model };
    if (effort !== null && effort.length > 0) {
      body['reasoningEffort'] = effort;
    }
    const raw = await this.postText('/api/dsh/model', JSON.stringify(body));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'model failed');
    }
  }

  async setPermission(sid: string, preset: string): Promise<void> {
    const body: Record<string, string> = { sid: sid, preset: preset };
    const raw = await this.postText('/api/dsh/permission', JSON.stringify(body));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'permission failed');
    }
  }

  async plugins(): Promise<PluginsResult> {
    const text = await this.getText('/api/dsh/plugins');
    const result = JSON.parse(text) as PluginsResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'plugins failed');
    }
    return result;
  }

  async setPlugin(name: string, enabled: boolean): Promise<void> {
    const body: Record<string, string | boolean> = { name: name, enabled: enabled };
    const raw = await this.postText('/api/dsh/plugin', JSON.stringify(body));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'plugin failed');
    }
  }

  async exportSession(sid: string): Promise<ExportResult> {
    const text = await this.getText('/api/dsh/export?sid=' + encodeURIComponent(sid));
    const result = JSON.parse(text) as ExportResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'export failed');
    }
    return result;
  }

  async wol(mac: string): Promise<void> {
    const body: Record<string, string> = { mac: mac };
    const raw = await this.postText('/api/wol', JSON.stringify(body));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'wol failed');
    }
  }

  async power(action: string): Promise<void> {
    const body: Record<string, string> = { action: action };
    const raw = await this.postText('/api/power', JSON.stringify(body));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'power failed');
    }
  }

  async trajectory(sid: string): Promise<TrajectoryResult> {
    const text = await this.getText('/api/dsh/trajectory?sid=' + encodeURIComponent(sid));
    const result = JSON.parse(text) as TrajectoryResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'trajectory failed');
    }
    return result;
  }

  async screens(): Promise<ScreenInfo[]> {
    const text = await this.getText('/api/screens');
    const result = JSON.parse(text) as ScreensResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'screens failed');
    }
    return result.screens ?? [];
  }

  async listFiles(root: string, path: string): Promise<FilesResult> {
    const rel = path.length > 0 ? path : '.';
    const text = await this.getText('/api/files/list?root=' + encodeURIComponent(root) +
      '&path=' + encodeURIComponent(rel));
    const result = JSON.parse(text) as FilesResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'files list failed');
    }
    return result;
  }

  async readFile(root: string, path: string): Promise<FileReadResult> {
    const text = await this.getText('/api/files/read?root=' + encodeURIComponent(root) +
      '&path=' + encodeURIComponent(path));
    const result = JSON.parse(text) as FileReadResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'file read failed');
    }
    return result;
  }

  async mouseClick(button: string, x?: number, y?: number): Promise<void> {
    const body: Record<string, string | number> = { action: 'click', button: button, count: 1 };
    if (x !== undefined && y !== undefined) {
      body['x'] = x;
      body['y'] = y;
    }
    const raw = await this.postText('/api/mouse', JSON.stringify(body));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'mouse failed');
    }
  }

  async keyboardType(text: string): Promise<void> {
    const body: Record<string, string> = { action: 'type', text: text };
    const raw = await this.postText('/api/keyboard', JSON.stringify(body));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'keyboard failed');
    }
  }

  async keyboardKey(key: string): Promise<void> {
    const body: Record<string, string> = { action: 'key', key: key };
    const raw = await this.postText('/api/keyboard', JSON.stringify(body));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'keyboard failed');
    }
  }

  async shellOpen(kind: string): Promise<string> {
    const body: Record<string, string> = { shell: kind };
    const raw = await this.postText('/api/shell/open', JSON.stringify(body));
    const result = JSON.parse(raw) as ShellOpenResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'shell open failed');
    }
    return result.shell ?? kind;
  }

  async shellRead(since: number): Promise<ShellReadResult> {
    const text = await this.getText('/api/shell/read?since=' + since.toString());
    const result = JSON.parse(text) as ShellReadResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'shell read failed');
    }
    return result;
  }

  async shellWrite(data: string): Promise<void> {
    const body: Record<string, string> = { data: data };
    const raw = await this.postText('/api/shell/write', JSON.stringify(body));
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'shell write failed');
    }
  }

  async shellClose(): Promise<void> {
    const raw = await this.postText('/api/shell/close', '{}');
    const result = JSON.parse(raw) as SimpleResult;
    if (!result.ok) {
      throw new Error(result.error ?? 'shell close failed');
    }
  }
}

export class StreamClient {
  private baseUrl: string;
  private token: string;
  private sid: string;
  private onFrame: (frame: StreamFrame) => void;
  private onDone: () => void;
  private request: http.HttpRequest | null = null;
  private decoder: util.TextDecoder;
  private pending: string = '';
  private stopped: boolean = false;
  private finished: boolean = false;

  constructor(baseUrl: string, token: string, sid: string,
    onFrame: (frame: StreamFrame) => void, onDone: () => void) {
    this.baseUrl = baseUrl;
    this.token = token;
    this.sid = sid;
    this.onFrame = onFrame;
    this.onDone = onDone;
    this.decoder = util.TextDecoder.create('utf-8', { ignoreBOM: true });
  }

  start(): void {
    if (this.request !== null) {
      return;
    }
    this.stopped = false;
    this.finished = false;
    const req = http.createHttp();
    this.request = req;
    const header: Record<string, string> = {
      'X-Bridge-Token': this.token,
      'X-DSH-Client': 'harmony',
      'Accept': 'text/event-stream'
    };
    const options: http.HttpRequestOptions = {
      method: http.RequestMethod.GET,
      header: header,
      connectTimeout: 10000,
      readTimeout: 300000
    };
    req.on('dataReceive', (data: ArrayBuffer) => {
      if (this.stopped || this.finished) {
        return;
      }
      try {
        const chunk = new Uint8Array(data);
        const text = this.decoder.decodeToString(chunk, { stream: true });
        this.pending += text;
        this.drain();
      } catch (err) {
        console.error('SSE decode failed: ' + JSON.stringify(err));
      }
    });
    req.on('dataEnd', () => {
      this.finish();
    });
    req.requestInStream(
      this.baseUrl + '/api/dsh/stream?sid=' + encodeURIComponent(this.sid),
      options,
      (err: BusinessError, code: number) => {
        if (err) {
          console.error('SSE request error: ' + JSON.stringify(err));
          this.finish();
        } else if (code !== 200) {
          console.error('SSE HTTP status: ' + code);
          this.finish();
        }
      }
    );
  }

  stop(): void {
    this.stopped = true;
    if (this.request !== null) {
      try {
        this.request.destroy();
      } catch (err) {
        console.error('SSE destroy failed: ' + JSON.stringify(err));
      }
      this.request = null;
    }
  }

  private finish(): void {
    if (this.stopped || this.finished) {
      return;
    }
    this.finished = true;
    try {
      const tail = this.decoder.decodeToString(new Uint8Array(0));
      if (tail.length > 0) {
        this.pending += tail;
      }
    } catch (err) {
      console.error('SSE flush failed: ' + JSON.stringify(err));
    }
    const req = this.request;
    this.request = null;
    if (req !== null) {
      try {
        req.destroy();
      } catch (err) {
        console.error('SSE finish destroy failed: ' + JSON.stringify(err));
      }
    }
    this.drain();
    this.onDone();
  }

  private drain(): void {
    this.pending = this.pending.replace(/\r\n/g, '\n');
    let idx = this.pending.indexOf('\n\n');
    while (idx >= 0) {
      const block = this.pending.substring(0, idx);
      this.pending = this.pending.substring(idx + 2);
      this.handleBlock(block);
      idx = this.pending.indexOf('\n\n');
    }
  }

  private handleBlock(block: string): void {
    const normalized = block.replace(/\r/g, '');
    const lines = normalized.split('\n');
    let payload = '';
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (line.startsWith('data:')) {
        let segment = line.substring(5);
        if (segment.startsWith(' ')) {
          segment = segment.substring(1);
        }
        if (payload.length > 0) {
          payload += '\n';
        }
        payload += segment;
      }
    }
    if (payload.trim().length === 0) {
      return;
    }
    try {
      const frame = JSON.parse(payload) as StreamFrame;
      this.onFrame(frame);
    } catch (err) {
      console.error('SSE frame parse failed: ' + JSON.stringify(err));
    }
  }
}
