"""A fila: um pedido por vez, etapa por etapa, reaproveitando o que já está pronto."""
import json
import time
import traceback
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from producao import geradores, relatorio
from producao.arquivos import ErroProducao, Itens, Pasta, arquivo_comum, sha256_arquivo
from producao.atual import comparar
from producao.frases import frases_do_pedido
from producao.leitura import avisos_de_leitura, falado, tempos_do_original
from producao.pedido import Pedido, PedidoInvalido, avisos, ler_pedido, listar, nome_legivel, resumo
from producao.processos import FalhaEtapa, executar

# Uma tentativa para todas as frases; as reprovadas ganham mais uma e, se preciso, as duas últimas juntas. Com a voz real,
# gerar uma frase custa quase tanto quanto carregar o modelo: mais três de uma vez dobravam o tempo do vídeo.
RODADAS = ((1,), (2,), (3, 4))
PROCESSOS_POR_ETAPA = 2  # se o processo cair, mais uma chance só para o que faltou
NOMES = {"narracao": "narração", "conferencia": "conferência da fala", "imagem": "imagens", "montagem": "montagem"}
TIPO = {"narracao": "frase", "conferencia": "conferencia", "imagem": "imagem"}


@dataclass(frozen=True)
class Escolha:
    """Um item do pedido: o texto, a cena e a versão pedida com `refazer`."""
    texto: str
    cena: int
    marca: str
    versao: int


class Escolhas:
    """Versões pedidas com `refazer`. Ficam no roteiro, pelo texto, e não no pedido: trocar um prompt gera
    outro pedido, mas a frase refeita continua sendo a escolhida."""

    def __init__(self, pasta: Pasta, roteiro: int):
        self.pasta, self.caminho = pasta, pasta.trabalho / "escolhas" / f"roteiro-{roteiro}.json"
        self.versoes = {"frase": {}, "imagem": {}}
        if self.caminho.exists() or self.caminho.is_symlink():
            if (lido := pasta.ler_registro(self.caminho)) is None:
                raise ErroProducao(f"o registro de itens refeitos está danificado (trabalho/escolhas/{self.caminho.name}). "
                                   "Apague-o para voltar à primeira versão de cada item")
            self.versoes = lido

    def itens(self, tipo: str, textos: list[tuple[str, int]]) -> list[Escolha]:
        vistos, saida = Counter(), []
        for texto, cena in textos:
            vistos[texto] += 1  # frases iguais são contadas: refazer uma não muda a outra
            marca = f"{resumo(texto)}:{vistos[texto]}"
            saida.append(Escolha(texto, cena, marca, self.versoes[tipo].get(marca, 1)))
        return saida

    def refazer(self, tipo: str, item: Escolha) -> int:
        """Uma versão que nenhum item de texto igual usa: senão a "nova" seria a que já toca em outro ponto."""
        iguais = item.marca.split(":")[0] + ":"
        nova = 1 + max([1, *(v for m, v in self.versoes[tipo].items() if m.startswith(iguais))])
        self.versoes[tipo][item.marca] = nova
        self.pasta.gravar_registro(self.caminho, self.versoes)
        return nova


class Direcao:
    """As imagens escolhidas pelo diretor-visual, pelo prompt do roteiro. O pedido aprovado não muda."""

    def __init__(self, pasta: Pasta, roteiro: int):
        self.pasta, self.caminho = pasta, pasta.trabalho / "escolhas" / f"direcao-{roteiro}.json"
        self.cenas = {}
        if self.caminho.exists() or self.caminho.is_symlink():
            if (lido := pasta.ler_registro(self.caminho)) is None:
                raise ErroProducao(f"as escolhas do diretor-visual estão danificadas (trabalho/escolhas/{self.caminho.name}). "
                                   "Aplique o plano de novo ou apague o arquivo para usar os prompts do roteiro")
            self.cenas = lido["cenas"]

    def gravar(self, cenas: dict[str, dict]) -> None:
        self.cenas = {**self.cenas, **cenas}
        self.pasta.gravar_registro(self.caminho, {"cenas": self.cenas})


def imagens_do_pedido(pedido: Pedido) -> list[tuple[str, int]]:
    return [(cena.prompt_imagem.strip(), i) for i, cena in enumerate(pedido.cenas) if cena.prompt_imagem.strip()]


