# Conferência da fala

Como a ferramenta decide se a voz disse o que está no roteiro. As regras estão em [`producao/comparar.py`](../producao/comparar.py).

## Os dois ouvintes

- **Whisper** escreve as palavras que ouviu. Ele nunca recebe o roteiro, nem o texto das outras frases. Mesmo assim, tende a escrever a palavra que faz sentido.
- **wav2vec2** dá, para cada instante do áudio, a chance de cada letra. Com isso, a ferramenta pergunta se o som combina mais com o roteiro ou com uma troca pequena: outra vogal, outra consoante no começo, outro número, uma palavra a menos, uma repetida ou a última cortada.

A frase só passa se os dois concordarem com o roteiro. Na dúvida, reprova: outra tentativa custa menos que um erro publicado.

## Regras

| Regra | Reprova quando |
|---|---|
| Palavras | O texto do Whisper é diferente do roteiro, com números por extenso e grafias da mesma fala igualadas (“pra” e “para”) |
| Troca de letra ou número | O som da frase combina mais com a troca |
| Desempate | Só para alarme falso: se o Whisper ouviu o roteiro e o som da frase ficou só um pouco contra, a palavra é ouvida sozinha, em dois recortes. Passa apenas se os dois combinarem com o roteiro, com folga |
| Palavra sozinha contra | O som da frase preferiu o roteiro por pouco, mas a palavra sozinha, nos dois recortes, combina com a troca, com folga |
| Palavra faltando, repetida ou cortada | O som combina mais com o erro. Vogal igual à vizinha tem tolerância (“renova a água”) |
| Final | Mais de 0,3 s de som depois da última palavra, ou áudio que acaba com a voz ainda alta |

Se as quatro tentativas de uma frase forem reprovadas, vale a de melhor nota, e o vídeo sai com `-REVISAR`.

## Resultados

Todas as frases foram ditas pela mesma voz (Cadu) e configuração usadas nos vídeos. Nas trocas, a voz recebeu o texto errado, e a conferência, o certo. Parte dos defeitos foi feita no próprio áudio: final cortado, palavra retirada, palavra repetida.

As regras foram escolhidas olhando só o conjunto de ajuste e gravadas num commit antes de abrir a medida 1. Nela, três trocas foram barradas só pelo Whisper. Isso motivou a regra “palavra sozinha contra”, também ajustada só no primeiro conjunto e gravada antes da medida 2, com 70 áudios novos. **A medida 2 é a única cega para as regras finais.**

| | Ajuste | Medida 1 | Medida 2 (cega) |
|---|---|---|---|
| Trocas sal/sol barradas | 55 de 55 | 61 de 62 | **50 de 50** |
| Outros pares parecidos (avó/avô, faca/vaca, mão/mãe…) | 9 de 9 | 15 de 15 | |
| Números trocados (109/119, sessenta/setenta…) | 7 de 7 | 11 de 11 | |
| Palavra faltando | 12 de 12 | 16 de 18 | |
| Palavra repetida | 11 de 11 | 16 de 16 | |
| Final cortado | 8 de 8 | 12 de 12 | |
| Frases certas aprovadas | 72 de 83 | 27 de 30 | 15 de 20 |

Os números são das regras finais nos três conjuntos. Com as regras de antes da última mudança, a medida 1 dava o mesmo resultado. Na medida 2, cada troca foi barrada pelos dois ouvintes ao mesmo tempo.

**Desempate.** “E o sal segue viagem”, dita certa, passou 23 de 23 vezes; sem o desempate, passaria 3. Dita “sol”, foi barrada nas 17 vezes. Nenhuma troca passou por causa dele, e por isso ele fica ligado.

## O que passou

- **Uma troca sal/sol, na medida 1.** A voz recebeu “De tarde, o sal esquenta a areia”, e a conferência, que esperava “sol”, aprovou. Os dois ouvintes ouviram “sol” com folga, também na palavra sozinha; a medida da vogal ficou entre as duas, um pouco mais perto de “sal”. Pode ser a voz que disse “sol”, porque a frase pede, ou um erro da conferência. O desempate não participou. A mesma frase, com outra semente, foi barrada na medida 2.
- **Duas palavras pequenas faltando, na medida 1.** “O vento levou [o] chapéu” e “dormiu [no] colo” (corte no áudio). Nos dois casos os ouvintes continuam ouvindo a palavra, que se confunde com a vizinha.

## Limites

- As medidas usam uma voz, uma configuração e frases curtas. Outra voz pede nova medição.
- 50 de 50 não garante erro zero: com esse tamanho de amostra, uma taxa real de até 6% ainda seria possível. Ouça a narração antes de publicar.
- As frases certas reprovadas incluem erros verdadeiros da voz (“bocijou”, som depois do fim), que não foram separados dos alarmes falsos.

## Repetir a medição

As frases, com o texto dito e a semente, estão em [`producao/tests_modelos/frases.json`](../producao/tests_modelos/frases.json).

```bash
.venv-producao/bin/python -m producao.tests_modelos.medir /tmp/medida medida2
```

Mudou uma regra? Ajuste olhando só o conjunto `ajuste` e meça em frases novas. Aumente `VERSAO` em `comparar.py` para que a conferência seja refeita; a narração pronta é mantida.

