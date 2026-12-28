// SPDX-License-Identifier: Apache-2.0
import { display, promptAction } from '@kit.ArkUI';
import { fileIo, picker } from '@kit.CoreFileKit';
import { media } from '@kit.MediaKit';
import { util } from '@kit.ArkTS';
import { abilityAccessCtrl, common } from '@kit.AbilityKit';
import { ApiClient, FeatureBody } from './ApiClient';
import { BackgroundSync } from './BackgroundSync';
import { VoiceRecorder } from './VoiceRecorder';

interface TerminalOpen { id: string }
interface TerminalRead { pos: number }

@Component
export struct FeatureCenter {
  api: ApiClient = new ApiClient();
  @State result: string = '';
  @State draft: string = '';
  @State recording: boolean = false;
  private terminalId: string = '';
  private terminalPos: number = 0;
  private voice: VoiceRecorder = new VoiceRecorder();
  private player?: media.AVPlayer;

  private toast(value: string): void { promptAction.showToast({ message: value }); }
  private body(value: FeatureBody): FeatureBody { return value; }
  private abilityContext(): common.UIAbilityContext { return getContext(this) as common.UIAbilityContext; }
  private async run(path: string, body?: FeatureBody): Promise<void> {
    try { this.result = await this.api.feature(path, body); }
    catch (error) { this.toast((error as Error).message); }
  }

  private async upload(): Promise<void> {
    try {
      const selected = await new picker.DocumentViewPicker(getContext(this)).select();
      if (selected.length === 0) return;
      const uri = selected[0];
      const file = fileIo.openSync(uri, fileIo.OpenMode.READ_ONLY);
      const stat = fileIo.statSync(file.fd);
      const data = new ArrayBuffer(stat.size);
      fileIo.readSync(file.fd, data);
      fileIo.closeSync(file);
      await this.run('/api/transfers', this.body({ name: uri.split('/').pop() ?? 'upload.bin', data: new util.Base64Helper().encodeToStringSync(new Uint8Array(data)) }));
    } catch (error) { this.toast((error as Error).message); }
  }

  private async terminal(shell: string): Promise<void> {
    await this.run('/api/terminal/open', this.body({ shell }));
    try {
      const value = JSON.parse(this.result) as TerminalOpen;
      this.terminalId = value.id;
      this.terminalPos = 0;
      this.readTerminal();
    } catch (_) { }
  }

  private async readTerminal(): Promise<void> {
    if (!this.terminalId) return;
    await this.run(`/api/terminal/read?id=${this.terminalId}&since=${this.terminalPos}`);
    try { this.terminalPos = (JSON.parse(this.result) as TerminalRead).pos; } catch (_) { }
  }

  private async toggleVoice(): Promise<void> {
    if (this.recording) {
      await this.voice.stop();
      this.recording = false;
      return;
    }
    const manager = abilityAccessCtrl.createAtManager();
    await manager.requestPermissionsFromUser(this.abilityContext(), ['ohos.permission.MICROPHONE']);
    await this.voice.start(this.api);
    this.recording = true;
  }

  private async play(path: string, body?: FeatureBody): Promise<void> {
    try {
      const data = await this.api.bytes(path, body);
      const file = fileIo.openSync(`${getContext(this).cacheDir}/media.wav`, fileIo.OpenMode.READ_WRITE | fileIo.OpenMode.CREATE | fileIo.OpenMode.TRUNC);
      fileIo.writeSync(file.fd, data);
      this.player = await media.createAVPlayer();
      this.player.setMediaSource(media.createMediaSourceWithFd({ fd: file.fd, offset: 0, length: data.byteLength }));
      this.player.on('stateChange', (state) => { if (state === 'initialized') this.player?.prepare(); else if (state === 'prepared') this.player?.play(); });
      fileIo.closeSync(file);
    } catch (error) { this.toast((error as Error).message); }
  }

