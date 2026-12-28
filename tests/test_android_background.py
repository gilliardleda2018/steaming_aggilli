import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "android" / "app" / "src" / "main"
MANIFEST = (SRC / "AndroidManifest.xml").read_text(encoding="utf-8")
JAVA = SRC / "java" / "br" / "com" / "aggillintelligence" / "music"
ACTIVITY = (JAVA / "MainActivity.java").read_text(encoding="utf-8")
SERVICE = (JAVA / "PlaybackService.java").read_text(encoding="utf-8")
HTML = (ROOT / "player" / "index.html").read_text(encoding="utf-8")
BRIDGE = HTML.split("/* AGGILLI_ANDROID_BACKGROUND_V1", 1)[1].split("</script>", 1)[0]


class AndroidBackgroundPlaybackTests(unittest.TestCase):
    def test_manifest_declares_media_foreground_service(self):
        for permission in ("FOREGROUND_SERVICE", "FOREGROUND_SERVICE_MEDIA_PLAYBACK", "POST_NOTIFICATIONS", "WAKE_LOCK"):
            with self.subTest(permission=permission):
                self.assertIn(f'android.permission.{permission}"', MANIFEST)
        self.assertIn('<service android:name=".PlaybackService" android:exported="false" android:foregroundServiceType="mediaPlayback" />', MANIFEST)

    def test_app_opens_the_current_server(self):
        self.assertIn('private static final String HOME="https://"+HOST+"/music/";', ACTIVITY)
        self.assertIn('HOST="tuntum.taila400aa.ts.net"', ACTIVITY)

    def test_webview_is_not_paused_or_deprioritized_in_background(self):
        self.assertIn("web.setRendererPriorityPolicy(WebView.RENDERER_PRIORITY_IMPORTANT,false);", ACTIVITY)
        self.assertNotIn("web.onPause()", ACTIVITY)
        self.assertNotIn("pauseTimers", ACTIVITY)

    def test_playback_bridge_is_main_frame_only(self):
        self.assertIn('WebViewCompat.addWebMessageListener(web,"AggilliPlayback",ORIGINS,', ACTIVITY)
        block = ACTIVITY.split('"AggilliPlayback"', 1)[1]
        self.assertIn("if(!isMainFrame||message.getData()==null)return;", block[:300])
        self.assertIn("Context.RECEIVER_NOT_EXPORTED", ACTIVITY)

    def test_service_holds_locks_only_while_playing(self):
        self.assertIn("ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK", SERVICE)
        self.assertIn("if (playing) holdLocks(); else releaseLocks();", SERVICE)
        self.assertIn("PowerManager.PARTIAL_WAKE_LOCK", SERVICE)
        self.assertIn("WifiManager.WIFI_MODE_FULL_HIGH_PERF", SERVICE)
        self.assertIn("releaseLocks();", SERVICE.split("public void onDestroy()", 1)[1])

    def test_no_background_start_of_the_service(self):
        # Android 14: só inicia o serviço quando começa a tocar; depois atualiza o que já roda.
        self.assertIn("if (running != null) { running.apply(playing, title); return; }", SERVICE)
        self.assertIn("if (!playing) return;", SERVICE)

    def test_player_reports_state_and_obeys_notification(self):
        self.assertIn("const bridge=window.AggilliPlayback;", BRIDGE)
        self.assertIn("if(!bridge||typeof bridge.postMessage!=='function')return;", BRIDGE)
        for command, call in (("toggle", "togglePlayPause()"), ("next", "nextTrack()"),
                              ("previous", "previousTrack()"), ("stop", "stopAudio()")):
            with self.subTest(command=command):
                self.assertIn(f"cmd==='{command}')" + call, BRIDGE)

    def test_version_was_bumped(self):
        props = (ROOT / "release.properties").read_text(encoding="utf-8")
        self.assertIn("versionName=1.2.0", props)
        self.assertIn("versionCode=6", props)


if __name__ == "__main__":
    unittest.main()
