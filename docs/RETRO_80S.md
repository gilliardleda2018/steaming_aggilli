# Visual anos 80 do Aggilli Music (AGGILLI_RETRO_80S_V1)

Data: 28/12/2026. Pedido: "deixar o app com um jeitão anos 80", tendo como referência um rack de som prateado da época
(gabinete de madeira, aparelhos de alumínio escovado, visores verdes fluorescentes, VU/analisador de barras).

## O que mudou

Só o visual do `player/index.html`. Nenhum id, função, rota, endpoint ou controle foi criado, removido ou renomeado.

1. **Bloco CSS `AGGILLI_RETRO_80S_V1`**, inserido como último `<style>` antes de `</head>`, para prevalecer sobre os
   blocos anteriores (`Brushed-aluminum stereo faceplates`, `Rotary controls`, `AGGILLI_RETRO_LOWER_DECK_V1`), que continuam no arquivo.
   - Gabinete com laterais de madeira (`main`).
   - Placas de alumínio claro com chanfro, parafusos nos cantos e etiquetas de modelo via `::before`
     (`Stereo Integrated Receiver AR-1985`, `Programmable DJ Selector DJ-80`, `Memory Program Queue MQ-80`, `Cloud Link Interface CL-82`, `Library Recording Deck RD-84`).
   - LED vermelho de força (`.player::after`).
   - Visores VFD: vidro verde-escuro e texto fósforo verde com brilho (display principal, lista de músicas, buscas, campos e status).
   - Teclas prateadas de tape deck (afundam ao clicar). Tecla ligada (`aria-pressed`/`.selected`) mostra LED verde no topo.
   - Barra de posição (`#seek`) desenhada como dial de sintonia, com escala e agulha vermelha. Continua sendo o mesmo `input range`.
   - Ajustes para celular (≤600px) e `prefers-reduced-motion`.
2. **VU meters L/R (`AGGILLI_VU_METERS_V1`)**, pedidos para preencher o espaço vazio entre os botões de mudo/EQ e o botão de volume.
   - Marcação: bloco `.vu-meters` dentro de `.aggilli-volume-line`, com dois mostradores âmbar (escala -20 a +3 VU, faixa vermelha
     acima de 0), ponteiro e LED de pico. Ids novos: `aggilliVuL`, `aggilliVuR`, `aggilliVuPeakL`, `aggilliVuPeakR`. É decorativo para
     leitores de tela (`aria-hidden`).
   - Áudio: `initVuMeters()` é chamada logo depois de `initSpectrum()`, no mesmo `AudioContext`. Ela pendura um divisor estéreo
     (`ChannelSplitter`) e dois `AnalyserNode` **em paralelo** na saída do analisador existente. O caminho do som
     (fontes → filtros do EQ → analisador → `context.destination`) **não muda**: os medidores só leem o sinal.
   - Leitura: RMS por canal, 0 VU = -18 dBFS, balística de ~300 ms, LED de pico aceso por 400 ms acima de 0 VU, ~30 quadros/s
     (ou ~7 com `prefers-reduced-motion`). Pausado, o ponteiro volta ao repouso.
   - No celular os medidores ficam numa linha própria, abaixo do volume.
   - As laterais de madeira do gabinete foram aprovadas pelo usuário e mantidas sem alteração.
3. **Dial de sintonia FM/AM (`AGGILLI_TUNER_DIAL_V1`)**, pedido para melhorar o "sintonizador" acima dos botões.
   - O `#seek` (barra de posição) foi envolvido por `#aggilliTunerDial`: vidro iluminado, escala FM 88–108 MHz e AM 530–1600 kHz,
     marcas, agulha vermelha (o próprio cursor do `#seek`) e luzes TUNED, STEREO e ON AIR.
   - O input continua o mesmo: mesmo id, mesma faixa 0–1000, mesmo `aria-label` e o mesmo código de busca. Clicar ou arrastar no dial
     muda a posição da música (verificado: clicar em 60% envia o valor 600).
   - Um script pequeno só lê o estado da mídia ativa (`activeMedia()`): TUNED e STEREO acendem quando há som; com a rádio ao vivo
     (sem duração), acende ON AIR e a agulha fica parada numa "estação" fixa em 98 MHz, no centro da escala.
   - No celular, metade das etiquetas da escala é ocultada para caber.
4. **Knobs de tonalidade GRAVE, MÉDIO e AGUDO (`AGGILLI_TONE_KNOBS_V1`)**, pedidos ao lado do volume e menores que ele.
   - Usam o mesmo `rotary-dial` do volume (arrastar, teclado e leitor de tela iguais), em tamanho menor.
   - Não criam um equalizador novo. Cada knob ajusta o seu grupo das 10 faixas existentes, com a mesma divisão dos presets
     (`expandBands`): grave até 125 Hz, médio até 2 kHz, agudo acima. Mexer num knob deixa o preset como "custom" e salva como o painel EQ.
   - O caminho inverso também vale: `updateBands()` chama `syncTone()`, então o painel EQ, os presets e o "Zerar" movem os knobs
     (cada knob mostra a média do seu grupo). Verificado: preset Rock → knobs em +4, -2 e +4.
   - No celular os knobs ficam numa linha própria, abaixo do volume, e os VU meters vão para a linha seguinte.
5. **Analisador de espectro** (função `frame` do `AGGILLI_SPECTRUM`): só cores e desenho. As barras passam a ser segmentadas
   em verde fluorescente, com âmbar acima de 70% e vermelho acima de 86% da altura. O cálculo de frequências, a taxa de quadros e o
   `prefers-reduced-motion` não mudaram.

## Verificação

- Prévia local com Chrome headless (desktop 1280px e celular 390px): sem erros de JavaScript. Com áudio tocando pelo botão Rádio,
  o estado é "ÁUDIO EM TEMPO REAL" e o analisador desenha as barras segmentadas.
- VU meters: com o som de teste tocando pelo botão Rádio, os ponteiros sobem e se mexem nos dois canais, sem erros de JavaScript.
- Dial: estados parado, tocando e rádio ao vivo conferidos por captura de tela. Clique no dial envia a posição certa.
  Obs.: no servidor de teste local (python http.server) a busca volta ao início porque ele não aceita requisições Range;
  o Apache/AzuraCast aceitam.
- Knobs: arrastar o GRAVE para cima levou as faixas 32/64/125 Hz juntas para +9, sem mexer na de 250 Hz; preset vira "custom".
- Testes: `tests/test_player_retro_80s.py` (novo, cobre tema, VU meters, dial e knobs, e confirma que o caminho do áudio não mudou) passa. Os testes já existentes que só leem o `player/index.html` dão o mesmo
  resultado antes e depois da mudança.
- Os marcadores exigidos pelo `publish-player.sh` (`clipToggle`, `aggilliVolume`, `aggilliEq16000`, `library`) continuam presentes.

## Publicar e desfazer

- Publicar: `sudo aggilli-publish-player <hash deste commit>` (backup automático em `/var/backups/aggilli-music/`).
- Desfazer: `sudo aggilli-publish-player eed3375`, o commit anterior, idêntico ao que estava no ar.
