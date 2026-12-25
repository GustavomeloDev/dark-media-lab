"""Ferramenta do agente diretor-visual: várias opções por cena, zoom para reprovar defeitos e a versão final.

    python -m producao.direcao rascunhos <plano.json> [--cena N ...] [--sementes 1,2]   (padrão: uma)
    python -m producao.direcao final     <plano.json> [--cena N ...]
    python -m producao.direcao zoom      <imagem.png> [...]
    python -m producao.direcao aplicar   <plano.json> <pedido.json>

O plano fica numa pasta só dele, e tudo é gravado ao lado: rascunhos/, finais/ e folhas. Formato:
    {"cenas": {"1": {"prompts": ["...", "..."], "tela": "Título\\nDetalhe", "sementes": [1], "escolha": [2, 1]}}}
`prompts` são ideias diferentes para a cena, cada uma pintada uma vez; `sementes` com mais números é só para a cena em
que nenhuma serviu. `escolha` é [prompt, semente] do rascunho aprovado. A mesma semente dá a
mesma composição em 4 e em 8 passos: o rascunho custa metade do tempo, e o final sai sem o grão dos 4 passos.
`produzir` faz tudo isto sozinho, a partir do mesmo plano; estes comandos servem para trabalhar uma cena à parte.
`aplicar` faz a fila usar essas escolhas no próximo `rodar`; o pedido aprovado não muda, e o relatório avisa."""
import argparse
import json
import os
import sys
from pathlib import Path

from producao import midia, modelos
from producao.arquivos import ErroProducao
from producao.geradores import imagens, montagem
from producao.pedido import PedidoInvalido

RASCUNHO, FINAL = 4, 8  # passos


def ler_plano(caminho: Path) -> dict[int, dict]:
    cenas = {int(n): c for n, c in json.loads(caminho.read_text(encoding="utf-8"))["cenas"].items()}
    for n, c in cenas.items():
        if not c.get("prompts") or not all(isinstance(p, str) and p.strip() for p in c["prompts"]):
            raise ValueError(f"cena {n}: faltam prompts")
        if (e := c.get("escolha")) and not (len(e) == 2 and 1 <= e[0] <= len(c["prompts"])):
            raise ValueError(f"cena {n}: a escolha deve ser [número do prompt, semente]")
    return dict(sorted(cenas.items()))


def pintar(tarefas: list[tuple[str, int, int, Path]]) -> None:
    """[(prompt, semente, passos, destino)]. O que já existe não é refeito."""
    if not (faltam := [t for t in tarefas if not t[3].exists()]):
        return
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TQDM_DISABLE="1")
    pintor = imagens.Pintor(modelos.pasta_padrao() / "realvis")
    for i, (prompt, semente, passos, destino) in enumerate(faltam, 1):
        imagens.PASSOS = passos
        dados = imagens.png(pintor.pintar, prompt, semente)
        midia.conferir_png(dados)
        destino.parent.mkdir(parents=True, exist_ok=True)
        provisorio = destino.with_suffix(".tmp")
        provisorio.write_bytes(dados)
        provisorio.replace(destino)
        print(f"[{i}/{len(faltam)}] {destino.name}", flush=True)


def como_no_video(imagem: Path, tela: str, legenda: str = "legenda aqui"):
    """O quadro com menos e com mais zoom, lado a lado e com o texto. O zoom empurra os olhos para baixo do título:
    um quadro só já escondeu esse defeito."""
    from PIL import Image
    dura = 20 * montagem.FPS  # longa o bastante para chegar ao zoom máximo
    quadros = montagem.Quadros([{"imagem": str(imagem), "tela": tela}], [0, dura], [[legenda, 0, dura]])
    par = Image.new("RGB", (2 * montagem.L, montagem.A))
    for i, k in enumerate((0, dura - 1)):
        par.paste(quadros.quadro(k), (i * montagem.L, 0))
    return par


