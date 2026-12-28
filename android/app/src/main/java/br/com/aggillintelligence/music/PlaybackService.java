package br.com.aggillintelligence.music;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.drawable.Icon;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

/**
 * AGGILLI_ANDROID_BACKGROUND_V1 — serviço em primeiro plano do tipo "mediaPlayback".
 *
 * Só roda enquanto o player informa que há som tocando. Mantém o processo vivo,
 * a CPU (PARTIAL_WAKE_LOCK) e o Wi-Fi acordados, e mostra a notificação com
 * Pausar/Tocar e Parar. Ao pausar, a notificação fica (para retomar) mas os
 * travamentos de CPU e Wi-Fi são liberados; ao parar, o serviço termina.
 */
public class PlaybackService extends Service {
    static final String ACTION_UPDATE = "br.com.aggillintelligence.music.UPDATE";
    static final String ACTION_STOP_SERVICE = "br.com.aggillintelligence.music.STOP_SERVICE";
    /** Comandos enviados pela notificação de volta para o player. */
    static final String ACTION_COMMAND = "br.com.aggillintelligence.music.COMMAND";
    static final String EXTRA_PLAYING = "playing";
    static final String EXTRA_TITLE = "title";
    static final String EXTRA_COMMAND = "command";

    private static final String CHANNEL = "playback";
    private static final int NOTIFICATION_ID = 1985;

    /** Serviço em execução: atualizações chegam direto, sem novo start (o Android 14
     *  proíbe iniciar serviço em primeiro plano com o app em segundo plano). */
    private static PlaybackService running;

    private PowerManager.WakeLock wakeLock;
    private WifiManager.WifiLock wifiLock;

    static void update(Context context, boolean playing, String title) {
        if (running != null) { running.apply(playing, title); return; }
        if (!playing) return; // nada tocando e serviço parado: não há o que mostrar
        Intent intent = new Intent(context, PlaybackService.class)
                .setAction(ACTION_UPDATE)
                .putExtra(EXTRA_PLAYING, playing)
                .putExtra(EXTRA_TITLE, title);
        context.startForegroundService(intent);
    }

    static void stop(Context context) {
        context.stopService(new Intent(context, PlaybackService.class));
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || ACTION_STOP_SERVICE.equals(intent.getAction())) {
            stopSelf();
            return START_NOT_STICKY;
        }
        running = this;
        apply(intent.getBooleanExtra(EXTRA_PLAYING, false), intent.getStringExtra(EXTRA_TITLE));
        return START_NOT_STICKY;
    }

    void apply(boolean playing, String title) {
        if (title == null || title.trim().isEmpty()) title = "Aggilli Music";
        Notification notification = build(playing, title);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
        } else {
            startForeground(NOTIFICATION_ID, notification);
        }
        if (playing) holdLocks(); else releaseLocks();
    }

    private Notification build(boolean playing, String title) {
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (manager.getNotificationChannel(CHANNEL) == null) {
            NotificationChannel channel = new NotificationChannel(CHANNEL, "Reprodução", NotificationManager.IMPORTANCE_LOW);
            channel.setDescription("Mantém a música tocando com o app em segundo plano");
            channel.setShowBadge(false);
            manager.createNotificationChannel(channel);
        }
        PendingIntent open = PendingIntent.getActivity(this, 0,
                new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification.Builder builder = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.ic_media_play)
                .setContentTitle(playing ? "Tocando agora" : "Pausado")
                .setContentText(title)
                .setContentIntent(open)
                .setOngoing(playing)
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setCategory(Notification.CATEGORY_TRANSPORT)
                .addAction(action(android.R.drawable.ic_media_previous, "Anterior", "previous", 1))
                .addAction(action(playing ? android.R.drawable.ic_media_pause : android.R.drawable.ic_media_play,
                        playing ? "Pausar" : "Tocar", "toggle", 2))
                .addAction(action(android.R.drawable.ic_media_next, "Próxima", "next", 3))
                .addAction(action(android.R.drawable.ic_menu_close_clear_cancel, "Parar", "stop", 4));
        builder.setStyle(new Notification.MediaStyle().setShowActionsInCompactView(0, 1, 2));
        return builder.build();
    }

    private Notification.Action action(int icon, String label, String name, int code) {
        return new Notification.Action.Builder(Icon.createWithResource(this, icon), label, command(name, code)).build();
    }

    private PendingIntent command(String name, int code) {
        Intent intent = new Intent(ACTION_COMMAND).setPackage(getPackageName()).putExtra(EXTRA_COMMAND, name);
        return PendingIntent.getBroadcast(this, code, intent, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private void holdLocks() {
        if (wakeLock == null) {
            PowerManager power = getSystemService(PowerManager.class);
            wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "AggilliMusic:playback");
            wakeLock.setReferenceCounted(false);
        }
        if (!wakeLock.isHeld()) wakeLock.acquire();
        if (wifiLock == null) {
            WifiManager wifi = getApplicationContext().getSystemService(WifiManager.class);
            if (wifi != null) {
                wifiLock = wifi.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "AggilliMusic:stream");
                wifiLock.setReferenceCounted(false);
            }
        }
        if (wifiLock != null && !wifiLock.isHeld()) wifiLock.acquire();
    }

    private void releaseLocks() {
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        if (wifiLock != null && wifiLock.isHeld()) wifiLock.release();
    }

    @Override public void onDestroy() {
        if (running == this) running = null;
        releaseLocks();
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }
}
