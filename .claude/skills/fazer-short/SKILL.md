---
name: fazer-short
description: Produz Shorts desenhados por código, com voz, legendas, trilha e capa, sem gerar imagem por IA. Aceita vários estilos, como cartoon, gráfico com números, papel, quadrinhos, quadro branco, stickman, pixel, neon, mapa, aquarela, massinha e outros. Use quando o usuário pedir um Short ou vídeo de curiosidade, história ou economia, disser um estilo, mandar um link como referência de tema, pedir para refazer um vídeo de `cartoon/videos`, ou anexar um `pedido-*.json` do aplicativo e escrever "produzir".
---

# Fazer um Short

O vídeo é um programa: cada quadro é desenhado por código, e o ffmpeg junta tudo. Fale com o usuário em português, em frases curtas.
Os comandos rodam na raiz do repositório. Detalhes das pastas: [`cartoon/README.md`](../../../cartoon/README.md).

## 1. Preparar

```bash
bash cartoon/preparar.sh
```

Precisa terminar em `PRONTO`. Se a rede barrar um endereço, mostre qual foi e pare.

## 2. Estilo

O estilo é o que o usuário disser. Se ele não disser, use o do canal, e avise qual escolheu:

- **Curiosidades e histórias** (canal Sabia dessa?): `cartoon`.
- **Economizar dinheiro** (canal de economia): `grafico`.

| Estilo | De onde partir |
|---|---|
| `cartoon` | Um dos 7 vídeos prontos, o mais parecido com o tema |
| `grafico` | `videos/tomada` e as formas de `grafico/motor.py` |
| `papel` | `videos/torre-papel`, uma abertura de 6 segundos |
| `quadrinhos` | `videos/torre-quadrinhos`, uma abertura de 6 segundos |
| Qualquer outro | O prompt em `estilos/PROMPTS.md` e o exemplo em `estilos/sNN.h` |

A lista completa, com o número de cada um, está em [`cartoon/estilos/README.md`](../../../cartoon/estilos/README.md). Para mostrar um estilo antes de decidir:

```bash
bash cartoon/estilo.sh 08 quadros 6 12 21
```

Os exemplos numerados contam sempre a história de um avião de papel. Servem para copiar o **visual**, e não a história. No primeiro Short de um estilo desses, os personagens e cenários ainda precisam ser desenhados: avise que leva mais tempo do que no cartoon e mostre a folha de quadros antes de gerar o vídeo.

## 3. Tema e fatos

- Se o usuário mandou um link, use só o **tema**. Roteiro, piadas, desenhos e narração são próprios.
- Confira cada fato em fonte antes de escrever. O que for lenda ou estimativa aparece como tal no texto ("talvez", "como costuma ser contada").
- Escolha um gancho que caiba em uma frase absurda e verdadeira, dita nos 2 primeiros segundos.

## 4. Roteiro e voz primeiro

```bash
bash cartoon/novo.sh NOME BASE
```

Escolha como base um vídeo pronto do mesmo estilo; num estilo novo, use `polvo`. Troque o campo `estilo` e escreva `video.json`: de 6 a 9 falas curtas, 30 a 40 segundos no total.

- `fala`: como se pronuncia ("Lústig", "mil novecentos e seis").
- `legenda`: como se escreve, em pedaços curtos separados por `|`. No cartoon, palavra em MAIÚSCULAS sai em amarelo; o resto, em branco.
- `pausa`: de 0,25 a 0,55 segundo.

Se veio um `pedido-*.json`, o roteiro já está aprovado: use `python3 cartoon/pedido.py ARQUIVO NOME` no lugar de escrever, e não mude o sentido das falas. Ajuste só a pronúncia e a divisão das legendas.

```bash
bash cartoon/fazer.sh NOME voz
```

A saída mostra em que segundo cada fala começa. São esses tempos que definem os cortes das cenas. Ajuste `duracao` para o fim da voz mais 1 a 2 segundos.

## 5. Cenas

Reescreva `filme.cpp`: uma função por cena, a lista `CENAS` com o segundo em que cada uma começa e `FIM` igual a `duracao`.
Reaproveite as peças de `cartoon/nucleo/`. Personagem ou cenário novo que sirva a outros vídeos vai para um `.h` ali.

- **Gráfico:** `filme.py` tem `quadro(t)`, que devolve a imagem de cada instante, e `EVENTOS`, os efeitos sonoros. Um número grande por cena, uma informação por vez e a fonte sempre na tela, com `fonte()`. Não tem `filme.cpp` nem `som.py`.
- **Estilo novo:** leia o prompt do estilo e o `sNN.h` dele. Formas, linhas, cores, luz, textura e movimento vêm dali; o "secret ingredient" é o que dá a cara do estilo, então não pule. Escreva para 1080x1920.
- Não mude o desenho de uma peça que já existe: os vídeos prontos usam a mesma. Crie outra ou acrescente uma opção com o valor antigo como padrão.
- Troque de cena a cada 2 a 5 segundos, com algo se mexendo sempre.
- Mude cenário, abertura, música e final de um vídeo para o outro, para não parecerem feitos em série.

## 6. Conferir barato

```bash
bash cartoon/fazer.sh NOME quadros 0.4 2.6 5 8 11 14 17 20
```

Veja a folha com atenção: texto cortado na borda, objeto atrás de outro, braço ou mão fora do lugar, legenda sobre o desenho.
Corrija e repita até estar limpo. **Só então** faça o vídeo inteiro.

## 7. Som e capa

- `som.py`: `D` é a duração, `CENAS` são os cortes, e cada linha `por(fx, segundo, efeito(), volume)` põe um efeito. Troque a música e os horários.
- `capa.cpp`: rosto grande com expressão, um objeto absurdo e até quatro palavras. Confira em tamanho de miniatura.

## 8. Vídeo final

```bash
bash cartoon/fazer.sh NOME
```

Olhe `folha.png` e compare o que foi escrito com o que a transcrição ouviu. Se uma palavra só falha depois da mixagem, abaixe a música ou o efeito naquele trecho.

## 9. Entregar

Envie o vídeo e a capa, com título, descrição, comentário para fixar e a tabela de fatos com as fontes. Diga sempre:

- que você **não consegue ouvir** o som, e quais trechos a transcrição errou;
- o que é piada ou invenção, e o que é fato;
- que a aprovação e a publicação são dele.

Nunca publique, faça commit, push ou PR sem o usuário pedir.
