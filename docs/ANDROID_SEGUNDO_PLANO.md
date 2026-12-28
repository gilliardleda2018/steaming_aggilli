# App Android: música em segundo plano (AGGILLI_ANDROID_BACKGROUND_V1)

Data: 28/12/2026. Pedido: APK do player `https://tuntum.taila400aa.ts.net/music/` que não pare de tocar em segundo plano.
Versão: **1.2.0 (versionCode 6)**.

## Problema
O app era só um WebView. Fora da tela, o Android rebaixa o processo do WebView, deixa a CPU e o Wi-Fi dormirem e,
depois de alguns minutos, encerra o app: a música para. O app também abria o nome antigo do servidor (`server.taila400aa.ts.net`).

## O que mudou
1. **Endereço:** `HOME` = `https://tuntum.taila400aa.ts.net/music/`. O nome antigo continua aceito na navegação e nas pontes
   (`ORIGINS`), para não quebrar links salvos.
2. **`PlaybackService` (novo):** serviço em primeiro plano do tipo `mediaPlayback`, o jeito oficial do Android para players.
   - Só inicia quando o player avisa que começou a tocar (com o app aberto). Com o serviço já rodando, as mudanças (próxima faixa,
     pausa) vão direto para ele: o Android 14 não deixa iniciar serviço em primeiro plano com o app em segundo plano.
   - Enquanto toca: `PARTIAL_WAKE_LOCK` (CPU) e `WifiLock` de alto desempenho. Ao pausar, os dois são liberados e a notificação
     fica como "Pausado", para retomar. "Parar" encerra o serviço.
   - Notificação no estilo de player (`MediaStyle`): Anterior, Pausar/Tocar, Próxima e Parar. Tocar nela abre o app.
3. **`MainActivity`:**
   - `setRendererPriorityPolicy(RENDERER_PRIORITY_IMPORTANT, false)`: o WebView mantém prioridade alta fora da tela.
   - `onPause()` continua sem pausar o WebView nem os timers do JavaScript.
   - Nova ponte `AggilliPlayback` (`addWebMessageListener`, só o frame principal das origens permitidas, como a ponte de voz):
     recebe `{type:"state", playing, title}` do player e repassa os botões da notificação ao player (receiver não exportado).
   - Android 13+: pede a permissão de notificação na primeira vez que toca. Se negar, a música continua, só a notificação fica oculta.
   - `launchMode="singleTask"`: tocar na notificação volta ao player aberto, sem abrir outro.
4. **Player (`player/index.html`, bloco `AGGILLI_ANDROID_BACKGROUND_V1`):** só roda se `window.AggilliPlayback` existir (no app).
   Avisa tocando/pausado e o título atual; obedece a `toggle`, `next`, `previous` e `stop`. No navegador comum não faz nada.
5. **Versão:** `release.properties` 1.1.2 (5) → 1.2.0 (6); o player mostra v1.2.0 (exigido por `tests/test_integrated_player.py`).

## Verificação
- Player: no navegador comum, sem erros. Com a ponte simulada, avisa "tocando" ao ligar a rádio, e Pausar, Tocar e Parar
  vindos da notificação funcionam e o estado volta para o app.
- Testes: `tests/test_android_background.py` (novo) e `tests/test_android_voice.py` (atualizado para o novo endereço).
- O APK é compilado pelo workflow `Aggilli Music Android APK` (GitHub Actions), que também roda toda a suíte de testes.

## Publicar
1. APK: artefato `AggilliMusic-Android-APK` da execução do workflow deste commit. Instalar por cima da versão anterior (mesmo
   `applicationId`, versão maior).
2. Player: `sudo aggilli-publish-player <commit>`. O app precisa do bloco novo do player para ativar o serviço.
3. Desfazer: `sudo aggilli-publish-player <commit anterior>` e reinstalar o APK 1.1.2. O bloco do player não faz nada sem o app novo.

## Limites conhecidos
- Fabricantes com economia de bateria agressiva (Xiaomi, Samsung e outros) podem encerrar apps mesmo com serviço em primeiro
  plano. Nesses aparelhos, em Configurações → Apps → Aggilli Music → Bateria, escolha "Sem restrições".
- Os controles da tela de bloqueio e do Bluetooth usam a notificação; ainda não há uma `MediaSession` nativa.

## Compilar sem GitHub Actions (28/12/2026)
As Actions da conta pararam ("The job was not started because your account is locked due to a billing issue"):
desde `ee37556` nenhuma compilação roda no GitHub. O APK passa a ser compilado no próprio Debian, que já tinha Java 21,
Android SDK 35 e Gradle 8.10.2 (usados pelo `aggilli-music-android-v2`):

```sh
bash ~/projetos/compilar-apk-aggilli-music.sh bd49e61   # como gilliard, não root
```
O script (`scripts/build-android-apk-debian.sh`) clona o commit numa pasta própria (`~/projetos/aggilli-music-apk-build`) e
grava o APK em `~/projetos/aggilli-music-apk/AggilliMusic-<versão>-<commit>.apk`.

**Assinatura:** o APK é assinado com a chave de debug do usuário gilliard no Debian. Se o app instalado no celular veio do
GitHub Actions (outra chave), o Android recusa atualizar por cima ("pacote conflita"): desinstale o app antigo antes.
Favoritos e playlists ficam no armazenamento do WebView e se perdem nessa troca.
