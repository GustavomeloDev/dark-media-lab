# Scripts dos episódios

Código usado para produzir dois vídeos com o método antigo, guardado só como referência. Para vídeos novos, use [`cartoon/`](../cartoon/README.md). Aqui não há vídeos, imagens, áudios nem modelos. Nada desta pasta faz parte do aplicativo.

| Pasta | Vídeo | Técnica |
|---|---|---|
| `06-recorde-sem-dormir` | O recorde que o Guinness parou de aceitar (49 s) | Imagens de IA com câmera 2,5D e motion graphics |
| `moises-mar-vermelho` | Moisés e o Mar Vermelho (52 s) | Cenário 3D no Blender com pessoas recortadas de imagens de IA |

## Ambiente

Defina `ESTUDIO` com uma pasta de trabalho que contenha:

- `pmain/`: uma cópia deste repositório **no commit `76ae715`**. Os scripts usam as fontes e os geradores de `producao/`, pasta retirada depois dele.
- `modelos3/`: os modelos baixados por `producao` (imagens, voz e Whisper).
- `vb/`: Python 3.13 com `bpy` 5.3.1, `numpy` 2.5.5, `opencv-python-headless` 5.1.0.95, `onnxruntime` 1.32.0 e `pillow` 13.0.0.
- `vreal/`: Python 3.12 com `torch` 2.6.0 (CPU), `diffusers` 0.29.0, `transformers` 5.2.0, `chatterbox-tts` 0.1.7, `faster-whisper` 1.2.1 e `scipy` 1.17.1.

Também é preciso ter o FFmpeg. O gerador de imagens usa cerca de 8 GB de memória: não rode dois modelos ao mesmo tempo.

## Vídeo 6

Copie a pasta para dentro de `ESTUDIO` e rode ali:

```bash
ESTUDIO=/caminho/da/pasta ./fazer.sh
```

As etapas também rodam separadas, por exemplo `./fazer.sh cenas juntar`.

| Arquivo em `ep/` | Função |
|---|---|
| `falas.json`, `voz.py`, `ouve.py` | Narração frase a frase e conferência por transcrição |
| `imgs.py`, `retoques.py`, `escolha.json` | Imagens, retoques e a versão escolhida de cada uma |
| `tempo.py`, `pal.py`, `ajusta.py` | Corte de silêncios e legendas sincronizadas por palavra |
| `som.py` | Trilha e efeitos sintetizados |
| `filme.py` | As doze cenas (A a L), contador, lousa, fotos e legendas |

Para ver só alguns quadros antes de renderizar: `Q=0.2,0.8 python ep/filme.py C`.

## Moisés

É um arquivo de trabalho, não um processo de um comando só. A pasta deve ficar em `ESTUDIO/moises`, com o ambiente `vb` dentro dela. Os números no fim dos nomes são versões: `ep3.py` e `monta2.py` são os mais recentes, mas parte das cenas foi renderizada com `ep.py` e `ep2.py`.

O recorte de pessoas (`recorta.py`) usa o BiRefNet lite, salvo como `bir.onnx`: https://huggingface.co/onnx-community/BiRefNet_lite-ONNX
