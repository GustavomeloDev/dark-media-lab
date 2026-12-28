# Testes reais da produção de vídeo

> Registro histórico. A ferramenta destes testes foi retirada em 27/12/2026 e está no Git até o commit `76ae715`. Os vídeos agora são feitos com [`cartoon/`](../cartoon/README.md).

Resultados da entrega 5, com voz, imagens e agentes de verdade, em 26/12/2026. Tudo foi produzido numa só sessão, no ambiente `gu-melo`, e não no `dark-media-lab`. Os números vêm dos relatórios das sessões. O que eles não trazem está como “não informado”, sem estimativa. As somas podem diferir em 1 s das parcelas, por arredondamento.

## Vídeo 3, versão de teste — pedido 3 (bocejo)

**Resultado:** `VÍDEO APROVADO` pelo revisor-visual, com 48,3 s. Os 5 arquivos foram entregues ao usuário. **Não foi publicado:** esta versão serviu só para testar a ferramenta. O vídeo 3 que está no canal é uma versão anterior: <https://youtube.com/shorts/On3N60spRTM>.

**Conteúdo:** nenhuma cena mostra alguém bocejando. Os rascunhos com bocejo pareciam grito ou dor, ou tinham a boca deformada. O vídeo abre com ondas na água, a cena 5 mostra um vulcão e a cena 6, só um cão.

**Condições:** main `7862bcb`; processador com cálculo em 16 bits; ffmpeg já instalado. O ambiente `gu-melo` tem rede irrestrita e o script de preparação de outro projeto, que não usa o `preparar-nuvem.sh`; por isso a máquina não veio pronta. Rodado à mão na sessão, o `preparar-nuvem.sh` levou 31,6 s e terminou em `PRONTO`. O pedido 4 foi produzido na mesma sessão, ao mesmo tempo.

| Etapa | Tempo |
|---|---|
| Narração | 5:00 |
| Conferência da fala | 1:57 |
| Rascunhos | 31:12 |
| Imagens finais | 10:34 |
| Montagem | 0:58 |
| **Soma de máquina** | **49:40** |
| **Do início ao vídeo aprovado** | **1 h 43 min** |

A previsão era de 70 min para os dois pedidos juntos, sem veto. Dos 40 blocos desse teste, 18 avançaram o pedido 3, 18 o pedido 4 e 4 não produziram nada; o maior levou 12 min.

| Cena | Rascunhos | Rodadas | Vetos do revisor |
|---|---|---|---|
| 1 | 11 | 5 | 0 |
| 2 | 8 | 4 | 0 |
| 3 | 2 | 1 | 0 |
| 4 | 6 | 3 | 0 |
| 5 | 13 | 6 | 1: orelha do homem partida em dois pedaços |
| 6 | 14 | 7 | 1: mancha azul no nariz do chimpanzé |
| 7 | 6 | 3 | 0 |
| **Total** | **60** | **29** | **2** |

- O diretor tinha confirmado as duas imagens vetadas. Por conta própria, ele reprovou imagens finais das cenas 1 e 7.
- `--diretor-terminou`: 15 usos, um por trabalho. Em todos, o diretor já tinha gravado o `terminei`.
- Parada por progresso parcial do diretor: nenhuma.
- Pareceres inválidos: nenhum. Foram 4 revisores novos nesse teste, contando o pedido 4.

**Não verificado:** ninguém ouviu o áudio; a fala foi conferida por programa, e o revisor só mediu o som. “Duke” e “bocejos” exigiram 4 tentativas cada. O revisor viu quadros parados, não o vídeo correndo, e não checou os dados científicos.

**Não informado:** número de imagens finais pintadas, tempo só dos agentes e memória usada.

## Pedido 4 (pôr do sol), na mesma sessão

**Resultado:** parou na cena 6 (Marte), sem MP4, depois de 1 h 42 min e 43:22 de máquina.

- **Motivo da parada:** o limite de 5 rodadas de rascunhos sem nenhum aprovado. O gerador põe laranja perto do sol ou deforma o sol; a última imagem final virou um eclipse.
- **Rascunhos:** 58, sendo 30 na cena 6, com 10 rodadas e 1 veto (parecia um deserto da Terra de dia, sem sol nem entardecer). Outro veto na cena 3: o chão alaranjado com crateras parecia Marte, e a narração fala da Terra.
- **`--diretor-terminou`:** 16 usos, um por trabalho. Nenhuma parada por progresso parcial do diretor.

## Vídeo 4 — última versão do pedido

**Resultado:** publicado em <https://youtube.com/shorts/lV4UcOwz86o>, com 38,6 s. Foi produzido na mesma sessão do pedido 3.

| Etapa | Tempo |
|---|---|
| Rascunhos | 42:26 |
| Imagens finais | 11:57 |
| Voz: 1 frase nova e 11 reaproveitadas | 3:12 |
| Conferência da fala | 1:21 |
| Montagem | 1:03 |
| **Soma de máquina, em 17 blocos** | **59:58** |
| **Do início à entrega** | **1 h 12 min** |

A previsão era de 30 a 38 min, sem veto. Dois terços dos rascunhos foram para a cena 6 (Lua), porque o título cobria a Lua; a imagem boa só apareceu na 6ª rodada.

| Cena | Rascunhos | Rodadas | Vetos do revisor |
|---|---|---|---|
| 1 | 4 | 2 | 0 |
| 2 | 2 | 1 | 0 |
| 3 | 2 | 1 | 0 |
| 4 | 2 | 1 | 0 |
| 5 | 2 | 1 | 0 |
| 6 | 36 | 6 | 1 |
| 7 | 6 | 3 | 0 |
| **Total** | **54** | **15** | **1** |

- Imagens finais: 9.
- Revisores: 3, sem nenhum parecer inválido.
- `--diretor-terminou`: 11 usos.

**Não informado:** tipo de processador.

## O que apareceu na execução

- **Reinício do contêiner.** Às 06:11, durante a produção dos pedidos 3 e 4, ele derrubou o bloco 19. A produção retomou de onde estava. Causa desconhecida.
- **Contagem da narração.** O relatório do pedido 4 registra 8 áudios novos, mas pelos blocos foram 14. Os 6 feitos antes do reinício parecem ter ficado fora da conta.
- **Sinal do diretor.** No bloco 2, a ferramenta usou o plano do pedido 3 antes do `--diretor-terminou`, porque o `terminei` já estava gravado. É o comportamento esperado.
- **Aviso no log da voz.** `Could not load Cangjie mapping` apareceu 13 vezes, sem falha registrada.

## Ambiente `dark-media-lab`

Só foi aberto numa sessão de teste, sem produzir vídeo. A preparação automática parou porque o Hugging Face desviou o download para `us.gcp.cdn.hf.co`, que não estava liberado. O script rodado de novo levou 32,5 s. O endereço e `*.cdn.hf.co` já foram acrescentados.

## Pendente

- Primeira produção completa no `dark-media-lab`.
- Confirmar que uma sessão nova abre com os modelos já guardados, sem baixar de novo.