def repartir(itens: list[dict], partes: int) -> list[list[dict]]:
    """Divide os itens entre os processos, equilibrando pelo tamanho do texto. A ordem é mantida em cada parte."""
    grupos = [[] for _ in range(max(1, min(partes, len(itens))))]
    tamanhos = [0] * len(grupos)
    for i in sorted(range(len(itens)), key=lambda i: -len(itens[i].get("texto", ""))):
        menor = tamanhos.index(min(tamanhos))
        grupos[menor].append(i)
        tamanhos[menor] += len(itens[i].get("texto", "")) + 1
    return [[itens[i] for i in sorted(g)] for g in grupos]


class Producao:
    """Um pedido, do texto ao MP4."""

    def __init__(self, pasta: Pasta, trava: int, pedido: Pedido, caminho: Path, conflito: str | None, nome_gerador: str,
                 avisar=print):
        self.pasta, self.trava, self.pedido, self.avisar = pasta, trava, pedido, avisar
        self.escolha = geradores.escolher(nome_gerador)
        self.geradores = {etapa: geradores.carregar(nome) for etapa, nome in self.escolha.items()}
        self.itens = Itens(pasta)
        self.novos: set[str] = set()
        self.etapas: dict[str, dict] = {}
        gerador = geradores.descrever(self.escolha)
        self.conflito, self.comando = conflito, relatorio.comando_refazer(pasta.raiz / caminho.name, gerador)
        self.rel = relatorio.novo(pedido, gerador, [*filter(None, [conflito, geradores.aviso(self.escolha)]),
                                                    *avisos(pedido), *avisos_de_leitura(pedido)])

    # ---- etapas
    def _etapa(self, etapa: str) -> dict:
        return self.etapas.setdefault(etapa, {"nome": NOMES[etapa], "segundos": 0.0, "processos": 0, "novos": 0,
                                              "reaproveitados": 0, "pico_mb": 0, "falhas": []})

    def _processo(self, etapa: str, tarefas: list[dict], quantos: int) -> None:
        """Uma tarefa por processo, todos ao mesmo tempo; `quantos` é o maior número de itens em um deles."""
        e = self._etapa(etapa)
        e["processos"] += len(tarefas)
        fixo, por_item = self.geradores[etapa].LIMITES[etapa]
        inicio, medida = time.monotonic(), {}
        try:
            executar(self.pasta, etapa, [{**t, "gerador": self.escolha[etapa]} for t in tarefas], fixo + por_item * quantos,
                     self.trava, self.pasta.logs / f"{self.pedido.nome}-{etapa}.log", medida)
        except FalhaEtapa as erro:
            e["falhas"].append(str(erro))
            raise
        finally:
            e["segundos"] = round(e["segundos"] + time.monotonic() - inicio, 1)
            e["pico_mb"] = max(e["pico_mb"], round(medida.get("pico_bytes", 0) / 2**20))

    def _completar(self, etapa: str, tarefas: list[dict]) -> None:
        """Gera só o que falta. Itens iguais entram uma vez."""
        tipo, pedidos = TIPO[etapa], {t["chave"]: t for t in tarefas}
        faltam = {c: t for c, t in pedidos.items() if self.itens.ler(tipo, c) is None}
        prontos = len(pedidos) - len(faltam)
        if faltam:
            self.avisar(f"  {NOMES[etapa]}: {len(faltam)} a gerar" + (f", {prontos} reaproveitado(s)" if prontos else ""))
        erro = None
        for vez in range(PROCESSOS_POR_ETAPA):
            if not faltam:
                break
            try:
                # Se faltou memória com dois ao mesmo tempo, a segunda chance vai com um só.
                partes = repartir(list(faltam.values()), self.geradores[etapa].processos(etapa) if vez == 0 else 1)
                self._processo(etapa, [{"itens": p} for p in partes], max(map(len, partes)))
                erro = "terminou sem entregar todos os itens"
            except FalhaEtapa as e:
                erro = str(e)
                self.avisar(f"  {NOMES[etapa]}: {erro}")
                if not e.repetir:
                    break
            feitos = {c for c in faltam if self.itens.ler(tipo, c) is not None}
            self.novos |= feitos
            self.etapas[etapa]["novos"] += len(feitos)
            faltam = {c: t for c, t in faltam.items() if c not in feitos}
        if faltam:
            raise ErroProducao(f"{NOMES[etapa]}: {erro}")
        if pedidos:
            self._etapa(etapa)["reaproveitados"] += prontos

    def _chave(self, etapa: str, **conteudo) -> str:
        return resumo({"etapa": etapa, "com": self.geradores[etapa].IDENTIDADE[etapa], **conteudo})

    # ---- frases
    def _tomada(self, f: Escolha, tentativa: int) -> dict:
        dito = falado(f.texto)
        chave = self._chave("narracao", texto=dito, versao=f.versao, tentativa=tentativa)
        return {"chave": chave, "texto": dito, "semente": int(chave[:8], 16)}

    def _conferida(self, f: Escolha, tentativa: int) -> dict | None:
        """A conferência é ligada ao áudio ouvido: mudar as regras dela não refaz a narração."""
        tomada = self._tomada(f, tentativa)
        chave, dito = tomada["chave"], tomada["texto"]
        if (audio := self.itens.ler("frase", chave)) is None:
            return None
        return {"chave": self._chave("conferencia", audio=audio["sha256"], texto=dito), "audio": chave,
                "sha256": audio["sha256"], "texto": dito, "tentativa": tentativa}

    def _julgar(self, f: Escolha, tentativas) -> list[dict]:
        saida = []
        for k in tentativas:
            if (c := self._conferida(f, k)) and (r := self.itens.ler("conferencia", c["chave"])):
                saida.append({**c, **r["info"]})
        return saida

    def _narrar(self, frases: list[Escolha]) -> list[dict]:
        pendentes, feitas = frases, ()
        for rodada in RODADAS:
            self._completar("narracao", [self._tomada(f, k) for f in pendentes for k in rodada])
            self._completar("conferencia", [c for f in pendentes for k in rodada if (c := self._conferida(f, k))])
            feitas += rodada
            pendentes = [f for f in pendentes if not any(t["aprovada"] for t in self._julgar(f, feitas))]
            if not pendentes:
                break
        saida = []
        for n, f in enumerate(frases, 1):
            tomadas = self._julgar(f, feitas)
            if not tomadas:
                raise ErroProducao(f"narração: a frase {n} ficou sem áudio conferido")
            melhor = max(tomadas, key=lambda t: (t["aprovada"], t["nota"], -t["tentativa"]))
            saida.append({**melhor, "texto": f.texto, "frase": n, "cena": f.cena, "versao": f.versao, "tomadas": tomadas,
                          "palavras": tempos_do_original(f.texto, melhor["palavras"]),
                          "reaproveitada": not any(t["audio"] in self.novos for t in tomadas)})
        return saida

    # ---- imagens
    def _ilustrar(self, imagens: list[Escolha]) -> dict[int, dict]:
        tarefas, direcao = {}, Direcao(self.pasta, self.pedido.id)
        for i in imagens:
            escolhida = direcao.cenas.get(i.marca)
            prompt = escolhida["prompt"] if escolhida else i.texto
            if escolhida and i.versao == 1:  # depois de um `refazer`, vale o prompt do diretor com outro acaso
                semente, extra = escolhida["semente"], {"semente": escolhida["semente"]}
            else:
                semente, extra = None, {}
            chave = self._chave("imagem", prompt=prompt, versao=i.versao, **extra)
            tarefas[i.cena] = {"chave": chave, "prompt": prompt, "versao": i.versao,
                               "semente": int(chave[:8], 16) if semente is None else semente}
            if prompt != i.texto:
                self.rel["avisos"].append(f"Cena {i.cena + 1}: o diretor-visual trocou o prompt de imagem do roteiro por “{prompt}”")
        self._completar("imagem", list(tarefas.values()))
        for i, t in tarefas.items():
            self.rel["avisos"] += [f"Cena {i + 1}: {a}" for a in self.itens.ler("imagem", t["chave"])["info"].get("avisos", [])]
        return tarefas

    # ---- tudo
    def executar(self) -> dict:
        """Devolve o relatório. Só ErroProducao sai daqui, com a mensagem para o usuário."""
        inicio = time.monotonic()
        try:
            escolhas = Escolhas(self.pasta, self.pedido.id)
            frases = self._narrar(escolhas.itens("frase", frases_do_pedido(self.pedido)))
            imagens = self._ilustrar(escolhas.itens("imagem", imagens_do_pedido(self.pedido)))
            pendente = any(not f["aprovada"] for f in frases)
            nome = self.pedido.nome + ("-REVISAR" if pendente else "")
            chave = self._chave("montagem", nome=nome, formato=self.geradores["montagem"].FORMATO,
                                frases=[[f["cena"], f["sha256"], f["texto"], f["palavras"]] for f in frases],
                                cenas=[[imagens[i]["chave"] if i in imagens else None, c.texto_na_tela]
                                       for i, c in enumerate(self.pedido.cenas)])
            if pronto := self._ja_publicado(chave, nome):
                return pronto
            return self._publicar(chave, nome, self._montar(frases, imagens), frases, imagens, inicio)
        except ErroProducao as e:
            self._registrar_falha(str(e), inicio)
            raise
        except OSError as e:
            mensagem = f"não foi possível gravar ou ler um arquivo ({e.strerror})"
            self._registrar_falha(mensagem, inicio)
            raise ErroProducao(mensagem) from e

    def _registro(self) -> Path:
        return self.pasta.trabalho / "videos" / f"{self.pedido.nome}.json"

    def _folha(self) -> Path:
        return self.pasta.saida / f"{self.pedido.nome}-cenas.jpg"

    def _outro(self, nome: str) -> str:
        return self.pedido.nome + ("" if nome.endswith("-REVISAR") else "-REVISAR")

    def _ja_publicado(self, chave: str, nome: str) -> dict | None:
        """O pedido só está pronto se vídeo e relatório ainda estiverem na pasta, inteiros."""
        registro, video = self.pasta.ler_registro(self._registro()), self.pasta.saida / f"{nome}.mp4"
        if (not registro or registro.get("chave") != chave or not arquivo_comum(video)
                or sha256_arquivo(video) != registro.get("sha256")):
            return None
        rel = relatorio.ler(self.pasta, self.pedido.nome)
        if rel is None or (rel.get("video") or {}).get("sha256") != registro["sha256"]:
            return None
        if rel["folha"] and (not arquivo_comum(self._folha()) or sha256_arquivo(self._folha()) != rel["folha"]["sha256"]):
            return None
        (self.pasta.saida / f"{self._outro(nome)}.mp4").unlink(missing_ok=True)
        self.avisar("  já estava pronto; nada foi refeito")
        # O vídeo é o mesmo, mas o arquivo pode ter mudado de nome, ou um pedido concorrente surgido ou sumido.
        atual = relatorio.atualizar(rel, self.pedido.arquivo, self.conflito, self.comando)
        if atual != rel:
            relatorio.gravar(self.pasta, self.pedido.nome, atual)
        return atual

    def _montar(self, frases: list[dict], imagens: dict[int, dict]) -> tuple[Path, dict]:
        plano = {"frases": [{"cena": f["cena"], "texto": f["texto"], "audio": str(self.itens.arquivo("frase", f["audio"])),
                             "palavras": f["palavras"]}
                            for f in frases],
                 "cenas": [{"imagem": str(self.itens.arquivo("imagem", imagens[i]["chave"])) if i in imagens else None,
                            "tela": c.texto_na_tela} for i, c in enumerate(self.pedido.cenas)]}
        self.avisar("  montagem")
        for vez in range(1, PROCESSOS_POR_ETAPA + 1):
            video, resultado = self.pasta.temporario(".mp4"), self.pasta.temporario(".json")
            try:
                self._processo("montagem", [{"plano": plano, "destino": str(video), "resultado": str(resultado)}], len(frases))
                self.etapas["montagem"]["novos"] = 1
                return video, json.loads(resultado.read_text(encoding="utf-8"))
            except FalhaEtapa as e:
                self.avisar(f"  montagem: {e}")
                _limpar(self.pasta.tmp)
                if vez == PROCESSOS_POR_ETAPA or not e.repetir:
                    raise ErroProducao(f"montagem: {e}") from None
        raise AssertionError

    def _publicar(self, chave, nome, montado, frases, imagens, inicio) -> dict:
        video, tempos = montado
        sha, saida = sha256_arquivo(video), self.pasta.saida
        relatorio.concluir(self.rel, nome, sha, tempos, frases, imagens, self.novos, self.pedido, self.comando)
        self._tempos(inicio)
        # O vídeo é o último a aparecer: quando ele está na pasta, a folha de cenas e o relatório dele também estão.
        if folha := tempos.get("folha"):
            self.rel["folha"] = {"arquivo": self._folha().name, "sha256": sha256_arquivo(Path(folha))}
            self.pasta.publicar(Path(folha), self._folha())
        relatorio.gravar(self.pasta, self.pedido.nome, self.rel)
        self.pasta.publicar(video, saida / f"{nome}.mp4")
        self.pasta.gravar_registro(self._registro(), {"chave": chave, "sha256": sha})
        (saida / f"{self._outro(nome)}.mp4").unlink(missing_ok=True)  # versão anterior com o outro nome
        if not folha:
            self._folha().unlink(missing_ok=True)
        return self.rel

    def _tempos(self, inicio: float) -> None:
        self.rel.update(etapas=list(self.etapas.values()), segundos=round(time.monotonic() - inicio, 1),
                        fim=relatorio.agora())

    def _registrar_falha(self, mensagem: str, inicio: float) -> None:
        self.rel.update(situacao="falha", erro=mensagem)
        if any((self.pasta.saida / f"{self.pedido.nome}{s}.mp4").exists() for s in ("", "-REVISAR")):
            self.rel["avisos"].append("O MP4 deste pedido que está na pasta é de uma execução anterior.")
        self._tempos(inicio)
        try:
            relatorio.gravar(self.pasta, self.pedido.nome, self.rel)
        except OSError:
            self.avisar("  não foi possível gravar o relatório da falha")


