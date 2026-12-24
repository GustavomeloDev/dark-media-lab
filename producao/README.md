# Fila de produção de vídeo

Lê os pedidos baixados do aplicativo e gera um MP4 e um relatório para cada um. É um projeto à parte: o aplicativo não depende daqui, e nada daqui depende dele. O único elo é o contrato em [`docs/PEDIDO_PRODUCAO.md`](../docs/PEDIDO_PRODUCAO.md).

> **Nesta entrega o gerador é falso.** Ele usa tons no lugar da voz e cores no lugar das imagens, para testar a fila. Voz e conferência reais vêm na entrega 3; imagens e montagem reais, na 4.

## Instalar (Linux, na sessão da nuvem)

- Python 3.11 ou mais novo, sem pacotes extras.
- `ffmpeg`, com o `ffprobe`.
- Para os testes, `pytest` e, para rodá-los em paralelo, `pytest-xdist`.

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

- `validar` só confere; não cria nada.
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

Sem espaço depois do sinal não há divisão: “2,5”, “3.000” e “Jonas 1:17” ficam inteiros. Na dúvida, a regra junta em vez de cortar. O tempo é proporcional ao tamanho do texto.

## Limites conhecidos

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

## Licenças

O código usa só a biblioteca padrão do Python (PSF). Programas externos, que não são distribuídos aqui:

| Programa | Uso | Licença |
|---|---|---|
| ffmpeg e ffprobe | Montar e conferir o MP4 | LGPL 2.1+; os pacotes do Ubuntu e do Debian são compilados como GPL |
| x264 (dentro do ffmpeg) | Codificar o vídeo | GPL 2+ |
| pytest e pytest-xdist (com execnet) | Só nos testes | MIT |
