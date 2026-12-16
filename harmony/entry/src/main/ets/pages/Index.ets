import { common } from '@kit.AbilityKit';
import { preferences } from '@kit.ArkData';
import { pasteboard } from '@kit.BasicServicesKit';
import { scanBarcode, scanCore } from '@kit.ScanKit';
import { promptAction } from '@kit.ArkUI';
import { photoAccessHelper } from '@kit.MediaLibraryKit';
import { fileIo, picker } from '@kit.CoreFileKit';
import { util } from '@kit.ArkTS';
import { ApiClient, normalizeBaseUrl, StreamClient } from '../common/ApiClient';
import { ContextResult, FileEntry, FilePayload, HistoryResult, ImagePayload, MessageInfo, ModelEffort, ModelOption, PairPayload, PermissionOption, PluginBundle, ScreenInfo, SessionInfo, SendResult, ShellReadResult, StatsResult, StreamEvent, StreamFrame, ToolArguments, ToolEventData, TrajectoryItem, TrajectoryResult, TrajectoryTurn } from '../common/Models';

@Entry
@Component
struct Index {
  @State screen: string = 'home';
  @State serverInput: string = '';
  @State tokenInput: string = '';
  @State serverBase: string = '';
  @State token: string = '';
  @State connected: boolean = false;
  @State clientPlatform: string = '';
  @State statusText: string = '未连接';
  @State errorText: string = '';
  @State sessions: SessionInfo[] = [];
  @State filterText: string = '';
  @State currentSid: string = '';
  @State currentTitle: string = '';
  @State currentCwd: string = '';
  @State messages: MessageInfo[] = [];
  @State inputText: string = '';
  @State sending: boolean = false;
  @State running: boolean = false;
  @State liveActive: boolean = false;
  @State liveText: string = '';
  @State liveThink: string = '';
  @State toolStatus: string = '';
  @State loadingSessions: boolean = false;
  @State loadingHistory: boolean = false;
  @State currentPinned: boolean = false;
  @State currentArchived: boolean = false;
  @State infoStats: StatsResult | null = null;
  @State infoGenerated: string[] = [];
  @State infoLoading: boolean = false;
  @State renameInput: string = '';
  @State pendingImages: ImagePayload[] = [];
  @State pendingFile: FilePayload | null = null;
  @State screens: ScreenInfo[] = [];
  @State selectedMonitor: number = 0;
  @State screenTick: number = 0;
  @State screenViewW: number = 0;
  @State screenViewH: number = 0;
  @State keyboardText: string = '';
  @State fileRoot: string = '';
  @State filePath: string = '';
  @State fileEntries: FileEntry[] = [];
  @State fileViewMode: string = 'list';
  @State fileViewName: string = '';
  @State fileViewText: string = '';
  @State fileViewImageUrl: string = '';
  @State fileLoading: boolean = false;
  @State shellOutput: string = '';
  @State shellPos: number = 0;
  @State shellRunning: boolean = false;
  @State shellKind: string = 'cmd';
  @State shellInput: string = '';
  @State shellGen: number = 0;
  @State trajectory: TrajectoryResult | null = null;
  @State trajectoryLoading: boolean = false;
  @State contextResult: ContextResult | null = null;
  @State contextLoading: boolean = false;
  @State modelOptions: ModelOption[] = [];
  @State permissionOptions: PermissionOption[] = [];
  @State selectedProvider: string = '';
  @State selectedModel: string = '';
  @State selectedEffort: string = '';
  @State selectedPermission: string = '';
  @State plugins: PluginBundle[] = [];
  @State pluginsLoading: boolean = false;
  @State wolMac: string = '';
  private contextRequestSeq: number = 0;
  private screenTimer: number = -1;
  private shellTimer: number = -1;
  private shellBusy: boolean = false;
  private consoleScroller: Scroller = new Scroller();
  private pref: preferences.Preferences | null = null;
  private api: ApiClient | null = null;
  private stream: StreamClient | null = null;
  private streamRetryCount: number = 0;
  private streamOpenedAt: number = 0;
  private infoRequestSeq: number = 0;
  private scroller: Scroller = new Scroller();

  aboutToAppear(): void {
    this.init();
  }

  aboutToDisappear(): void {
    this.stopStream();
    this.stopScreenTimer();
    this.stopConsoleTimer();
  }

  onBackPress(): boolean {
    if (this.screen === 'plugins') {
      this.screen = 'settings';
      return true;
    }
    if (this.screen === 'power') {
      this.screen = 'settings';
      return true;
    }
    if (this.screen === 'sessionSettings') {
      this.backToSessionInfo();
      return true;
    }
    if (this.screen === 'trajectory') {
      this.returnToChat();
      return true;
    }
    if (this.screen === 'console') {
      this.leaveConsole();
      return true;
    }
    if (this.screen === 'files') {
      this.backFromFiles();
      return true;
    }
    if (this.screen === 'screen') {
      this.goHome();
      return true;
    }
    if (this.screen === 'info') {
      this.returnToChat();
      return true;
    }
    if (this.screen === 'chat') {
      this.goHome();
      return true;
    }
    if (this.screen === 'settings') {
      this.screen = 'home';
      return true;
    }
    return false;
  }

  private showToast(msg: string): void {
    promptAction.showToast({ message: msg });
  }

  private async init(): Promise<void> {
    try {
      const ctx = getContext(this) as common.UIAbilityContext;
      const pref = await preferences.getPreferences(ctx, 'dsh_remote');
      this.pref = pref;
      this.serverBase = await pref.get('serverBase', '') as string;
      this.token = await pref.get('token', '') as string;
      this.serverInput = this.serverBase;
      this.tokenInput = this.token;
      if (this.serverBase.length > 0 && this.token.length > 0) {
        await this.connect(false, false);
      }
    } catch (err) {
      this.errorText = '读取本地设置失败';
    }
  }

  private async connect(showToast: boolean, goHome: boolean): Promise<void> {
    const base = normalizeBaseUrl(this.serverInput);
    const tok = this.tokenInput.trim();
    if (base.length === 0 || tok.length === 0) {
      this.errorText = '请填写服务器地址和访问令牌';
      return;
    }
    this.stopStream();
    this.streamRetryCount = 0;
    this.loadingSessions = true;
    this.errorText = '';
    try {
      const api = new ApiClient(base, tok);
      this.clientPlatform = await api.ping();
      this.api = api;
      this.serverBase = base;
      this.token = tok;
      this.connected = true;
      this.statusText = '已连接';
      if (this.pref !== null) {
        await this.pref.put('serverBase', base);
        await this.pref.put('token', tok);
        await this.pref.flush();
      }
      await this.loadSessions();
      if (showToast) {
        this.showToast('连接成功');
      }
      if (goHome) {
        this.screen = 'home';
      }
    } catch (err) {
      this.connected = false;
      this.statusText = '连接失败';
      this.errorText = '连接失败，请检查地址、令牌和网络';
      if (showToast) {
        this.showToast('连接失败');
      }
    } finally {
      this.loadingSessions = false;
    }
  }

  private async scanPairQr(): Promise<void> {
    try {
      const ctx = getContext(this) as common.UIAbilityContext;
      const options: scanBarcode.ScanOptions = {
        scanTypes: [scanCore.ScanType.ALL],
        enableMultiMode: false,
        enableAlbum: true
      };
      const result = await scanBarcode.startScanForResult(ctx, options);
      await this.applyPairPayload(result.originalValue ?? '');
    } catch (err) {
      this.showToast('未完成扫码');
    }
  }

  private async applyPairPayload(raw: string): Promise<void> {
    let payload: PairPayload | null = null;
    try {
      const obj = JSON.parse(raw) as PairPayload;
      if (obj.type === 'dsh-remote-pair' && obj.token !== undefined && obj.token.length > 0 &&
        obj.servers !== undefined && obj.servers.length > 0) {
        payload = obj;
      }
    } catch (err) {
      payload = null;
    }
    if (payload === null) {
      this.errorText = '二维码不是 DSH Remote 配对码';
      this.showToast('二维码无效');
      return;
    }
    const token = payload.token ?? '';
    const servers = payload.servers ?? [];
    for (let i = 0; i < servers.length; i++) {
      const base = normalizeBaseUrl(servers[i]);
      if (base.length === 0) {
        continue;
      }
      this.serverInput = base;
      this.tokenInput = token;
      await this.connect(false, false);
      if (this.connected) {
        this.errorText = '';
        this.screen = 'home';
        this.showToast('扫码连接成功');
        return;
      }
    }
    this.errorText = '扫码配对失败：二维码里的服务器都连接不上';
    this.showToast('连接失败');
  }

  private async loadSessions(): Promise<void> {
    if (this.api === null) {
      return;
    }
    this.loadingSessions = true;
    try {
      this.sessions = await this.api.sessions();
      if (this.currentSid.length > 0) {
        for (let i = 0; i < this.sessions.length; i++) {
          const s: SessionInfo = this.sessions[i];
          if (s.id === this.currentSid) {
            if (s.title.length > 0) {
              this.currentTitle = s.title;
            }
            if (s.cwd.length > 0) {
              this.currentCwd = s.cwd;
            }
            this.currentPinned = s.pinned;
            this.currentArchived = s.archived;
            break;
          }
        }
      }
    } catch (err) {
      this.errorText = '加载会话列表失败';
    } finally {
      this.loadingSessions = false;
    }
  }

  private filteredSessions(): SessionInfo[] {
    const q = this.filterText.trim().toLowerCase();
    if (q.length === 0) {
      return this.sessions;
    }
    return this.sessions.filter((s: SessionInfo) =>
      s.title.toLowerCase().indexOf(q) >= 0 || s.cwd.toLowerCase().indexOf(q) >= 0);
  }

  private formatTime(ts: number): string {
    if (ts <= 0) {
      return '';
    }
    const d = new Date(ts);
    const mm = (d.getMonth() + 1).toString().padStart(2, '0');
    const dd = d.getDate().toString().padStart(2, '0');
    const hh = d.getHours().toString().padStart(2, '0');
    const mi = d.getMinutes().toString().padStart(2, '0');
    return mm + '-' + dd + ' ' + hh + ':' + mi;
  }

  private stopStream(): void {
    this.streamOpenedAt = 0;
    if (this.stream !== null) {
      this.stream.stop();
      this.stream = null;
    }
  }

  private startStream(): void {
    this.stopStream();
    if (this.api === null || this.currentSid.length === 0) {
      return;
    }
    const sid = this.currentSid;
    this.streamOpenedAt = 0;
    this.stream = new StreamClient(
      this.api.baseUrl,
      this.api.token,
      sid,
      (frame: StreamFrame) => {
        if (sid === this.currentSid) {
          this.onFrame(frame);
        }
      },
      () => {
        if (sid === this.currentSid) {
          this.onStreamDone();
        }
      }
    );
    this.stream.start();
  }

  private scrollToBottom(): void {
    setTimeout(() => {
      this.scroller.scrollEdge(Edge.Bottom);
    }, 40);
  }

  private openSession(s: SessionInfo): void {
    this.stopStream();
    this.streamRetryCount = 0;
    this.currentSid = s.id;
    this.currentTitle = s.title;
    this.currentCwd = s.cwd;
    this.currentPinned = s.pinned;
    this.currentArchived = s.archived;
    this.renameInput = s.title;
    this.infoStats = null;
    this.infoGenerated = [];
    this.pendingImages = [];
    this.pendingFile = null;
    this.messages = [];
    this.liveActive = false;
    this.liveText = '';
    this.liveThink = '';
    this.toolStatus = '';
    this.running = s.running;
    this.errorText = '';
    this.screen = 'chat';
    this.loadHistory(s.id);
    this.startStream();
  }

