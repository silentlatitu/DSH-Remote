// SPDX-License-Identifier: Apache-2.0
import { display, promptAction } from '@kit.ArkUI';
import { scanBarcode, scanCore } from '@kit.ScanKit';
import { ApiClient } from '../common/ApiClient';
import { Message, Session, StreamFrame } from '../common/Models';
import { FeatureCenter } from '../common/FeatureCenter';

@Entry
@Component
struct Index {
  @StorageLink('serverBase') serverBase: string = 'http://127.0.0.1:8770';
  @StorageLink('serverToken') serverToken: string = '';
  @StorageLink('themeDark') themeDark: boolean = false;
  @StorageLink('english') english: boolean = false;
  @State private sessions: Session[] = [];
  @State private messages: Message[] = [];
  @State private page: number = 0;
  @State private loading: boolean = false;
  @State private connected: boolean = false;
  @State private backend: string = 'dsh';
  @State private sid: string = '';
  @State private chatTitle: string = '';
  @State private draft: string = '';
  @State private streamText: string = '';
  @State private reasoning: string = '';
  @State private sending: boolean = false;
  private api: ApiClient = new ApiClient();
  private scroller: Scroller = new Scroller();
  private lastSeq: number = 0;

  async aboutToAppear(): Promise<void> {
    PersistentStorage.persistProp('serverBase', this.serverBase);
    PersistentStorage.persistProp('serverToken', this.serverToken);
    PersistentStorage.persistProp('themeDark', false);
    PersistentStorage.persistProp('english', false);
    this.api.base = this.serverBase;
    this.api.token = this.serverToken;
    this.backend = await this.api.backend();
    this.loadSessions();
  }

  private toast(message: string): void {
    promptAction.showToast({ message, duration: 2500 });
  }

  private report(error: Error): void {
    this.loading = false;
    this.toast(error.message);
  }

  private syncConnection(): void {
    this.api.base = this.serverBase.replace(/\/$/, '');
    this.api.token = this.serverToken.trim();
  }

  private async testConnection(): Promise<void> {
    this.syncConnection();
    try {
      await this.api.ping();
      this.connected = true;
      this.toast('连接成功');
    } catch (error) {
      this.connected = false;
      this.report(error as Error);
    }
  }

  private async selectBackend(backend: string): Promise<void> {
    try {
      await this.api.setBackend(backend);
      this.backend = backend;
      this.toast(backend === 'kimi' ? '后续新会话使用 Kimi Code' : '后续新会话使用 DSH');
      this.page = 0;
      await this.loadSessions();
    } catch (error) {
      this.report(error as Error);
    }
  }

  private async loadSessions(): Promise<void> {
    this.syncConnection();
    this.loading = true;
    try {
      this.sessions = await this.api.sessions();
      this.connected = true;
    } catch (error) {
      this.report(error as Error);
    } finally {
      this.loading = false;
    }
  }

  private async openChat(session: Session): Promise<void> {
    this.sid = session.id;
    AppStorage.setOrCreate('currentSid', this.sid);
    this.chatTitle = session.title;
    this.page = 1;
    this.messages = [];
    this.streamText = '';
    this.reasoning = '';
    this.lastSeq = 0;
    await this.loadHistory();
    this.startStream();
  }

  private async loadHistory(): Promise<void> {
    try {
      this.messages = (await this.api.history(this.sid, 60)).filter((message: Message) =>
        message.text.trim().length > 0 || message.reasoning.trim().length > 0);
      this.streamText = '';
      this.reasoning = '';
      this.scroller.scrollEdge(Edge.Bottom);
    } catch (error) {
      this.report(error as Error);
    }
  }

  private async startStream(): Promise<void> {
    this.lastSeq = 0;
    const requestedSid = this.sid;
    try {
      await this.api.stream(requestedSid, (frame: StreamFrame) => {
        if (requestedSid !== this.sid || frame.seq <= this.lastSeq) return;
        this.lastSeq = frame.seq;
        if (frame.type === 'delta') this.streamText += frame.text;
        if (frame.type === 'reasoning') this.reasoning += frame.text;
      }, () => this.loadHistory());
    } catch (_) {
      if (requestedSid === this.sid && this.page === 1) {
        setTimeout(() => this.loadHistory(), 3000);
      }
    }
  }

