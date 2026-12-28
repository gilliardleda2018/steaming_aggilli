# Nextcloud -> AzuraCast (somente importação)

Sincroniza arquivos MP3 de uma pasta WebDAV e extrai áudio MP3 de MP4 antes de enviar para a biblioteca da estação 1 do AzuraCast. Não remove nem altera arquivos na nuvem. Não altera o player, playlists ou serviços.

## Pré-requisitos
- Debian com `python3-httpx`, `ffmpeg` e chave de API do AzuraCast já existente em `/etc/aggilli-music/azuracast-api-key`.
- Pasta Nextcloud WebDAV padrão: `musicas/` (plural). Opcionalmente configure `AGGILLI_WEBDAV_FOLDER=musicas` no arquivo `/etc/aggilli-music/nextcloud-sync.env`.
- Conta WebDAV com senha de aplicativo; não colocar senha no Git.

## Instalação (root, depois de revisar o código)
```bash
apt-get install -y python3-httpx ffmpeg
install -m 600 /dev/null /etc/aggilli-music/nextcloud-sync.env
# Edite o arquivo com duas linhas:
# AGGILLI_WEBDAV_USER=...
# AGGILLI_WEBDAV_APP_PASSWORD=...
install -m 644 integrations/nextcloud_azura/aggilli-nextcloud-sync.service /etc/systemd/system/
install -m 644 integrations/nextcloud_azura/aggilli-nextcloud-sync.timer /etc/systemd/system/
systemctl daemon-reload
systemctl start aggilli-nextcloud-sync.service
journalctl -u aggilli-nextcloud-sync.service -n 50 --no-pager
# Só depois de validar:
systemctl enable --now aggilli-nextcloud-sync.timer
```

A execução manual via Windows BAT requer nome DNS/SSH correto e permissão para iniciar o serviço. O BAT é opcional: o timer no Debian automatiza a cada 15 minutos. Evite dar sudo irrestrito ao usuário; autorize somente o comando necessário.

## Limites e segurança
- Somente arquivos diretamente na pasta `musica/` (não recursivo).
- Upload máximo 100 MB após conversão, conforme o backend existente.
- Arquivos já presentes com o mesmo nome são ignorados, não substituídos.
- MP4 sem trilha de áudio falha sem modificar o original.
- O estado fica em `/var/lib/aggilli-music/nextcloud-azura-state.json`.
- Antes de ativar o timer, valide uma importação pequena e confira se a estação indexou a faixa.

## Diagnóstico do erro HTTP 403

O caminho antigo era `musica/` (singular). O novo padrão é `musicas/`.
O erro 403 também pode significar que a conta WebDAV não tem acesso à pasta
ou que a senha de aplicativo foi revogada. Não trocar credenciais nem afrouxar
permissões automaticamente.

Após atualizar o código no Debian, confirme que o serviço lê
`/etc/aggilli-music/nextcloud-sync.env` e inclua:

```ini
AGGILLI_WEBDAV_FOLDER=musicas
```

Para verificar sem mostrar senhas, execute como administrador:

```sh
systemctl cat aggilli-nextcloud-sync.service
systemctl start aggilli-nextcloud-sync.service
journalctl -u aggilli-nextcloud-sync.service -n 40 --no-pager
```

O sincronizador não faz exclusões remotas nem tenta a pasta antiga após um
403. **Commit no GitHub não atualiza automaticamente o script em execução
no Debian**; confirme a atualização local antes de reiniciar o serviço.

## Catálogo do player após a importação automática (28/12/2026)

**Problema:** o timer (a cada 15 min) importava a música nova para o AzuraCast, mas o catálogo do player
(`/var/www/aggilli-music/catalogo.json`) só era refeito pelo botão administrativo "Sincronizar Nextcloud → AzuraCast"
(o `queue_worker.py` chama `refresh_player_catalog.py`; o timer não chamava). Resultado: a faixa entrava na rádio, mas
**não aparecia no player**.

