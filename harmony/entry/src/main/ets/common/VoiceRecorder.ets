// SPDX-License-Identifier: Apache-2.0
import { audio } from '@kit.AudioKit';
import { util } from '@kit.ArkTS';
import { ApiClient, FeatureBody } from './ApiClient';

export class VoiceRecorder {
  private capturer?: audio.AudioCapturer;
  private pending: Uint8Array = new Uint8Array(0);
  private session: string = '';
  private api?: ApiClient;

  async start(api: ApiClient): Promise<void> {
    this.api = api;
    this.session = `${Date.now()}`;
    this.capturer = await audio.createAudioCapturer({
      streamInfo: { samplingRate: audio.AudioSamplingRate.SAMPLE_RATE_16000, channels: audio.AudioChannel.CHANNEL_1,
        sampleFormat: audio.AudioSampleFormat.SAMPLE_FORMAT_S16LE, encodingType: audio.AudioEncodingType.ENCODING_TYPE_RAW },
      capturerInfo: { source: audio.SourceType.SOURCE_TYPE_MIC, capturerFlags: 0 }
    });
    this.capturer.on('readData', (data: ArrayBuffer) => this.accept(new Uint8Array(data)));
    await this.capturer.start();
  }

  private append(data: Uint8Array): void {
    const next = new Uint8Array(this.pending.length + data.length);
    next.set(this.pending); next.set(data, this.pending.length); this.pending = next;
  }

  private accept(data: Uint8Array): void {
    this.append(data);
    if (this.pending.length >= 64000) {
      const chunk = this.pending;
      this.pending = new Uint8Array(0);
      this.send(chunk, false);
    }
  }

  private send(data: Uint8Array, final: boolean): void {
    if (!this.api) return;
    const wav = VoiceRecorder.wav(data);
    const body: FeatureBody = { id: this.session, data: new util.Base64Helper().encodeToStringSync(wav), final };
    this.api.feature('/api/stt/chunk', body).catch(() => { });
  }

  async stop(): Promise<void> {
    if (!this.capturer) return;
    await this.capturer.stop();
    this.capturer.release();
    this.capturer = undefined;
    if (this.pending.length > 0) this.send(this.pending, false);
    this.pending = new Uint8Array(0);
    this.send(new Uint8Array(0), true);
  }

  private static wav(data: Uint8Array): Uint8Array {
    const output = new Uint8Array(44 + data.length);
    const view = new DataView(output.buffer);
    const ascii = (offset: number, value: string) => { for (let i = 0; i < value.length; i++) output[offset + i] = value.charCodeAt(i); };
    ascii(0, 'RIFF'); view.setUint32(4, 36 + data.length, true); ascii(8, 'WAVEfmt ');
    view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, 16000, true); view.setUint32(28, 32000, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
    ascii(36, 'data'); view.setUint32(40, data.length, true); output.set(data, 44);
    return output;
  }
}
