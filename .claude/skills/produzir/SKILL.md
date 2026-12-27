---
name: produzir
description: Produz os vídeos dos pedidos anexados (pedido-*.json), do texto ao MP4 aprovado pelo revisor-visual. Use quando o usuário anexar um ou mais pedidos e escrever "produzir", ou pedir para continuar, refazer uma cena ou retomar uma produção.
---

# Produzir

O comando `produzir` cuida das etapas, do estado e da ordem. Ele não chama agentes: termina dizendo quem falta. Você chama
o agente, guarda a resposta no arquivo indicado e roda o comando de novo. Fale com o usuário em português, em frases curtas.

## 1. Preparar

1. Copie os pedidos anexados para `producao/pedidos/` sem abrir para editar nem mudar o conteúdo. Essa pasta fica fora do Git.
2. Confira a máquina. Leva 1 segundo se o ambiente já veio pronto, ou cerca de 1 minuto se faltar tudo:

   ```bash
   bash producao/preparar-nuvem.sh
   ```

   Se terminar em `NÃO FICOU PRONTO`, mostre ao usuário os endereços que falharam e pare. Não procure outro caminho para baixar.

## 2. Repetir até acabar

Rode sempre em segundo plano, com o limite padrão da ferramenta. Cada bloco para sozinho antes de 25 minutos:

```bash
/opt/dml/venv/bin/python -m producao produzir producao/pedidos
```

Se o usuário escreveu "produzir mesmo assim", acrescente `--mesmo-assim`. Só com essas palavras dele, ou com o "sim" à pergunta
do código 12. O sim vale para os pedidos daquela previsão.

| Código | O que fazer |
|---|---|
| 10 | Faça os passos marcados `[novo]` e **rode o comando de novo logo em seguida**, sem esperar os agentes: a voz e os outros pedidos andam enquanto eles trabalham |
| 11 | Acabou o bloco. Rode de novo |
| 12 | A máquina é lenta. Mostre a previsão, pergunte e **espere a resposta**. Não rode nada enquanto isso |
| 0 ou 3 | Terminou tudo; com 3, há frase para o usuário ouvir |
| 1 | Terminou, mas há pedido parado, inválido ou com falha. Explique qual e por quê |
| 4 | Já há um bloco em andamento nesta pasta. Espere ele terminar |

Se todos os passos forem `[já avisado]`, falta um agente que está trabalhando: espere ele terminar e rode de novo. Um passo
`[já avisado]` pode trazer uma linha `situação`: é só para você acompanhar, não chame outro agente por causa dela.

## 3. Quem faz cada passo

**diretor-visual**: chame o agente com o "texto para o agente", como está. Ele escreve no `plano.json`. Pode continuar o mesmo
agente entre os passos do mesmo pedido. Há **no máximo um diretor por pedido**: enquanto ele trabalha, o comando não pede outro,
mesmo com o plano pela metade. Quando o agente terminar, por qualquer motivo, rode o comando uma vez com o `--diretor-terminou`
que o passo mostrou. Nunca antes: é isso que libera o próximo. Se ele não resolveu, sai um passo `[novo]` com o motivo; na terceira
vez seguida, o pedido para.

```bash
/opt/dml/venv/bin/python -m producao produzir producao/pedidos --diretor-terminou pedido-12.json:3
```

**revisor-visual**: chame **sempre um agente novo**, separado, com **só** o "texto para o agente". Não acrescente nada: nem o que o
diretor achou, nem o plano, nem vetos anteriores, nem a sua opinião, nem pressa. Salve a resposta dele inteira, sem mudar uma
palavra, no `parecer.md` indicado. Nunca escreva, complete ou corrija um parecer. Se o comando disser que a resposta não valeu,
chame um revisor novo com o texto que ele der.

**sessão, entregar**: envie os arquivos listados assim que o passo aparecer, sem esperar os outros pedidos: o MP4, a cópia leve,
a folha, o relatório e o parecer. Diga que o revisor aprovou e que **a decisão de publicar é do usuário**. Nada é publicado.

**sessão, avisar que parou**: explique em 2 ou 3 frases qual cena, o que o revisor viu e o que foi tentado. Continue com os outros.

## 4. Regras

- Só mostre ao usuário um vídeo com `VÍDEO APROVADO`. Um arquivo com `-NAO-APROVADO` no nome nunca é entregue como pronto.
- Não renomeie MP4, não edite `trabalho/producao/` nem `trabalho/aprovacoes/`, e não use `rodar` para contornar um veto.
- Se o título ou a legenda cobrir o objeto em destaque em 2 rodadas da mesma cena, o comando só aceita ideias novas sem ele. Quem
  registra é o diretor, no `plano.json`; não registre por ele.
- Um veto manda só aquela cena de volta. Depois de 2 vetos na mesma cena, o comando só aceita ideia sem pessoas; no terceiro, o
  pedido para e a fila segue.
- Não rode outra coisa pesada junto: a voz fica várias vezes mais lenta.

## 5. Quando o usuário responde

- **Não gostou de uma cena, ou quer tentar de novo um pedido parado**: a contagem de vetos dela recomeça.

  ```bash
  /opt/dml/venv/bin/python -m producao produzir producao/pedidos --pedido pedido-12.json --recusar 3 --motivo "o que ele disse"
  ```

- **Pedido parado porque o diretor não resolveu**: use `--pedido pedido-12.json`, sem `--recusar`; ele ganha novas tentativas.
- **Quer outra leitura de uma frase**: use o comando `refazer … --frase N` do relatório e depois `produzir`. O MP4 muda, então
  passa de novo pelo revisor.
- **Pedido parado por algo que não é imagem** (som, texto): resolva a causa e use `--pedido pedido-12.json`, sem `--recusar`.
