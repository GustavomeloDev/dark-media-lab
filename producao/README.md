# Fila de produção de vídeo

Lê os pedidos baixados do aplicativo e gera um MP4 e um relatório para cada um. É um projeto à parte: o aplicativo não depende daqui, e nada daqui depende dele. O único elo é o contrato em [`docs/PEDIDO_PRODUCAO.md`](../docs/PEDIDO_PRODUCAO.md).

> **Para um vídeo de verdade, use `--gerador real`.** Sem essa opção, tudo é falso (tons e cores) e serve só para testar a fila.

## Instalar (Linux, na sessão da nuvem)

- Python 3.11 ou mais novo, sem pacotes extras.
- `ffmpeg`, com o `ffprobe`.
- Para os testes, `pytest`, `pillow` 12.3.0 e, para rodá-los em paralelo, `pytest-xdist`.

Isso basta para `validar` e para o gerador falso. O gerador real pede mais: Python 3.12, 4 núcleos, 16 GB de memória, 16 GB livres em disco, as bibliotecas em versão fixa e os modelos.

```bash
python3.12 -m venv .venv-producao
```

```bash
.venv-producao/bin/python -m pip install --no-deps -r producao/requisitos-real.txt
```

```bash
.venv-producao/bin/python -m producao baixar-modelos
```

`baixar-modelos` é o único comando que usa a internet. Traz 13 GB em partes de 64 MB, continua de onde parou se for interrompido e confere o SHA-256 de cada arquivo com a lista fixa em [`modelos.json`](modelos.json). Os modelos ficam em `producao/modelos/`, fora do Git, ou na pasta indicada em `DML_MODELOS`.

## Usar

Os comandos rodam na raiz do repositório. Coloque os pedidos em `producao/pedidos/`, que fica fora do Git, ou em outra pasta.

```bash
python -m producao validar producao/pedidos
```

```bash
python -m producao rodar producao/pedidos
```

```bash
python -m producao refazer 'producao/pedidos/pedido-12 (1).json' --frase 3
```

Para gerar de verdade, use o Python do ambiente criado acima:

```bash
.venv-producao/bin/python -m producao rodar producao/pedidos --gerador real
```

- `validar` só confere; não cria nada. Também mostra o que a voz não vai saber ler.
- `--gerador` escolhe quem faz cada etapa: `falso` (padrão), `real` ou etapa por etapa, como `narracao=real,conferencia=real` (o que não for citado fica falso). Com o real, `rodar` confere antes as bibliotecas e os modelos; se faltar algo, explica o que fazer e não começa. Ele nunca baixa nada.
- `rodar` gera o que falta. Pode ser repetido à vontade: o que está pronto e inteiro é reaproveitado.
- `refazer` pede outra versão da frase ou da imagem (`--cena N`) e refaz o vídeo. Quando há frase pendente, o relatório traz o comando pronto para copiar e colar na raiz do repositório. Os próximos `rodar` mantêm essa escolha, inclusive em um pedido novo do mesmo roteiro.

| Código de saída | Significado |
|---|---|
| 0 | Tudo pronto |
| 1 | Algum pedido inválido ou com falha (os outros foram feitos) |
| 2 | Comando errado, pasta sem pedidos ou ffmpeg ausente |
| 3 | Tudo gerado, mas há vídeo `-REVISAR` |
| 4 | Já há um comando em andamento na pasta |
| 130 | Interrompido; rode de novo para continuar |

## Mais de um pedido do mesmo roteiro

Editar o roteiro no aplicativo gera um pedido novo, e o navegador pode salvá-lo ao lado do antigo como `pedido-12 (1).json`. Entre pedidos válidos do mesmo roteiro, só a data de aprovação decide; o nome e a data do arquivo não contam.

- **Datas diferentes:** só o mais novo é produzido. O outro aparece no resumo como `SUBSTITUÍDO`, com o nome do mais novo, não muda o código de saída e não aceita `refazer`. Se ele já tinha um vídeo em `saida/`, o vídeo não é apagado, e o resumo avisa que está desatualizado.
- **Datas iguais, ou algum sem data:** a ferramenta não escolhe. Todos são produzidos, com aviso no relatório e no resumo de cada um. Retire da pasta o que não vale; o aviso some no próximo `rodar`, sem refazer o vídeo.

```text
pedido-12.json
    SUBSTITUÍDO: há um pedido mais novo deste roteiro: pedido-12 (1).json · o vídeo pedido-12-8c916892.mp4, que está na pasta, ficou desatualizado
pedido-12 (1).json
    PRONTO: pedido-12-61cc0e13.mp4
```

Com três ou mais pedidos, um é substituído se houver outro com data mais nova e nenhum estiver sem data. Se os mais novos empatarem entre si, eles são produzidos com aviso.

