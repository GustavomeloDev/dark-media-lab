"""python -m producao produzir <pasta>: conduz os pedidos, dos textos ao MP4 aprovado, em blocos com tempo máximo.

Faz sozinho tudo o que é da máquina e guarda o estado em arquivos. Não chama agentes: quando precisa do diretor-visual ou
do revisor-visual, termina dizendo quem, em que pasta e com que texto. Quem chama é a sessão, seguindo
.claude/skills/produzir/SKILL.md. A resposta também é um arquivo, então dá para parar em qualquer ponto e rodar de novo.

    trabalho/direcao/<pedido>/     roteiro.md, vetos.md e rascunhos; o diretor escreve plano.json aqui
    trabalho/revisao/<pedido>-…/   só o que o revisor pode ver; a resposta dele vai em parecer.md"""
import json
import re
import shlex
import shutil
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from producao import aprovacao, midia, relatorio
from producao.arquivos import ErroProducao, Pasta, arquivo_comum, sha256_arquivo
from producao.fila import Direcao, Escolhas, Producao, gravar_resumo, imagens_do_pedido, limpar, triar
from producao.frases import frases_do_pedido
from producao.pedido import Pedido, resumo
from producao.processos import Pausa, Prazo

AGENTE, BLOCO, RESPOSTA = 10, 11, 12  # códigos de saída, além dos de `rodar`
MINUTOS = 24  # a nuvem encerra em 30 um comando em segundo plano
VETOS_SEM_PESSOAS, VETOS_PARAR = 2, 3
TENTATIVAS_DIRETOR = 3  # trabalhos seguidos que ele termina sem resolver
SEM_CAMPO = object()
RODADAS_SEM_PESSOAS, RODADAS_PARAR = 3, 5  # de rascunhos, sem o diretor aprovar nenhum
RODADAS_COBERTO = 2  # em que o título ou a legenda cobriu o objeto: daí em diante, só ideias novas sem ele
LEVE_MAX = 3_000_000
# Segundos, medidos em 4 núcleos: {calcula em 16 bits?: ...}. Os agentes são estimativa.
IMAGEM_S = {True: {"rascunho": 38, "imagem": 70}, False: {"rascunho": 150, "imagem": 255}}
FRASE_S, MONTAGEM_S, AGENTES_S = 45, 80, 450
_GENTE = re.compile(r"\b(m[ae]n|wom[ae]n|persons?|people|boys?|girls?|child(ren)?|bab(y|ies)|kids?|adults?|teenagers?|faces?|portraits?"
                    r"|heads?|shoulders?|hands?|arms?|fingers?|crowds?|scientists?|doctors?|nurses?|students?|workers?|famil(y|ies)"
                    r"|couples?|mothers?|fathers?|friends?|he|she|his|her"
                    r"|humans?|figures?|lad(y|ies)|brides?|teens?|farmers?|astronauts?)\b", re.IGNORECASE)
# Palavras de estilo, que cabem em qualquer prompt: contadas como objeto, barrariam todas as ideias.
_NAO_OBJETO = re.compile(r"\b(realistic|photo(graph)?|pictures?|images?|frames?|scenes?|shots?|views?|lens|background|light|close-up|wide"
                         r"|the|an?|in|on|of|over|with)\b", re.IGNORECASE)


def _tem(objeto: str, texto: str) -> bool:
    """A palavra inteira, no singular ou no plural: “moon” não está em “moonlight”."""
    return re.search(rf"\b{re.escape(objeto)}(s|es)?\b", texto, re.IGNORECASE) is not None


@dataclass(frozen=True)
class Passo:
    """O que falta e quem faz. `id` muda quando o pedido muda, para a sessão ser avisada uma vez de cada coisa."""
    id: str
    quem: str
    oque: str
    pasta: Path | None
    texto: str
    situacao: str = ""  # como vai um trabalho que já foi pedido
    ao_terminar: str = ""
    alerta: str = ""  # novidade sobre ele que a sessão precisa ver já, sem ser um pedido novo


class PlanoInvalido(ValueError):
    pass


