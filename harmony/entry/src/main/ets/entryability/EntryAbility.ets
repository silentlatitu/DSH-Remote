// SPDX-License-Identifier: Apache-2.0
import { AbilityConstant, ConfigurationConstant, UIAbility, Want } from '@kit.AbilityKit';
import { window } from '@kit.ArkUI';
import { ApiClient } from '../common/ApiClient';
import { BackgroundSync } from '../common/BackgroundSync';

export default class EntryAbility extends UIAbility {
  onCreate(want: Want, launchParam: AbilityConstant.LaunchParam): void {
    this.context.getApplicationContext().setColorMode(ConfigurationConstant.ColorMode.COLOR_MODE_NOT_SET);
    if (AppStorage.get('backgroundSync') === true) {
      const api = new ApiClient();
      api.base = AppStorage.get('serverBase') ?? 'http://127.0.0.1:8770';
      api.token = AppStorage.get('serverToken') ?? '';
      BackgroundSync.start(this.context, api);
    }
  }

  onDestroy(): void {
    BackgroundSync.stop(this.context);
  }

  onWindowStageCreate(windowStage: window.WindowStage): void {
    windowStage.loadContent('pages/Index', (error) => {
      if (error.code) {
        console.error(`Failed to load Index: ${error.code}`);
      }
    });
  }
}
