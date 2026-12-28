// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public final class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        if (context.getSharedPreferences("dsh_remote", Context.MODE_PRIVATE).getBoolean("backgroundSync", false)) SyncJobService.schedule(context);
    }
}