def _limpar(tmp: Path) -> None:
    """Restos de etapas encerradas no meio: um vídeo incompleto pode ocupar bastante disco."""
    for resto in tmp.iterdir():
        resto.unlink(missing_ok=True)


def produzir(pasta: Pasta, trava: int, pedido: Pedido, caminho: Path, conflito: str | None, gerador: str,
             avisar=print) -> dict:
    """Um pedido com problema vira uma linha no resumo; nunca derruba os outros."""
    linha = _produzir(pasta, trava, pedido, caminho, conflito, gerador, avisar)
    return {**linha, "detalhe": " · ".join(filter(None, [linha["detalhe"], conflito]))}


def _produzir(pasta, trava, pedido, caminho, conflito, gerador, avisar) -> dict:
    try:
        rel = Producao(pasta, trava, pedido, caminho, conflito, gerador, avisar).executar()
        return {"arquivo": pedido.arquivo, "situacao": rel["situacao"], "video": rel["video"]["arquivo"],
                "detalhe": f"{len(rel['pendencias'])} pendência(s)" if rel["pendencias"] else ""}
    except ErroProducao as e:
        return {"arquivo": pedido.arquivo, "situacao": "falha", "video": None, "detalhe": str(e)}
    except Exception as e:  # defeito da própria ferramenta: registra e segue com os outros
        with open(pasta.logs / "erros.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} {pedido.arquivo}\n{traceback.format_exc()}\n")
        return {"arquivo": pedido.arquivo, "situacao": "falha", "video": None,
                "detalhe": f"erro inesperado ({type(e).__name__}); veja trabalho/logs/erros.log"}
    finally:
        _limpar(pasta.tmp)


