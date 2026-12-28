// SPDX-License-Identifier: Apache-2.0
import { http } from '@kit.NetworkKit';
import { util } from '@kit.ArkTS';
import { Message, Session, StreamFrame } from './Models';

export interface FeatureBody {
  backend?: string;
  cwd?: string;
  sid?: string;
  requestId?: string;
  mode?: string;
  images?: string[];
  files?: string[];
  title?: string;
  on?: boolean;
  text?: string;
  path?: string;
  name?: string;
  data?: string;
  direction?: string;
  shell?: string;
  id?: string;
  cols?: number;
  rows?: number;
  app?: string;
  action?: string;
  platform?: string;
  readonly?: boolean;
  enabled?: boolean;
  final?: boolean;
}

interface Envelope {
  ok: boolean;
  error?: string;
  sessions?: Session[];
  messages?: Message[];
  hasMore?: boolean;
  sid?: string;
  backend?: string;
}

interface BackendBody { backend: string }
interface CreateBody { cwd: string }
interface SendBody { sid: string; text: string; requestId: string; mode: string; images: string[]; files: string[] }
interface SessionBody { sid: string }
interface RenameBody { sid: string; title: string }
interface PinBody { sid: string; on: boolean }

export class ApiClient {
  base: string = 'http://127.0.0.1:8770';
  token: string = '';

  private async request(path: string, method: http.RequestMethod, body?: object): Promise<Envelope> {
    const result = await this.raw(path, method, body);
    return JSON.parse(result) as Envelope;
  }

  async raw(path: string, method: http.RequestMethod, body?: object): Promise<string> {
    const client = http.createHttp();
    try {
      const response = await client.request(this.base + path, {
        method,
        header: {
          'Content-Type': 'application/json',
          'X-Bridge-Token': this.token,
          'X-DSH-Client': 'harmony'
        },
        connectTimeout: 6000,
        readTimeout: method === http.RequestMethod.POST ? 30000 : 15000,
        expectDataType: http.HttpDataType.STRING,
        extraData: body === undefined ? undefined : JSON.stringify(body)
      });
      if (response.responseCode >= 400) {
        throw new Error(response.result as string);
      }
      return response.result as string;
    } finally {
      client.destroy();
    }
  }

  feature(path: string, body?: FeatureBody): Promise<string> {
    return this.raw(path, body === undefined ? http.RequestMethod.GET : http.RequestMethod.POST, body);
  }

  async bytes(path: string, body?: FeatureBody): Promise<ArrayBuffer> {
    const client = http.createHttp();
    try {
      const response = await client.request(this.base + path, {
        method: body === undefined ? http.RequestMethod.GET : http.RequestMethod.POST,
        header: { 'Content-Type': 'application/json', 'X-Bridge-Token': this.token, 'X-DSH-Client': 'harmony' },
        connectTimeout: 6000,
        readTimeout: 65000,
        expectDataType: http.HttpDataType.ARRAY_BUFFER,
        extraData: body === undefined ? undefined : JSON.stringify(body)
      });
      if (response.responseCode >= 400) throw new Error(`HTTP ${response.responseCode}`);
      return response.result as ArrayBuffer;
    } finally {
      client.destroy();
    }
  }

  ping(): Promise<Envelope> {
    return this.request('/api/ping', http.RequestMethod.GET);
  }

  async backend(): Promise<string> {
    const value = await this.request('/api/backend', http.RequestMethod.GET);
    return value.backend ?? 'dsh';
  }

  async setBackend(backend: string): Promise<void> {
    const body: BackendBody = { backend };
    await this.request('/api/backend', http.RequestMethod.POST, body);
  }

  sessions(): Promise<Session[]> {
    return this.request('/api/dsh/sessions?limit=60&archived=exclude', http.RequestMethod.GET)
      .then((value: Envelope) => value.sessions ?? []);
  }

  history(sid: string, limit: number = 60): Promise<Message[]> {
    return this.request(`/api/dsh/history?sid=${encodeURIComponent(sid)}&limit=${limit}`, http.RequestMethod.GET)
      .then((value: Envelope) => value.messages ?? []);
  }

  create(cwd: string = ''): Promise<string> {
    const body: CreateBody = { cwd };
    return this.request('/api/dsh/new', http.RequestMethod.POST, body).then((value: Envelope) => value.sid ?? '');
  }

  send(sid: string, text: string, requestId: string): Promise<Envelope> {
    const body: SendBody = { sid, text, requestId, mode: 'auto', images: [], files: [] };
    return this.request('/api/dsh/send', http.RequestMethod.POST, body);
  }

  cancel(sid: string): Promise<Envelope> {
    const body: SessionBody = { sid };
    return this.request('/api/dsh/cancel', http.RequestMethod.POST, body);
  }

  rename(sid: string, title: string): Promise<Envelope> {
    const body: RenameBody = { sid, title };
    return this.request('/api/dsh/rename', http.RequestMethod.POST, body);
  }

  pin(sid: string, on: boolean): Promise<Envelope> {
    const body: PinBody = { sid, on };
    return this.request('/api/dsh/pin', http.RequestMethod.POST, body);
  }

  archive(sid: string, on: boolean): Promise<Envelope> {
    const body: PinBody = { sid, on };
    return this.request('/api/dsh/archive', http.RequestMethod.POST, body);
  }

  async stream(sid: string, onFrame: (frame: StreamFrame) => void, onEnd: () => void): Promise<void> {
    const client = http.createHttp();
    const decoder = new util.TextDecoder('utf-8');
    let buffered = '';
    client.on('dataReceive', (data: ArrayBuffer) => {
      buffered += decoder.decodeToString(new Uint8Array(data), { stream: true });
      const lines = buffered.split('\n');
      buffered = lines.pop() ?? '';
      for (const line of lines) {
        if (!line.startsWith('data:')) continue;
        try {
          const frame = JSON.parse(line.substring(5).trim()) as StreamFrame;
          onFrame(frame);
          if (frame.type === 'turn/end') onEnd();
        } catch (_) {
          console.warn('Ignoring malformed SSE frame');
        }
      }
    });
    try {
      const status = await client.requestInStream(`${this.base}/api/dsh/stream?sid=${encodeURIComponent(sid)}`, {
        method: http.RequestMethod.GET,
        header: { 'X-Bridge-Token': this.token, 'Accept': 'text/event-stream' },
        connectTimeout: 8000,
        readTimeout: 90000
      });
      if (status !== 200) {
        throw new Error(`SSE HTTP ${status}`);
      }
    } finally {
      client.destroy();
    }
  }
}