  build() {
    Scroll() {
      Column({ space: 8 }) {
        TextInput({ text: this.draft, placeholder: '文本 / 文件路径 / 命令' }).onChange((value) => { this.draft = value })
        Button('读取电脑剪贴板').onClick(() => this.run('/api/clipboard'))
        Button('写入电脑剪贴板').onClick(() => this.run('/api/clipboard', this.body({ text: this.draft })))
        Button('手机传文件到电脑').onClick(() => this.upload())
        Button('电脑文件分享 / 队列').onClick(() => this.run('/api/transfers', this.body({ direction: 'download', path: this.draft })))
        Button('窗口列表').onClick(() => this.run('/api/windows'))
        Button('启动 VS Code').onClick(() => this.run('/api/apps/launch', this.body({ app: 'vscode' })))
        Button('启动 Visual Studio').onClick(() => this.run('/api/apps/launch', this.body({ app: 'devenv' })))
        Button('启动 DevEco').onClick(() => this.run('/api/apps/launch', this.body({ app: 'deveco' })))
        Button('新建 cmd 终端').onClick(() => this.terminal('cmd'))
        Button('新建 PowerShell 终端').onClick(() => this.terminal('powershell'))
        Button('新建 WSL 终端').onClick(() => this.terminal('wsl'))
        Button('发送命令并读取').onClick(async () => {
          if (this.terminalId) await this.run('/api/terminal/write', this.body({ id: this.terminalId, data: `${this.draft}\r\n` }));
          this.readTerminal();
        })
        Button('终端 Resize 120×40').onClick(() => this.run('/api/terminal/resize', this.body({ id: this.terminalId, cols: 120, rows: 40 })))
        Button('显示器与投屏参数').onClick(() => this.run('/api/screens'))
        Button('Ctrl+V 粘贴').onClick(() => this.run('/api/keyboard', this.body({ action: 'paste', text: this.draft })))
        Button('播放电脑音频').onClick(() => this.play('/api/audio.wav?ms=1000'))
        Button('设备令牌列表').onClick(() => this.run('/api/devices'))
        Button('创建只读令牌').onClick(() => this.run('/api/devices', this.body({ name: 'HarmonyOS', readonly: true })))
        Button('开启后台通知').onClick(() => BackgroundSync.start(this.abilityContext(), this.api))
        Button('关闭后台通知').onClick(() => BackgroundSync.stop(this.abilityContext()))
        Button('连续语音').onClick(() => this.toggleVoice())
        Button('TTS 播放').onClick(() => this.play('/api/tts', this.body({ text: this.draft })))
        Button('会话模板').onClick(() => this.run('/api/templates'))
        Button('Markdown 导出').onClick(() => this.run(`/api/dsh/export?format=markdown&sid=${AppStorage.get('currentSid') ?? ''}`))
        Button('PDF 导出').onClick(async () => {
          const data = await this.api.bytes(`/api/dsh/export?format=pdf&sid=${AppStorage.get('currentSid') ?? ''}`);
          const file = fileIo.openSync(`${getContext(this).cacheDir}/conversation.pdf`, fileIo.OpenMode.READ_WRITE | fileIo.OpenMode.CREATE | fileIo.OpenMode.TRUNC);
          fileIo.writeSync(file.fd, data);
          fileIo.closeSync(file);
          this.toast('已导出 conversation.pdf');
        })
        Button('诊断与 RPC 能力').onClick(() => this.run('/api/diagnostics'))
        Button('mDNS / 托盘').onClick(() => this.run('/api/system/tray'))
        Button('开启开机自启').onClick(() => this.run('/api/system/autostart', this.body({ enabled: true })))
        Button('检查更新').onClick(() => this.run('/api/update/check'))
        Text(this.result).fontSize(13).width('100%').padding(12)
      }.width('100%').padding(this.isTablet() ? 36 : 12)
    }
  }

  private isTablet(): boolean {
    const screen = display.getDefaultDisplaySync();
    return screen.width / screen.densityPixels >= 600;
  }
}
