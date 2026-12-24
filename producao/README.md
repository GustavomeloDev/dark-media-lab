# Fila de produção de vídeo

Lê os pedidos baixados do aplicativo e gera um MP4 e um relatório para cada um. É um projeto à parte: o aplicativo não depende daqui, e nada daqui depende dele. O único elo é o contrato em [`docs/PEDIDO_PRODUCAO.md`](../docs/PEDIDO_PRODUCAO.md).

> **Nesta entrega o gerador é falso.** Ele usa tons no lugar da voz e cores no lugar das imagens, para testar a fila. Voz e conferência reais vêm na entrega 3; imagens e montagem reais, na 4.

## Instalar (Linux, na sessão da nuvem)

- Python 3.11 ou mais novo, sem pacotes extras.
- `ffmpeg`, com o `ffprobe`.
- Para os testes, `pytest`.

## Usar

Os comandos rodam na raiz do repositório. Coloque os pedidos em `producao/pedidos/`, que fica fora do Git, ou em outra pasta.

```bash
python -m producao validar producao/pedidos
```

```bash
python -m producao rodar producao/pedidos
```

```bash
python -m producao refazer producao/pedidos/pedido-12.json --frase 3
```

- `validar` só confere; não cria nada.
- `rodar` gera o que falta. Pode ser repetido à vontade: o que está pronto e inteiro é reaproveitado.
- `refazer` pede outra versão da frase ou da imagem (`--cena N`) e refaz o vídeo. O número da frase está no relatório. Os próximos `rodar` mantêm essa escolha, inclusive em um pedido novo do mesmo roteiro.

| Código de saída | Significado |
|---|---|
| 0 | Tudo pronto |
| 1 | Algum pedido inválido ou com falha (os outros foram feitos) |
| 2 | Comando errado, pasta sem pedidos ou ffmpeg ausente |
| 3 | Tudo gerado, mas há vídeo `-REVISAR` |
| 4 | Já há um comando em andamento na pasta |
| 130 | Interrompido; rode de novo para continuar |

## O que aparece na pasta

- `saida/pedido-<id>-<código>.mp4`, com `-REVISAR` no fim se alguma frase ficou pendente. O código vem do pedido: uma nova versão do roteiro não apaga o vídeo anterior.
- `saida/pedido-<id>-<código>-relatorio.txt` e `.json` ([exemplo em texto](exemplo-relatorio.txt), [exemplo em JSON](exemplo-relatorio.json)).
- `saida/resumo.txt` e `.json`: a situação de cada arquivo da fila, atualizada a cada pedido.
- `trabalho/`: itens prontos, escolhas do `refazer` e registros. Para liberar espaço, apague só `trabalho/itens/`, com a fila parada; tudo será gerado de novo. `trabalho/escolhas/` guarda o que você pediu para refazer.

As duas pastas criam o próprio `.gitignore`.

## Como funciona

- **Processos separados.** Narração, conferência, imagens e montagem rodam cada uma em outro processo, com tempo máximo. Se um cair, há uma segunda chance só para o que faltou. Se faltar memória no computador, o Linux é orientado a encerrar a etapa, e não a fila.
- **Nada pela metade.** Todo arquivo é escrito em `trabalho/tmp` e só então muda de nome. O MP4 passa pelo `ffprobe` antes e é o último a aparecer: quando ele está em `saida/`, o relatório também está.
- **Reaproveitamento.** Cada frase e imagem é identificada pelo texto, pelas configurações, pela versão do gerador e pela versão pedida com `refazer`. Antes de reaproveitar, o SHA-256 é conferido.
- **Trava.** É do sistema operacional e some quando os processos acabam, mesmo encerrados à força.
- **Conferência da fala.** Uma tentativa para todas as frases e mais três para as reprovadas. Se nenhuma passar, vale a de melhor nota e o vídeo sai com `-REVISAR`.

## Divisão em frases

Uma frase termina em `.`, `!`, `?` ou `…` (um ou mais, com aspas ou parênteses que fecham) seguido de espaço, ou em linha em branco. Não termina quando:

- a próxima letra é minúscula (“E então... nada.”, “Por quê? — perguntou ela.”);
- o ponto é de abreviação (“Dr. Silva”, “pág. 12”, “586 a.C. Jerusalém”) ou de inicial (“J. R.”);
- o ponto segue só o número de um item (“1. O sal.”).

Sem espaço depois do sinal não há divisão: “2,5”, “3.000” e “Jonas 1:17” ficam inteiros. Na dúvida, a regra junta em vez de cortar.

## Limites conhecidos

- `rodar` e `refazer` só funcionam no Linux.
- Pedidos colocados na pasta durante a execução entram no próximo `rodar`.
- `trabalho/` só cresce; não há limpeza automática.
- Não há como voltar a uma versão anterior depois de `refazer`.
- A escolha do `refazer` vale para o roteiro: se houver dois pedidos dele na pasta com a mesma frase, os dois usam a versão nova.
- Se o MP4 for retirado de `saida/`, o próximo `rodar` monta o vídeo outra vez. Retire também o pedido da pasta.
- Duas frases podem ficar juntas quando a primeira termina em abreviação ou letra maiúscula isolada (“Foi em 586 a.C. Depois…”).

## Testes

```bash
python -m pytest producao/tests
```

`python -m pytest`, sem caminho, continua rodando só os testes do aplicativo.

## Licenças

O código usa só a biblioteca padrão do Python (PSF). Programas externos, que não são distribuídos aqui:

| Programa | Uso | Licença |
|---|---|---|
| ffmpeg e ffprobe | Montar e conferir o MP4 | LGPL 2.1+; os pacotes do Ubuntu e do Debian são compilados como GPL |
| x264 (dentro do ffmpeg) | Codificar o vídeo | GPL 2+ |
| pytest | Só nos testes | MIT |