## O que aparece na pasta

- `saida/pedido-<id>-<código>.mp4`, com `-REVISAR` no fim se alguma frase ficou pendente. O código vem do pedido: uma nova versão do roteiro não apaga o vídeo anterior.
- `saida/pedido-<id>-<código>-relatorio.txt` e `.json` ([exemplo em texto](exemplo-relatorio.txt), [exemplo em JSON](exemplo-relatorio.json)).
- `saida/pedido-<id>-<código>-cenas.jpg`: a folha de cenas, com um quadro numerado de cada cena, para você conferir as imagens. Só com a montagem real.
- `saida/resumo.txt` e `.json`: a situação de cada arquivo da fila, atualizada a cada pedido.
- `trabalho/`: itens prontos, escolhas do `refazer` e registros. Para liberar espaço, apague só `trabalho/itens/`, com a fila parada; tudo será gerado de novo. `trabalho/escolhas/` guarda o que você pediu para refazer.

As duas pastas criam o próprio `.gitignore`.

## Como funciona

- **Processos separados.** Narração, conferência, imagens e montagem rodam cada uma em outro processo, com tempo máximo. Se um cair, há uma segunda chance só para o que faltou. Se faltar memória no computador, o Linux é orientado a encerrar a etapa, e não a fila.
- **Nada pela metade.** Todo arquivo é escrito em `trabalho/tmp` e só então muda de nome. O MP4 passa pelo `ffprobe` antes e é o último a aparecer: quando ele está em `saida/`, a folha de cenas e o relatório também estão.
- **Reaproveitamento.** Cada frase e imagem é identificada pelo texto, pelas configurações, pela versão do gerador e pela versão pedida com `refazer`. Antes de reaproveitar, o SHA-256 é conferido.
- **Trava.** É do sistema operacional e some quando os processos acabam, mesmo encerrados à força.
- **Um modelo por vez.** Uma etapa só começa depois que os processos da anterior terminaram: voz e imagem nunca ficam juntas na memória.
- **Dois processos ao mesmo tempo.** Na voz e na conferência reais, se houver memória, dois processos dividem as frases. Se um cair, o outro termina o dele, e a segunda chance vai com um só.
- **Conferência da fala.** Uma tentativa para todas as frases; as reprovadas ganham mais uma e, se preciso, as duas últimas juntas. Se nenhuma das quatro passar, vale a de melhor nota e o vídeo sai com `-REVISAR`.

## Divisão em frases

Uma frase termina em `.`, `!`, `?` ou `…` (um ou mais, com aspas ou parênteses que fecham) seguido de espaço, ou em linha em branco. Não termina quando:

- a próxima letra é minúscula (“E então... nada.”, “Por quê? — perguntou ela.”);
- o ponto é de abreviação (“Dr. Silva”, “pág. 12”, “586 a.C. Jerusalém”) ou de inicial (“J. R.”);
- o ponto segue só o número de um item (“1. O sal.”).

Sem espaço depois do sinal não há divisão: “2,5”, “3.000” e “Jonas 1:17” ficam inteiros. Na dúvida, a regra junta em vez de cortar. O tempo é proporcional ao tamanho do texto.

## Como a voz lê números e siglas

Só o que vai para a voz é escrito por extenso. Legenda e relatório ficam com o texto original.

| No texto | A voz diz |
|---|---|
| 45 a 60% | quarenta e cinco a sessenta por cento |
| 21 pessoas · 21 cães | vinte e uma pessoas · vinte e um cães |
| 2,5 · 3.000 · 2017 | dois vírgula cinco · três mil · dois mil e dezessete |
| Jonas 1:17 · às 1:17 | Jonas um, dezessete · às uma e dezessete |
| R$ 2,5 milhões · 37 °C · século XIX | dois vírgula cinco milhões de reais · trinta e sete graus Celsius · século dezenove |

O que não tem leitura certa vira aviso no `validar` e no relatório, com o que a voz disse: sigla desconhecida (“NOAA”), “1:17” sem livro nem “às”, símbolo solto, número cujo gênero não dá para saber. A lista de siglas e palavras conhecidas está em [`leitura.py`](leitura.py).

## Conferência da fala

Dois ouvintes, sem internet: o Whisper escreve as palavras que ouviu, sem nunca receber o roteiro; o wav2vec2 diz se o som combina mais com o roteiro ou com uma troca pequena. A frase só passa se os dois concordarem. As regras, os conjuntos de teste e os resultados estão em [`docs/CONFERENCIA.md`](../docs/CONFERENCIA.md).

O relatório em JSON guarda, para cada frase, todas as tentativas com o motivo da reprovação, e o início e o fim de cada palavra do texto original, que as legendas usam.

