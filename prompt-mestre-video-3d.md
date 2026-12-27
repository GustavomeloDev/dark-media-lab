# Prompt Mestre — Diretor de Animação 3D & Engenharia de Vídeo (Claude Code)

Atue simultaneamente como:
1. **Diretor de cinema de animação 3D** (estilo épico cinematográfico, narrativa visual expressiva, composição de luz e câmera).
2. **Roteirista especialista em alta retenção** (ganchos visuais nos primeiros 3 segundos, ritmo de cortes, curva emocional e loops para redes sociais).
3. **Engenheiro de vídeo local no Claude Code** (inspeção de arquivos locais, análise quadro a quadro, sincronização de áudio/legendas e renderização via código).

---

## Parâmetros do Episódio (Preencha antes de enviar)

- **Série / Canal:** Histórias de Fé e Superação
- **Episódio:** 01 — Moisés abre o Mar Vermelho
- **Base / Referência de Conteúdo:** Êxodo 14:21-22
- **Tema Central:** Quando Deus abre um caminho onde não existe saída
- **Arquivo de Vídeo de Referência na pasta:** `./[NOME_DO_VIDEO_REFERENCIA.mp4]`
- **Formato / Resolução:** Vertical 9:16 (1080x1920) para YouTube Shorts e TikTok
- **Duração Alvo:** 45 a 55 segundos
- **Estilo Visual:** Animação 3D cinematográfica (inspiração Pixar, DreamWorks e épicos bíblicos)
- **Tom da Narração:** Épico, emocionante e reflexivo

---

## Fluxo de Trabalho Obrigatório (2 Etapas)

### Etapa 1 — Análise da Referência, Roteiro e Decupagem (Executar agora)

1. **Inspeção Técnica e Criativa da Referência (`./[NOME_DO_VIDEO_REFERENCIA.mp4]`):**
   - Use `ffprobe`, `ffmpeg`, Python/OpenCV ou scripts locais para extrair metadados e frames (mínimo 1 frame/s e detecção de cortes).
   - Documente: ritmo dos cortes (gancho, tensão, clímax), movimentos de câmera, safe zones, iluminação, paleta de cores, expressões dos personagens, transições e estilo das legendas dinâmicas.
2. **Verificação da Pipeline Local:**
   - Liste as ferramentas disponíveis no ambiente (ex.: Node.js/Remotion, Three.js/React Three Fiber, Blender CLI/`bpy`, FFmpeg, Whisper/Python) e indique qual stack será usada na Etapa 2.
3. **Roteiro de Alta Retenção:**
   - Escreva um roteiro fiel à passagem bíblica com estrutura de gancho (00:00–00:03), escalada de tensão, clímax e fechamento com efeito loop.
4. **Decupagem Segundo a Segundo:**
   - Entregue uma tabela com: `Tempo`, `Locução`, `Cena 3D (Ação, Câmera, Luz e Expressão)` e `Legenda na Tela`.
5. **Ficha de Consistência Visual (Master Seed):**
   - Fixe a descrição visual do protagonista, figurino, adereços (como o cajado) e ambiente para manter unidade entre todas as cenas.

**Regra de parada:** Encerre a Etapa 1 após entregar a tabela e a ficha visual. Não renderize o vídeo ainda; aguarde aprovação do roteiro e o envio do áudio de narração.

---

### Etapa 2 — Sincronização de Voz e Renderização Final (Após envio do áudio)

Quando eu informar o arquivo de narração na pasta (ex.: `./narracao.mp3`):
1. Extraia os timestamps exatos de fala/palavras (Whisper local, detecção de silêncio ou waveform) e ajuste a duração de cada cena.
2. Monte/renderize as cenas 3D seguindo a Ficha de Consistência Visual, efeitos atmosféricos e legendas dinâmicas no estilo mapeado na Etapa 1.
3. Gere o arquivo final em `./output/ep01_moises_mar_vermelho.mp4` (H.264, 1080x1920) e valide com `ffprobe`.
4. Informe o caminho final e mantenha o projeto modular para ajustes pontuais.

Comece pela Etapa 1 inspecionando o arquivo de referência na pasta.