  private newChat(): void {
    this.stopStream();
    this.streamRetryCount = 0;
    this.currentSid = '';
    this.currentTitle = '新会话';
    this.currentCwd = '';
    this.currentPinned = false;
    this.currentArchived = false;
    this.infoStats = null;
    this.infoGenerated = [];
    this.pendingImages = [];
    this.pendingFile = null;
    this.messages = [];
    this.liveActive = false;
    this.liveText = '';
    this.liveThink = '';
    this.toolStatus = '';
    this.running = false;
    this.errorText = '';
    this.screen = 'chat';
  }

  private goHome(): void {
    this.stopStream();
    this.stopScreenTimer();
    this.stopConsoleTimer();
    this.streamRetryCount = 0;
    this.screen = 'home';
    this.currentSid = '';
    this.currentPinned = false;
    this.currentArchived = false;
    this.infoStats = null;
    this.infoGenerated = [];
    this.pendingImages = [];
    this.pendingFile = null;
    this.running = false;
    this.liveActive = false;
    this.liveText = '';
    this.liveThink = '';
    this.toolStatus = '';
    this.loadSessions();
  }

  private async loadHistory(sid: string): Promise<void> {
    if (this.api === null || sid.length === 0) {
      return;
    }
    this.loadingHistory = true;
    try {
      const result: HistoryResult = await this.api.history(sid, 40);
      if (this.currentSid === sid) {
        this.messages = result.messages ?? [];
        this.scrollToBottom();
      }
    } catch (err) {
      this.errorText = '加载会话消息失败';
    } finally {
      this.loadingHistory = false;
    }
  }

  private async sendMessage(): Promise<void> {
    const text = this.inputText.trim();
    const images = this.pendingImages;
    const file = this.pendingFile;
    const files = file !== null ? [file] : [];
    const hasImages = images.length > 0;
    const hasFile = files.length > 0;
    if ((text.length === 0 && !hasImages && !hasFile) || this.sending || this.api === null) {
      return;
    }
    if (this.currentSid.length > 0 && this.stream === null) {
      this.startStream();
    }
    this.streamRetryCount = 0;
    this.inputText = '';
    this.pendingImages = [];
    this.pendingFile = null;
    let userText = text;
    if (userText.length === 0) {
      if (hasImages) {
        userText = '[图片]';
      } else if (file !== null) {
        userText = '[文件] ' + file.name;
      }
    }
    const userMsg: MessageInfo = { seq: -1, role: 'user', text: userText };
    this.messages = this.messages.concat([userMsg]);
    this.sending = true;
    if (!this.liveActive) {
      this.liveActive = true;
      this.liveText = '';
      this.liveThink = '';
    }
    this.running = true;
    this.errorText = '';
    this.scrollToBottom();
    try {
      const requestId = Date.now().toString() + '-' + Math.random().toString(36).substring(2);
      const result: SendResult = await this.api.send(this.currentSid, text, this.currentCwd, images, files, requestId);
      if (result.sid !== undefined && result.sid.length > 0) {
        this.currentSid = result.sid;
        if (result.cwd !== undefined && result.cwd.length > 0) {
          this.currentCwd = result.cwd;
        }
        if (result.title !== undefined && result.title.length > 0) {
          this.currentTitle = result.title;
        }
        if (this.stream === null) {
          this.startStream();
        }
      }
    } catch (err) {
      this.pendingImages = images;
      this.pendingFile = file;
      this.running = false;
      this.liveActive = false;
      this.errorText = '发送失败，请检查连接';
      this.showToast('发送失败');
    } finally {
      this.sending = false;
    }
  }

  private imageMime(uri: string): string {
    let clean = uri.toLowerCase();
    const q = clean.indexOf('?');
    if (q >= 0) {
      clean = clean.substring(0, q);
    }
    if (clean.endsWith('.png')) {
      return 'image/png';
    }
    if (clean.endsWith('.gif')) {
      return 'image/gif';
    }
    if (clean.endsWith('.webp')) {
      return 'image/webp';
    }
    if (clean.endsWith('.bmp')) {
      return 'image/bmp';
    }
    return 'image/jpeg';
  }

  private imageName(uri: string): string {
    let clean = uri;
    const q = clean.indexOf('?');
    if (q >= 0) {
      clean = clean.substring(0, q);
    }
    const slash = clean.lastIndexOf('/');
    if (slash >= 0 && slash < clean.length - 1) {
      return clean.substring(slash + 1);
    }
    return 'image';
  }

  private async pickImages(): Promise<void> {
    const remain = 9 - this.pendingImages.length;
    if (remain <= 0) {
      this.showToast('最多一次发送 9 张图片');
      return;
    }
    try {
      const picker = new photoAccessHelper.PhotoViewPicker();
      const options = new photoAccessHelper.PhotoSelectOptions();
      options.MIMEType = photoAccessHelper.PhotoViewMIMETypes.IMAGE_TYPE;
      options.maxSelectNumber = remain;
      const result = await picker.select(options);
      const uris = result.photoUris ?? [];
      let next = this.pendingImages;
      for (let i = 0; i < uris.length && next.length < 9; i++) {
        const uri = uris[i];
        try {
          const file = fileIo.openSync(uri, fileIo.OpenMode.READ_ONLY);
          try {
            const stat = fileIo.statSync(file.fd);
            if (stat.size <= 0) {
              continue;
            }
            const buffer = new ArrayBuffer(stat.size);
            fileIo.readSync(file.fd, buffer);
            const bytes = new Uint8Array(buffer);
            const base64Helper = new util.Base64Helper();
            const base64 = base64Helper.encodeToStringSync(bytes);
            const payload: ImagePayload = {
              mediaType: this.imageMime(uri),
              data: base64,
              name: this.imageName(uri)
            };
            next = next.concat([payload]);
          } finally {
            fileIo.closeSync(file);
          }
        } catch (err) {
          console.error('read image failed: ' + JSON.stringify(err));
        }
      }
      this.pendingImages = next;
    } catch (err) {
      this.showToast('选择图片失败');
    }
  }

  private async stopTurn(): Promise<void> {
    if (this.api === null || this.currentSid.length === 0) {
      return;
    }
    try {
      await this.api.cancel(this.currentSid);
      this.running = false;
      this.liveActive = false;
      this.toolStatus = '';
    } catch (err) {
      this.showToast('停止失败');
    }
  }

  private async pickFile(): Promise<void> {
    try {
      const ctx = getContext(this) as common.UIAbilityContext;
      const documentPicker = new picker.DocumentViewPicker(ctx);
      const options = new picker.DocumentSelectOptions();
      options.maxSelectNumber = 1;
      const uris = await documentPicker.select(options);
      if (uris.length === 0) {
        return;
      }
      const uri = uris[0];
      const file = fileIo.openSync(uri, fileIo.OpenMode.READ_ONLY);
      try {
        const stat = fileIo.statSync(file.fd);
        if (stat.size <= 0) {
          return;
        }
        const buffer = new ArrayBuffer(stat.size);
        fileIo.readSync(file.fd, buffer);
        const bytes = new Uint8Array(buffer);
        const base64Helper = new util.Base64Helper();
        this.pendingFile = {
          name: this.imageName(uri),
          data: base64Helper.encodeToStringSync(bytes)
        };
      } finally {
        fileIo.closeSync(file);
      }
    } catch (err) {
      this.showToast('选择文件失败');
    }
  }

  private stopScreenTimer(): void {
    if (this.screenTimer >= 0) {
      clearInterval(this.screenTimer);
      this.screenTimer = -1;
    }
  }

  private startScreenTimer(): void {
    this.stopScreenTimer();
    this.screenTick = Date.now();
    this.screenTimer = setInterval(() => {
      this.screenTick = Date.now();
    }, 2000);
  }

  private async loadScreens(): Promise<void> {
    if (this.api === null) {
      return;
    }
    try {
      const list = await this.api.screens();
      this.screens = list;
      if (list.length > 0) {
        let primary = list[0].index;
        for (let i = 0; i < list.length; i++) {
          if (list[i].primary) {
            primary = list[i].index;
            break;
          }
        }
        this.selectedMonitor = primary;
      }
    } catch (err) {
      this.errorText = '获取显示器列表失败';
    }
  }

  private openScreen(): void {
    if (this.api === null) {
      this.showToast('先连接电脑');
      return;
    }
    this.errorText = '';
    this.screen = 'screen';
    this.selectedMonitor = 0;
    this.loadScreens();
    this.startScreenTimer();
  }

  private screenUrl(): string {
    if (this.api === null) {
      return '';
    }
    return this.api.baseUrl + '/api/screen.jpg?t=' + encodeURIComponent(this.api.token) +
      '&monitor=' + this.selectedMonitor.toString() + '&w=1600&_=' + this.screenTick.toString();
  }

  private currentScreenInfo(): ScreenInfo | null {
    for (let i = 0; i < this.screens.length; i++) {
      if (this.screens[i].index === this.selectedMonitor) {
        return this.screens[i];
      }
    }
    return null;
  }

  private async touchScreen(tx: number, ty: number): Promise<void> {
    if (this.api === null || this.screenViewW <= 0 || this.screenViewH <= 0) {
      return;
    }
    const info = this.currentScreenInfo();
    if (info === null) {
      return;
    }
    const imgAspect = info.width / info.height;
    const boxAspect = this.screenViewW / this.screenViewH;
    let drawW = this.screenViewW;
    let drawH = this.screenViewH;
    let offX = 0;
    let offY = 0;
    if (boxAspect > imgAspect) {
      drawH = this.screenViewH;
      drawW = drawH * imgAspect;
      offX = (this.screenViewW - drawW) / 2;
    } else {
      drawW = this.screenViewW;
      drawH = drawW / imgAspect;
      offY = (this.screenViewH - drawH) / 2;
    }
    if (drawW <= 0 || drawH <= 0) {
      return;
    }
    const px = (tx - offX) / drawW;
    const py = (ty - offY) / drawH;
    if (px < 0 || px > 1 || py < 0 || py > 1) {
      return;
    }
    const absX = Math.round((info.x ?? 0) + px * info.width);
    const absY = Math.round((info.y ?? 0) + py * info.height);
    try {
      await this.api.mouseClick('left', absX, absY);
    } catch (err) {
      this.showToast('鼠标点击失败');
    }
  }

  private async sendKeyboardText(): Promise<void> {
    const text = this.keyboardText;
    if (text.length === 0 || this.api === null) {
      return;
    }
    try {
      await this.api.keyboardType(text);
      this.keyboardText = '';
    } catch (err) {
      this.showToast('键盘输入失败');
    }
  }

  private async sendKey(key: string): Promise<void> {
    if (this.api === null) {
      return;
    }
    try {
      await this.api.keyboardKey(key);
    } catch (err) {
      this.showToast('按键发送失败');
    }
  }

  private async rightClick(): Promise<void> {
    if (this.api === null) {
      return;
    }
    try {
      await this.api.mouseClick('right');
    } catch (err) {
      this.showToast('鼠标右键失败');
    }
  }

  private stopConsoleTimer(): void {
    if (this.shellTimer >= 0) {
      clearInterval(this.shellTimer);
      this.shellTimer = -1;
    }
  }

  private openConsole(): void {
    if (this.api === null) {
      this.showToast('先连接电脑');
      return;
    }
    this.errorText = '';
    this.shellOutput = '';
    this.shellPos = 0;
    this.shellGen = 0;
    this.shellRunning = false;
    this.screen = 'console';
    this.attachConsole();
  }