def _ler_pasta(raiz: Path) -> list[tuple[Path, Pedido | PedidoInvalido]]:
    lidos = []
    for caminho in listar(raiz):
        try:
            lidos.append((caminho, ler_pedido(caminho)))
        except PedidoInvalido as e:
            lidos.append((caminho, e))
    return lidos


def _substituido(pasta: Pasta, pedido: Pedido, novos: str) -> dict:
    """O pedido antigo não gera vídeo; o que ele já tinha gerado fica na pasta, com aviso."""
    antigos = [v for s in ("", "-REVISAR") if (pasta.saida / (v := f"{pedido.nome}{s}.mp4")).exists()]
    aviso = f"o vídeo {' e '.join(antigos)}, que está na pasta, ficou desatualizado" if antigos else ""
    return {"arquivo": pedido.arquivo, "situacao": "substituido", "video": None,
            "detalhe": " · ".join(filter(None, [f"há um pedido mais novo deste roteiro: {novos}", aviso]))}


def rodar(raiz: Path, gerador: str = "falso", avisar=print) -> list[dict]:
    pasta = Pasta(raiz)
    pasta.preparar()
    trava = pasta.travar()
    try:
        linhas, vistos = [], {}
        arquivos = _ler_pasta(pasta.raiz)
        substituidos, conflitos = comparar([p for _, p in arquivos if isinstance(p, Pedido)])
        for n, (caminho, pedido) in enumerate(arquivos, 1):
            arquivo = nome_legivel(caminho)
            avisar(f"[{n}/{len(arquivos)}] {arquivo}")
            if isinstance(pedido, PedidoInvalido):
                linha = {"arquivo": arquivo, "situacao": "invalido", "video": None, "detalhe": str(pedido)}
            elif pedido.integridade in vistos:
                linha = {"arquivo": arquivo, "situacao": "repetido", "video": None,
                         "detalhe": f"mesmo conteúdo de {vistos[pedido.integridade]}"}
            else:
                vistos[pedido.integridade] = arquivo
                if novos := substituidos.get(pedido.integridade):
                    linha = _substituido(pasta, pedido, novos)
                else:
                    linha = produzir(pasta, trava, pedido, caminho, conflitos.get(pedido.integridade), gerador, avisar)
            avisar("  " + relatorio.linha(linha))
            linhas.append(linha)
            _gravar_resumo(pasta, linhas, avisar)
        return linhas
    finally:
        pasta.destravar()