  private async send(): Promise<void> {
    if (this.draft.trim().length === 0 || this.sending) return;
    const text = this.draft;
    this.draft = '';
    this.sending = true;
    this.streamText = '';
    this.reasoning = '';
    this.messages = this.messages.concat([{ role: 'user', seq: Date.now(), messageId: '', text, reasoning: '', images: [], files: [] }]);
    this.scroller.scrollEdge(Edge.Bottom);
    try {
      await this.api.send(this.sid, text, `${Date.now()}-${Math.floor(Math.random() * 1000000000)}`);
      this.startStream();
    } catch (error) {
      this.report(error as Error);
    } finally {
      this.sending = false;
    }
  }

  private async newSession(): Promise<void> {
    try {
      const id = await this.api.create();
      await this.openChat({ id, title: '新会话', cwd: '', running: false, updatedAt: Date.now(), model: '', permission: '', pinned: false, archived: false });
    } catch (error) {
      this.report(error as Error);
    }
  }

  private async scanPair(): Promise<void> {
    try {
      const options: scanBarcode.ScanOptions = { scanTypes: [scanCore.ScanType.QR_CODE], enableMultiMode: true, enableAlbum: true };
      const result = await scanBarcode.startScanForResult(getContext(this), options);
      const payload = JSON.parse(result.originalValue) as PairPayloadLocal;
      if (payload.type !== 'dsh-remote-pair') throw new Error('无效的配对二维码');
      const servers: string[] = payload.servers ?? [];
      // Prefer the HTTPS tunnel URL (reachable off-LAN); only fall back to a
      // LAN address when the QR carries no https:// server.
      let chosen: string = '';
      for (const value of servers) {
        if (typeof value === 'string' && value.toLowerCase().startsWith('https://')) {
          chosen = value;
          break;
        }
      }
      if (chosen.length === 0) {
        for (const value of servers) {
          if (typeof value === 'string' && value.length > 0) {
            chosen = value;
            break;
          }
        }
      }
      if (chosen.length === 0) throw new Error('配对二维码没有可用的服务器地址');
      // The QR's one-time token is exchanged against the scanned server first;
      // serverBase / serverToken are written only after the exchange succeeds,
      // so a failed exchange cannot leave half-applied pairing settings.
      let nextToken: string = '';
      if (payload.once) {
        const client = new ApiClient();
        client.base = chosen.replace(/\/$/, '');
        client.token = payload.token;
        const response = JSON.parse(await client.feature('/api/pair/exchange', { name: 'HarmonyOS', platform: 'harmony' })) as PairExchangeLocal;
        if (!response.token) throw new Error('服务器未返回设备令牌');
        nextToken = response.token;
      } else {
        nextToken = payload.token;
      }
      if (nextToken.length === 0) throw new Error('配对令牌为空');
      this.serverBase = chosen.replace(/\/$/, '');
      this.serverToken = nextToken;
      this.syncConnection();
      await this.testConnection();
    } catch (error) {
      this.report(error as Error);
    }
  }

  @Builder
  Header(title: string) {
    Row() {
      if (this.page !== 0) {
        Button('返回').onClick(() => { this.page = 0; this.sid = ''; this.loadSessions(); })
      }
      Text(title).fontSize(22).fontWeight(FontWeight.Bold).layoutWeight(1)
      Circle().width(10).height(10).backgroundColor(this.connected ? '#27A56F' : '#D05050')
    }.width('100%').padding(12)
  }

  build() {
    Column() {
      this.Header(this.page === 0 ? 'DSH Remote' : this.page === 1 ? this.chatTitle : this.page === 3 ? (this.english ? 'Feature center' : '功能中心') : '连接设置')
      if (this.page === 0) {
        this.SessionPage()
      } else if (this.page === 1) {
        this.ChatPage()
      } else if (this.page === 3) {
        FeatureCenter({ api: this.api })
      } else {
        this.SettingsPage()
      }
    }.width('100%').height('100%').backgroundColor(this.themeDark ? '#11151C' : '#F4F6FA')
  }

  @Builder
  SessionPage() {
    Column() {
      Row() {
        Button('新建').onClick(() => this.newSession())
        Button('刷新').onClick(() => this.loadSessions())
        Button('连接').onClick(() => { this.page = 2 })
        Button(this.english ? 'Features' : '功能').onClick(() => { this.page = 3 })
        Button(this.english ? '中文' : 'EN').onClick(() => { this.english = !this.english })
      }.padding(8)
      if (this.loading) LoadingProgress().width(36)
      List() {
        ForEach(this.sessions, (session: Session) => {
          ListItem() {
            Column() {
              Text(session.title || '未命名').fontSize(17).fontColor(this.themeDark ? '#E9EDF5' : '#172033')
              Text(`${session.model} ${session.running ? '● 运行中' : ''}`).fontSize(12).fontColor('#697386')
              Text(session.cwd).fontSize(11).fontColor('#697386').maxLines(1)
            }.alignItems(HorizontalAlign.Start).width('100%').padding(14).backgroundColor(this.themeDark ? '#1C222D' : '#FFFFFF').borderRadius(14)
          }.padding(5).onClick(() => this.openChat(session))
        }, (session: Session) => session.id)
      }.layoutWeight(1).width('100%').lanes(this.isTablet() ? 2 : 1)
    }.layoutWeight(1)
  }