  private startConsoleTimer(): void {
    this.stopConsoleTimer();
    this.shellTimer = setInterval(() => {
      this.refreshShell();
    }, 800);
  }

  private async attachConsole(): Promise<void> {
    if (this.api === null) {
      return;
    }
    try {
      const result = await this.api.shellRead(0);
      if (this.screen !== 'console') {
        return;
      }
      if (result.running === true) {
        this.applyShellRead(result);
        this.startConsoleTimer();
      } else {
        await this.startShell(this.shellKind);
      }
    } catch (err) {
      if (this.screen === 'console') {
        await this.startShell(this.shellKind);
      }
    }
  }

  private async startShell(kind: string): Promise<void> {
    if (this.api === null) {
      return;
    }
    try {
      const actual = await this.api.shellOpen(kind);
      if (this.screen !== 'console') {
        return;
      }
      this.shellKind = actual;
      this.shellOutput = '';
      this.shellPos = 0;
      this.shellGen = 0;
      this.shellRunning = true;
      this.errorText = '';
      this.startConsoleTimer();
    } catch (err) {
      this.shellRunning = false;
      this.errorText = '启动终端失败';
      this.showToast('启动终端失败');
    }
  }

  private applyShellRead(result: ShellReadResult): void {
    if (result.gen !== undefined) {
      if (this.shellGen !== 0 && result.gen !== this.shellGen) {
        this.shellOutput = '';
        this.shellPos = 0;
        this.shellGen = result.gen;
        return;
      }
      this.shellGen = result.gen;
    }
    if (result.data !== undefined && result.data.length > 0) {
      this.shellOutput += result.data;
      if (this.shellOutput.length > 200000) {
        this.shellOutput = this.shellOutput.substring(this.shellOutput.length - 100000);
      }
      this.consoleScroller.scrollEdge(Edge.Bottom);
    }
    if (result.pos !== undefined) {
      this.shellPos = result.pos;
    }
    if (result.running !== undefined) {
      this.shellRunning = result.running;
    }
    if (result.shell !== undefined) {
      this.shellKind = result.shell;
    }
  }

  private async refreshShell(): Promise<void> {
    if (this.api === null || this.screen !== 'console' || this.shellBusy) {
      return;
    }
    this.shellBusy = true;
    try {
      const result = await this.api.shellRead(this.shellPos);
      if (this.screen === 'console') {
        this.applyShellRead(result);
      }
    } catch (err) {
      console.error('shell poll failed');
    } finally {
      this.shellBusy = false;
    }
  }

  private async sendShell(): Promise<void> {
    const command = this.shellInput;
    if (command.length === 0 || this.api === null) {
      return;
    }
    if (!this.shellRunning) {
      this.showToast('终端未启动');
      return;
    }
    this.shellInput = '';
    try {
      await this.api.shellWrite(command + '\r\n');
    } catch (err) {
      this.showToast('命令发送失败');
    }
  }

  private async sendShellControl(data: string): Promise<void> {
    if (this.api === null || !this.shellRunning) {
      return;
    }
    try {
      await this.api.shellWrite(data);
    } catch (err) {
      this.showToast('控制字符发送失败');
    }
  }

  private clearConsole(): void {
    this.shellOutput = '';
  }

  private async leaveConsole(): Promise<void> {
    this.stopConsoleTimer();
    this.screen = 'home';
    this.shellRunning = false;
    if (this.api !== null) {
      try {
        await this.api.shellClose();
      } catch (err) {
        console.error('shell close failed');
      }
    }
  }

  private fileJoin(base: string, name: string): string {
    return base.length > 0 ? base + '/' + name : name;
  }

  private isImageName(name: string): boolean {
    const lower = name.toLowerCase();
    return lower.endsWith('.png') || lower.endsWith('.jpg') || lower.endsWith('.jpeg') ||
      lower.endsWith('.gif') || lower.endsWith('.webp') || lower.endsWith('.bmp');
  }

  private openFiles(): void {
    if (this.currentSid.length === 0 || this.currentCwd.length === 0) {
      this.showToast('先打开一个会话');
      return;
    }
    this.fileRoot = this.currentCwd;
    this.filePath = '';
    this.fileEntries = [];
    this.fileViewMode = 'list';
    this.fileViewName = '';
    this.fileViewText = '';
    this.fileViewImageUrl = '';
    this.errorText = '';
    this.screen = 'files';
    this.loadFiles('');
  }

  private async loadFiles(path: string): Promise<void> {
    if (this.api === null || this.fileRoot.length === 0) {
      return;
    }
    this.filePath = path;
    this.fileViewMode = 'list';
    this.fileEntries = [];
    this.errorText = '';
    this.fileLoading = true;
    try {
      const result = await this.api.listFiles(this.fileRoot, path);
      this.fileEntries = result.entries ?? [];
    } catch (err) {
      this.errorText = '读取目录失败';
    } finally {
      this.fileLoading = false;
    }
  }

  private fileRawUrl(name: string): string {
    if (this.api === null) {
      return '';
    }
    const rel = this.fileJoin(this.filePath, name);
    return this.api.baseUrl + '/api/files/raw?root=' + encodeURIComponent(this.fileRoot) +
      '&path=' + encodeURIComponent(rel) + '&t=' + encodeURIComponent(this.api.token) +
      '&_=' + Date.now().toString();
  }

  private async openFileEntry(entry: FileEntry): Promise<void> {
    if (entry.type === 'directory') {
      this.loadFiles(this.fileJoin(this.filePath, entry.name));
      return;
    }
    this.fileViewName = entry.name;
    this.errorText = '';
    if (this.isImageName(entry.name)) {
      this.fileViewImageUrl = this.fileRawUrl(entry.name);
      this.fileViewMode = 'image';
      return;
    }
    this.fileLoading = true;
    try {
      const result = await this.api.readFile(this.fileRoot, this.fileJoin(this.filePath, entry.name));
      this.fileViewText = result.text ?? '';
      this.fileViewMode = 'text';
    } catch (err) {
      this.errorText = '读取文件失败';
    } finally {
      this.fileLoading = false;
    }
  }

  private fileUp(): void {
    if (this.filePath.length === 0) {
      return;
    }
    const slash = this.filePath.lastIndexOf('/');
    const parent = slash >= 0 ? this.filePath.substring(0, slash) : '';
    this.loadFiles(parent);
  }

  private backFromFiles(): void {
    if (this.fileViewMode !== 'list') {
      this.fileViewMode = 'list';
      return;
    }
    if (this.currentSid.length > 0) {
      this.returnToChat();
    } else {
      this.goHome();
    }
  }

  private openTrajectory(): void {
    if (this.currentSid.length === 0) {
      this.showToast('先打开一个会话');
      return;
    }
    this.errorText = '';
    this.trajectory = null;
    this.screen = 'trajectory';
    this.loadTrajectory();
  }

  private async loadTrajectory(): Promise<void> {
    if (this.api === null || this.currentSid.length === 0) {
      return;
    }
    const sid = this.currentSid;
    this.trajectoryLoading = true;
    try {
      const result = await this.api.trajectory(sid);
      if (this.currentSid === sid) {
        this.trajectory = result;
      }
    } catch (err) {
      if (this.currentSid === sid) {
        this.errorText = '加载会话轨迹失败';
      }
    } finally {
      if (this.currentSid === sid) {
        this.trajectoryLoading = false;
      }
    }
  }

  private trajectoryTurns(): TrajectoryTurn[] {
    const result = this.trajectory;
    if (result === null || result.turns === undefined) {
      return [];
    }
    return result.turns;
  }

  private trajectoryItems(turn: TrajectoryTurn): TrajectoryItem[] {
    return turn.items ?? [];
  }

  private trajectoryKindLabel(kind: string | undefined): string {
    if (kind === 'assistant') {
      return '助手';
    }
    if (kind === 'tool') {
      return '工具';
    }
    if (kind === 'user') {
      return '用户';
    }
    return kind ?? '事件';
  }

  private trajectoryClip(text: string | undefined, max: number): string {
    if (text === undefined) {
      return '';
    }
    if (text.length <= max) {
      return text;
    }
    return text.substring(0, max) + '…';
  }

  private openSessionSettings(): void {
    if (this.currentSid.length === 0) {
      this.showToast('先打开一个会话');
      return;
    }
    this.errorText = '';
    this.contextResult = null;
    this.modelOptions = [];
    this.permissionOptions = [];
    this.selectedProvider = '';
    this.selectedModel = '';
    this.selectedEffort = '';
    this.selectedPermission = '';
    this.screen = 'sessionSettings';
    this.loadContext();
  }

  private backToSessionInfo(): void {
    this.screen = 'info';
    this.loadInfo();
  }

  private async loadContext(): Promise<void> {
    if (this.api === null || this.currentSid.length === 0) {
      return;
    }
    const sid = this.currentSid;
    this.contextRequestSeq++;
    const requestId = this.contextRequestSeq;
    this.contextLoading = true;
    try {
      const result = await this.api.context(sid);
      if (this.currentSid !== sid || this.contextRequestSeq !== requestId) {
        return;
      }
      this.contextResult = result;
      const options: ModelOption[] = [];
      const groups = result.model?.catalog?.groups ?? [];
      for (let i = 0; i < groups.length; i++) {
        const group = groups[i];
        const models = group.models ?? [];
        for (let j = 0; j < models.length; j++) {
          const model = models[j];
          options.push({
            provider: group.id ?? '',
            providerName: group.name ?? group.id ?? '',
            modelId: model.id ?? '',
            modelName: model.name ?? model.id ?? '',
            efforts: model.reasoning?.efforts ?? [],
            defaultEffort: model.reasoning?.defaultEffort ?? ''
          });
        }
      }
      this.modelOptions = options;
      this.permissionOptions = result.permission?.catalog?.options ?? [];
      const current = result.model?.current;
      if (current !== undefined) {
        this.selectedProvider = current.provider ?? '';
        this.selectedModel = current.model ?? '';
        this.selectedEffort = current.reasoningEffort ?? '';
      }
      this.selectedPermission = result.permission?.current ?? '';
    } catch (err) {
      if (this.currentSid === sid && this.contextRequestSeq === requestId) {
        this.errorText = '加载模型/权限失败';
      }
    } finally {
      if (this.contextRequestSeq === requestId) {
        this.contextLoading = false;
      }
    }
  }

  private chooseModel(option: ModelOption): void {
    this.selectedProvider = option.provider;
    this.selectedModel = option.modelId;
    this.selectedEffort = option.defaultEffort;
  }

  private selectedEffortOptions(): ModelEffort[] {
    for (let i = 0; i < this.modelOptions.length; i++) {
      const option = this.modelOptions[i];
      if (option.provider === this.selectedProvider && option.modelId === this.selectedModel) {
        return option.efforts;
      }
    }
    return [];
  }

  private async applyModel(): Promise<void> {
    if (this.api === null || this.currentSid.length === 0 ||
      this.selectedProvider.length === 0 || this.selectedModel.length === 0) {
      return;
    }
    try {
      await this.api.setModel(this.currentSid, this.selectedProvider, this.selectedModel,
        this.selectedEffort.length > 0 ? this.selectedEffort : null);
      this.showToast('模型已切换');
      await this.loadContext();
    } catch (err) {
      this.showToast('模型切换失败');
    }
  }

  private async applyPermission(preset: string): Promise<void> {
    if (this.api === null || this.currentSid.length === 0 || preset.length === 0) {
      return;
    }
    try {
      await this.api.setPermission(this.currentSid, preset);
      this.selectedPermission = preset;
      this.showToast('权限已切换');
    } catch (err) {
      this.showToast('权限切换失败');
    }
  }

