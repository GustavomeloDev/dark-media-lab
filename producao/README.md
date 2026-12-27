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

`baixar-modelos` e `conferir-rede` são os únicos comandos que usam a internet. O primeiro traz 13 GB por 12 conexões, continua de onde parou se for interrompido e confere o SHA-256 de cada arquivo com a lista fixa em [`modelos.json`](modelos.json). Os modelos ficam em `producao/modelos/`, fora do Git, ou na pasta indicada em `DML_MODELOS`.

### Tudo de uma vez, na nuvem

```bash
bash producao/preparar-nuvem.sh
```

Instala o ffmpeg, as bibliotecas e os modelos em `/opt/dml`, fora do repositório. Do zero, levou de 45 a 55 s (com o ffmpeg já instalado; o download dele, à parte, levou 34 s e corre junto com o resto); repetido, menos de 1 s. Se algo falhar, mostra o endereço que a rede não deixou usar.

### Endereços de rede

```bash
python3 -m producao conferir-rede
```

| Endereço | Para quê | Na lista padrão de pacotes da nuvem? |
|---|---|---|
| `archive.ubuntu.com`, `security.ubuntu.com` | ffmpeg | sim |
| `pypi.org`, `files.pythonhosted.org` | bibliotecas | sim |
| `download.pytorch.org` | índice do PyTorch para processador | **não** |
| `download-r2.pytorch.org` | de onde o arquivo do PyTorch vem, por indicação do índice | **não** |
| `huggingface.co` | modelos: arquivos pequenos e o desvio dos grandes | **não** |
| `us.aws.cdn.hf.co` | modelos: os 9 arquivos grandes, por desvio | **não** |
| `us.gcp.cdn.hf.co` | os mesmos arquivos, quando o Hugging Face desvia para cá | **não** |
| `*.cdn.hf.co` | outros desvios do Hugging Face, que ainda não apareceram | **não** |

O Hugging Face escolhe o desvio, e ele varia. Nos testes de 25 e 26/12/2026 foi sempre `us.aws.cdn.hf.co`; na sessão de teste do ambiente `dark-media-lab` foi `us.gcp.cdn.hf.co`, que não estava liberado, e a preparação parou. Por isso os três ficam na lista. `conferir-rede` segue o desvio de cada arquivo e mostra o nome real do que falhou.

### Criar o ambiente na nuvem

O ambiente `dark-media-lab` já existe. Para refazê-lo, nas configurações de ambientes da nuvem:

1. **Nome e acesso:** `dark-media-lab`, pessoal, só com o repositório `GustavomeloDev/dark-media-lab`.
2. **Rede:** limitada, com a lista padrão de pacotes ligada e mais estes endereços:

   ```text
   download.pytorch.org
   download-r2.pytorch.org
   huggingface.co
   us.aws.cdn.hf.co
   us.gcp.cdn.hf.co
   *.cdn.hf.co
   ```

   O endereço com `*` só pode ser acrescentado nas configurações: quando é o Claude que propõe o ambiente, só entram nomes exatos.
3. **Variáveis, chaves e senhas:** nenhuma.
4. **Script de preparação:**

   ```bash
   if [ -d dark-media-lab ]; then bash dark-media-lab/producao/preparar-nuvem.sh || true; fi
   ```

O `|| true` deixa a sessão abrir mesmo se a preparação falhar, e por isso a falha não aparece sozinha. No começo de cada produção, rode `preparar-nuvem.sh` de novo: ele confere tudo, baixa só o que falta e termina em `PRONTO` ou mostra o endereço barrado.

**Confirmado em 26/12/2026:** uma sessão nova abriu com os 13 GB de modelos já guardados (31 arquivos), o `preparar-nuvem.sh` levou 3,3 s sem baixar nada, e o vídeo 5 foi produzido inteiro neste ambiente ([`docs/TESTES_REAIS.md`](../docs/TESTES_REAIS.md)).

## Produzir um vídeo para publicar

Anexe os pedidos a uma sessão da nuvem e escreva **produzir**. A sessão segue [`.claude/skills/produzir/SKILL.md`](../.claude/skills/produzir/SKILL.md) e só mostra o vídeo com o `VÍDEO APROVADO` do revisor. Por baixo está um comando só, repetido até acabar:

```bash
/opt/dml/venv/bin/python -m producao produzir producao/pedidos
```

