# Pedido de produção — contrato, versão 1

Arquivo que o aplicativo entrega à ferramenta de vídeo. Exemplo: [`exemplo_pedido.json`](exemplo_pedido.json).

Hoje quem lê é [`cartoon/pedido.py`](../cartoon/pedido.py), que usa o título e a narração. O texto na tela e o prompt de imagem continuam no arquivo, mas os Shorts em cartoon não os usam.

## Como é gerado

- Na tela do roteiro, botão **Baixar pedido de produção** (`GET /scripts/<id>/pedido.json`), com login.
- Só com o roteiro **aprovado e sem bloqueios** de aprovação (fonte, afirmações verificadas, cenas preenchidas, título). Os dois são conferidos na mesma leitura do banco que gera o arquivo. Uma afirmação incluída depois da aprovação bloqueia o pedido até ser verificada.
- Nada é gravado pelo download. O nome é sempre `pedido-<id>.json`.

## Formato

JSON em UTF-8, sem BOM. Todos os campos são obrigatórios e não há outros.

| Campo | Tipo | Conteúdo |
|---|---|---|
| `tipo` | texto | Sempre `dml-pedido-producao` |
| `versao` | inteiro | `1` |
| `roteiro.id` | inteiro | Número do roteiro no aplicativo |
| `roteiro.titulo` | texto | Título principal, só para identificação |
| `roteiro.aprovado_em` | texto ou `null` | Data da aprovação em UTC, `AAAA-MM-DDTHH:MM:SSZ`; `null` se não houver registro |
| `cenas[].ordem` | inteiro | 1, 2, 3… sem saltos |
| `cenas[].narracao` | texto | Texto falado |
| `cenas[].texto_na_tela` | texto | 1ª linha: título; demais: detalhe. Pode ser vazio |
| `cenas[].prompt_imagem` | texto | Em inglês. Vazio: a cena vira um cartão com texto |
| `integridade` | texto | `sha256:` + 64 dígitos hexadecimais minúsculos |

As quebras de linha são sempre `\n`. Fora isso, os textos vão exatamente como foram aprovados.

**Não entram:** quem aprovou, notas, fontes, afirmações, comentários, caminhos e configurações.

## Código de integridade

1. Retire o campo `integridade`.
2. Escreva o restante como JSON compacto: chaves em ordem alfabética em todos os níveis (as listas mantêm a ordem), sem espaços entre os elementos, acentos e emoji sem escape.
3. Codifique em UTF-8, calcule o SHA-256 e coloque `sha256:` na frente.

```python
import hashlib
import json


def integridade(pedido: dict) -> str:
    conteudo = {k: v for k, v in pedido.items() if k != "integridade"}
    texto = json.dumps(conteudo, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(texto.encode("utf-8")).hexdigest()
```

Espaços e recuo do arquivo não mudam o código. Ele detecta alteração acidental ou arquivo incompleto; **não prova que o roteiro foi aprovado**, porque qualquer pessoa pode recalculá-lo.

## Limites recomendados

Passar deles gera aviso na prévia do pacote e na tela do roteiro, nunca recusa nem corte. Por isso, quem lê o pedido deve aceitar textos maiores.

- Título na tela: 30 caracteres. Detalhe: 60. Duas linhas, sem emoji.
- Prompt de imagem: 45 palavras, em inglês, assunto principal primeiro, uma única cena simples; sem tela dividida, "no …", "9:16", texto na imagem ou cor como estilo.

Os avisos sobre o conteúdo do prompt procuram expressões comuns: podem deixar passar um caso ou avisar à toa.

## O que a ferramenta recusa

Arquivo que não é um pedido da versão 1, integridade divergente, pedido sem cenas e narração sem nenhuma letra ou número.

## Mudanças de versão

Qualquer campo novo, retirado ou com outro significado aumenta `versao`. Quem lê deve recusar versão que não conhece.
