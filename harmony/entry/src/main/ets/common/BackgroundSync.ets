// SPDX-License-Identifier: Apache-2.0
import { backgroundTaskManager } from '@kit.BackgroundTasksKit';
import { notificationManager } from '@kit.NotificationKit';
import { common, wantAgent } from '@kit.AbilityKit';
import { ApiClient } from './ApiClient';

interface NotificationItem { seq: number; title: string }
interface NotificationPage { pos: number; items: NotificationItem[] }

export class BackgroundSync {
  private static timer: number = -1;
  private static taskId: number = -1;
  private static sequence: number = 0;

  static async start(context: common.UIAbilityContext, api: ApiClient): Promise<void> {
    if (BackgroundSync.timer >= 0) return;
    await notificationManager.requestEnableNotification(context);
    const info: wantAgent.WantAgentInfo = {
      wants: [{ bundleName: 'com.dsh.remote', abilityName: 'EntryAbility' }],
      operationType: wantAgent.OperationType.START_ABILITY,
      requestCode: 8770
    };
    const agent: object = await wantAgent.getWantAgent(info);
    const request = new backgroundTaskManager.ContinuousTaskRequest();
    request.backgroundTaskModes = [backgroundTaskManager.BackgroundTaskMode.MODE_DATA_TRANSFER];
    request.wantAgent = agent;
    BackgroundSync.taskId = await backgroundTaskManager.startContinuousTask(context, request);
    AppStorage.setOrCreate('backgroundSync', true);
    BackgroundSync.timer = setInterval(async () => {
      try {
        const page = JSON.parse(await api.feature(`/api/notifications?since=${BackgroundSync.sequence}`)) as NotificationPage;
        BackgroundSync.sequence = page.pos;
        for (const item of page.items) {
          const notification: notificationManager.NotificationRequest = {
            id: item.seq,
            content: {
              notificationContentType: notificationManager.ContentType.NOTIFICATION_CONTENT_BASIC_TEXT,
              normal: { title: 'DSH Remote', text: item.title }
            }
          };
          await notificationManager.publish(notification);
        }
      } catch (_) { }
    }, 15000);
  }

  static async stop(context: common.UIAbilityContext): Promise<void> {
    if (BackgroundSync.timer >= 0) clearInterval(BackgroundSync.timer);
    BackgroundSync.timer = -1;
    if (BackgroundSync.taskId >= 0) await backgroundTaskManager.stopBackgroundRunning(context, BackgroundSync.taskId);
    BackgroundSync.taskId = -1;
    AppStorage.setOrCreate('backgroundSync', false);
  }
}