def folha(itens: list[tuple[str, Path]], tela: str, destino: Path) -> None:
    """Opções de uma cena lado a lado, já com o texto. Serve para a composição; defeito só se vê no zoom."""
    from PIL import Image, ImageDraw
    colunas = min(4, len(itens))
    fundo = Image.new("RGB", (colunas * 460, -(-len(itens) // colunas) * 850), "white")
    for i, (rotulo, caminho) in enumerate(itens):
        x, y = i % colunas * 460, i // colunas * 850
        com_mais_zoom = como_no_video(caminho, tela).crop((montagem.L, 0, 2 * montagem.L, montagem.A))
        fundo.paste(com_mais_zoom.resize((450, 800)), (x, y + 45))
        ImageDraw.Draw(fundo).text((x + 4, y + 22), rotulo, font=montagem.fonte(montagem.MEDIA, 26), anchor="lm", fill="black")
    fundo.save(destino, quality=90)


def zoom(imagem: Path, destino: Path) -> None:
    """A imagem sem texto, em seis pedaços ampliados que se sobrepõem um pouco, para procurar defeitos."""
    from PIL import Image
    with Image.open(imagem) as im:
        im = im.convert("RGB")
        w, h = im.size
        lado_x, lado_y = round(w * 0.56), round(h * 0.38)
        fundo = Image.new("RGB", (3 * 660, 2 * 780), "white")
        for i in range(6):
            x, y = (i // 3) * (w - lado_x), round((i % 3) * (h - lado_y) / 2)
            fundo.paste(im.crop((x, y, x + lado_x, y + lado_y)).resize((650, 770), Image.Resampling.LANCZOS),
                        (i % 3 * 660, i // 3 * 780))
        fundo.save(destino, quality=92)


def aplicar(cenas: dict[int, dict], pedido: Path) -> None:
    from producao import fila
    from producao.arquivos import Pasta
    from producao.pedido import ler_pedido
    lido, pasta = ler_pedido(pedido), Pasta(pedido.parent)
    itens = {i.cena + 1: i for i in fila.Escolhas(pasta, lido.id).itens("imagem", fila.imagens_do_pedido(lido))}
    if fora := [n for n in cenas if n not in itens]:
        raise ValueError(f"o pedido não tem imagem nas cenas {fora}")
    pasta.preparar()
    pasta.travar()
    try:
        # A versão volta a ser a do diretor, mesmo que a cena já tenha sido refeita antes.
        escolhas = fila.Escolhas(pasta, lido.id)
        for n in cenas:
            escolhas.versoes["imagem"].pop(itens[n].marca, None)
        pasta.gravar_registro(escolhas.caminho, escolhas.versoes)
        fila.Direcao(pasta, lido.id).gravar({itens[n].marca: {"prompt": c["prompts"][c["escolha"][0] - 1].strip(),
                                                              "semente": c["escolha"][1]} for n, c in cenas.items()})
    finally:
        pasta.destravar()


def main(argv: list[str] | None = None) -> int:
    for saida in (sys.stdout, sys.stderr):
        saida.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="python -m producao.direcao", description="Várias opções de imagem por cena.")
    sub = p.add_subparsers(dest="comando", required=True)
    for nome in ("rascunhos", "final"):
        c = sub.add_parser(nome)
        c.add_argument("plano", type=Path)
        c.add_argument("--cena", type=int, action="append")
        if nome == "rascunhos":
            c.add_argument("--sementes", type=lambda t: [int(x) for x in t.split(",")],
                           help="padrão: as do plano, ou só a 1")
    sub.add_parser("zoom").add_argument("imagens", nargs="+", type=Path)
    c = sub.add_parser("aplicar")
    c.add_argument("plano", type=Path)
    c.add_argument("pedido", type=Path)
    a = p.parse_args(argv)
    if a.comando == "zoom":
        for i in a.imagens:
            zoom(i, i.with_name(f"{i.stem}-zoom.jpg"))
        return 0
    try:
        cenas = {n: c for n, c in ler_plano(a.plano).items() if not getattr(a, "cena", None) or n in a.cena}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print(f"Plano inválido: {e}", file=sys.stderr)
        return 2
    raiz = a.plano.resolve().parent
    if a.comando == "rascunhos":
        feitos = {n: [(f"cena {n} · prompt {k} · semente {s}", raiz / "rascunhos" / f"cena{n}-p{k}-s{s}.png", q, s)
                      for k, q in enumerate(c["prompts"], 1) for s in a.sementes or c.get("sementes") or [1]] for n, c in cenas.items()}
        pintar([(q, s, RASCUNHO, d) for itens in feitos.values() for _, d, q, s in itens])
        for n, itens in feitos.items():
            folha([(r, d) for r, d, *_ in itens], cenas[n].get("tela", ""), raiz / f"rascunhos-cena{n}.jpg")
        return 0
    if faltam := [n for n, c in cenas.items() if not c.get("escolha")]:
        print(f"Falta a escolha das cenas {faltam}", file=sys.stderr)
        return 2
    if a.comando == "aplicar":
        try:
            aplicar(cenas, a.pedido)
        except (ErroProducao, PedidoInvalido, ValueError, OSError) as e:
            print(f"Não foi possível: {e}", file=sys.stderr)
            return 1
        print(f"{len(cenas)} cena(s) aplicadas. O próximo `rodar --gerador real` usa estas imagens.")
        return 0
    destinos = {n: raiz / "finais" / f"cena{n}-p{c['escolha'][0]}-s{c['escolha'][1]}.png" for n, c in cenas.items()}
    pintar([(c["prompts"][c["escolha"][0] - 1], c["escolha"][1], FINAL, destinos[n]) for n, c in cenas.items()])
    for n, d in destinos.items():
        zoom(d, d.with_name(f"{d.stem}-zoom.jpg"))
        como_no_video(d, cenas[n].get("tela", "")).save(d.with_name(f"{d.stem}-video.jpg"), quality=92)
    return 0


if __name__ == "__main__":
    sys.exit(main())
