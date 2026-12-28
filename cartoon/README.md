# Shorts desenhados por código

Faz Shorts verticais (1080x1920, 30 quadros por segundo) em vários estilos, com voz, legendas, trilha e capa. O primeiro estilo foi o cartoon, e a pasta ficou com esse nome. Nenhuma IA gera imagem, e por isso é rápido. O passo a passo para criar um vídeo novo está em [`.claude/skills/fazer-short/SKILL.md`](../.claude/skills/fazer-short/SKILL.md).

É independente do aplicativo. Substituiu a fila com imagens por IA, retirada em 27/12/2026.

## Estilos

| Estilo | Situação | Combina com |
|---|---|---|
| `cartoon` | Pronto: 7 vídeos completos | Curiosidades e histórias |
| `grafico` | Pronto: 1 vídeo completo | Contas e números, no canal de economia |
| `papel`, `quadrinhos` | Uma abertura de 6 segundos de cada | Fábulas; golpes e crimes |
| Os 16 de `estilos/` | Prompt e exemplo de cada um | Veja [`estilos/README.md`](estilos/README.md) |

## Usar

Precisa de Linux com `g++`, `ffmpeg` e Python 3.12 ou mais novo. Não usa placa de vídeo.

```bash
bash cartoon/preparar.sh
```

```bash
bash cartoon/fazer.sh estatua
```

O vídeo sai em `cartoon/saida/estatua/estatua.mp4`, fora do Git. `preparar.sh` roda uma vez, ocupa cerca de 1 GB em `~/.cache/dml-cartoon` (ou a pasta em `DML_CARTOON`), e confere os modelos pelo SHA-256. Endereços usados: `github.com`, `release-assets.githubusercontent.com`, `pypi.org` e `files.pythonhosted.org`.

| Comando | O que faz |
|---|---|
| `fazer.sh NOME` | Voz, som, filme, capa e conferência |
| `fazer.sh NOME voz` | Só a narração e os tempos das legendas |
| `fazer.sh NOME quadros 0.4 5 9` | Uma folha com esses segundos, sem gerar o filme |
| `fazer.sh NOME som`, `filme`, `juntar`, `capa` ou `conferir` | Só essa etapa |
| `estilo.sh 08 quadros 6 12 21` | Mostra um dos 16 estilos de exemplo; `video 6 10` gera 6 segundos a partir do 10 |
| `novo.sh NOME BASE` | Começa um vídeo novo a partir de um pronto |
| `python3 cartoon/pedido.py pedido-12.json NOME` | Põe nesse vídeo as falas de um pedido baixado no aplicativo |

### Na nuvem

Nas configurações do ambiente, o script de preparação passa a ser:

```bash
if [ -d dark-media-lab ]; then bash dark-media-lab/cartoon/preparar.sh || true; fi
```

O antigo chamava `producao/preparar-nuvem.sh`, que não existe mais. Os endereços do PyTorch e do Hugging Face liberados para a fila antiga não são usados aqui.

## Tempo

Medido em 27/12/2026, numa máquina de 4 núcleos: a Estátua, de 35 segundos, levou 56 segundos do texto ao arquivo conferido. A preparação levou 30 segundos. Desenhar as cenas de um vídeo novo é o que mais demora, e não está nessa conta.

## Pastas

| Pasta | Conteúdo |
|---|---|
| `nucleo/` | Peças de desenho usadas por todos os vídeos |
| `estilos/` | Os 16 estilos do AnyStyle: prompts e exemplos |
| `grafico/` | Motor, som e fontes do estilo gráfico, em Python |
| `videos/NOME/video.json` | Título, estilo, voz, velocidade, duração e falas |
| `videos/NOME/filme.cpp` | Cenas e cortes. No estilo gráfico, `filme.py` |
| `videos/NOME/som.py` | Trilha e efeitos, feitos por código. No estilo gráfico, o som é de `grafico/som.py` |
| `videos/NOME/capa.cpp` | Capa, quando há |

| Peças | O que tem |
|---|---|
| `anystyle.h` | Formas, texto, luz e exportação |
| `desenho.h` | Pessoas, rua, Paris, campo, emus, objetos |
| `mar.h` | Polvo e fundo do mar |
| `tempo.h` | Cleópatra, pirâmide, mamute, dinossauros, tubarão |
| `vila.h` | Vila medieval e dançarinos |
| `estatua.h` | Estátua da Liberdade, porto, barcos, rolo de tinta |

## Vídeos incluídos

| Nome | Vídeo | Duração |
|---|---|---|
| `gelo` | O homem que empurrou gelo por 9 horas | 39,6 s |
| `torre` | Ele vendeu a Torre Eiffel (com capa) | 39,6 s |
| `emus` | A guerra dos emus | 42 s |
| `polvo` | O polvo, um alienígena na Terra | 35,4 s |
| `tempo` | O tempo te engana | 31,6 s |
| `danca` | A praga da dança de 1518 | 37,6 s |
| `estatua` | Quase pintaram a Estátua da Liberdade (com capa) | 34,8 s |
| `tomada` | Tirar tudo da tomada economiza quanto? (gráfico) | 34 s |
| `torre-papel` | Abertura da Torre Eiffel em papel | 5,9 s |
| `torre-quadrinhos` | Abertura da Torre Eiffel em quadrinhos | 5,9 s |

O volume final segue um ajuste só para todos, então os primeiros vídeos podem soar um pouco diferentes do arquivo original.

## Licenças

- `anystyle.h` e a pasta `estilos/`: AIVZA, MIT, texto em `nucleo/LICENSE-anystyle.txt`. Origem: https://github.com/artdanish88/aivza-anystyle
- Fontes: OFL, texto em `nucleo/fonts/` e, a Bricolage Grotesque, em `grafico/fontes/`.
- Voz: modelo Kokoro (Apache 2.0) pelo pacote kokoro-onnx (MIT). Os modelos não ficam no repositório.
- Música e efeitos: feitos por código, sem amostras de terceiros.
