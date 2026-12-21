// SPDX-License-Identifier: Apache-2.0
import { promptAction } from '@kit.ArkUI';
import { scanBarcode, scanCore } from '@kit.ScanKit';
import { ApiClient } from '../common/ApiClient';
import { Message, Session, StreamFrame } from '../common/Models';

@Entry
@Component
struct Index {
  @StorageLink('serverBase') serverBase: string = 'http://127.0.0.1:8770';
  @StorageLink('serverToken') serverToken: string = '';
  @StorageLink('themeDark') themeDark: boolean = false;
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
    this.messages = this.messages.concat([{ role: 'user', seq: Date.now(), messageId: '', text, reasoning: '' }]);
    this.scroller.scrollEdge(Edge.Bottom);
    try {
      await this.api.send(this.sid, text, `${Date.now()}-${Math.random()}`);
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
      this.serverToken = payload.token;
      this.serverBase = payload.servers.length > 0 ? payload.servers[0] : this.serverBase;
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
      this.Header(this.page === 0 ? 'DSH Remote' : this.page === 1 ? this.chatTitle : '连接设置')
      if (this.page === 0) {
        this.SessionPage()
      } else if (this.page === 1) {
        this.ChatPage()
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
      }.layoutWeight(1).width('100%')
    }.layoutWeight(1)
  }

  @Builder
  ChatPage() {
    Column() {
      List({ scroller: this.scroller }) {
        ForEach(this.messages, (message: Message) => {
          ListItem() {
            Column() {
              if (message.reasoning.length > 0) Text(message.reasoning).fontSize(12).fontColor('#697386')
              Text(message.text).fontSize(16).fontColor(this.themeDark ? '#E9EDF5' : '#172033').textAlign(message.role === 'user' ? TextAlign.End : TextAlign.Start)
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
        Text('NFC 配对将在后续版本提供。').fontSize(12).fontColor('#697386').margin(16)
      }.width('100%')
    }.layoutWeight(1)
  }
}

interface PairPayloadLocal {
  type: string;
  v: number;
  token: string;
  servers: string[];
}
