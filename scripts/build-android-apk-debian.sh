#!/usr/bin/env bash
# Compila o APK do Aggilli Music no Debian, sem GitHub Actions (28/12/2026: as Actions da
# conta estão bloqueadas por cobrança). Usa o mesmo Java 21, Android SDK e Gradle 8.10.2 que já
# compilaram o aggilli-music-android-v2 neste servidor.
#
# Rode como o usuário gilliard (não root), para usar o SDK e a chave de debug dele:
#   bash ~/projetos/compilar-apk-aggilli-music.sh [commit]
#
# Não altera Apache, AzuraCast, Docker nem os clones de trabalho: compila numa pasta própria.
set -Eeuo pipefail
revision=${1:-bd49e61}
[[ $revision =~ ^[0-9a-f]{7,40}$ ]] || { echo 'Uso: compilar-apk-aggilli-music.sh [commit]' >&2; exit 2; }
if (( EUID == 0 )); then echo 'Rode como gilliard, não como root.' >&2; exit 1; fi

readonly repo_url=https://github.com/gilliardleda2018/steaming_aggilli.git
readonly branch=feat/nextcloud-webdav-sync
readonly work="$HOME/projetos/aggilli-music-apk-build"
readonly out="$HOME/projetos/aggilli-music-apk"
export JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Android/Sdk}"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
readonly gradle="$HOME/.local/opt/gradle-8.10.2/bin/gradle"

[[ -x $JAVA_HOME/bin/java ]] || { echo "Java 21 não encontrado em $JAVA_HOME" >&2; exit 3; }
[[ -d $ANDROID_HOME/platforms/android-35 ]] || { echo "Android SDK 35 não encontrado em $ANDROID_HOME" >&2; exit 3; }
[[ -x $gradle ]] || { echo "Gradle 8.10.2 não encontrado em $gradle" >&2; exit 3; }

if [[ ! -d $work/.git ]]; then git clone --quiet --branch "$branch" "$repo_url" "$work"; fi
git -C "$work" fetch --quiet origin "$branch"
git -C "$work" checkout --quiet --detach "$revision"
commit=$(git -C "$work" rev-parse --short HEAD)
version=$(sed -n 's/^versionName=//p' "$work/release.properties")
echo "Compilando Aggilli Music $version (commit $commit)..."

printf 'sdk.dir=%s\n' "$ANDROID_HOME" >"$work/android/local.properties"
(cd "$work/android" && "$gradle" --no-daemon --max-workers=2 :app:assembleDebug)

install -d "$out"
apk="$out/AggilliMusic-$version-$commit.apk"
cp "$work/android/app/build/outputs/apk/debug/app-debug.apk" "$apk"
echo "APK pronto: $apk"
sha256sum "$apk"