  private permissionLabel(value: string | undefined): string {
    if (value === 'read-only') {
      return '只读';
    }
    if (value === 'workspace-write') {
      return '工作区可写';
    }
    if (value === 'danger-full-access') {
      return '完全访问';
    }
    return value ?? '';
  }

  private async copyText(text: string, success: string): Promise<void> {
    if (text.length === 0) {
      return;
    }
    try {
      const data = pasteboard.createData(pasteboard.MIMETYPE_TEXT_PLAIN, text);
      const systemPasteboard = pasteboard.getSystemPasteboard();
      await systemPasteboard.setData(data);
      this.showToast(success);
    } catch (err) {
      this.showToast('复制失败');
    }
  }

  private async copySessionMarkdown(): Promise<void> {
    if (this.api === null || this.currentSid.length === 0) {
      return;
    }
    try {
      const result = await this.api.exportSession(this.currentSid);
      await this.copyText(result.markdown ?? '', '已复制会话 Markdown');
    } catch (err) {
      this.showToast('复制会话失败');
    }
  }

  private copyMessage(message: MessageInfo): void {
    if (message.text.length > 0) {
      this.copyText(message.text, '已复制消息');
    } else if (message.images !== undefined && message.images.length > 0) {
      this.copyText('[图片]', '已复制消息');
    }
  }

  private async sendWol(): Promise<void> {
    const mac = this.wolMac.trim();
    if (this.api === null || mac.length === 0) {
      this.showToast('请输入 MAC 地址');
      return;
    }
    try {
      await this.api.wol(mac);
      this.showToast('已发送唤醒包');
    } catch (err) {
      this.showToast('唤醒失败，请检查 MAC 地址');
    }
  }

  private openPowerScreen(): void {
    if (!this.connected || this.api === null) {
      this.showToast('先连接电脑');
      return;
    }
    this.errorText = '';
    this.screen = 'power';
  }

  private confirmPower(title: string, message: string, action: string): void {
    AlertDialog.show({
      title: title,
      message: message,
      primaryButton: {
        value: '取消',
        action: () => {
        }
      },
      secondaryButton: {
        value: '确定',
        action: () => {
          this.sendPower(action);
        }
      }
    });
  }

  private async sendPower(action: string): Promise<void> {
    if (this.api === null) {
      return;
    }
    try {
      await this.api.power(action);
      this.showToast('指令已发送');
    } catch (err) {
      this.showToast('电源操作失败');
    }
  }

  private openPlugins(): void {
    if (!this.connected || this.api === null) {
      this.showToast('先连接电脑');
      return;
    }
    this.errorText = '';
    this.plugins = [];
    this.screen = 'plugins';
    this.loadPlugins();
  }

  private async loadPlugins(): Promise<void> {
    if (this.api === null) {
      return;
    }
    this.pluginsLoading = true;
    try {
      const result = await this.api.plugins();
      this.plugins = result.bundles ?? [];
    } catch (err) {
      this.errorText = '读取插件列表失败';
    } finally {
      this.pluginsLoading = false;
    }
  }

  private canTogglePlugin(bundle: PluginBundle): boolean {
    return bundle.removable === true && (bundle.readOnlyReason ?? '').length === 0;
  }

  private async togglePlugin(bundle: PluginBundle, on: boolean): Promise<void> {
    const name = bundle.name ?? '';
    if (this.api === null || name.length === 0 || !this.canTogglePlugin(bundle)) {
      return;
    }
    try {
      await this.api.setPlugin(name, on);
      this.showToast(on ? '插件已启用' : '插件已停用');
    } catch (err) {
      this.showToast('插件切换失败');
    } finally {
      await this.loadPlugins();
    }
  }

  private openInfo(): void {
    if (this.currentSid.length === 0) {
      this.showToast('先打开一个会话');
      return;
    }
    this.renameInput = this.currentTitle;
    this.errorText = '';
    this.screen = 'info';
    this.loadInfo();
  }

  private async loadInfo(): Promise<void> {
    if (this.api === null || this.currentSid.length === 0) {
      return;
    }
    const sid = this.currentSid;
    this.infoRequestSeq++;
    const requestId = this.infoRequestSeq;
    this.infoStats = null;
    this.infoGenerated = [];
    this.infoLoading = true;
    try {
      const stats = await this.api.stats(sid);
      const files = await this.api.generatedFiles(sid);
      if (this.currentSid === sid && this.infoRequestSeq === requestId) {
        this.infoStats = stats;
        this.infoGenerated = files;
      }
    } catch (err) {
      if (this.currentSid === sid && this.infoRequestSeq === requestId) {
        this.errorText = '加载会话信息失败';
      }
    } finally {
      if (this.infoRequestSeq === requestId) {
        this.infoLoading = false;
      }
    }
  }

  private async saveRename(): Promise<void> {
    const title = this.renameInput.trim();
    if (title.length === 0 || this.api === null || this.currentSid.length === 0) {
      return;
    }
    try {
      await this.api.rename(this.currentSid, title);
      this.currentTitle = title;
      this.showToast('已重命名');
      this.loadSessions();
    } catch (err) {
      this.showToast('重命名失败');
    }
  }

  private async togglePin(): Promise<void> {
    if (this.api === null || this.currentSid.length === 0) {
      return;
    }
    const next = !this.currentPinned;
    try {
      await this.api.pin(this.currentSid, next);
      this.currentPinned = next;
      this.showToast(next ? '已置顶' : '已取消置顶');
      this.loadSessions();
    } catch (err) {
      this.showToast('置顶操作失败');
    }
  }

  private async toggleArchive(): Promise<void> {
    if (this.api === null || this.currentSid.length === 0) {
      return;
    }
    const next = !this.currentArchived;
    try {
      await this.api.archive(this.currentSid, next);
      this.currentArchived = next;
      this.showToast(next ? '已归档' : '已取消归档');
      this.loadSessions();
    } catch (err) {
      this.showToast('归档操作失败');
    }
  }

  private fmtNumber(n: number | undefined): string {
    if (n === undefined) {
      return '-';
    }
    if (n >= 1000000) {
      return (n / 1000000).toFixed(2) + 'M';
    }
    if (n >= 1000) {
      return (n / 1000).toFixed(1) + 'K';
    }
    return Math.round(n).toString();
  }

  private fmtDuration(ms: number | undefined): string {
    if (ms === undefined) {
      return '-';
    }
    const seconds = ms / 1000;
    if (seconds >= 60) {
      return (seconds / 60).toFixed(1) + ' 分钟';
    }
    return seconds.toFixed(1) + ' 秒';
  }

  private infoModelLabel(): string {
    const stats = this.infoStats;
    if (stats === null || stats.model === undefined) {
      return '-';
    }
    const model = stats.model;
    return (model.provider ?? '') + ' / ' + (model.model ?? '') + ' / ' + (model.reasoningEffort ?? '');
  }

  private infoCacheLabel(): string {
    const stats = this.infoStats;
    if (stats === null || stats.cacheHitRate === undefined || stats.cacheHitRate === null) {
      return '-';
    }
    return (stats.cacheHitRate * 100).toFixed(1) + '%';
  }

  private infoContextLabel(): string {
    const stats = this.infoStats;
    if (stats === null || stats.contextPressure === undefined) {
      return '-';
    }
    const p = stats.contextPressure;
    return this.fmtNumber(p.pressureTokens) + ' / ' + this.fmtNumber(p.contextWindow);
  }

  private infoTokensLabel(): string {
    const stats = this.infoStats;
    if (stats === null || stats.tokenUsage === undefined) {
      return '-';
    }
    const u = stats.tokenUsage;
    return '输入 ' + this.fmtNumber(u.uncachedInputTokens) + ' · 输出 ' + this.fmtNumber(u.outputTokens) +
      ' · 缓存读 ' + this.fmtNumber(u.cacheReadTokens);
  }

  private infoTurnsLabel(): string {
    const stats = this.infoStats;
    if (stats === null || stats.sessionStats === undefined) {
      return '-';
    }
    const s = stats.sessionStats;
    return (s.turns ?? 0).toString() + ' 轮 · ' + (s.steps ?? 0).toString() + ' 步';
  }

  private infoLlmLabel(): string {
    const stats = this.infoStats;
    if (stats === null || stats.sessionStats === undefined) {
      return '-';
    }
    const s = stats.sessionStats;
    return 'LLM ' + this.fmtDuration(s.llmMs) + ' · 工具 ' + this.fmtDuration(s.toolMs);
  }

  private toolLabel(data: ToolEventData | undefined): string {
    if (data === undefined) {
      return '正在调用工具';
    }
    const name = data.name ?? 'tool';
    let detail = data.description ?? data.command ?? '';
    if (detail.length === 0 && data.arguments !== undefined && data.arguments.length > 0) {
      try {
        const args = JSON.parse(data.arguments) as ToolArguments;
        detail = args.description ?? args.command ?? args.cmd ?? args.file_path ?? '';
      } catch (err) {
        detail = '';
      }
    }
    if (detail.length > 0) {
      return '正在运行：' + name + ' · ' + detail;
    }
    return '正在运行：' + name;
  }

  private onFrame(frame: StreamFrame): void {
    const t = frame.type ?? '';
    if (t === 'open') {
      this.streamOpenedAt = Date.now();
      return;
    }
    if (t === 'snapshot') {
      return;
    }
    if (t === 'delta' || t === 'reasoning' || t === 'stream' || t === 'event') {
      this.streamRetryCount = 0;
    }
    if (t === 'error') {
      this.errorText = '流式连接错误：' + (frame.error ?? 'unknown');
      this.running = false;
      this.clearLive();
      this.stopStream();
      return;
    }
    if (t === 'delta') {
      this.liveActive = true;
      this.liveText += frame.text ?? '';
      this.scrollToBottom();
      return;
    }
    if (t === 'reasoning') {
      this.liveActive = true;
      this.liveThink += frame.text ?? '';
      this.scrollToBottom();
      return;
    }
    if (t === 'stream') {
      const state = frame.state ?? '';
      if (state === 'end') {
        this.liveActive = false;
      } else {
        this.liveActive = true;
        this.liveText = '';
        this.liveThink = '';
      }
      return;
    }
    if (t === 'event') {
      const ev: StreamEvent | undefined = frame.event;
      if (ev === undefined) {
        return;
      }
      const et = ev.type ?? '';
      if (et === 'turn/start') {
        this.running = true;
        this.liveActive = true;
        this.liveText = '';
        this.liveThink = '';
        this.toolStatus = '';
      } else if (et === 'turn/end') {
        this.running = false;
        this.liveActive = false;
        this.toolStatus = '';
        this.finishTurn();
      } else if (et === 'tool/call') {
        this.toolStatus = this.toolLabel(ev.data);
      } else if (et === 'tool/result') {
        this.toolStatus = '';
      }
    }
  }

  private async finishTurn(): Promise<void> {
    const sid = this.currentSid;
    await this.loadHistory(sid);
    if (this.currentSid === sid) {
      this.liveActive = false;
      this.liveText = '';
      this.liveThink = '';
      this.loadSessions();
    }
  }

  private isChatScreen(): boolean {
    return this.screen === 'chat' || this.screen === 'info' || this.screen === 'sessionSettings';
  }

  private returnToChat(): void {
    this.screen = 'chat';
    if (this.stream === null && this.currentSid.length > 0) {
      this.syncRunning(this.currentSid);
    }
  }

