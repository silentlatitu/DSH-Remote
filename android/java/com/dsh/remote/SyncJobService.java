// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.SharedPreferences;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

public final class SyncJobService extends JobService {
    private volatile boolean running;

    static void schedule(Context context) {
        JobScheduler scheduler = (JobScheduler)context.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        JobInfo info = new JobInfo.Builder(8770, new ComponentName(context, SyncJobService.class))
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPeriodic(15 * 60 * 1000).setPersisted(true).build();
        scheduler.schedule(info);
        context.getSharedPreferences("dsh_remote", MODE_PRIVATE).edit().putBoolean("backgroundSync", true).apply();
    }

    static void stop(Context context) {
        ((JobScheduler)context.getSystemService(Context.JOB_SCHEDULER_SERVICE)).cancel(8770);
        context.getSharedPreferences("dsh_remote", MODE_PRIVATE).edit().putBoolean("backgroundSync", false).apply();
    }

    @Override public boolean onStartJob(JobParameters params) {
        if (running) return false;
        running = true;
        new Thread(() -> {
            try { poll(); } finally { running = false; jobFinished(params, false); }
        }, "dsh-notifications").start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters params) { running = false; return true; }

    private void poll() {
        SharedPreferences prefs = getSharedPreferences("dsh_remote", MODE_PRIVATE);
        try {
            String base = prefs.getString("serverBase", "http://127.0.0.1:8770");
            int since = prefs.getInt("notificationSeq", 0);
            HttpURLConnection connection = (HttpURLConnection)new URL(base + "/api/notifications?since=" + since).openConnection();
            connection.setConnectTimeout(6000); connection.setReadTimeout(15000);
            connection.setRequestProperty("X-Bridge-Token", prefs.getString("serverToken", ""));
            String otp = Totp.now(prefs.getString("totpSecret", "")); if (!otp.isEmpty()) connection.setRequestProperty("X-Bridge-OTP", otp);
            connection.setRequestProperty("X-DSH-Client", "android");
            InputStream input = connection.getResponseCode() >= 400 ? connection.getErrorStream() : connection.getInputStream();
            ByteArrayOutputStream out = new ByteArrayOutputStream(); byte[] buffer = new byte[8192]; int read;
            while ((read = input.read(buffer)) >= 0) out.write(buffer, 0, read);
            connection.disconnect();
            JSONObject result = new JSONObject(out.toString("UTF-8"));
            JSONArray items = result.optJSONArray("items");
            if (items != null && items.length() > 0) {
                JSONObject last = items.getJSONObject(items.length() - 1);
                notify(last.optString("title", "DSH Remote"));
            }
            prefs.edit().putInt("notificationSeq", result.optInt("pos", since)).apply();
        } catch (Exception ignored) { }
    }

    private void notify(String text) {
        NotificationManager manager = (NotificationManager)getSystemService(NOTIFICATION_SERVICE);
        if (manager == null) return;
        if (android.os.Build.VERSION.SDK_INT >= 26) manager.createNotificationChannel(new NotificationChannel("tasks", "任务通知", NotificationManager.IMPORTANCE_DEFAULT));
        Notification.Builder builder = android.os.Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, "tasks") : new Notification.Builder(this);
        Notification notification = builder.setSmallIcon(R.drawable.ic_launcher_blue)
            .setContentTitle("DSH Remote").setContentText(text).setAutoCancel(true).build();
        manager.notify((int)(System.currentTimeMillis() & 0x7fffffff), notification);
    }
}