1. Voz e conferência, enquanto o diretor escreve 2 ideias por cena.
2. Rascunhos de 4 passos; o diretor escolhe com a imagem ampliada. Só a cena sem candidato bom ganha outra rodada.
   - **Objeto em destaque** (a Lua, o sol): já na primeira rodada, uma ideia pede o objeto entre o título e a legenda, e a outra mostra o assunto sem ele.
   - **Objeto coberto pelo texto.** O diretor registra em `reprovados`, no plano: `{"rascunho": [1, 1], "motivo": "coberto", "objeto": "moon"}`. Em 2 rodadas da mesma cena, só valem ideias novas sem o objeto; o rascunho já visto e não coberto ainda pode ser escolhido. O campo é opcional, e um registro errado é avisado e não conta. Quem reconhece o objeto é a palavra do prompt: “moon” não pega “moonlight”, nem um sinônimo.
3. Imagens finais de 8 passos, conferidas pelo diretor e julgadas pelo revisor. Um veto manda só aquela cena de volta. Depois de 2 vetos, só ideias sem pessoas; no terceiro, o pedido para, com a explicação, e a fila segue.
4. Montagem com **os próprios arquivos aprovados**, conferidos pelo SHA-256.
5. O revisor julga o MP4. Aprovado, ele perde o `-NAO-APROVADO` do nome e ganha uma cópia leve (540x960, com som, menos de 3 MB).

O comando não chama agentes: ele termina dizendo quem falta, em que pasta e com que texto. Há no máximo um diretor por pedido: o plano só é usado quando ele grava `terminei` com o número do trabalho, ou quando a sessão informa com `--diretor-terminou` que o agente acabou. Se ele acabar sem resolver, recebe o motivo de volta (por exemplo, qual ideia foi recusada e por qual palavra); na terceira vez seguida, o pedido para e a fila segue. O revisor recebe uma pasta só com as imagens, a narração e o texto na tela; nada do diretor. O pedido mais adiantado tem prioridade: o primeiro vídeo aprovado não espera o segundo.

- **Blocos.** A nuvem encerra em 30 min um comando em segundo plano. Cada bloco não começa nada depois de 16 min e para aos 24 (`--minutos`); o próximo continua.
- **Processador lento.** Sem cálculo em 16 bits, ele mostra a previsão, não gera nada e espera a resposta. `--mesmo-assim` vale para os pedidos daquela previsão.
- **Recusar uma cena.** `--pedido ARQUIVO --recusar N --motivo "…"`: volta ao diretor, e a contagem de vetos recomeça. Só `--pedido` retoma um pedido parado.
- **Imagem trocada com `refazer --cena`** não vale aqui: a próxima montagem volta à imagem aprovada. Use `--recusar`.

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
| 10 | Só em `produzir`: falta um agente ou a sessão; a saída diz o quê |
| 11 | Só em `produzir`: acabou o tempo do bloco; rode de novo |
| 12 | Só em `produzir`: processador lento; pergunte ao usuário |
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

- `saida/pedido-<id>-<código>.mp4`, com `-REVISAR` no fim se alguma frase ficou pendente e `-NAO-APROVADO` se as imagens são de verdade e o revisor-visual não aprovou exatamente este arquivo. O relatório diz a mesma coisa na primeira linha. O código vem do pedido: uma nova versão do roteiro não apaga o vídeo anterior.
- `saida/pedido-<id>-<código>-relatorio.txt` e `.json` ([exemplo em texto](exemplo-relatorio.txt), [exemplo em JSON](exemplo-relatorio.json)).
- `saida/pedido-<id>-<código>-cenas.jpg`: a folha de cenas, com um quadro numerado de cada cena, para você conferir as imagens. Só com a montagem real.
- `saida/resumo.txt` e `.json`: a situação de cada arquivo da fila, atualizada a cada pedido.
- `saida/…-leve.mp4` e `…-parecer.md`: a cópia para o celular e o parecer do revisor. Só existem para o vídeo aprovado.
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

`produzir` conduz os dois. Para trabalhar uma cena à parte, há `producao/direcao.py`:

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