**Correção:**
- `scripts/deploy-sync-code.sh` agora instala no drop-in do `aggilli-nextcloud-sync.service`
  `ExecStartPost=-<venv> /opt/aggilli-sync/current/refresh_player_catalog.py`, e confere a instalação ao final.
  O `-` mantém a importação como sucesso se só a atualização do catálogo falhar; o erro aparece no `journalctl`.
- `refresh_player_catalog.py` não reescreve o arquivo nem cria backup quando o catálogo do AzuraCast não mudou
  (evita um `catalogo.json.backup-*` a cada 15 minutos). As proteções existentes continuam: não cria o arquivo do zero
  e recusa catálogo menor que o anterior.
- O botão manual continua igual; a segunda atualização que ele faz vira um "Catalog unchanged".
- Testes: `tests/test_stability.py` (catálogo inalterado não é tocado; o instalador inclui o `ExecStartPost`).

**Implantação (root, no Debian):**
```sh
sudo bash scripts/deploy-sync-code.sh <commit>      # instala código e drop-ins
sudo systemctl enable --now aggilli-nextcloud-sync.timer
sudo systemctl start aggilli-nextcloud-sync.service
journalctl -u aggilli-nextcloud-sync.service -n 30 --no-pager
```
Desfazer: `sudo bash scripts/deploy-sync-code.sh --rollback` (o drop-in é regravado na próxima implantação).

**Observações do diagnóstico de 28/12/2026:**
- A pasta `musicas/` tinha 63 arquivos, sem nada novo desde 22/11; todas as músicas válidas já estavam no catálogo (74 faixas,
  16 repetidas por virem também de `musicas/musica/`).
- Ficaram de fora só downloads incompletos do yt-dlp (`*.f251.webm`, `*.f616.mp4`, `*.temp.mp4`, `*.ytdl`) do mix
  "Enigma Music 2026" de 2 h; não são faixas válidas.
- O AzuraCast ficou parado de ~15/12 a 28/12; nesse período o timer não conseguia importar.
- `AGGILLI_SYNC_MAX_FILES` padrão = 1: importa uma faixa por execução (uma a cada 15 min).

## Mixes longos e taxa do MP3 (28/12/2026)

**Problema:** M4A/MP4/WebM eram convertidos sempre a 192 kbps. Acima de ~72 minutos o MP3 passa do limite de upload
de 100 MiB (ex.: "PINK FLOYD STYLE MEDITATION²", 80 min, daria ~110 MiB) e a faixa era descartada com
`SKIP exceeds upload limit`. Como o descarte não era registrado, o arquivo era baixado e convertido de novo a cada 15 minutos.

**Correção (`sync.py`):**
- Mede a duração com `ffprobe` e escolhe a maior taxa entre 192, 160, 128, 112, 96, 80 e 64 kbps que caiba em 95% do limite.
  Até ~72 min continua 192 kbps; 80 min → 160 kbps (~92 MiB); 2 h → 96 kbps (~82 MiB). O log mostra `BITRATE <n> kbps ...`.
- Acima de ~3,6 h nem 64 kbps cabe: a faixa é descartada com `SKIP too long for upload limit`.
- Todo descarte é gravado no estado (`/var/lib/aggilli-music/nextcloud-azura-state.json`) com o etag do arquivo:
  não é baixado de novo. É tentado outra vez se o arquivo mudar (etag diferente) ou se o limite de upload aumentar desde o descarte (`RETRY after upload limit change`).
- O padrão de 192 kbps não mudou. O limite padrão continua 100 MiB, mas agora é configurável por `AGGILLI_UPLOAD_LIMIT_MB` (em `/etc/aggilli-music/nextcloud-sync.env`) e deve ser igual ao `PHP_MAX_FILE_SIZE` do AzuraCast (`/var/azuracast/azuracast.env`).
- Se o AzuraCast recusar com 413 (limite dele menor), a faixa é registrada como descartada e a rodada continua; antes o erro abortava a rodada e bloqueava todas as faixas seguintes. MP3 enviados como MP3 não são reconvertidos.
- Testes: `tests/test_sync_bitrate.py`.

**Implantação:** `bash deploy-sync-code.sh <commit>` (mesmo procedimento da seção anterior). Desfazer: `--rollback`.