def refazer(caminho: Path, frase: int | None = None, cena: int | None = None, gerador: str = "falso",
            avisar=print) -> list[dict]:
    """Pede outra versão de uma frase ou da imagem de uma cena e refaz o vídeo."""
    pedido = ler_pedido(caminho)
    pasta = Pasta(caminho.parent)
    pasta.preparar()
    trava = pasta.travar()
    try:
        substituidos, conflitos = comparar([pedido, *(p for _, p in _ler_pasta(pasta.raiz) if isinstance(p, Pedido))])
        if novos := substituidos.get(pedido.integridade):
            raise ErroProducao(f"{pedido.arquivo} foi substituído por um pedido mais novo deste roteiro: {novos}")
        escolhas = Escolhas(pasta, pedido.id)
        if frase is not None:
            tipo, itens = "frase", escolhas.itens("frase", frases_do_pedido(pedido))
            if not 1 <= frase <= len(itens):
                raise ErroProducao(f"o pedido tem frases de 1 a {len(itens)}")
            item = itens[frase - 1]
        else:
            tipo, itens = "imagem", {i.cena + 1: i for i in escolhas.itens("imagem", imagens_do_pedido(pedido))}
            if not 1 <= cena <= len(pedido.cenas):
                raise ErroProducao(f"o pedido tem cenas de 1 a {len(pedido.cenas)}")
            if cena not in itens:
                raise ErroProducao(f"a cena {cena} não tem prompt de imagem")
            item = itens[cena]
        nova = escolhas.refazer(tipo, item)
        avisar(f"{caminho.name}: {'frase' if tipo == 'frase' else 'imagem da cena'} {frase or cena}, versão {nova}")
        linha = produzir(pasta, trava, pedido, caminho, conflitos.get(pedido.integridade), gerador, avisar)
        avisar("  " + relatorio.linha(linha))
        linhas = [linha if x["arquivo"] == linha["arquivo"] else x for x in relatorio.ler_resumo(pasta)]
        _gravar_resumo(pasta, linhas if linha in linhas else [*linhas, linha], avisar)
        return [linha]
    finally:
        pasta.destravar()


def _gravar_resumo(pasta: Pasta, linhas: list[dict], avisar) -> None:
    try:
        relatorio.gravar_resumo(pasta, linhas)
    except OSError as e:
        avisar(f"  não foi possível atualizar o resumo da fila ({e.strerror})")