  private onStreamDone(): void {
    const sid = this.currentSid;
    const lived = this.streamOpenedAt > 0 ? Date.now() - this.streamOpenedAt : 0;
    this.stream = null;
    this.streamOpenedAt = 0;
    if (lived > 30000) {
      this.streamRetryCount = 0;
    }
    if (sid.length === 0 || !this.isChatScreen()) {
      return;
    }
    this.syncRunning(sid);
  }

  private clearLive(): void {
    this.liveActive = false;
    this.liveText = '';
    this.liveThink = '';
    this.toolStatus = '';
  }

  private scheduleReconnect(sid: string): void {
    setTimeout(() => {
      if (this.running && this.stream === null && this.currentSid === sid && this.isChatScreen()) {
        this.startStream();
      }
    }, 800);
  }

  private async syncRunning(sid: string): Promise<void> {
    if (this.api === null || this.currentSid !== sid || !this.isChatScreen()) {
      return;
    }
    let known = false;
    let stateRunning = this.running;
    try {
      stateRunning = await this.api.running(sid);
      known = true;
    } catch (err) {
      known = false;
    }
    if (this.api === null || this.currentSid !== sid || !this.isChatScreen()) {
      return;
    }
    if (known) {
      this.running = stateRunning;
      if (!stateRunning) {
        this.clearLive();
        await this.loadHistory(sid);
        return;
      }
      if (this.streamRetryCount < 5) {
        this.streamRetryCount++;
        this.scheduleReconnect(sid);
      } else {
        this.errorText = '流式连接反复中断，请检查网络';
        this.running = false;
        this.clearLive();
      }
      return;
    }
    if (this.running) {
      if (this.streamRetryCount < 5) {
        this.streamRetryCount++;
        this.scheduleReconnect(sid);
      } else {
        this.errorText = '流式连接中断，请检查网络';
        this.running = false;
        this.clearLive();
      }
    } else {
      this.clearLive();
      await this.loadHistory(sid);
    }
  }