  private isTablet(): boolean {
    const screen = display.getDefaultDisplaySync();
    return screen.width / screen.densityPixels >= 600;
  }

  private markdown(text: string): string {
    const escaped = text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    return escaped.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\n/g, '<br>');
  }

  private attachmentLabel(message: Message): string {
    const parts: string[] = [];
    if (message.files) {
      for (const file of message.files) {
        parts.push('附件 ' + file.name);
      }
    }
    if (message.images && message.images.length > 0) {
      parts.push(message.images.length + ' 张图片');
    }
    return parts.join('\n');
  }

  @Builder
  ChatPage() {
    Column() {
      List({ scroller: this.scroller }) {
        ForEach(this.messages, (message: Message) => {
          ListItem() {
            Column() {
              if (message.reasoning.length > 0) Text(message.reasoning).fontSize(12).fontColor('#697386')
              if (message.role === 'user') {
                Text(message.text).fontSize(16).fontColor(this.themeDark ? '#E9EDF5' : '#172033').textAlign(TextAlign.End)
              } else {
                RichText(this.markdown(message.text)).width('100%')
              }
              if (this.attachmentLabel(message).length > 0) Text(this.attachmentLabel(message)).fontSize(13).fontColor('#356fe5')
            }.width('100%').padding(14).backgroundColor(message.role === 'user' ? '#E8F0FF' : (this.themeDark ? '#1C222D' : '#FFFFFF')).borderRadius(14)
          }.padding(5)
        }, (message: Message) => `${message.messageId}-${message.seq}`)
      }.layoutWeight(1).width('100%')
      if (this.reasoning.length > 0) Text(this.reasoning).fontSize(12).fontColor('#697386').maxLines(3)
      if (this.streamText.length > 0) Text(this.streamText).fontSize(16).padding(12).width('100%')
      TextArea({ text: this.draft, placeholder: '发送消息…' }).onChange((value: string) => { this.draft = value }).height(80).margin(8)
      Row() {
        Button(this.sending ? '发送中' : '发送').enabled(!this.sending).onClick(() => this.send())
        Button('取消生成').onClick(() => this.api.cancel(this.sid))
      }.padding(8)
    }.layoutWeight(1)
  }

  @Builder
  SettingsPage() {
    Scroll() {
      Column() {
        Text(`当前后端：${this.backend === 'kimi' ? 'Kimi Code' : 'DSH / DSH NEXT'}`).fontSize(16).margin(8)
        Row() {
          Button('使用 DSH').onClick(() => this.selectBackend('dsh'))
          Button('使用 Kimi Code').onClick(() => this.selectBackend('kimi'))
        }.margin(8)
        TextInput({ text: this.serverBase, placeholder: '服务器地址' }).onChange((value: string) => { this.serverBase = value }).margin(8)
        TextInput({ text: this.serverToken, placeholder: '令牌' }).onChange((value: string) => { this.serverToken = value }).margin(8)
        Button('测试连接').onClick(() => this.testConnection()).margin(8)
        Button('扫码连接').onClick(() => this.scanPair()).margin(8)
        Row() {
          Text('深色主题').layoutWeight(1)
          Toggle({ type: ToggleType.Switch, isOn: this.themeDark }).onChange((value: boolean) => { this.themeDark = value })
        }.padding(16)
        Text('注意：Harmony 端暂不支持 TOTP 二次验证。若 bridge 已启用 TOTP，本端请求会返回 401；请改用 Android 或网页客户端，或先关闭 TOTP。')
          .fontSize(12).fontColor('#B54708').margin(16)
        Text('NFC 配对将在后续版本提供。').fontSize(12).fontColor('#697386').margin(16)
      }.width('100%')
    }.layoutWeight(1)
  }
}

interface PairPayloadLocal {
  type: string;
  v: number;
  token: string;
  once?: boolean;
  servers: string[];
}

interface PairExchangeLocal {
  ok: boolean;
  token?: string;
}