## Imagens

Uma por cena com prompt, na vertical (768x1344), pelo RealVisXL V4.0 Lightning em 8 passos, sem internet. Com 4, a pele e os tecidos saem com grão e manchas.

- **Prompt comprido.** O gerador lê 75 pedaços de palavra por vez, umas 50 palavras em inglês. O que passa disso é lido em mais de uma parte, sem cortar nada, e o relatório avisa: o que vem depois costuma aparecer menos.
- **Imagem vazia.** Se sair de uma cor só, é feita outra. Se a segunda também sair assim, o pedido falha com a explicação.
- **O conteúdo quem confere é você**, na folha de cenas. O programa não sabe se a imagem combina com a narração. Para gerar outra, use `refazer --cena N`.

### Diretor e revisor

O prompt do roteiro sozinho dá uma imagem só, com os defeitos que vierem. Para um vídeo de publicar, dois agentes do Claude Code, em [`.claude/agents/`](../.claude/agents), cuidam das imagens:

- **`diretor-visual`** escreve ideias diferentes para cada cena, gera várias opções, amplia cada uma e escolhe. Não pede mãos, multidões nem aparelhos, que o gerador erra.
- **`revisor-visual`** não participou da escolha e só tem um poder: vetar. Olha cada imagem ampliada e, depois, o MP4.

Eles usam `producao/direcao.py`:

```
python -m producao.direcao rascunhos plano.json           # 4 passos: só para escolher a composição
python -m producao.direcao final plano.json               # 8 passos, com ampliação e prévia com o texto
python -m producao.direcao aplicar plano.json pedido.json # a fila passa a usar as escolhas
```

O pedido aprovado não é alterado: a troca de prompt fica em `trabalho/escolhas/` e aparece nos avisos do relatório. **A aprovação final continua sendo sua.**

## Montagem

Vídeo de 1080x1920, 30 quadros por segundo, no estilo aprovado no vídeo 2.

- **Título** amarelo, de 92 a 60 px, em até 2 linhas; **detalhe** branco, de 40 a 34 px, em até 2 linhas. O título é a primeira linha do texto na tela; o resto é o detalhe.
- **Legenda** branca, com até 4 palavras por vez, no tempo de cada palavra e com o texto original do roteiro (“45 a 60%”).
- **“Cena ilustrativa criada por IA”** em toda cena com imagem. Nada no pedido desliga.
- **Posição**, a do vídeo 2: primeira linha do título centrada em y=300, com a segunda e o detalhe logo abaixo; legenda em y=1360; aviso de IA em y=1440. À direita ficam 192 px livres para os botões do Shorts, e o mesmo à esquerda, para o texto ficar no centro.
- **Cena sem prompt** vira um cartão escuro com o texto no meio.
- **O que não dá para mostrar é avisado.** Emoji sai do texto. Título ou detalhe que não cabe nem no menor tamanho não aparece no vídeo; o relatório diz qual é, para você encurtar.
- **Som.** Silêncio das pontas aparado, mesma força em cada frase, pausa de 0,45 s (0,35 s depois de pergunta), volume final de −14 LUFS e pico até −1,5 dB.
- **O texto é desenhado como imagem.** Nada do pedido entra em filtro ou comando do ffmpeg.

Mudou só a montagem? Aumente `VERSAO` em [`geradores/montagem.py`](geradores/montagem.py): os vídeos são montados de novo com a mesma voz e as mesmas imagens.

## Tempo e memória

Medido com o pedido do vídeo 3 (13 frases, 48 s de narração), numa máquina da nuvem com 4 núcleos, 16 GB e sem placa de vídeo:

| | Tempo | Memória no pico |
|---|---|---|
| Narração: 13 frases e mais 10 tentativas | 6 min 58 s | 6,6 GB |
| Conferência das 23 | 2 min 42 s | 6,8 GB |
| 7 imagens, processador sem cálculo em 16 bits | 17 min 47 s | 10,4 GB |
| Montagem | 1 min 18 s | 0,1 GB na etapa principal |
| **Vídeo do zero, somando as etapas** | **uns 29 min** | |

As imagens dependem do processador que a nuvem entregar. Com cálculo em 16 bits (`amx_bf16` ou `avx512_bf16` em `/proc/cpuinfo`), cada uma levou 41 s em 4 passos; sem ele, uns 2 min 30 s. Os tempos acima também são em 4 passos; com os 8 atuais, cada imagem demora cerca do dobro, e a escolha do diretor (rascunhos e revisão) é tempo à parte. O vídeo inteiro ainda não foi medido assim. Na primeira vez depois que a nuvem religa a máquina, some uns 5 min para ler o modelo do disco. O programa percebe qual é o caso e usa o cálculo mais rápido para a máquina.