  @Builder
  HomeView() {
    Column() {
      Row() {
        Column() {
          Text('DSH Remote').fontSize(24).fontWeight(FontWeight.Bold).fontColor('#111827')
          Text(this.connected
            ? (this.clientPlatform.length > 0 ? 'Windows bridge 已连接 · 客户端 ' + this.clientPlatform : 'Windows bridge 已连接')
            : '尚未连接 Windows bridge')
            .fontSize(12).fontColor(this.connected ? '#10B981' : '#9CA3AF').margin({ top: 3 })
        }.alignItems(HorizontalAlign.Start).layoutWeight(1)

        if (this.connected) {
          Button('终端')
            .onClick(() => {
              this.openConsole();
            })
            .height(36).fontSize(13).backgroundColor('#E8EEF9').fontColor('#2563EB').margin({ right: 8 })
          Button('投屏')
            .onClick(() => {
              this.openScreen();
            })
            .height(36).fontSize(13).backgroundColor('#E8EEF9').fontColor('#2563EB').margin({ right: 8 })
        }
        Button('设置')
          .onClick(() => {
            this.screen = 'settings';
          })
          .height(36).fontSize(13).backgroundColor('#E8EEF9').fontColor('#2563EB')
      }.width('100%').justifyContent(FlexAlign.SpaceBetween)

      if (this.errorText.length > 0) {
        Text(this.errorText).fontSize(12).fontColor('#DC2626').margin({ top: 8 })
      }

      if (!this.connected) {
        Column() {
          Text('还没有连接电脑').fontSize(17).fontWeight(FontWeight.Medium).fontColor('#111827')
          Text('先填写 Windows 电脑上的服务器地址和 bridge 访问令牌。').fontSize(13)
            .fontColor('#6B7280').textAlign(TextAlign.Center).margin({ top: 8, bottom: 16 })
          Button('打开连接设置')
            .onClick(() => {
              this.screen = 'settings';
            })
            .backgroundColor('#2563EB').fontColor('#FFFFFF').height(42).width('70%')
        }.width('100%').padding(24).margin({ top: 40 }).backgroundColor('#FFFFFF').borderRadius(16)
      } else {
        TextInput({ text: this.filterText, placeholder: '搜索会话标题或工作目录' })
          .onChange((value: string) => {
            this.filterText = value;
          })
          .height(42).width('100%').backgroundColor('#FFFFFF').borderRadius(10)
          .margin({ top: 14, bottom: 10 })

        Row() {
          Text('会话').fontSize(14).fontWeight(FontWeight.Medium).fontColor('#374151')
          Blank()
          Button('刷新')
            .onClick(() => {
              this.loadSessions();
            })
            .height(32).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB').margin({ right: 8 })
          Button('＋ 新会话')
            .onClick(() => {
              this.newChat();
            })
            .height(32).fontSize(12).backgroundColor('#2563EB').fontColor('#FFFFFF')
        }.width('100%').margin({ bottom: 8 })

        if (this.loadingSessions) {
          LoadingProgress().width(32).height(32).margin({ top: 10, bottom: 10 })
        } else if (this.filteredSessions().length === 0) {
          Text('没有会话').fontSize(13).fontColor('#9CA3AF').margin({ top: 20 })
        } else {
          List() {
            ForEach(this.filteredSessions(), (s: SessionInfo) => {
              ListItem() {
                Column() {
                  Row() {
                    Text(s.title.length > 0 ? s.title : '未命名会话')
                      .fontSize(16).fontWeight(FontWeight.Medium).fontColor('#111827')
                      .maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis }).layoutWeight(1)
                    if (s.running) {
                      Text('运行中').fontSize(10).fontColor('#FFFFFF').backgroundColor('#10B981')
                        .padding({ left: 6, right: 6, top: 2, bottom: 2 }).borderRadius(8)
                    }
                    if (s.archived) {
                      Text('已归档').fontSize(10).fontColor('#6B7280').backgroundColor('#F3F4F6')
                        .padding({ left: 6, right: 6, top: 2, bottom: 2 }).borderRadius(8).margin({ left: 4 })
                    }
                  }.width('100%')

                  Text(s.cwd).fontSize(11).fontColor('#6B7280').maxLines(1)
                    .textOverflow({ overflow: TextOverflow.Ellipsis }).margin({ top: 4 })

                  Row() {
                    Text(s.model.length > 0 ? s.model : '默认模型').fontSize(11).fontColor('#2563EB')
                    Text(' · ' + s.permission).fontSize(11).fontColor('#9CA3AF')
                    Blank()
                    Text(this.formatTime(s.updatedAt)).fontSize(11).fontColor('#9CA3AF')
                  }.width('100%').margin({ top: 6 })
                }.alignItems(HorizontalAlign.Start).padding(14).width('100%')
                .backgroundColor('#FFFFFF').borderRadius(12)
              }.margin({ bottom: 8 }).onClick(() => {
                this.openSession(s);
              })
            }, (s: SessionInfo) => s.id)
          }.layoutWeight(1).width('100%').edgeEffect(EdgeEffect.Spring)
        }
      }
    }.width('100%').height('100%').padding({ left: 14, right: 14, top: 18, bottom: 10 })
  }

  @Builder
  MessageView(m: MessageInfo) {
    Column() {
      Text(m.role === 'user' ? '我' : 'DSH')
        .fontSize(11).fontColor(m.role === 'user' ? '#2563EB' : '#6B7280').margin({ bottom: 4 })
      if (m.reasoning !== undefined && m.reasoning.length > 0) {
        Text(m.reasoning).fontSize(11).fontColor('#6B7280').lineHeight(17)
          .maxLines(6).textOverflow({ overflow: TextOverflow.Ellipsis })
          .padding(8).width('100%').backgroundColor('#F1F5F9').borderRadius(8).margin({ bottom: 6 })
      }
      if (m.text.length > 0) {
        Text(m.text).fontSize(15).fontColor('#111827').lineHeight(23).width('100%')
      } else if (m.images !== undefined && m.images.length > 0) {
        Text('[图片 × ' + m.images.length.toString() + ']')
          .fontSize(15).fontColor('#111827').width('100%')
      }
    }.alignItems(HorizontalAlign.Start).padding(12).width('100%').margin({ bottom: 8 })
      .backgroundColor(m.role === 'user' ? '#E8F0FF' : '#FFFFFF').borderRadius(12)
      .gesture(LongPressGesture().onAction(() => {
        this.copyMessage(m);
      }))
  }

  @Builder
  LiveView() {
    Column() {
      Text('DSH 正在生成').fontSize(11).fontColor('#2563EB').margin({ bottom: 4 })
      if (this.liveThink.length > 0) {
        Text(this.liveThink).fontSize(11).fontColor('#6B7280').lineHeight(17)
          .padding(8).width('100%').backgroundColor('#F1F5F9').borderRadius(8).margin({ bottom: 6 })
      }
      if (this.liveText.length > 0) {
        Text(this.liveText).fontSize(15).fontColor('#111827').lineHeight(23).width('100%')
      }
      if (this.toolStatus.length > 0) {
        Text(this.toolStatus).fontSize(12).fontColor('#B45309').margin({ top: 6 })
      }
    }.alignItems(HorizontalAlign.Start).padding(12).width('100%').margin({ bottom: 8 })
      .backgroundColor('#FFFFFF').borderRadius(12)
  }

  @Builder
  ChatView() {
    Column() {
      Row() {
        Button('返回')
          .onClick(() => {
            this.goHome();
          })
          .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        Text(this.currentTitle.length > 0 ? this.currentTitle : '会话')
          .fontSize(16).fontWeight(FontWeight.Medium).fontColor('#111827')
          .maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis }).layoutWeight(1)
          .margin({ left: 10, right: 10 })
        if (this.currentSid.length > 0) {
          Button('文件')
            .onClick(() => {
              this.openFiles();
            })
            .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB').margin({ right: 6 })
          Button('信息')
            .onClick(() => {
              this.openInfo();
            })
            .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB').margin({ right: 6 })
        }
        if (this.running) {
          Button('停止')
            .onClick(() => {
              this.stopTurn();
            })
            .height(34).fontSize(12).backgroundColor('#FEE2E2').fontColor('#DC2626')
        }
      }.width('100%').justifyContent(FlexAlign.SpaceBetween).margin({ bottom: 8 })

      if (this.errorText.length > 0) {
        Text(this.errorText).fontSize(12).fontColor('#DC2626').margin({ bottom: 6 })
      }

      Scroll(this.scroller) {
        Column() {
          if (this.loadingHistory) {
            LoadingProgress().width(28).height(28).margin({ top: 12, bottom: 12 })
          }
          if (this.messages.length === 0 && !this.liveActive) {
            Text('发送第一条消息，开始和电脑上的 DSH 对话').fontSize(13).fontColor('#9CA3AF')
              .margin({ top: 30 })
          }
          ForEach(this.messages, (m: MessageInfo) => {
            this.MessageView(m)
          }, (m: MessageInfo, index?: number) => (index ?? 0).toString() + '-' + m.seq + '-' + m.role)
          if (this.liveActive || this.liveText.length > 0 || this.liveThink.length > 0) {
            this.LiveView()
          }
        }.width('100%').alignItems(HorizontalAlign.Start).padding({ bottom: 8 })
      }.layoutWeight(1).width('100%').scrollBar(BarState.Off)

      Row({ space: 6 }) {
        Button('图片')
          .onClick(() => {
            this.pickImages();
          })
          .height(32).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        Button('文件')
          .onClick(() => {
            this.pickFile();
          })
          .height(32).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        if (this.pendingFile !== null) {
          Text('文件：' + (this.pendingFile?.name ?? ''))
            .fontSize(11).fontColor('#2563EB').maxLines(1)
            .textOverflow({ overflow: TextOverflow.Ellipsis }).layoutWeight(1)
        } else if (this.pendingImages.length > 0) {
          Text('已选图片 ' + this.pendingImages.length.toString()).fontSize(11).fontColor('#2563EB').layoutWeight(1)
        }
        if (this.pendingImages.length > 0 || this.pendingFile !== null) {
          Button('清除')
            .onClick(() => {
              this.pendingImages = [];
              this.pendingFile = null;
            })
            .height(30).fontSize(11).backgroundColor('#FEE2E2').fontColor('#DC2626')
        }
      }.width('100%').margin({ top: 6, bottom: 4 })

      Row() {
        TextInput({ text: this.inputText, placeholder: this.currentSid.length > 0 ? '输入消息…' : '输入第一条消息，创建新会话…' })
          .onChange((value: string) => {
            this.inputText = value;
          })
          .height(44).layoutWeight(1).backgroundColor('#FFFFFF').borderRadius(12)
          .margin({ right: 8 })
        Button('发送')
          .onClick(() => {
            this.sendMessage();
          })
          .height(44).fontSize(14).backgroundColor('#2563EB').fontColor('#FFFFFF')
          .padding({ left: 16, right: 16 })
      }.width('100%').margin({ top: 4 })
    }.width('100%').height('100%').padding({ left: 12, right: 12, top: 18, bottom: 10 })
  }

  @Builder
  SettingsView() {
    Column() {
      Row() {
        Button('返回')
          .onClick(() => {
            this.screen = 'home';
          })
          .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        Text('连接设置').fontSize(22).fontWeight(FontWeight.Bold).fontColor('#111827')
          .margin({ left: 12 })
      }.width('100%').alignItems(VerticalAlign.Center).margin({ bottom: 18 })

      Text('Windows 电脑地址').fontSize(13).fontColor('#374151').width('100%').margin({ bottom: 6 })
      TextInput({ text: this.serverInput, placeholder: 'http://192.168.1.10:8770 或 https://xxx.trycloudflare.com' })
        .onChange((value: string) => {
          this.serverInput = value;
        })
        .height(44).width('100%').backgroundColor('#FFFFFF').borderRadius(10).margin({ bottom: 14 })

      Text('访问令牌').fontSize(13).fontColor('#374151').width('100%').margin({ bottom: 6 })
      TextInput({ text: this.tokenInput, placeholder: '电脑上 bridge/bridge-token.txt' })
        .onChange((value: string) => {
          this.tokenInput = value;
        })
        .type(InputType.Password)
        .height(44).width('100%').backgroundColor('#FFFFFF').borderRadius(10).margin({ bottom: 14 })

      if (this.statusText.length > 0) {
        Text(this.statusText).fontSize(12).fontColor(this.connected ? '#10B981' : '#9CA3AF')
          .width('100%').margin({ bottom: 8 })
      }
      if (this.errorText.length > 0) {
        Text(this.errorText).fontSize(12).fontColor('#DC2626').width('100%').margin({ bottom: 8 })
      }

      Button('扫码连接')
        .onClick(() => {
          this.scanPairQr();
        })
        .height(46).width('100%').backgroundColor('#10B981').fontColor('#FFFFFF').margin({ top: 4, bottom: 8 })

      Button('连接并保存')
        .onClick(() => {
          this.connect(true, true);
        })
        .height(46).width('100%').backgroundColor('#2563EB').fontColor('#FFFFFF').margin({ top: 4, bottom: 12 })

      if (this.connected) {
        Button('插件管理')
          .onClick(() => {
            this.openPlugins();
          })
          .height(44).width('100%').backgroundColor('#E8EEF9').fontColor('#2563EB').margin({ bottom: 8 })
        Button('电脑电源')
          .onClick(() => {
            this.openPowerScreen();
          })
          .height(44).width('100%').backgroundColor('#FEE2E2').fontColor('#DC2626').margin({ bottom: 12 })
      }

      Text('连接地址和令牌只保存在本机 Preferences 中。电脑端 bridge 需要先启动 DSH Desktop 和 bridge.py。')
        .fontSize(12).fontColor('#6B7280').lineHeight(18).width('100%')
    }.alignItems(HorizontalAlign.Start).width('100%').height('100%')
      .padding({ left: 16, right: 16, top: 18, bottom: 14 })
  }

  @Builder
  PluginsView() {
    Column() {
      Row() {
        Button('返回')
          .onClick(() => {
            this.screen = 'settings';
          })
          .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        Text('插件管理').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#111827')
          .margin({ left: 12 }).layoutWeight(1)
        Button('刷新')
          .onClick(() => {
            this.loadPlugins();
          })
          .height(32).fontSize(11).backgroundColor('#E8EEF9').fontColor('#2563EB')
      }.width('100%').alignItems(VerticalAlign.Center).margin({ bottom: 10 })

      if (this.errorText.length > 0) {
        Text(this.errorText).fontSize(12).fontColor('#DC2626').margin({ bottom: 6 })
      }

      if (this.pluginsLoading) {
        LoadingProgress().width(30).height(30).margin({ top: 6, bottom: 6 })
      }

      Scroll() {
        Column() {
          if (this.plugins.length === 0 && !this.pluginsLoading) {
            Text('暂无插件').fontSize(12).fontColor('#9CA3AF').width('100%').padding(12)
          }
          ForEach(this.plugins, (bundle: PluginBundle) => {
            Column() {
              Row() {
                Column() {
                  Text(bundle.title ?? bundle.name ?? '插件')
                    .fontSize(14).fontWeight(FontWeight.Medium).fontColor('#111827')
                    .width('100%').maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis })
                  Text((bundle.name ?? '') + (bundle.version !== undefined && bundle.version.length > 0
                    ? ' · ' + bundle.version : ''))
                    .fontSize(11).fontColor('#6B7280').width('100%')
                    .maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis })
                }.layoutWeight(1).alignItems(HorizontalAlign.Start)
                Toggle({ type: ToggleType.Switch, isOn: bundle.enabled === true })
                  .onChange((isOn: boolean) => {
                    this.togglePlugin(bundle, isOn);
                  })
                  .enabled(this.canTogglePlugin(bundle))
              }.width('100%').alignItems(VerticalAlign.Center)

              if (bundle.description !== undefined && bundle.description.length > 0) {
                Text(bundle.description).fontSize(12).fontColor('#4B5563').width('100%')
                  .maxLines(3).textOverflow({ overflow: TextOverflow.Ellipsis }).margin({ top: 4 })
              }
              if (bundle.readOnlyReason !== undefined && bundle.readOnlyReason.length > 0) {
                Text('不可切换：' + bundle.readOnlyReason).fontSize(11).fontColor('#9CA3AF')
                  .width('100%').margin({ top: 4 })
              }
            }.width('100%').alignItems(HorizontalAlign.Start).padding(12)
              .backgroundColor('#FFFFFF').borderRadius(10).margin({ bottom: 8 })
          }, (bundle: PluginBundle) => bundle.name ?? '')
        }.width('100%').alignItems(HorizontalAlign.Start)
      }.layoutWeight(1).width('100%').scrollBar(BarState.Off)
    }.width('100%').height('100%').padding({ left: 12, right: 12, top: 18, bottom: 10 })
  }

  @Builder
  PowerView() {
    Column() {
      Row() {
        Button('返回')
          .onClick(() => {
            this.screen = 'settings';
          })
          .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        Text('电脑电源').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#111827')
          .margin({ left: 12 }).layoutWeight(1)
      }.width('100%').alignItems(VerticalAlign.Center).margin({ bottom: 14 })

      if (this.errorText.length > 0) {
        Text(this.errorText).fontSize(12).fontColor('#DC2626').margin({ bottom: 8 })
      }

      if (!this.connected) {
        Text('尚未连接 Windows bridge').fontSize(12).fontColor('#9CA3AF').width('100%')
      } else {
        Text('以下操作会立即影响 Windows 电脑，请确认后再执行。')
          .fontSize(12).fontColor('#6B7280').width('100%').margin({ bottom: 12 })

        Button('锁定电脑')
          .onClick(() => {
            this.confirmPower('锁定电脑', '确定锁定 Windows 电脑？', 'lock');
          })
          .height(44).width('100%').backgroundColor('#E8EEF9').fontColor('#2563EB').margin({ bottom: 8 })
        Button('关闭显示器')
          .onClick(() => {
            this.confirmPower('关闭显示器', '确定关闭 Windows 显示器？', 'monitor_off');
          })
          .height(44).width('100%').backgroundColor('#E8EEF9').fontColor('#2563EB').margin({ bottom: 8 })
        Button('休眠电脑')
          .onClick(() => {
            this.confirmPower('休眠电脑', '确定让 Windows 电脑休眠？', 'hibernate');
          })
          .height(44).width('100%').backgroundColor('#FEE2E2').fontColor('#DC2626').margin({ bottom: 8 })
        Button('关机')
          .onClick(() => {
            this.confirmPower('远程关机', '确定让 Windows 电脑在 3 秒后关机？', 'shutdown');
          })
          .height(44).width('100%').backgroundColor('#FEE2E2').fontColor('#DC2626').margin({ bottom: 8 })
        Button('重启')
          .onClick(() => {
            this.confirmPower('远程重启', '确定让 Windows 电脑在 3 秒后重启？', 'reboot');
          })
          .height(44).width('100%').backgroundColor('#FEE2E2').fontColor('#DC2626').margin({ bottom: 8 })

        Text('远程开机（WOL）').fontSize(13).fontWeight(FontWeight.Medium).fontColor('#374151')
          .width('100%').margin({ top: 8, bottom: 6 })
        Row({ space: 6 }) {
          TextInput({ text: this.wolMac, placeholder: 'AA:BB:CC:DD:EE:FF' })
            .onChange((value: string) => {
              this.wolMac = value;
            })
            .height(40).layoutWeight(1).backgroundColor('#FFFFFF').borderRadius(8)
          Button('唤醒')
            .onClick(() => {
              this.sendWol();
            })
            .height(40).fontSize(12).backgroundColor('#2563EB').fontColor('#FFFFFF')
        }.width('100%')
      }

      if (!this.connected) {
        Text('远程开机（WOL）需要先连接 bridge。').fontSize(11).fontColor('#9CA3AF')
          .width('100%').margin({ top: 8 })
      }
    }.width('100%').height('100%').padding({ left: 16, right: 16, top: 18, bottom: 14 })
  }

  @Builder
  SessionSettingsView() {
    Column() {
      Row() {
        Button('返回')
          .onClick(() => {
            this.backToSessionInfo();
          })
          .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        Text('模型与权限').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#111827')
          .margin({ left: 12 }).layoutWeight(1)
      }.width('100%').alignItems(VerticalAlign.Center).margin({ bottom: 10 })

      if (this.errorText.length > 0) {
        Text(this.errorText).fontSize(12).fontColor('#DC2626').margin({ bottom: 6 })
      }

      if (this.contextLoading) {
        LoadingProgress().width(30).height(30).margin({ top: 6, bottom: 6 })
      }

      Scroll() {
        Column() {
          Text('模型').fontSize(13).fontWeight(FontWeight.Medium).fontColor('#374151')
            .width('100%').margin({ bottom: 6 })
          Text('当前选择：' + this.selectedProvider + ' / ' + this.selectedModel +
            (this.selectedEffort.length > 0 ? ' / ' + this.selectedEffort : ''))
            .fontSize(11).fontColor('#6B7280').width('100%').margin({ bottom: 6 })
          if (this.modelOptions.length === 0 && !this.contextLoading) {
            Text('暂无可用模型').fontSize(12).fontColor('#9CA3AF').width('100%').margin({ bottom: 6 })
          }
          ForEach(this.modelOptions, (option: ModelOption) => {
            Button(option.modelName + ' · ' + option.providerName)
              .onClick(() => {
                this.chooseModel(option);
              })
              .height(38).fontSize(12)
              .backgroundColor(this.selectedProvider === option.provider && this.selectedModel === option.modelId
                ? '#2563EB' : '#E8EEF9')
              .fontColor(this.selectedProvider === option.provider && this.selectedModel === option.modelId
                ? '#FFFFFF' : '#2563EB')
              .width('100%').margin({ bottom: 4 })
          }, (option: ModelOption) => option.provider + '/' + option.modelId)

          if (this.selectedEffortOptions().length > 0) {
            Text('推理强度').fontSize(13).fontWeight(FontWeight.Medium).fontColor('#374151')
              .width('100%').margin({ top: 8, bottom: 6 })
            ForEach(this.selectedEffortOptions(), (effort: ModelEffort) => {
              Button(effort.name ?? effort.id ?? '')
                .onClick(() => {
                  this.selectedEffort = effort.id ?? '';
                })
                .height(36).fontSize(12)
                .backgroundColor(this.selectedEffort === (effort.id ?? '') ? '#2563EB' : '#E8EEF9')
                .fontColor(this.selectedEffort === (effort.id ?? '') ? '#FFFFFF' : '#2563EB')
                .width('100%').margin({ bottom: 4 })
            }, (effort: ModelEffort) => effort.id ?? '')
          }

          Button('应用模型')
            .onClick(() => {
              this.applyModel();
            })
            .height(40).fontSize(13).backgroundColor('#2563EB').fontColor('#FFFFFF').width('100%')
            .margin({ top: 6, bottom: 14 })

          Text('权限').fontSize(13).fontWeight(FontWeight.Medium).fontColor('#374151')
            .width('100%').margin({ bottom: 6 })
          Text('当前权限：' + this.permissionLabel(this.selectedPermission))
            .fontSize(11).fontColor('#6B7280').width('100%').margin({ bottom: 6 })
          ForEach(this.permissionOptions, (option: PermissionOption) => {
            Button(this.permissionLabel(option.value))
              .onClick(() => {
                this.applyPermission(option.value ?? '');
              })
              .height(38).fontSize(12)
              .backgroundColor(this.selectedPermission === option.value ? '#2563EB' : '#E8EEF9')
              .fontColor(this.selectedPermission === option.value ? '#FFFFFF' : '#2563EB')
              .width('100%').margin({ bottom: 4 })
          }, (option: PermissionOption) => option.value ?? '')
        }.width('100%').alignItems(HorizontalAlign.Start)
      }.layoutWeight(1).width('100%').scrollBar(BarState.Off)
    }.width('100%').height('100%').padding({ left: 12, right: 12, top: 18, bottom: 10 })
  }

  @Builder
  TrajectoryView() {
    Column() {
      Row() {
        Button('返回')
          .onClick(() => {
            this.returnToChat();
          })
          .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        Text('会话轨迹').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#111827')
          .margin({ left: 12 }).layoutWeight(1)
        if (this.trajectory !== null && this.trajectory.hasMore === true) {
          Text('部分').fontSize(11).fontColor('#9CA3AF')
        }
      }.width('100%').alignItems(VerticalAlign.Center).margin({ bottom: 8 })

      if (this.errorText.length > 0) {
        Text(this.errorText).fontSize(12).fontColor('#DC2626').margin({ bottom: 6 })
      }

      if (this.trajectoryLoading) {
        LoadingProgress().width(30).height(30).margin({ top: 6, bottom: 6 })
      }

      Scroll() {
        Column() {
          if (!this.trajectoryLoading && this.trajectoryTurns().length === 0) {
            Text('暂无轨迹').fontSize(12).fontColor('#9CA3AF').width('100%').padding(12)
          }
          ForEach(this.trajectoryTurns(), (turn: TrajectoryTurn, turnIndex?: number) => {
            Column() {
              Text('第 ' + (turn.turn ?? 0).toString() + ' 轮 · ' +
                (turn.items?.length ?? 0).toString() + ' 项')
                .fontSize(13).fontWeight(FontWeight.Medium).fontColor('#111827')
                .width('100%').margin({ bottom: 6 })
              ForEach(this.trajectoryItems(turn), (item: TrajectoryItem, itemIndex?: number) => {
                Column() {
                  Row() {
                    Text(this.trajectoryKindLabel(item.kind)).fontSize(11).fontColor('#7C3AED')
                    if (item.step !== undefined) {
                      Text('步骤 ' + (item.step ?? 0).toString()).fontSize(10).fontColor('#9CA3AF')
                        .margin({ left: 6 })
                    }
                    if (item.durationMs !== undefined) {
                      Text(this.fmtDuration(item.durationMs)).fontSize(10).fontColor('#9CA3AF')
                        .margin({ left: 6 })
                    }
                  }.width('100%').margin({ bottom: 3 })
                  if (item.text !== undefined && item.text.length > 0) {
                    Text('正文：' + this.trajectoryClip(item.text, 300))
                      .fontSize(12).fontColor('#111827').width('100%').margin({ bottom: 3 })
                  }
                  if (item.reasoning !== undefined && item.reasoning.length > 0) {
                    Text('思考：' + this.trajectoryClip(item.reasoning, 200))
                      .fontSize(11).fontColor('#6B7280').width('100%').margin({ bottom: 3 })
                  }
                  if (item.name !== undefined && item.name.length > 0) {
                    Text('工具：' + item.name + (item.args !== undefined && item.args.length > 0
                      ? ' · ' + this.trajectoryClip(item.args, 150) : ''))
                      .fontSize(11).fontColor('#2563EB').width('100%').margin({ bottom: 3 })
                  }
                  if (item.result !== undefined && item.result.length > 0) {
                    Text('结果：' + this.trajectoryClip(item.result, 200))
                      .fontSize(11).fontColor('#4B5563').width('100%').margin({ bottom: 3 })
                  }
                }.width('100%').alignItems(HorizontalAlign.Start).padding(8)
                  .backgroundColor('#F9FAFB').borderRadius(6).margin({ bottom: 4 })
              }, (item: TrajectoryItem, itemIndex?: number) =>
                (turnIndex ?? 0).toString() + '-' + (itemIndex ?? 0).toString())
            }.width('100%').alignItems(HorizontalAlign.Start).padding(10)
              .backgroundColor('#FFFFFF').borderRadius(8).margin({ bottom: 8 })
          }, (turn: TrajectoryTurn, turnIndex?: number) => (turnIndex ?? 0).toString())
        }.width('100%').alignItems(HorizontalAlign.Start)
      }.layoutWeight(1).width('100%').scrollBar(BarState.Off)
    }.width('100%').height('100%').padding({ left: 12, right: 12, top: 18, bottom: 10 })
  }

  @Builder
  ConsoleView() {
    Column() {
      Row() {
        Button('返回')
          .onClick(() => {
            this.leaveConsole();
          })
          .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        Text('电脑终端').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#111827')
          .margin({ left: 12 }).layoutWeight(1)
        Text(this.shellRunning ? '运行中' : '已停止')
          .fontSize(11).fontColor(this.shellRunning ? '#10B981' : '#9CA3AF')
      }.width('100%').alignItems(VerticalAlign.Center).margin({ bottom: 8 })

      if (this.errorText.length > 0) {
        Text(this.errorText).fontSize(12).fontColor('#DC2626').margin({ bottom: 6 })
      }

      Row({ space: 6 }) {
        Button('CMD')
          .onClick(() => {
            this.startShell('cmd');
          })
          .height(32).fontSize(11).backgroundColor(this.shellKind === 'cmd' ? '#2563EB' : '#E8EEF9')
          .fontColor(this.shellKind === 'cmd' ? '#FFFFFF' : '#2563EB').layoutWeight(1)
        Button('PowerShell')
          .onClick(() => {
            this.startShell('powershell');
          })
          .height(32).fontSize(11).backgroundColor(this.shellKind === 'powershell' ? '#2563EB' : '#E8EEF9')
          .fontColor(this.shellKind === 'powershell' ? '#FFFFFF' : '#2563EB').layoutWeight(1)
        Button('Bash')
          .onClick(() => {
            this.startShell('bash');
          })
          .height(32).fontSize(11).backgroundColor(this.shellKind === 'bash' ? '#2563EB' : '#E8EEF9')
          .fontColor(this.shellKind === 'bash' ? '#FFFFFF' : '#2563EB').layoutWeight(1)
        Button('清屏')
          .onClick(() => {
            this.clearConsole();
          })
          .height(32).fontSize(11).backgroundColor('#E8EEF9').fontColor('#2563EB').layoutWeight(1)
      }.width('100%').margin({ bottom: 8 })

      Scroll(this.consoleScroller) {
        Text(this.shellOutput.length > 0 ? this.shellOutput : '终端输出会显示在这里。')
          .fontSize(11).fontColor('#E5E7EB').width('100%').lineHeight(16)
      }.layoutWeight(1).width('100%').padding(10).backgroundColor('#111827').borderRadius(8)
        .scrollBar(BarState.Off)

      Row({ space: 6 }) {
        Button('Ctrl+C')
          .onClick(() => {
            this.sendShellControl('\u0003');
          })
          .height(40).fontSize(11).backgroundColor('#FEE2E2').fontColor('#DC2626')
        TextInput({ text: this.shellInput, placeholder: '输入命令，回车发送' })
          .onChange((value: string) => {
            this.shellInput = value;
          })
          .height(40).layoutWeight(1).backgroundColor('#FFFFFF').borderRadius(8)
        Button('发送')
          .onClick(() => {
            this.sendShell();
          })
          .height(40).fontSize(12).backgroundColor('#2563EB').fontColor('#FFFFFF')
      }.width('100%').margin({ top: 8 })
    }.width('100%').height('100%').padding({ left: 12, right: 12, top: 18, bottom: 10 })
  }

  @Builder
  FilesView() {
    Column() {
      Row() {
        Button('返回')
          .onClick(() => {
            this.backFromFiles();
          })
          .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        Text('电脑文件').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#111827')
          .margin({ left: 12 }).layoutWeight(1)
        Button('上一级')
          .onClick(() => {
            this.fileUp();
          })
          .height(32).fontSize(11).backgroundColor('#E8EEF9').fontColor('#2563EB')
          .enabled(this.filePath.length > 0)
      }.width('100%').alignItems(VerticalAlign.Center).margin({ bottom: 6 })

      Text(this.fileRoot + (this.filePath.length > 0 ? ' / ' + this.filePath : ''))
        .fontSize(11).fontColor('#6B7280').width('100%').maxLines(1)
        .textOverflow({ overflow: TextOverflow.Ellipsis }).margin({ bottom: 8 })

      if (this.errorText.length > 0) {
        Text(this.errorText).fontSize(12).fontColor('#DC2626').margin({ bottom: 6 })
      }

      if (this.fileLoading) {
        LoadingProgress().width(30).height(30).margin({ top: 6, bottom: 6 })
      }

      if (this.fileViewMode === 'list') {
        Scroll() {
          Column() {
            if (this.fileEntries.length === 0 && !this.fileLoading) {
              Text('目录为空').fontSize(12).fontColor('#9CA3AF').width('100%').padding(12)
            }
            ForEach(this.fileEntries, (entry: FileEntry) => {
              Row() {
                Text(entry.type === 'directory' ? '目录' : '文件')
                  .fontSize(11).fontColor(entry.type === 'directory' ? '#2563EB' : '#6B7280').width(40)
                Text(entry.name).fontSize(14).fontColor('#111827').layoutWeight(1).maxLines(1)
                  .textOverflow({ overflow: TextOverflow.Ellipsis })
                if (entry.type !== 'directory') {
                  Text(this.fmtNumber(entry.size)).fontSize(11).fontColor('#9CA3AF').margin({ left: 8 })
                }
              }.width('100%').padding(10).backgroundColor('#FFFFFF').borderRadius(8).margin({ bottom: 6 })
                .onClick(() => {
                  this.openFileEntry(entry);
                })
            }, (entry: FileEntry) => entry.name + '|' + entry.type)
          }.width('100%').alignItems(HorizontalAlign.Start)
        }.layoutWeight(1).width('100%').scrollBar(BarState.Off)
      } else if (this.fileViewMode === 'text') {
        Row() {
          Button('返回列表')
            .onClick(() => {
              this.fileViewMode = 'list';
            })
            .height(30).fontSize(11).backgroundColor('#E8EEF9').fontColor('#2563EB')
          Text(this.fileViewName).fontSize(13).fontWeight(FontWeight.Medium).fontColor('#111827')
            .margin({ left: 8 }).layoutWeight(1).maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis })
        }.width('100%').margin({ bottom: 6 })
        Scroll() {
          Text(this.fileViewText).fontSize(12).fontColor('#111827').width('100%').lineHeight(18)
        }.layoutWeight(1).width('100%').padding(10).backgroundColor('#FFFFFF').borderRadius(8)
          .scrollBar(BarState.Off)
      } else {
        Row() {
          Button('返回列表')
            .onClick(() => {
              this.fileViewMode = 'list';
            })
            .height(30).fontSize(11).backgroundColor('#E8EEF9').fontColor('#2563EB')
          Text(this.fileViewName).fontSize(13).fontWeight(FontWeight.Medium).fontColor('#111827')
            .margin({ left: 8 }).layoutWeight(1).maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis })
        }.width('100%').margin({ bottom: 6 })
        Image(this.fileViewImageUrl).width('100%').layoutWeight(1).objectFit(ImageFit.Contain)
          .backgroundColor('#000000').borderRadius(8)
      }
    }.width('100%').height('100%').padding({ left: 12, right: 12, top: 18, bottom: 10 })
  }

  @Builder
  ScreenView() {
    Column() {
      Row() {
        Button('返回')
          .onClick(() => {
            this.goHome();
          })
          .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        Text('电脑投屏').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#111827')
          .margin({ left: 12 }).layoutWeight(1)
        Text('2 秒刷新').fontSize(11).fontColor('#9CA3AF')
      }.width('100%').alignItems(VerticalAlign.Center).margin({ bottom: 8 })

      if (this.errorText.length > 0) {
        Text(this.errorText).fontSize(12).fontColor('#DC2626').margin({ bottom: 6 })
      }

      if (this.screens.length > 0) {
        Row() {
          ForEach(this.screens, (s: ScreenInfo) => {
            Button('显示器 ' + s.index.toString() + (s.primary ? ' · 主' : ''))
              .onClick(() => {
                this.selectedMonitor = s.index;
                this.screenTick = Date.now();
              })
              .height(32).fontSize(11)
              .backgroundColor(this.selectedMonitor === s.index ? '#2563EB' : '#E8EEF9')
              .fontColor(this.selectedMonitor === s.index ? '#FFFFFF' : '#2563EB')
              .margin({ right: 6 })
          }, (s: ScreenInfo) => s.index.toString())
        }.width('100%').margin({ bottom: 8 })
      }

      Image(this.screenUrl())
        .width('100%').layoutWeight(1).objectFit(ImageFit.Contain)
        .backgroundColor('#000000').borderRadius(8)
        .onAreaChange((oldValue: Area, newValue: Area) => {
          this.screenViewW = newValue.width as number;
          this.screenViewH = newValue.height as number;
        })
        .onTouch((event: TouchEvent) => {
          if (event.type === TouchType.Down && event.touches.length > 0) {
            this.touchScreen(event.touches[0].x, event.touches[0].y);
          }
        })

      Row({ space: 6 }) {
        TextInput({ text: this.keyboardText, placeholder: '发送键盘输入到电脑当前焦点窗口' })
          .onChange((value: string) => {
            this.keyboardText = value;
          })
          .height(36).layoutWeight(1).backgroundColor('#FFFFFF').borderRadius(8)
        Button('发送')
          .onClick(() => {
            this.sendKeyboardText();
          })
          .height(36).fontSize(12).backgroundColor('#2563EB').fontColor('#FFFFFF')
      }.width('100%').margin({ top: 8 })

      Row({ space: 4 }) {
        Button('Enter')
          .onClick(() => {
            this.sendKey('enter');
          })
          .height(32).fontSize(11).backgroundColor('#E8EEF9').fontColor('#2563EB').layoutWeight(1)
        Button('退格')
          .onClick(() => {
            this.sendKey('backspace');
          })
          .height(32).fontSize(11).backgroundColor('#E8EEF9').fontColor('#2563EB').layoutWeight(1)
        Button('Tab')
          .onClick(() => {
            this.sendKey('tab');
          })
          .height(32).fontSize(11).backgroundColor('#E8EEF9').fontColor('#2563EB').layoutWeight(1)
        Button('Esc')
          .onClick(() => {
            this.sendKey('esc');
          })
          .height(32).fontSize(11).backgroundColor('#E8EEF9').fontColor('#2563EB').layoutWeight(1)
        Button('右键')
          .onClick(() => {
            this.rightClick();
          })
          .height(32).fontSize(11).backgroundColor('#E8EEF9').fontColor('#2563EB').layoutWeight(1)
      }.width('100%').margin({ top: 6 })

      Text('点击画面 = 鼠标左键；键盘输入发送到电脑当前焦点窗口。')
        .fontSize(11).fontColor('#6B7280').margin({ top: 6 })
    }.width('100%').height('100%').padding({ left: 10, right: 10, top: 18, bottom: 10 })
  }

  @Builder
  InfoView() {
    Column() {
      Row() {
        Button('返回')
          .onClick(() => {
            this.returnToChat();
          })
          .height(34).fontSize(12).backgroundColor('#E8EEF9').fontColor('#2563EB')
        Text('会话信息').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#111827')
          .margin({ left: 12 }).layoutWeight(1)
      }.width('100%').alignItems(VerticalAlign.Center).margin({ bottom: 10 })

      if (this.errorText.length > 0) {
        Text(this.errorText).fontSize(12).fontColor('#DC2626').margin({ bottom: 6 })
      }

      if (this.infoLoading) {
        LoadingProgress().width(30).height(30).margin({ top: 8, bottom: 8 })
      }

      Scroll() {
        Column() {
          Column() {
            Text('统计').fontSize(13).fontWeight(FontWeight.Medium).fontColor('#374151').margin({ bottom: 8 })
            Text('模型：' + this.infoModelLabel()).fontSize(13).fontColor('#111827').width('100%').margin({ bottom: 4 })
            Text('轮次：' + this.infoTurnsLabel()).fontSize(13).fontColor('#111827').width('100%').margin({ bottom: 4 })
            Text('耗时：' + this.infoLlmLabel()).fontSize(13).fontColor('#111827').width('100%').margin({ bottom: 4 })
            Text('缓存命中率：' + this.infoCacheLabel()).fontSize(13).fontColor('#111827').width('100%').margin({ bottom: 4 })
            Text('上下文：' + this.infoContextLabel()).fontSize(13).fontColor('#111827').width('100%').margin({ bottom: 4 })
            Text('Token：' + this.infoTokensLabel()).fontSize(13).fontColor('#111827').width('100%')
          }.alignItems(HorizontalAlign.Start).padding(14).width('100%').backgroundColor('#FFFFFF')
            .borderRadius(12).margin({ bottom: 10 })

          Row({ space: 8 }) {
            Button('查看轨迹')
              .onClick(() => {
                this.openTrajectory();
              })
              .height(40).fontSize(13).backgroundColor('#E8EEF9').fontColor('#2563EB').layoutWeight(1)
            Button('模型与权限')
              .onClick(() => {
                this.openSessionSettings();
              })
              .height(40).fontSize(13).backgroundColor('#E8EEF9').fontColor('#2563EB').layoutWeight(1)
          }.width('100%').margin({ bottom: 10 })

          Button('复制会话 Markdown')
            .onClick(() => {
              this.copySessionMarkdown();
            })
            .height(40).fontSize(13).backgroundColor('#E8EEF9').fontColor('#2563EB').width('100%')
            .margin({ bottom: 10 })

          Row({ space: 8 }) {
            Button(this.currentPinned ? '取消置顶' : '置顶')
              .onClick(() => {
                this.togglePin();
              })
              .height(40).fontSize(13).backgroundColor('#E8EEF9').fontColor('#2563EB').layoutWeight(1)
            Button(this.currentArchived ? '取消归档' : '归档')
              .onClick(() => {
                this.toggleArchive();
              })
              .height(40).fontSize(13).backgroundColor('#E8EEF9').fontColor('#2563EB').layoutWeight(1)
          }.width('100%').margin({ bottom: 10 })

          Row({ space: 8 }) {
            TextInput({ text: this.renameInput, placeholder: '会话名称' })
              .onChange((value: string) => {
                this.renameInput = value;
              })
              .height(42).layoutWeight(1).backgroundColor('#FFFFFF').borderRadius(10)
            Button('保存名称')
              .onClick(() => {
                this.saveRename();
              })
              .height(42).fontSize(13).backgroundColor('#2563EB').fontColor('#FFFFFF')
          }.width('100%').margin({ bottom: 12 })

          Text('生成的文件（' + this.infoGenerated.length.toString() + '）')
            .fontSize(13).fontWeight(FontWeight.Medium).fontColor('#374151').width('100%').margin({ bottom: 6 })
          if (this.infoGenerated.length === 0) {
            Text('这个会话没有记录到生成文件').fontSize(12).fontColor('#9CA3AF').width('100%')
          } else {
            ForEach(this.infoGenerated.slice(0, 50), (file: string, index?: number) => {
              Text(file).fontSize(11).fontColor('#4B5563').width('100%').padding(8)
                .backgroundColor('#FFFFFF').borderRadius(8).margin({ bottom: 4 })
                .maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis })
            }, (file: string) => file)
          }
        }.width('100%').alignItems(HorizontalAlign.Start).padding({ bottom: 12 })
      }.layoutWeight(1).width('100%').scrollBar(BarState.Off)
    }.width('100%').height('100%').padding({ left: 14, right: 14, top: 18, bottom: 10 })
  }

  build() {
    Column() {
      if (this.screen === 'home') {
        this.HomeView()
      } else if (this.screen === 'chat') {
        this.ChatView()
      } else if (this.screen === 'info') {
        this.InfoView()
      } else if (this.screen === 'screen') {
        this.ScreenView()
      } else if (this.screen === 'files') {
        this.FilesView()
      } else if (this.screen === 'console') {
        this.ConsoleView()
      } else if (this.screen === 'trajectory') {
        this.TrajectoryView()
      } else if (this.screen === 'sessionSettings') {
        this.SessionSettingsView()
      } else if (this.screen === 'power') {
        this.PowerView()
      } else if (this.screen === 'plugins') {
        this.PluginsView()
      } else {
        this.SettingsView()
      }
    }.width('100%').height('100%').backgroundColor('#F4F6FA')
  }
}
