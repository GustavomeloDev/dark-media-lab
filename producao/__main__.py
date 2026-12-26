"""python -m producao validar|baixar-modelos|conferir-rede|produzir|rodar|refazer"""
import argparse
import shutil
import signal
import sys
from pathlib import Path

from producao import geradores
from producao.leitura import avisos_de_leitura
from producao.pedido import PedidoInvalido, avisos, ler_pedido, listar

SUCESSO, FALHA, USO, PENDENCIA, OCUPADA, INTERROMPIDO = 0, 1, 2, 3, 4, 130


def codigo(linhas: list[dict]) -> int:
    """Falha vale mais que pendência: 1 se algum pedido não virou vídeo, 3 se algum precisa ser revisto."""
    situacoes = {x["situacao"] for x in linhas}
    return FALHA if situacoes & {"falha", "invalido", "parado"} else PENDENCIA if "revisar" in situacoes else SUCESSO


def validar(alvos: list[Path]) -> int:
    ruim, total = 0, 0
    for alvo in alvos:
        for caminho in listar(alvo) if alvo.is_dir() else [alvo]:
            total += 1
            try:
                pedido = ler_pedido(caminho)
            except PedidoInvalido as e:
                ruim += 1
                print(f"INVÁLIDO  {caminho.name}: {e}")
                continue
            print(f"VÁLIDO    {caminho.name}: “{' '.join(pedido.titulo.split())}”, {len(pedido.cenas)} cena(s)")
            for aviso in [*avisos(pedido), *avisos_de_leitura(pedido)]:
                print(f"          aviso: {aviso}")
    if not total:
        print("Nenhum pedido (.json) encontrado.")
        return USO
    return FALHA if ruim else SUCESSO


def _gerador(texto: str) -> str:
    try:
        geradores.escolher(texto)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None
    return texto


def _trabalho(texto: str) -> tuple[str, int]:
    arquivo, _, n = texto.rpartition(":")
    if not arquivo or not n.isdecimal():
        raise argparse.ArgumentTypeError("use o texto que o comando mostrou, como pedido-12.json:3")
    return arquivo, int(n)


def _cenas(texto: str) -> list[int]:
    try:
        return sorted({int(x) for x in texto.split(",")})
    except ValueError:
        raise argparse.ArgumentTypeError("use números de cena separados por vírgula") from None


def _baixar() -> int:
    from producao import modelos
    from producao.arquivos import ErroProducao
    try:
        modelos.baixar(modelos.pasta_padrao())
        return SUCESSO
    except ErroProducao as e:
        print(f"Não foi possível: {e}.", file=sys.stderr)
        return FALHA
    except OSError as e:
        print(f"Não foi possível usar a pasta dos modelos: {e.strerror}.", file=sys.stderr)
        return FALHA
    except KeyboardInterrupt:
        print("Interrompido. Rode de novo para continuar de onde parou.", file=sys.stderr)
        return INTERROMPIDO