O tempo depende de quantas frases são reprovadas. O que limita a voz é a velocidade da memória da máquina; mais processos não ajudam. Não rode outra coisa pesada junto: com um só núcleo ocupado por outro programa, a voz ficou várias vezes mais lenta.

## Limites conhecidos

- A conferência barra erros demais, de propósito: conforme o texto, de 10% a 30% das frases certas ganham outra tentativa.
- Artigo ou preposição que a voz engole pode passar, se os dois ouvintes acharem que ouviram (“levou o chapéu”).
- O texto na tela tem lugar fixo e pode cobrir um rosto da imagem. A folha de cenas mostra isso; `refazer --cena N` gera outra.
- O gerador de imagem erra aparelhos, mãos e o número de pessoas. Confira cada cena.
- Nomes estrangeiros são lidos como em português e reprovados com mais frequência (“Duke”).
- `rodar` e `refazer` só funcionam no Linux.
- Pedidos colocados na pasta durante a execução entram no próximo `rodar`.
- `trabalho/` só cresce; não há limpeza automática.
- Não há como voltar a uma versão anterior depois de `refazer`.
- A escolha do `refazer` vale para o roteiro: se dois pedidos dele, sem desempate pela data, tiverem a mesma frase, os dois usam a versão nova.
- O aviso de vídeo desatualizado depende de o pedido antigo continuar na pasta. Se ele for apagado ou trocado pelo novo com o mesmo nome, o vídeo antigo fica em `saida/` sem aviso; o código no nome é outro.
- O comando do relatório usa o lugar da pasta na última execução. Se mudar a pasta de lugar, rode de novo para atualizá-lo.
- Se o MP4 for retirado de `saida/`, o próximo `rodar` monta o vídeo outra vez. Retire também o pedido da pasta.
- Duas frases podem ficar juntas quando a primeira termina em abreviação ou letra maiúscula isolada (“Foi em 586 a.C. Depois…”).

## Testes

```bash
python -m pytest producao/tests -n auto
```

Sem o `pytest-xdist`, retire `-n auto`: os testes são os mesmos, só que em sequência.

`python -m pytest`, sem caminho, continua rodando só os testes do aplicativo.

Os testes que usam os modelos ficam à parte, em `producao/tests_modelos`, e não entram nos comandos acima. Pedem o ambiente do gerador real, com o `pytest` instalado nele:

```bash
.venv-producao/bin/python -m pytest producao/tests_modelos
```

`producao/tests_modelos/medir.py` repete a medição da conferência com as mesmas frases e sementes.

## Licenças

A fila usa só a biblioteca padrão do Python (PSF). Programas, modelos e bibliotecas externos não são distribuídos aqui; do que está no Git, só vêm de fora a [voz de referência](vozes/LEIA.md) (CC0) e a [fonte Inter](fontes/LEIA.md) (OFL 1.1).

| Programa | Uso | Licença |
|---|---|---|
| ffmpeg e ffprobe | Montar e conferir o MP4 | LGPL 2.1+; os pacotes do Ubuntu e do Debian são compilados como GPL |
| x264 (dentro do ffmpeg) | Codificar o vídeo | GPL 2+ |
| Pillow | Montagem | MIT-CMU |
| pytest e pytest-xdist (com execnet) | Só nos testes | MIT |

Modelos e bibliotecas do gerador real, em versão fixa:

| O quê | Uso | Licença |
|---|---|---|
| Chatterbox Multilingual (modelo e código) | Voz | MIT |
| resemble-perth | Marca d'água do áudio, mantida | MIT |
| s3tokenizer | Voz | Apache 2.0 |
| Whisper large-v3-turbo (OpenAI), convertido para CTranslate2 | Conferência: palavras | MIT |
| wav2vec2 XLSR-53 em português | Conferência: som | Apache 2.0 |
| RealVisXL V4.0 Lightning | Imagens | CreativeML Open RAIL++-M |
| faster-whisper, ctranslate2 | Rodar o Whisper | MIT |
| torch, torchaudio | Rodar os modelos | BSD |
| transformers, diffusers, tokenizers, safetensors, huggingface-hub | Rodar os modelos | Apache 2.0 |
| soxr | Conversão de áudio | LGPL 2.1+ |
| certifi, tqdm | Apoio | MPL 2.0 (tqdm, também MIT) |
| av | Vem com o faster-whisper; traz ffmpeg (LGPL 3) e as bibliotecas x264 e x265 (GPL 2+) | BSD |
| As outras de `requisitos-real.txt` | Apoio | MIT, BSD, ISC, Apache 2.0, PSF e equivalentes |

O pykakasi (GPL 3), que o Chatterbox pede para japonês, não é instalado nem usado.
