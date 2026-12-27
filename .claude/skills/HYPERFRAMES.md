# Skill HyperFrames: origem e uso neste projeto

- **Origem:** https://github.com/heygen-com/hyperframes, commit `41a1c106db8c01d312f94feaca5565061e4eca99` (versão 0.10.76), copiada sem alterações em 27/12/2026.
- **Licença:** Apache 2.0, em `HYPERFRAMES-LICENSE`. A licença do Dark Media Lab não muda.
- **Pastas incluídas (núcleo):** `hyperframes`, `hyperframes-cli`, `hyperframes-registry`, `media-use`, `reverse-any-video` e `style-sampling`.

## Uso no canal

- Os vídeos são verticais, 1080x1920. A skill recomenda, para o Shorts, texto entre as linhas 288 e 1248 e entre as colunas 48 e 888. O comando `check --safe-zone shorts` avisa o que ficar fora.
- Apresentador virtual, vídeo por IA e modelos do `style-sampling` são pagos, e o catálogo de músicas pede uma conta gratuita. O projeto usa só opções gratuitas até decisão do dono do canal.
- Para não enviar dados de uso, defina `HYPERFRAMES_NO_TELEMETRY=1` e `DO_NOT_TRACK=1` antes dos comandos.
- A ferramenta em si não fica aqui: ela é baixada pelo `npx` (Node 22 ou mais novo) e precisa do FFmpeg.