def _interromper(*_):
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    for saida in (sys.stdout, sys.stderr):
        saida.reconfigure(errors="replace", line_buffering=True)
    p = argparse.ArgumentParser(prog="python -m producao", epilog=(
        "Códigos de saída: 0 tudo pronto; 1 algum pedido inválido ou com falha; 2 comando errado; "
        "3 tudo gerado, mas há vídeo -REVISAR; 10, em produzir, falta um agente ou a sessão; 11 acabou o tempo do bloco, rode de "
        "novo; 12 pergunte ao usuário; 4 já há um comando em andamento na pasta; 130 interrompido."))
    ajuda = ("falso (padrão): só testa a fila; real: voz, conferência, imagens e montagem de verdade; "
             "ou por etapa, como montagem=real")
    sub = p.add_subparsers(dest="comando", required=True, metavar="comando")
    c = sub.add_parser("validar", help="confere pedidos sem gerar nada")
    c.add_argument("alvos", nargs="+", type=Path, metavar="arquivo-ou-pasta")
    sub.add_parser("baixar-modelos", help="baixa os modelos de voz, conferência e imagem (13 GB); só este comando e conferir-rede usam a internet")
    c = sub.add_parser("rodar", help="gera os vídeos de todos os pedidos da pasta")
    c.add_argument("pasta", type=Path)
    c.add_argument("--gerador", type=_gerador, default="falso", metavar="G", help=ajuda)
    sub.add_parser("conferir-rede", help="mostra quais endereços de internet da preparação a rede não deixa usar")
    c = sub.add_parser("produzir", help="conduz os pedidos até o MP4 aprovado, em blocos, com o diretor e o revisor visuais")
    c.add_argument("pasta", type=Path)
    c.add_argument("--gerador", type=_gerador, default="real", metavar="G", help="real (padrão) ou falso, para testar")
    c.add_argument("--minutos", type=float, default=24, metavar="M", help="tempo máximo deste bloco (padrão: 24)")
    c.add_argument("--mesmo-assim", action="store_true", help="o usuário já aceitou a demora de um processador sem 16 bits")
    c.add_argument("--diretor-terminou", type=_trabalho, action="append", default=[], metavar="ARQUIVO:N", help="o agente diretor-visual do trabalho N acabou")
    c.add_argument("--recusar", type=_cenas, metavar="N,N", help="o usuário não quer a imagem destas cenas; use com --pedido")
    c.add_argument("--pedido", metavar="ARQUIVO", help="o nome do pedido, na pasta; sem --recusar, retoma um pedido parado")
    c.add_argument("--motivo", default="", help="o que ele disse, para o diretor-visual")
    c = sub.add_parser("refazer", help="gera outra versão de uma frase ou imagem e refaz o vídeo")
    c.add_argument("pedido", type=Path, help="o arquivo pedido-<id>.json, na pasta da fila")
    c.add_argument("--gerador", type=_gerador, default="falso", metavar="G", help=ajuda)
    qual = c.add_mutually_exclusive_group(required=True)
    qual.add_argument("--frase", type=int, metavar="N", help="número da frase no relatório")
    qual.add_argument("--cena", type=int, metavar="N", help="refaz a imagem da cena N")
    a = p.parse_args(argv)
    if a.comando == "validar":
        return validar(a.alvos)
    if a.comando == "baixar-modelos":
        return _baixar()
    if a.comando == "conferir-rede":
        from producao import rede
        return FALHA if rede.conferir() else SUCESSO

    if sys.platform == "win32":
        print("produzir, rodar e refazer funcionam no Linux (sessão na nuvem). No Windows, use só validar.", file=sys.stderr)
        return USO
    from producao import fila
    from producao.arquivos import ErroProducao, FilaOcupada
    if falta := [x for x in ("ffmpeg", "ffprobe") if not shutil.which(x)]:
        print(f"Falta instalar: {', '.join(falta)}.", file=sys.stderr)
        return USO
    if a.comando == "produzir" and (a.recusar and not a.pedido or not 0 < a.minutos <= 600):
        print("Use --recusar junto com --pedido, e --minutos entre 0 e 600.", file=sys.stderr)
        return USO
    if a.comando in ("rodar", "produzir") and not a.pasta.is_dir():
        print(f"Pasta não encontrada: {a.pasta}", file=sys.stderr)
        return USO
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, _interromper)
    try:
        geradores.verificar(geradores.escolher(a.gerador))
        if a.comando == "refazer":
            return codigo(fila.refazer(a.pedido, a.frase, a.cena, a.gerador))
        if a.comando == "produzir":
            from producao.produzir import produzir
            feito, linhas = produzir(a.pasta, a.gerador, a.minutos, a.mesmo_assim,
                                     (a.pedido, a.recusar or [], a.motivo) if a.pedido else None, a.diretor_terminou)
            if feito is not None:
                return feito
        else:
            linhas = fila.rodar(a.pasta, a.gerador)
        if not linhas:
            print("Nenhum pedido (.json) encontrado na pasta.")
            return USO
        return codigo(linhas)
    except FilaOcupada as e:
        print(e, file=sys.stderr)
        return OCUPADA
    except PedidoInvalido as e:
        print(f"{a.pedido.name}: {e}.", file=sys.stderr)
        return FALHA
    except ErroProducao as e:
        print(f"Não foi possível: {e}.".replace("..", "."), file=sys.stderr)
        return FALHA
    except OSError as e:
        print(f"Não foi possível usar a pasta: {e.strerror}.", file=sys.stderr)
        return FALHA
    except KeyboardInterrupt:
        print("Interrompido. Rode de novo para continuar de onde parou.", file=sys.stderr)
        return INTERROMPIDO


if __name__ == "__main__":
    sys.exit(main())