class Conducao:
    """Um pedido. Nada fica só na memória: cada chamada olha os arquivos e decide o próximo passo."""

    def __init__(self, pasta: Pasta, trava: int, pedido: Pedido, caminho: Path, conflito: str | None, gerador: str,
                 prazo: Prazo, avisar):
        self.pasta, self.pedido, self.nome, self.avisar, self.prazo = pasta, pedido, pedido.nome, avisar, prazo
        self._nova = lambda: Producao(pasta, trava, pedido, caminho, conflito, gerador, avisar, conduzido=True, prazo=prazo)
        self.p = self._nova()
        self.direcao = pasta.trabalho / "direcao" / self.nome
        self.caminho = pasta.trabalho / "producao" / f"{self.nome}.json"
        self.estado = {"cenas": {}, "revisao": None, "revisoes": 0, "parado": None, "etapas": {}, "novos": [],
                       "inicio": relatorio.agora()}
        self.sinal = None  # o “terminei” do plano, na última leitura
        if self.caminho.exists() or self.caminho.is_symlink():
            if (lido := pasta.ler_registro(self.caminho)) is None:
                raise ErroProducao(f"o estado da produção está danificado (trabalho/producao/{self.caminho.name}). Apague-o "
                                   "para recomeçar a revisão; as frases e imagens prontas são reaproveitadas")
            self.estado = lido
        self.estado.setdefault("diretor", {"n": 0, "aberto": None, "tentativas": 0, "porque": ""})
        self.cenas = {i.cena + 1: i for i in Escolhas(pasta, pedido.id).itens("imagem", imagens_do_pedido(pedido))}
        for n in self.cenas:
            c = self.estado["cenas"].setdefault(str(n), {"vetos": 0, "vetadas": [], "motivos": [], "rodadas": 0, "aprovada": None})
            # mostrados: [prompt, semente, rodada]; cobertos: [prompt, semente, objeto]; `conta_desde`: rodadas até ela não contam.
            for campo, valor in (("mostrados", []), ("cobertos", []), ("conta_desde", 0)):
                c.setdefault(campo, valor)
        self.p.continuar(self.estado["etapas"], self.estado["novos"], self.estado["inicio"])

    def cena(self, n: int) -> dict:
        return self.estado["cenas"][str(n)]

    def gravar(self) -> None:
        self.estado.update(etapas=self.p.etapas, novos=sorted(self.p.novos))
        self.pasta.gravar_registro(self.caminho, self.estado)

    # ---- o que o diretor escreveu
    def plano(self) -> dict[int, dict]:
        """{cena: {"prompts", "sementes", "escolha", "final_conferido", "reprovados"}}. Vazio se ele ainda não escreveu.
        “reprovados” é opcional e nunca invalida o plano: quem lê é `_cobertos_no_plano`."""
        caminho, self.sinal = self.direcao / "plano.json", None
        if not caminho.exists():
            return {}
        try:
            lido = json.loads(caminho.read_text(encoding="utf-8"))  # o sinal e as cenas, da mesma leitura
            self.sinal = lido.get("terminei", SEM_CAMPO)
            cenas = {int(n): c for n, c in lido["cenas"].items()}
            for n, c in cenas.items():
                c["prompts"] = [p.strip() for p in c["prompts"]]
                if not c["prompts"] or not all(c["prompts"]):
                    raise PlanoInvalido(f"cena {n}: faltam prompts")
                sementes = c.setdefault("sementes", [1])
                if not sementes or not all(type(s) is int and 0 <= s < 2**32 for s in sementes):
                    raise PlanoInvalido(f"cena {n}: “sementes” deve ser uma lista de números inteiros")
                for campo in ("escolha", "final_conferido"):
                    e = c.setdefault(campo, None)
                    if e and not (len(e) == 2 and 1 <= e[0] <= len(c["prompts"]) and e[1] in sementes):
                        raise PlanoInvalido(f"cena {n}: “{campo}” deve ser [número do prompt, semente], de um rascunho do plano")
        except PlanoInvalido:
            raise
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise PlanoInvalido(f"plano.json não pôde ser lido ({type(e).__name__}: {e})") from None
        if fora := [n for n in cenas if n not in self.cenas]:
            raise PlanoInvalido(f"o pedido não tem imagem nas cenas {fora}")
        return cenas

    def rascunhos(self, n: int, plano: dict) -> dict[tuple[int, int], dict]:
        """{(prompt, semente): tarefa} das ideias que ainda valem. Saem as vetadas, as que o texto cobriu, as com pessoas depois
        de 2 vetos e, depois de 2 rodadas cobertas, as ideias novas com o objeto. O rascunho com o objeto que o diretor já viu
        e não ficou coberto continua valendo: a regra evita pintar mais, não joga fora uma imagem boa."""
        c, estado, barrados = plano[n], self.cena(n), self.objetos_barrados(n)
        fora = estado["vetadas"] + [x[:2] for x in estado["cobertos"]]
        return {(k, s): self.p.imagem(q, 1, s, "rascunho") for k, q in enumerate(c["prompts"], 1) for s in c["sementes"]
                if [q, s] not in fora and not (estado["vetos"] >= VETOS_SEM_PESSOAS and _GENTE.search(q))
                and not (any(_tem(o, q) for o in barrados) and not self._mostrado(n, q, s))}

    # ---- objeto coberto pelo título ou pela legenda
    def _mostrado(self, n: int, prompt: str, semente: int) -> bool:
        return any(x[:2] == [prompt, semente] for x in self.cena(n)["mostrados"])

    def _anotar_mostrados(self, oque: str, cenas: list[int], plano: dict) -> None:
        """O que o diretor vai abrir neste trabalho; o que ele ainda não tinha visto forma uma rodada. É anotado aqui, e não ao
        pintar: se o bloco cair entre a folha pronta e o estado gravado, a rodada não se perde nem conta duas vezes."""
        for n in cenas:
            if oque == "escolher os rascunhos":
                vistos = list(self.rascunhos(n, plano))
            elif oque == "conferir as imagens finais":  # pode ser uma ideia que ele escolheu sem passar pela folha
                vistos = [self._escolha(n, plano)]
            else:
                continue
            lista = self.cena(n)["mostrados"]
            rodada = max((r for *_, r in lista), default=0) + 1
            lista += [[q, s, rodada] for k, s in vistos if not self._mostrado(n, q := plano[n]["prompts"][k - 1], s)]

    def objetos_barrados(self, n: int) -> list[str]:
        """Os objetos que o texto cobriu em 2 rodadas diferentes. “moon” e “full moon” são o mesmo objeto: conta o nome mais curto."""
        c = self.cena(n)
        rodada = {(q, s): r for q, s, r in c["mostrados"] if r > c["conta_desde"]}
        vistos = [(o, rodada[q, s]) for q, s, o in c["cobertos"] if (q, s) in rodada]
        return sorted({o for o, _ in vistos if len({r for outro, r in vistos if _tem(o, outro)}) >= RODADAS_COBERTO})

    def _cobertos_no_plano(self, n: int, cena: dict) -> tuple[list[list], list[str]]:
        """([[prompt, semente, objeto]], registros que não contam e por quê). Um registro ruim nunca segura o pedido."""
        bons, ruins = [], []
        lista = cena.get("reprovados") or []
        for x in lista if isinstance(lista, list) else [lista]:
            if not isinstance(x, dict) or x.get("motivo") != "coberto":
                if not isinstance(x, dict):
                    ruins.append(f"cena {n}: um item de “reprovados” não está no formato pedido e não conta")
                continue  # outro motivo é só anotação do diretor
            r, objeto = x.get("rascunho"), x.get("objeto")
            onde = f"cena {n}: o “coberto” do rascunho {r} não conta, porque"
            if not (isinstance(r, list) and len(r) == 2 and all(type(i) is int for i in r) and 1 <= r[0] <= len(cena["prompts"])
                    and self._mostrado(n, q := cena["prompts"][r[0] - 1], r[1])):
                ruins.append(f"{onde} você ainda não viu esse rascunho")
            elif not isinstance(objeto, str) or not (objeto := " ".join(objeto.lower().split())) or not _tem(objeto, q):
                ruins.append(f"{onde} “objeto” deve ser uma palavra do prompt, em inglês")
            elif not _NAO_OBJETO.sub("", objeto).strip():
                ruins.append(f"{onde} “{objeto}” não é o nome de um objeto")
            else:
                bons.append([q, r[1], objeto])
        return bons, ruins

    def _anotar_cobertos(self, plano: dict) -> bool:
        """Guarda no estado o que o diretor registrou: apagar do plano depois não zera a conta, e ler duas vezes não conta
        em dobro. True se alguma cena passou agora a recusar o objeto."""
        antes, ruins = {n: self.objetos_barrados(n) for n in self.cenas}, []
        for n, cena in plano.items():
            bons, r = self._cobertos_no_plano(n, cena)
            self.cena(n)["cobertos"] += [x for i, x in enumerate(bons) if x not in self.cena(n)["cobertos"] + bons[:i]]
            ruins += r
        d = self.estado["diretor"]
        ja = d.setdefault("ignorados", [])
        d["dizer"] = [r for i, r in enumerate(ruins) if r not in ja + ruins[:i]]
        ja += d["dizer"]
        for r in d["dizer"]:
            self.avisar(f"  {r}")
        agora = {n: self.objetos_barrados(n) for n in self.cenas}
        for n in self.cenas:
            if novos := [o for o in agora[n] if o not in antes[n]]:
                self.avisar(f"  cena {n}: o texto cobriu “{_lista(novos)}” em {RODADAS_COBERTO} rodadas; agora, só ideias novas sem isso")
        return agora != antes

    def sem_pessoas(self, n: int) -> bool:
        """Pelos vetos é regra, e `rascunhos` recusa o resto; pelas rodadas é só o pedido ao diretor."""
        c = self.cena(n)
        return c["vetos"] >= VETOS_SEM_PESSOAS or c["rodadas"] >= RODADAS_SEM_PESSOAS

    def _escolha(self, n: int, plano: dict) -> tuple[int, int] | None:
        """None se ele não escolheu ou se a escolha é uma imagem que não vale mais."""
        e = tuple(plano[n]["escolha"] or ())
        return e if e in self.rascunhos(n, plano) else None

    def _final(self, n: int, plano: dict) -> dict:
        k, s = self._escolha(n, plano)
        return self.p.imagem(plano[n]["prompts"][k - 1], 1, s)

    def _pronto(self, tipo: str, tarefa: dict) -> dict | None:
        return self.p.itens.ler(tipo, tarefa["chave"])

    def _aprovada(self, n: int) -> dict | None:
        """A tarefa da imagem aprovada, se o arquivo ainda for exatamente o que o revisor viu."""
        a = self.cena(n)["aprovada"]
        if not a:
            return None
        tarefa = self.p.imagem(a["prompt"], 1, a["semente"])
        item = self._pronto("imagem", tarefa)
        return tarefa if item and item["sha256"] == a["sha256"] else None

    # ---- qual é o próximo passo
    def proximo(self) -> tuple[int | None, object, Passo | None]:
        """(prioridade, ação da máquina, passo de outra pessoa ou agente). Menor prioridade vem antes: um vídeo quase
        pronto termina antes de o próximo começar."""
        if self.estado["parado"]:
            return None, None, Passo(f"{self.nome}:parado:{resumo(self.estado['parado'])}", "sessão", "avisar o usuário que este pedido parou",
                                     self.direcao, self.estado["parado"])
        voz = self.p.voz_pronta()
        if video := self._video_aprovado():
            return None, None, video
        prioridade, acao, passo = self._imagens(voz)
        if acao is None and not voz:  # a voz sai enquanto o diretor ou o revisor trabalha
            return 5, self._voz, passo
        return prioridade, acao, passo

    def _imagens(self, voz: bool):
        if self.estado["revisao"]:
            return self._em_revisao()
        faltam = [n for n in self.cenas if not self._aprovada(n)]
        if not faltam:
            return (1, self._montar, None) if voz else (2, self._voz, None)
        self._preparar_direcao()
        plano, erro = {}, ""
        try:
            plano = self.plano()
        except PlanoInvalido as e:
            erro = str(e)
        if trabalho := self.estado["diretor"]["aberto"]:
            if not self._terminou(trabalho, plano, erro):
                return self._esperar_diretor(trabalho, faltam, plano, erro)
            self._fechar(trabalho, plano, erro)
            if self.estado["parado"]:
                return self.proximo()
        prioridade, acao, pedido = self._seguinte(faltam, plano, erro)
        return prioridade, acao, pedido and self._abrir_trabalho(*pedido, plano)

    def _seguinte(self, faltam: list[int], plano: dict, erro: str):
        """(prioridade, ação da máquina, None) ou (None, None, (trabalho do diretor, cenas, texto)). Só olha, não muda nada."""
        if erro:
            return None, None, ("corrigir o plano", faltam, f"O plano.json foi recusado: {erro}. Corrija-o.")
        novas = [n for n in faltam if n not in plano or not self.rascunhos(n, plano)]
        if novas:
            livres = [n for n in novas if not self.objetos_barrados(n)]
            onde = "" if livres == novas else f" (só nas cenas {_lista(livres)})"
            posicao = (f"Se a cena tem um objeto em destaque, como a Lua ou o sol{onde}: uma ideia pede o objeto entre o título e a "
                       "legenda, com a parte de cima vazia; a outra mostra o assunto sem esse objeto. ") if livres else ""
            return None, None, ("escrever as ideias", novas, (
                "Escreva o plano.json com 2 ideias diferentes por cena e 1 semente. Se ele já existe, mantenha o que está lá e acrescente "
                f"as ideias novas ao fim de “prompts”. {posicao}Não gere imagens: o comando gera os rascunhos."))
        sem_escolha = [n for n in faltam if not self._escolha(n, plano)]
        if any(not self._rascunhada(n, plano) for n in sem_escolha):
            return 4, lambda: self._rascunhar(sem_escolha, plano), None
        if sem_escolha:
            return None, None, ("escolher os rascunhos", sem_escolha, (
                "Abra as folhas rascunhos-cenaN.jpg e o zoom de cada candidato, em rascunhos/. Grave em “escolha” o [prompt, semente] "
                "aprovado. Só para a cena sem nenhum rascunho bom, acrescente ideias novas a “prompts” (o melhor) ou mais números a "
                "“sementes”, e deixe “escolha” como null. Se o título ou a legenda cobriu o objeto em destaque, registre em “reprovados”: "
                "{\"rascunho\": [prompt, semente], \"motivo\": \"coberto\", \"objeto\": \"a palavra do prompt\"}."))
        if any(not self._finalizada(n, plano) for n in faltam):
            return 3, lambda: self._finalizar(faltam, plano), None
        a_conferir = [n for n in faltam if plano[n]["final_conferido"] != plano[n]["escolha"]]
        if a_conferir:
            return None, None, ("conferir as imagens finais", a_conferir, (
                "Abra, em finais/, o -zoom.jpg e o -video.jpg de cada cena: a imagem de 8 passos muda em detalhes. Se estiver boa, copie "
                "a “escolha” para “final_conferido”. Se não, troque a “escolha” ou acrescente ideias com “escolha” null; se o texto cobriu o "
                "objeto em destaque, registre também em “reprovados”, com o motivo “coberto”."))
        return 0, lambda: self._abrir_revisao_das_imagens(faltam, plano), None

    # ---- diretor
    def _preparar_direcao(self) -> None:
        self.direcao.mkdir(parents=True, exist_ok=True)
        self._escrever(self.direcao / "roteiro.md", self._roteiro(True))
        self._escrever_vetos()
        if not (plano := self.direcao / "plano.json").exists():  # já com o campo que o diretor preenche ao terminar
            self._escrever(plano, '{"terminei": null, "cenas": {}}\n')

    def _escrever_vetos(self) -> None:
        t = ["# Vetos", ""]
        for n in self.cenas:
            c = self.cena(n)
            t += [f"- Cena {n}: {m}" for m in c["motivos"]]
            if self.sem_pessoas(n):
                t.append(f"- Cena {n}: a partir de agora, só ideias SEM PESSOAS (nem rosto, nem parte do corpo).")
            if o := self.objetos_barrados(n):
                t.append(f"- Cena {n}: o texto já cobriu “{_lista(o)}” em {RODADAS_COBERTO} rodadas. A partir de agora, só ideias novas SEM isso.")
        self._escrever(self.direcao / "vetos.md", "\n".join(t) + "\n")

    def _escrever(self, caminho: Path, texto: str) -> None:
        dados = texto.encode("utf-8")
        if not caminho.exists() or caminho.read_bytes() != dados:
            self.pasta.gravar(caminho, dados)

    def _roteiro(self, com_prompt: bool, tempos: dict | None = None) -> str:
        t = [f"# {' '.join(self.pedido.titulo.split())}", ""]
        for i, c in enumerate(self.pedido.cenas, 1):
            quando = f", de {relatorio.tempo(tempos[i][0])} a {relatorio.tempo(tempos[i][1])}" if tempos else ""
            t += [f"## Cena {i}{quando}", "", f"Narração: {c.narracao}", "", f"Texto na tela: {c.texto_na_tela}", ""]
            if i not in self.cenas:
                t += ["Esta cena é um cartão, sem imagem.", ""]
            elif com_prompt:
                t += [f"Prompt do roteiro: {c.prompt_imagem}", ""]
        return "\n".join(t)

    # Um diretor por pedido: enquanto o trabalho dele está aberto, nenhum outro é pedido, mesmo com o plano pela metade.
    def _abrir_trabalho(self, oque: str, cenas: list[int], texto: str, plano: dict) -> Passo:
        d = self.estado["diretor"]
        self._anotar_mostrados(oque, cenas, plano)
        self._escrever_vetos()  # de novo: a regra do objeto pode ter começado ao fechar o trabalho anterior
        d["n"] = max(d["n"], self.sinal if type(self.sinal) is int else 0) + 1  # nunca um número que já esteja no plano
        antes = [f"O trabalho anterior terminou sem resolver (tentativa {d['tentativas']} de {TENTATIVAS_DIRETOR}): {d['porque']}."
                 ] if d["tentativas"] else []
        recusas = [r + "." for n in cenas for r in self._recusas(n, plano) if r not in d["porque"]]
        vetos = [f"A cena {n} já foi vetada {self.cena(n)['vetos']} vez(es); leia vetos.md." for n in cenas if self.cena(n)["vetos"]]
        vazias = [f"A cena {n} agora é SEM PESSOAS: nem rosto, nem parte do corpo, nem palavras como woman, face ou hands."
                  for n in cenas if self.sem_pessoas(n)]
        cobertas = [f"Na cena {n}, o texto cobriu “{_lista(o)}” em {RODADAS_COBERTO} rodadas: ideia nova, só SEM isso. Mostre o assunto de outro jeito; "
                    "mudar a semente ou a redação não vale. Um rascunho já pintado e não coberto ainda pode ser escolhido."
                    for n in cenas if (o := self.objetos_barrados(n))]
        dizer = [r + "." for r in d.pop("dizer", [])]
        fim = f"Quando tudo estiver pronto, e só então, grave “terminei”: {d['n']} no plano.json."
        d["aberto"] = {"n": d["n"], "oque": oque, "cenas": cenas, "terminou": False, "refeito": 0,
                       "recusas": [r for n in cenas for r in self._recusas(n, plano)],
                       "escolhas": {str(n): plano[n]["escolha"] for n in cenas if n in plano},
                       "texto": " ".join([f"Pasta: {self.direcao}. Leia roteiro.md.", f"Cenas: {_lista(cenas)}.", *antes, texto,
                                          *recusas, *vetos, *vazias, *cobertas, *dizer, fim])}
        self.gravar()
        return self._passo_do_diretor(d["aberto"])

    def _passo_do_diretor(self, t: dict, situacao: str = "", alerta: str = "") -> Passo:
        fim = shlex.quote(f"{self.pedido.arquivo}:{t['n']}")
        return Passo(f"{self.nome}:diretor:{t['n']}", "diretor-visual", f"{t['oque']} (cenas {_lista(t['cenas'])})", self.direcao,
                     t["texto"], situacao, f"--diretor-terminou {fim}", alerta)

    def _terminou(self, t: dict, plano: dict, erro: str) -> bool:
        """Quem diz é o diretor, no plano, ou a sessão, quando o agente acaba. Um plano sem o campo “terminei” só conta se
        resolver todas as cenas pedidas."""
        if t["terminou"] or self.sinal is not SEM_CAMPO:
            return t["terminou"] or (type(self.sinal) is int and self.sinal == t["n"])
        return not erro and not self._sem_resolver(t, plano)

    def _sem_resolver(self, t: dict, plano: dict) -> list[int]:
        return [n for n in t["cenas"] if not self._resolvida(n, plano, t["escolhas"].get(str(n)))]

    def _resolvida(self, n: int, plano: dict, antes: list | None) -> bool:
        """O diretor deu à máquina algo novo para fazer nesta cena, ou confirmou a imagem final?"""
        if n not in plano:
            return False
        if self._escolha(n, plano):
            return plano[n]["escolha"] != antes or plano[n]["final_conferido"] == plano[n]["escolha"]
        return any(not self._pronto("rascunho", t) for t in self.rascunhos(n, plano).values())

    def _recusas(self, n: int, plano: dict) -> list[str]:
        """As ideias que as regras “sem pessoas” e “objeto coberto” barram, com a palavra."""
        if n not in plano:
            return []
        ideias, barrados = list(enumerate(plano[n]["prompts"], 1)), self.objetos_barrados(n)
        gente = [f"cena {n}: a ideia {k} (“{q}”) foi recusada pela palavra “{m[0]}”"
                 for k, q in ideias if (m := _GENTE.search(q))] if self.cena(n)["vetos"] >= VETOS_SEM_PESSOAS else []
        return gente + [f"cena {n}: a ideia {k} (“{q}”) foi recusada: tem “{o}”, que o texto já cobriu em {RODADAS_COBERTO} rodadas"
                        for k, q in ideias if (o := next((o for o in barrados if _tem(o, q)), None))
                        and not any(x[0] == q for x in self.cena(n)["mostrados"])]

    def _motivo(self, n: int, plano: dict) -> str:
        if n not in plano:
            return f"cena {n}: não está no plano.json"
        porque, e = self._recusas(n, plano), plano[n]["escolha"]
        if self._escolha(n, plano):
            porque.append(f"cena {n}: a imagem final não foi confirmada nem trocada")
        elif e and [plano[n]["prompts"][e[0] - 1], e[1]] in self.cena(n)["vetadas"]:
            porque.append(f"cena {n}: a escolha {e} é uma imagem já vetada")
        elif e and [plano[n]["prompts"][e[0] - 1], e[1]] in [x[:2] for x in self.cena(n)["cobertos"]]:
            porque.append(f"cena {n}: a escolha {e} é um rascunho que você reprovou porque o texto cobre o objeto")
        elif e and not porque:
            porque.append(f"cena {n}: a escolha {e} é uma semente nova de uma ideia com o objeto que o texto cobriu em {RODADAS_COBERTO} rodadas")
        elif not e:
            porque.append(f"cena {n}: nenhuma escolha feita e nenhuma ideia ou semente nova que possa ser pintada")
        return "; ".join(porque)

    def _porque(self, t: dict, plano: dict, erro: str) -> str:
        return f"o plano.json foi recusado: {erro}" if erro else "; ".join(self._motivo(n, plano) for n in self._sem_resolver(t, plano))

    def _fechar(self, t: dict, plano: dict, erro: str) -> None:
        """O diretor terminou. Se não resolveu, conta uma tentativa; no limite, o pedido para em vez de repetir para sempre."""
        mudou = self._anotar_cobertos(plano)
        d, porque = self.estado["diretor"], self._porque(t, plano, erro)
        if porque and mudou and not erro:  # a regra do objeto começou agora, e ele não tinha como saber: não gasta uma tentativa
            d.update(aberto=None, porque="")
            return self.gravar()
        d.update(aberto=None, porque=porque, tentativas=d["tentativas"] + 1 if porque else 0)
        if d["tentativas"] >= TENTATIVAS_DIRETOR:
            self._parar(f"O diretor-visual terminou {TENTATIVAS_DIRETOR} vezes seguidas sem resolver o trabalho “{t['oque']}”. "
                        f"Na última: {porque}.")
        self.gravar()

    def _esperar_diretor(self, t: dict, faltam: list[int], plano: dict, erro: str):
        """Ele ainda trabalha: nada do plano é usado. Só é refeito o que ele precisa abrir, se tiver sumido da pasta."""
        _, _, pedido = self._seguinte(faltam, plano, erro)
        situacao = (f"o plano.json de agora ainda não resolve: {pedido[0]} (cenas {_lista(pedido[1])}). {self._porque(t, plano, erro)}"
                    if pedido else "falta só o diretor dizer que terminou")
        recusas = [r for n in t["cenas"] for r in self._recusas(n, plano) if r not in t["recusas"]]
        if t["refeito"]:
            situacao += ". Os arquivos que ele abre tinham sumido e foram refeitos"
        alerta = f"{self.nome}:alerta:{resumo([t['n'], t['refeito'], recusas])}" if recusas or t["refeito"] else ""
        passo = self._passo_do_diretor(t, situacao, alerta)

        def refazer(fazer, *args):
            fazer(*args)
            t["refeito"] += 1
        if t["oque"] == "escolher os rascunhos":
            sumiram = [n for n in t["cenas"] if n in plano and (r := self.rascunhos(n, plano)) and not self._rascunhada(n, plano)
                       and all(self._pronto("rascunho", x) for x in r.values())]
            if sumiram:
                return 4, lambda: refazer(self._rascunhar, sumiram, plano, False), passo
        if t["oque"] == "conferir as imagens finais" and all(n in plano and plano[n]["escolha"] == t["escolhas"][str(n)] for n in t["cenas"]):
            if all(self._escolha(n, plano) and self._pronto("imagem", self._final(n, plano)) for n in faltam if n in plano) and any(
                    not self._finalizada(n, plano) for n in t["cenas"]):
                return 3, lambda: refazer(self._finalizar, [n for n in faltam if n in plano], plano), passo
        return None, None, passo

    # O diretor só é chamado quando o que ele vai abrir existe: o bloco pode ter acabado entre a pintura e a folha.
    def _rascunho(self, n: int, k: int, s: int) -> Path:
        return self.direcao / "rascunhos" / f"cena{n}-p{k}-s{s}.png"

    def _igual(self, tipo: str, tarefa: dict, copia: Path) -> bool:
        item = self._pronto(tipo, tarefa)
        return bool(item) and arquivo_comum(copia) and sha256_arquivo(copia) == item["sha256"]

    def _rascunhada(self, n: int, plano: dict) -> bool:
        """A folha é gravada por último e mostra todas as opções."""
        folha = self.direcao / f"rascunhos-cena{n}.jpg"
        return folha.exists() and all(self._igual("rascunho", t, c := self._rascunho(n, *ks)) and folha.stat().st_mtime_ns >= c.stat().st_mtime_ns
                                      for ks, t in self.rascunhos(n, plano).items())

    def _finalizada(self, n: int, plano: dict) -> bool:
        copia = self.direcao / "finais" / f"cena{n}.png"
        return self._igual("imagem", self._final(n, plano), copia) and copia.with_name(f"cena{n}-video.jpg").exists()

    def _rascunhar(self, cenas: list[int], plano: dict, nova_rodada: bool = True) -> None:
        from producao import direcao
        tarefas = {n: self.rascunhos(n, plano) for n in cenas}
        novas = [n for n in cenas if not self._rascunhada(n, plano)]
        for n in novas:
            if nova_rodada and self.cena(n)["rodadas"] >= RODADAS_PARAR:
                return self._parar(f"A cena {n} teve {RODADAS_PARAR} rodadas de rascunhos e o diretor-visual não aprovou nenhum.")
        self.p._completar("rascunho", [t for n in novas for t in tarefas[n].values()])
        for n in novas:
            itens = []
            for (k, s), t in tarefas[n].items():
                destino = self._copiar("rascunho", t, self._rascunho(n, k, s))
                direcao.zoom(destino, destino.with_name(f"{destino.stem}-zoom.jpg"))
                itens.append((f"cena {n} · prompt {k} · semente {s}", destino))
            direcao.folha(itens, self.pedido.cenas[n - 1].texto_na_tela, self.direcao / f"rascunhos-cena{n}.jpg")
            self.cena(n)["rodadas"] += nova_rodada

    def _copiar(self, tipo: str, tarefa: dict, destino: Path) -> Path:
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.p.itens.arquivo(tipo, tarefa["chave"]), destino)
        return destino

    def _ver(self, n: int, png: Path) -> None:
        """O que os agentes abrem: os pedaços ampliados e o quadro como no vídeo."""
        from producao import direcao
        direcao.zoom(png, png.with_name(f"{png.stem}-zoom.jpg"))
        direcao.como_no_video(png, self.pedido.cenas[n - 1].texto_na_tela).save(png.with_name(f"{png.stem}-video.jpg"), quality=92)

    def _finalizar(self, cenas: list[int], plano: dict) -> None:
        self.p._completar("imagem", [self._final(n, plano) for n in cenas])
        shutil.rmtree(self.direcao / "finais", ignore_errors=True)
        for n in cenas:
            self._ver(n, self._copiar("imagem", self._final(n, plano), self.direcao / "finais" / f"cena{n}.png"))

    # ---- voz e montagem
    def _voz(self) -> None:
        self.p._narrar(Escolhas(self.pasta, self.pedido.id).itens("frase", frases_do_pedido(self.pedido)))

    def _montar(self) -> None:
        """Usa o próprio arquivo aprovado: a chave é a mesma, e a fila confere o SHA-256 antes de montar."""
        escolhas = Escolhas(self.pasta, self.pedido.id)
        for i in self.cenas.values():
            escolhas.versoes["imagem"].pop(i.marca, None)
        self.pasta.gravar_registro(escolhas.caminho, escolhas.versoes)
        Direcao(self.pasta, self.pedido.id).gravar({i.marca: self.cena(n)["aprovada"] for n, i in self.cenas.items()})
        anterior, self.p = self.p, self._nova()  # o relatório de uma montagem não herda o da anterior
        self.p.continuar(anterior.etapas, list(anterior.novos), self.estado["inicio"])
        rel = self.p.executar()
        video = self.pasta.saida / rel["video"]["arquivo"]
        if rel["revisao"]["aprovado"]:
            return self._entregar(rel)
        pasta = self._pasta_da_revisao("video")
        shutil.copyfile(video, pasta / f"video{aprovacao.MARCA}.mp4")
        inicios = [c["inicio_s"] for c in rel["cenas"]] + [rel["video"]["duracao_s"]]
        tempos = {i: (inicios[i - 1], inicios[i]) for i in range(1, len(inicios))}
        midia.ffmpeg("-i", str(video), "-vf", "fps=1,scale=360:-2,tile=5x3:padding=8:color=white", "-q:v", "3", str(pasta / "segundos-%02d.jpg"))
        for i, (de, ate) in tempos.items():
            for parte, s in (("comeco", de + 0.1), ("fim", max(de, ate - 0.2))):
                midia.ffmpeg("-ss", f"{s:.2f}", "-i", str(video), "-frames:v", "1", "-q:v", "2", str(pasta / f"cena{i}-{parte}.jpg"))
        falas = [f"- {relatorio.tempo(f['inicio_s'])} a {relatorio.tempo(f['fim_s'])}: {f['texto']}" for f in rel["frases"]]
        self._escrever(pasta / "roteiro.md", self._roteiro(False, tempos) + "\n## Falas\n\n" + "\n".join(falas) + "\n")
        self._abrir_revisao("video", pasta, list(range(1, len(self.pedido.cenas) + 1)), {"video": rel["video"]["sha256"]})

    # ---- revisor
    def _pasta_da_revisao(self, tipo: str) -> Path:
        self.estado["revisoes"] += 1
        pasta = self.pasta.trabalho / "revisao" / f"{self.nome}-{tipo}-{self.estado['revisoes']}"
        shutil.rmtree(pasta, ignore_errors=True)
        pasta.mkdir(parents=True)
        return pasta

    def _abrir_revisao(self, tipo: str, pasta: Path, cenas: list[int], arquivos: dict) -> None:
        """Só depois de a pasta estar completa."""
        self.estado["revisao"] = {"tipo": tipo, "pasta": pasta.name, "cenas": cenas, "arquivos": arquivos}

    def _abrir_revisao_das_imagens(self, cenas: list[int], plano: dict) -> None:
        """A pasta não diz qual foi o prompt, a ideia, a semente nem o que o diretor achou."""
        arquivos = {}
        for n in cenas:
            tarefa = self._final(n, plano)
            arquivos[str(n)] = {"prompt": tarefa["prompt"], "semente": tarefa["semente"],
                                "sha256": self._pronto("imagem", tarefa)["sha256"]}
        pasta = self._pasta_da_revisao("imagens")
        for n in cenas:
            self._ver(n, self._copiar("imagem", self._final(n, plano), pasta / f"cena{n}.png"))
        self._escrever(pasta / "roteiro.md", self._roteiro(False))
        self._abrir_revisao("imagens", pasta, cenas, arquivos)

    def _mudou(self, r: dict, pasta: Path) -> bool:
        """O que o revisor viu ainda é o que está para ser usado?"""
        esperado = {f"video{aprovacao.MARCA}.mp4": r["arquivos"]["video"]} if r["tipo"] == "video" else {
            f"cena{n}.png": a["sha256"] for n, a in r["arquivos"].items()}
        return any(not arquivo_comum(pasta / f) or sha256_arquivo(pasta / f) != sha for f, sha in esperado.items())

    def _em_revisao(self):
        r = self.estado["revisao"]
        pasta = self.pasta.trabalho / "revisao" / r["pasta"]
        if self._mudou(r, pasta):
            return 0, self._descartar_revisao, None
        parecer, porque, texto = pasta / "parecer.md", "", ""
        if parecer.exists():
            try:
                texto = parecer.read_text(encoding="utf-8")
                veredito = aprovacao.ler_parecer(texto, r["cenas"])
                return 0, lambda: self._julgar(r, texto, *veredito), None
            except (OSError, ValueError) as e:
                porque = f" A resposta anterior não valeu: {e}. Dê a resposta completa de novo."
        o_que = "o vídeo" if r["tipo"] == "video" else "as imagens"
        como = ("Abra as folhas segundos-*.jpg, os quadros cenaN-comeco.jpg e cenaN-fim.jpg e confira o MP4 com o ffmpeg."
                if r["tipo"] == "video" else "Para cada cena, abra o cenaN-zoom.jpg e o cenaN-video.jpg.")
        return None, None, Passo(f"{self.nome}:revisor:{r['pasta']}:{resumo([porque, texto])}", "revisor-visual", f"julgar {o_que} (cenas {_lista(r['cenas'])})", pasta, (
            f"Julgue {o_que} desta pasta, e leia só ela: {pasta}. O roteiro está em roteiro.md. {como} Cenas a julgar: "
            f"{_lista(r['cenas'])}. Responda com a tabela, uma linha por cena, e a última linha com o veredito.{porque}"))

    def _descartar_revisao(self) -> None:
        self.avisar("  os arquivos em revisão mudaram; a revisão recomeça")
        self.estado["revisao"] = None

    def _julgar(self, r: dict, texto: str, aprovado: bool, vetadas: dict[int, str]) -> None:
        self.estado["revisao"] = None
        if r["tipo"] == "video":
            if aprovado:
                aprovacao.aprovar(self.pasta, self.nome, r["arquivos"]["video"], texto)
                self.avisar("  revisor-visual: VÍDEO APROVADO")
                return
            if not vetadas:
                return self._parar(f"O revisor-visual vetou o vídeo por um motivo que não é de imagem. O parecer está em trabalho/revisao/{r['pasta']}/parecer.md.")
        else:
            for n in r["cenas"]:
                if n not in vetadas:
                    self.cena(n)["aprovada"] = r["arquivos"][str(n)]
        self.vetar({n: m for n, m in vetadas.items() if n in self.cenas}, r)
        if cartoes := [n for n in vetadas if n not in self.cenas]:
            self._parar(f"O revisor-visual vetou a cena {_lista(cartoes)}, que é um cartão sem imagem: o defeito está no texto. O parecer está em trabalho/revisao/{r['pasta']}/parecer.md.")

    def vetar(self, cenas: dict[int, str], r: dict) -> None:
        quem = "revisor-visual" + (", no vídeo" if r["tipo"] == "video" else "")
        for n, motivo in cenas.items():
            c = self.cena(n)
            imagem = c["aprovada"] if r["tipo"] == "video" else r["arquivos"][str(n)]  # a que ele viu
            c["vetadas"].append([imagem["prompt"], imagem["semente"]])
            c.update(vetos=c["vetos"] + 1, aprovada=None, rodadas=0)
            c["motivos"].append(f"veto {c['vetos']}, {quem}: {motivo or 'sem detalhe'}")
            self.avisar(f"  cena {n}: vetada pelo {quem} ({c['vetos']} de {VETOS_PARAR})")
            if c["vetos"] >= VETOS_PARAR:
                self._parar(f"A cena {n} foi vetada {c['vetos']} vezes, a última já com uma ideia sem pessoas. "
                            f"Motivos: {'; '.join(c['motivos'])}. Nenhuma imagem com defeito foi usada.")

    def _parar(self, motivo: str) -> None:
        self.estado["parado"] = " ".join(filter(None, [self.estado["parado"], motivo]))

    def recusar(self, cenas: list[int], motivo: str) -> None:
        """O usuário não gostou da imagem: a decisão é dele, e a contagem recomeça. Sem cenas, só retoma um pedido parado."""
        if fora := [n for n in cenas if n not in self.cenas]:
            raise ErroProducao(f"{self.pedido.arquivo} não tem imagem na cena {_lista(fora)}")
        self.estado.update(revisao=None, parado=None)
        self.estado["diretor"].update(tentativas=0, porque="")  # um trabalho aberto continua: o diretor dele ainda pode estar ativo
        if not cenas:
            for c in self.estado["cenas"].values():
                c.update(vetos=min(c["vetos"], VETOS_PARAR - 1), rodadas=0)
            return self.gravar()
        aprovacao.anular(self.pasta, self.nome)
        for n in cenas:
            c = self.cena(n)
            if c["aprovada"]:
                c["vetadas"].append([c["aprovada"]["prompt"], c["aprovada"]["semente"]])
            c.update(vetos=0, rodadas=0, aprovada=None, conta_desde=max((r for *_, r in c["mostrados"]), default=0))
            c["motivos"].append(f"recusada pelo usuário: {motivo or 'sem detalhe'}")
        if arquivo_comum(self.p._registro()) and (rel := relatorio.ler(self.pasta, self.nome)) and rel["video"]:
            self._desmarcar(rel)
        self.gravar()

    def diretor_terminou(self, n: int) -> None:
        """O agente acabou, com ou sem o “terminei”. O número evita fechar o trabalho de um diretor mais novo."""
        t = self.estado["diretor"]["aberto"]
        if t and t["n"] == n:
            t["terminou"] = True
            self.gravar()

    def _desmarcar(self, rel: dict) -> None:
        nome = self.nome + ("-REVISAR" if rel["pendencias"] else "")
        atual, final = self.pasta.saida / rel["video"]["arquivo"], f"{nome}{aprovacao.MARCA}"
        if arquivo_comum(atual):
            self.pasta.publicar(atual, self.pasta.saida / f"{final}.mp4")
        relatorio.gravar(self.pasta, self.nome, relatorio.marcar(rel, final, False, True))
        self.p.leve().unlink(missing_ok=True)

    # ---- entrega
    def _video_aprovado(self) -> Passo | None:
        """Pronto para mostrar: o MP4 na pasta é o que o revisor aprovou, e a cópia leve existe."""
        rel = relatorio.ler(self.pasta, self.nome)
        if not rel or not rel["video"] or not (rel.get("revisao") or {}).get("aprovado"):
            return None
        video = self.pasta.saida / rel["video"]["arquivo"]
        if (not arquivo_comum(video) or not arquivo_comum(self.p.leve()) or sha256_arquivo(video) != rel["video"]["sha256"]
                or not aprovacao.aprovado(self.pasta, self.nome, rel["video"]["sha256"])
                or any(not self._aprovada(n) for n in self.cenas)):
            return None
        arquivos = [video, self.p.leve(), self.pasta.saida / f"{self.nome}-relatorio.txt", self.pasta.saida / f"{self.nome}-parecer.md"]
        if rel["folha"]:
            arquivos.insert(2, self.pasta.saida / rel["folha"]["arquivo"])
        ouvir = (f" Há {len(rel['pendencias'])} frase(s) para o usuário ouvir antes de publicar: estão no relatório."
                 if rel["pendencias"] else "")
        return Passo(f"{self.nome}:entregar:{rel['video']['sha256']}", "sessão", "entregar ao usuário, que decide se publica", self.pasta.saida,
                     "Envie: " + ", ".join(a.name for a in arquivos) + "." + ouvir)

    def _entregar(self, rel: dict) -> None:
        self._copia_leve(self.pasta.saida / rel["video"]["arquivo"], rel["video"]["duracao_s"])
        parecer = self.pasta.ler_registro(self.pasta.trabalho / "aprovacoes" / f"{self.nome}.json")["parecer"]
        self.pasta.gravar(self.pasta.saida / f"{self.nome}-parecer.md",
                          f"Arquivo visto: SHA-256 {rel['video']['sha256']}\n\n{parecer.strip()}\n".encode("utf-8"))

    def _copia_leve(self, video: Path, dura: float) -> None:
        """540x960 com som, menor que 3 MB."""
        kbps = min(700, int(LEVE_MAX * 8 * 0.9 / 1000 / dura) - 64)
        for tentativa in (kbps, kbps * 2 // 3, kbps // 2):
            tmp = self.pasta.temporario(".mp4")
            midia.ffmpeg("-i", str(video), "-vf", "scale=540:960", "-c:v", "libx264", "-preset", "medium", "-b:v", f"{tentativa}k",
                         "-maxrate", f"{tentativa}k", "-bufsize", f"{tentativa}k", "-c:a", "aac", "-b:a", "64k", "-ac", "1",
                         "-movflags", "+faststart", str(tmp))
            if tmp.stat().st_size < LEVE_MAX:
                self.pasta.publicar(tmp, self.p.leve())
                return
            tmp.unlink()
        raise ErroProducao("a cópia leve não coube em 3 MB; o vídeo é longo demais para ela")

    # ---- previsão e resumo
    def falta(self) -> dict[str, int]:
        """Quanto ainda há para gerar, contando 2 rascunhos por cena sem escolha."""
        try:
            plano = self.plano()
        except PlanoInvalido:
            plano = {}
        conta = {"frases": 0 if self.p.voz_pronta() else len(frases_do_pedido(self.pedido)), "rascunho": 0, "imagem": 0}
        for n in (n for n in self.cenas if not self._aprovada(n)):
            if n in plano and self._escolha(n, plano):
                conta["imagem"] += not self._pronto("imagem", self._final(n, plano))
                continue
            tarefas = self.rascunhos(n, plano) if n in plano else {}
            conta["rascunho"] += sum(not self._pronto("rascunho", t) for t in tarefas.values()) if tarefas else 2
            conta["imagem"] += 1
        return conta

    def linha(self, situacao: str | None = None, detalhe: str = "") -> dict:
        rel = relatorio.ler(self.pasta, self.nome)
        video = rel["video"]["arquivo"] if rel and rel["video"] and (self.pasta.saida / rel["video"]["arquivo"]).exists() else None
        return {"arquivo": self.pedido.arquivo, "situacao": situacao or rel["situacao"], "video": video, "detalhe": detalhe}


def _lista(cenas) -> str:
    return ", ".join(map(str, cenas))


def previsao(faltas: list[dict[str, int]], rapido: bool) -> str:
    seg = IMAGEM_S[rapido]
    voz = sum(f["frases"] for f in faltas) * FRASE_S
    rascunhos, finais = (sum(f[t] for f in faltas) * seg[t] for t in ("rascunho", "imagem"))
    n = len(faltas)
    total = voz + rascunhos + finais + n * (MONTAGEM_S + AGENTES_S)
    return (f"{n} vídeo(s), cerca de {round(total / 60)} min sem nenhum veto: voz {round(voz / 60)}, rascunhos {round(rascunhos / 60)}, "
            f"imagens finais {round(finais / 60)}, montagem {round(n * MONTAGEM_S / 60)}, agentes {round(n * AGENTES_S / 60)} (estimativa)")


class _Fila:
    def __init__(self, pasta: Pasta, trava: int, gerador: str, prazo: Prazo, avisar):
        self.pasta, self.avisar, self.prazo = pasta, avisar, prazo
        self.caminho = pasta.trabalho / "producao" / "fila.json"
        self.geral = pasta.ler_registro(self.caminho) or {"avisados": [], "mesmo_assim": []}
        self.linhas, self.conducoes, self.falhas = {}, [], {}
        for caminho, pedido, linha, conflito in triar(pasta):
            arquivo = pedido.arquivo if pedido else caminho.name
            if linha:
                self.linhas[arquivo] = linha
                avisar(f"{arquivo}\n  {relatorio.linha(linha)}")
                continue
            self.linhas[arquivo] = None
            try:
                self.conducoes.append(Conducao(pasta, trava, pedido, caminho, conflito, gerador, prazo, avisar))
            except ErroProducao as e:
                self._falhou(arquivo, str(e))

    def _falhou(self, arquivo: str, erro: str) -> None:
        self.linhas[arquivo] = {"arquivo": arquivo, "situacao": "falha", "video": None, "detalhe": erro}
        self.falhas[arquivo] = erro
        self.avisar(f"{arquivo}\n  FALHA: {erro}")

    def proteger(self, c: Conducao, fazer):
        """Um pedido com problema não derruba os outros. Só o fim do bloco e a interrupção passam."""
        try:
            return fazer()
        except Pausa:
            raise
        except ErroProducao as e:
            self._falhou(c.pedido.arquivo, str(e))
        except Exception as e:
            with open(self.pasta.logs / "erros.log", "a", encoding="utf-8") as f:
                f.write(f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} {c.pedido.arquivo}\n{traceback.format_exc()}\n")
            detalhe = f"não foi possível usar a pasta ({e.strerror})" if isinstance(e, OSError) else f"erro inesperado ({type(e).__name__})"
            self._falhou(c.pedido.arquivo, f"{detalhe}; veja trabalho/logs/erros.log")
        finally:
            limpar(self.pasta.tmp)
        return None

    def achar(self, arquivo: str) -> Conducao:
        if c := next((c for c in self.ativos() if c.pedido.arquivo == arquivo), None):
            return c
        raise ErroProducao(f"não há um pedido em produção com o nome {arquivo}")

    def ativos(self) -> list[Conducao]:
        return [c for c in self.conducoes if c.pedido.arquivo not in self.falhas]

    def gravar(self) -> None:
        self.caminho.parent.mkdir(exist_ok=True)
        self.pasta.gravar_registro(self.caminho, self.geral)

    def passar(self) -> tuple[int | None, list[Passo]]:
        """Um passo da máquina, no pedido mais adiantado. Devolve o código de saída quando é hora de parar."""
        acoes, passos = [], []
        for i, c in enumerate(self.ativos()):
            if (r := self.proteger(c, c.proximo)) is None:
                continue
            prioridade, acao, passo = r
            if acao:
                acoes.append((prioridade, i, c, acao))
            if passo:
                passos.append(passo)
            self._anotar(c, passo)
        if any(x and x not in self.geral["avisados"] for p in passos for x in (p.id, p.alerta)):
            return AGENTE, passos
        if not acoes:
            return (AGENTE if any(":entregar:" not in p.id and ":parado:" not in p.id for p in passos) else 0), passos
        if self.prazo.acabou():
            return BLOCO, passos
        _, _, c, acao = min(acoes, key=lambda x: x[:2])
        self.avisar(f"{c.pedido.arquivo}")

        def fazer():
            # Grava também quando o bloco acaba no meio: os tempos e o que ficou pronto entram no relatório.
            try:
                acao()
            finally:
                c.gravar()
        try:
            self.proteger(c, fazer)
        except Pausa:
            return BLOCO, passos
        return None, passos

    def _anotar(self, c: Conducao, passo: Passo | None) -> None:
        if passo and ":entregar:" in passo.id:
            linha = c.linha(None, "VÍDEO APROVADO pelo revisor-visual")
        elif c.estado["parado"]:
            linha = c.linha("parado", c.estado["parado"])
        else:
            linha = c.linha("aguardando", f"{passo.quem}: {passo.oque}" if passo else "em produção")
        self.linhas[c.pedido.arquivo] = linha

    def resumo(self) -> list[dict]:
        linhas = [x for x in self.linhas.values() if x]
        gravar_resumo(self.pasta, linhas, self.avisar)
        return linhas


def _mostrar(passos: list[Passo], avisados: list[str], avisar) -> None:
    avisar("\nPRÓXIMOS PASSOS")
    for p in passos:
        avisar(f"\n{'[novo]' if p.id not in avisados else '[já avisado]'} {p.quem}: {p.oque}")
        avisar(f"  pasta: {p.pasta}")
        if p.situacao:
            avisar(f"  situação: {p.situacao}")
        avisar(f"  {'texto para o agente' if p.quem != 'sessão' else 'o que fazer'}: {p.texto}")
        if p.ao_terminar:
            avisar(f"  quando este agente terminar, rode de novo com: {p.ao_terminar}")
        if p.quem == "revisor-visual":
            avisar(f"  salve a resposta dele, sem mudar nada, em: {p.pasta / 'parecer.md'}")


def produzir(raiz: Path, gerador: str = "real", minutos: float = MINUTOS, mesmo_assim: bool = False, recusa: tuple | None = None,
             terminou: list[tuple[str, int]] = (), avisar=print) -> tuple[int | None, list[dict]]:
    """(código, linhas do resumo). Código None: acabou, e as linhas dizem como. `recusa`: (arquivo, cenas, motivo).
    `terminou`: [(arquivo, número do trabalho do diretor)]."""
    prazo, pasta = Prazo.de(minutos), Pasta(raiz)
    pasta.preparar()
    trava = pasta.travar()
    try:
        fila = _Fila(pasta, trava, gerador, prazo, avisar)
        for arquivo, n in terminou:
            fila.achar(arquivo).diretor_terminou(n)
        if recusa:
            fila.achar(recusa[0]).recusar(*recusa[1:])
        rapido = all(c.p.geradores["imagem"].rapido() for c in fila.conducoes)
        falta = {c.nome: f for c in fila.ativos() if not c.estado["parado"] and (f := fila.proteger(c, c.falta)) and
                 (any(f.values()) or not c._video_aprovado())}
        faltas = list(falta.values())
        if faltas:
            avisar(f"Processador {'com' if rapido else 'SEM'} cálculo em 16 bits. Previsão: {previsao(faltas, rapido)}.")
        # O "sim" vale para os pedidos desta previsão, e não para os que chegarem depois.
        aceitos = fila.geral["mesmo_assim"] = sorted({*fila.geral["mesmo_assim"], *(falta if mesmo_assim else ())})
        fila.gravar()
        if not rapido and any(n not in aceitos and (f["rascunho"] or f["imagem"]) for n, f in falta.items()):
            avisar("\nPERGUNTE AO USUÁRIO e espere a resposta: este computador é o lento. Com o “sim” dele, rode de novo com "
                   f"--mesmo-assim. Num computador com 16 bits seriam: {previsao(faltas, True)}. Uma sessão nova pode cair em um.")
            return RESPOSTA, fila.resumo()
        while True:
            codigo, passos = fila.passar()
            linhas = fila.resumo()
            if codigo is not None:
                break
        if passos:
            _mostrar(passos, fila.geral["avisados"], avisar)
        # Um pedido que falhou agora não perde os avisos: o agente dele pode estar trabalhando.
        vistos = {c.nome for c in fila.ativos()}
        fila.geral["avisados"] = [x for p in passos for x in (p.id, p.alerta) if x] + [a for a in fila.geral["avisados"] if a.split(":")[0] not in vistos]
        fila.gravar()
        if codigo == BLOCO:
            avisar(f"\nFim do bloco de {minutos:g} min. Está tudo guardado: rode o mesmo comando para continuar.")
        return codigo or None, linhas
    finally:
        pasta.destravar()