| | Processador com cálculo em 16 bits | Sem cálculo em 16 bits | Memória no pico |
|---|---|---|---|
| Voz: 13 frases e mais 10 tentativas | 6 min 58 s | igual | 6,6 GB |
| Conferência das 23 | 2 min 42 s | igual | 6,8 GB |
| Rascunhos: 7 cenas × 2 ideias × 1 semente = 14 | 6 a 9 min (27 a 39 s cada) | uns 32 min (cerca de 138 s cada) | 10,1 GB |
| 7 imagens finais, 8 passos | uns 8 min (cerca de 70 s cada) | uns 29 min (cerca de 245 s cada) | 10,4 GB |
| Montagem | 1 min 18 s | igual | 0,1 GB na etapa principal |
| Diretor e revisor | 5 a 10 min (estimativa) | igual | |
| **Previsão, do pedido ao vídeo aprovado, sem veto** | **30 a 38 min** | **77 a 83 min, em pelo menos 4 blocos** | |

Voz, conferência, montagem e o tempo de cada imagem foram medidos; o total é a soma, para 14 rascunhos e nenhum veto. O caso sem 16 bits foi simulado numa máquina que tem esse cálculo, com `DML_SEM_16_BITS=1`: dois blocos de rascunhos levaram 279 e 273 s para 2 imagens cada, e as 2 finais, 491 s. Como a voz sai enquanto o diretor escreve, o total tende a ser um pouco menor.

**Na prática demorou bem mais que a previsão**, porque algumas cenas pediram muitas rodadas de rascunhos:

| | Vídeo 3, versão de teste não publicada | Vídeo 4, publicado |
|---|---|---|
| Do início ao fim | 1 h 43 min, junto com outro pedido | 1 h 12 min |
| Tempo de máquina | 49:40 | 59:58 |
| Rascunhos | 60, em 31:12 | 54, em 42:26 |
| Imagens finais | 10:34 | 11:57 |
| Voz | 5:00 | 3:12 (1 frase nova, 11 reaproveitadas) |
| Conferência da fala | 1:57 | 1:21 |
| Montagem | 0:58 | 1:03 |

Os rascunhos foram de 63% a 71% do tempo de máquina. Os detalhes, por cena, estão em [`docs/TESTES_REAIS.md`](../docs/TESTES_REAIS.md). O vídeo 3 que está no canal é uma versão anterior. O vídeo 5, já no `dark-media-lab`, levou 52 min, com 43:11 de máquina e 24 rascunhos: menos por causa do tema, e não de mudança na ferramenta.

- Cada rodada a mais, por causa de um veto, soma por cena uns 3 min com 16 bits e uns 9 sem, fora os agentes.
- O processador é o que a nuvem entregar; aparece em `/proc/cpuinfo` como `amx_bf16` ou `avx512_bf16`. O programa percebe e usa o cálculo mais rápido.
- Na primeira vez depois que a nuvem religa a máquina, some uns 5 min para ler o modelo do disco.

O tempo depende de quantas frases são reprovadas. O que limita a voz é a velocidade da memória da máquina; mais processos não ajudam. Não rode outra coisa pesada junto: com um só núcleo ocupado por outro programa, a voz ficou várias vezes mais lenta.

## Limites conhecidos

- A conferência barra erros demais, de propósito: conforme o texto, de 10% a 30% das frases certas ganham outra tentativa.
- Artigo ou preposição que a voz engole pode passar, se os dois ouvintes acharem que ouviram (“levou o chapéu”).
- O texto na tela tem lugar fixo e pode cobrir um rosto da imagem. A folha de cenas mostra isso; `refazer --cena N` gera outra.
- O gerador de imagem erra aparelhos, mãos e o número de pessoas. Confira cada cena.
- Um objeto em destaque no céu, como a Lua ou o sol, tende a sair no alto, atrás do título. No vídeo 4, essa cena sozinha usou 36 dos 54 rascunhos.
- Bocejo sai parecendo grito ou dor, ou com a boca deformada. A versão de teste do vídeo 3, sobre bocejo, foi aprovada pelo revisor sem nenhuma cena de alguém bocejando, e não foi publicada.
- Nomes estrangeiros são lidos como em português e reprovados com mais frequência (“Duke”).
- `produzir`, `rodar` e `refazer` só funcionam no Linux.
- A aprovação guardada protege de engano: o programa lê o parecer que a sessão salvou, e não tem como provar quem o escreveu.
- “Sem pessoas” é conferido por uma lista de palavras em inglês. Um prompt que sugere gente com outras palavras passa por ela, e um inocente (“clock face”) é barrado, com aviso; quem decide é o revisor.
- Um plano sem o campo `terminei` vale assim que resolver todas as cenas pedidas. O programa já cria o arquivo com o campo; isso só acontece se o diretor o apagar.
- O revisor vê quadros, e não ouve: som e fala dependem da conferência automática e de você.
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
