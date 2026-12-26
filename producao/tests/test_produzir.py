"""`produzir` de ponta a ponta, com o gerador falso. O teste faz o papel dos agentes, só pelos arquivos."""
import json
import re
import shutil
import signal
import time

import pytest

from producao import aprovacao, produzir
from producao.arquivos import Pasta, sha256_arquivo

from .apoio import esperar, executar, gravar, iniciar, itens, midia_inteira, novo_pedido, relatorio, videos

AGENTE, BLOCO, RESPOSTA = 10, 11, 12


def rodar(pasta, *args, falso=None):
    return executar("produzir", pasta, "--gerador", "falso", *args, falso=falso)


def direcao(pasta, nome):
    return pasta / "trabalho" / "direcao" / nome


def escrever_plano(pasta, nome, cenas):
    (direcao(pasta, nome) / "plano.json").write_text(json.dumps({"cenas": cenas}, ensure_ascii=False), encoding="utf-8")


def ler_plano(pasta, nome):
    return json.loads((direcao(pasta, nome) / "plano.json").read_text(encoding="utf-8"))["cenas"]


def ideias(n, sufixo=""):
    return {str(i): {"prompts": [f"calm sea {i}{sufixo}", f"empty harbor {i}{sufixo}"]} for i in range(1, n + 1)}


def tabela(cenas, vetadas=()):
    linhas = [f"| {n} | mar calmo | {3 if n in vetadas else 9} | {'**VETADA**' if n in vetadas else '**APROVADA**'} | "
              f"{'mão com seis dedos' if n in vetadas else '-'} |" for n in cenas]
    fim = f"VÍDEO VETADO: cenas {', '.join(map(str, vetadas))}" if vetadas else "VÍDEO APROVADO"
    return "\n".join(["| Cena | O que se vê | Nota | Veredito | Motivo |", "|---|---|---|---|---|", *linhas, "", f"`{fim}`"])


def revisao(pasta, nome):
    estado = json.loads((pasta / "trabalho" / "producao" / f"{nome}.json").read_text(encoding="utf-8"))
    r = estado["revisao"]
    return r and (pasta / "trabalho" / "revisao" / r["pasta"], r["cenas"])


def dirigir(pasta, nome):
    """O diretor escolhe a primeira opção que ainda não escolheu e confere o final."""
    plano = ler_plano(pasta, nome)
    for c in plano.values():
        c["escolha"] = c["final_conferido"] = c.get("escolha") or [1, 1]
    escrever_plano(pasta, nome, plano)


def revisar(pasta, nome, vetadas=()):
    onde, cenas = revisao(pasta, nome)
    (onde / "parecer.md").write_text(tabela(cenas, vetadas), encoding="utf-8")
    return onde


def ate_a_revisao(pasta, nome, n=2):
    assert rodar(pasta)[0] == AGENTE
    escrever_plano(pasta, nome, ideias(n))
    assert rodar(pasta)[0] == AGENTE
    dirigir(pasta, nome)
    codigo, saida = rodar(pasta)
    assert codigo == AGENTE and "julgar as imagens" in saida, saida


def test_from_the_order_to_the_approved_video(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "[novo] diretor-visual: escrever as ideias (cenas 1, 2)" in saida and "Previsão" in saida
    assert "a calm sea" in (direcao(tmp_path, nome) / "roteiro.md").read_text(encoding="utf-8")
    # Enquanto o diretor pensa, a voz já sai; o mesmo aviso não interrompe de novo.
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "narração: 3 a gerar" in saida and "[já avisado]" in saida
    escrever_plano(tmp_path, nome, ideias(2))
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "rascunhos: 4 a gerar" in saida and "escolher os rascunhos" in saida  # 2 ideias x 1 semente
    d = direcao(tmp_path, nome)
    assert {p.name for p in d.glob("*.jpg")} == {"rascunhos-cena1.jpg", "rascunhos-cena2.jpg"}
    assert len(list((d / "rascunhos").glob("*.png"))) == len(list((d / "rascunhos").glob("*-zoom.jpg"))) == 4
    plano = ler_plano(tmp_path, nome)
    plano["1"]["escolha"], plano["2"]["escolha"] = [1, 1], [2, 1]
    escrever_plano(tmp_path, nome, plano)
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "imagens: 2 a gerar" in saida and "conferir as imagens finais" in saida
    for c in plano.values():
        c["final_conferido"] = c["escolha"]
    escrever_plano(tmp_path, nome, plano)
    assert "julgar as imagens" in rodar(tmp_path)[1] and not videos(tmp_path)
    onde = revisar(tmp_path, nome)
    vistas = {n: sha256_arquivo(onde / f"cena{n}.png") for n in (1, 2)}
    antes = itens(tmp_path)
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "montagem" in saida and "julgar o vídeo" in saida and "imagens:" not in saida
    # As imagens do vídeo são os próprios arquivos aprovados: nada foi pintado de novo.
    assert itens(tmp_path) == antes
    assert set(vistas.values()) <= {sha256_arquivo(p) for p in (tmp_path / "trabalho/itens/imagem").glob("*.png")}
    # Sem o "VÍDEO APROVADO", o nome e o relatório dizem isso.
    assert videos(tmp_path) == [f"{nome}-NAO-APROVADO.mp4"]
    texto = (tmp_path / "saida" / f"{nome}-relatorio.txt").read_text(encoding="utf-8")
    assert texto.startswith("NÃO APROVADO: ") and "Não publique" in texto and f"{nome}-NAO-APROVADO.mp4" in texto
    onde = revisar(tmp_path, nome)
    assert (onde / "segundos-01.jpg").is_file() and (onde / "cena2-fim.jpg").is_file()
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "VÍDEO APROVADO" in saida and "entregar ao usuário" in saida
    assert videos(tmp_path) == [f"{nome}-leve.mp4", f"{nome}.mp4"]
    video, leve = (tmp_path / "saida" / f"{nome}{s}.mp4" for s in ("", "-leve"))
    assert sha256_arquivo(video) == sha256_arquivo(onde / "video-NAO-APROVADO.mp4") and leve.stat().st_size < 3_000_000
    midia_inteira(leve)
    texto = (tmp_path / "saida" / f"{nome}-relatorio.txt").read_text(encoding="utf-8")
    assert "NÃO APROVADO" not in texto and f"VÍDEO APROVADO pelo revisor-visual, para o SHA-256 {sha256_arquivo(video)}" in texto
    assert "GERADOR FALSO" in texto and "narração: " in texto and ", 3 novo(s)" in texto  # o tempo de todos os blocos
    assert sha256_arquivo(video) in (tmp_path / "saida" / f"{nome}-parecer.md").read_text(encoding="utf-8")
    codigo, saida = rodar(tmp_path)
    assert codigo == 0 and "a gerar" not in saida and "montagem" not in saida
    assert rodar(tmp_path)[0] == 0


def test_the_reviewer_never_gets_the_opinion_of_the_director(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    ate_a_revisao(tmp_path, nome)
    (direcao(tmp_path, nome) / "parecer.md").write_text("adorei a cena 1", encoding="utf-8")
    codigo, saida = rodar(tmp_path)
    pedido = next(x for x in saida.splitlines() if "Julgue as imagens" in x)
    onde, _ = revisao(tmp_path, nome)
    assert str(onde) in pedido and "direcao" not in pedido
    assert {p.name for p in onde.iterdir()} == {"roteiro.md", *(f"cena{n}{s}" for n in (1, 2) for s in (".png", "-zoom.jpg", "-video.jpg"))}
    lido = pedido + (onde / "roteiro.md").read_text(encoding="utf-8")
    for segredo in ("harbor", "calm sea", "prompt", "semente", "adorei", "escolha", "Prompt"):
        assert segredo not in lido, segredo


def test_veto_redoes_only_that_scene_and_the_third_stops_the_order(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    ate_a_revisao(tmp_path, nome)
    revisar(tmp_path, nome, [2])
    antes = itens(tmp_path)
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "cena 2: vetada pelo revisor-visual (1 de 3)" in saida and "(cenas 2)" in saida
    assert "seis dedos" in (direcao(tmp_path, nome) / "vetos.md").read_text(encoding="utf-8")
    plano = ler_plano(tmp_path, nome)
    plano["2"].update(prompts=[*plano["2"]["prompts"], "portrait of a woman, close-up"], escolha=[3, 1])
    escrever_plano(tmp_path, nome, plano)
    codigo, saida = rodar(tmp_path)  # a escolha do diretor precisa de um rascunho visto antes
    assert codigo == AGENTE and "imagens: 1 a gerar" in saida and "conferir as imagens finais (cenas 2)" in saida
    dirigir(tmp_path, nome)
    assert "julgar as imagens (cenas 2)" in rodar(tmp_path)[1]
    assert antes.items() <= itens(tmp_path).items()  # a cena 1 não foi tocada
    revisar(tmp_path, nome, [2])
    # Depois do segundo veto: sem pessoas. Uma ideia com pessoa nem é pintada.
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "SEM PESSOAS" in saida
    plano = ler_plano(tmp_path, nome)
    plano["2"] = {"prompts": [*plano["2"]["prompts"][:0], "close-up of her face"]}
    escrever_plano(tmp_path, nome, plano)
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "a gerar" not in saida and "escrever as ideias" in saida
    plano["2"] = {"prompts": ["foggy mountain at dawn"], "escolha": [1, 1], "final_conferido": [1, 1]}
    escrever_plano(tmp_path, nome, plano)
    assert "julgar as imagens (cenas 2)" in rodar(tmp_path)[1]
    revisar(tmp_path, nome, [2])
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "este pedido parou" in saida and "vetada 3 vezes" in saida and "seis dedos" in saida
    codigo, saida = rodar(tmp_path)
    assert codigo == 1 and "PARADO" in (tmp_path / "saida/resumo.txt").read_text(encoding="utf-8") and not videos(tmp_path)
    # O usuário manda tentar de novo.
    codigo, saida = rodar(tmp_path, "--pedido", "pedido-1.json", "--recusar", "2", "--motivo", "quero um farol")
    assert codigo == AGENTE and "diretor-visual" in saida
    assert "quero um farol" in (direcao(tmp_path, nome) / "vetos.md").read_text(encoding="utf-8")


def test_a_stopped_or_bad_order_does_not_hold_the_next_one(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    outro = gravar(tmp_path, novo_pedido(id=2, titulo="Outro"))
    (tmp_path / "pedido-0.json").write_text("{", encoding="utf-8")
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "INVÁLIDO" in saida and saida.count("[novo] diretor-visual") == 2
    for n in (nome, outro):
        escrever_plano(tmp_path, n, ideias(2, n[7]))
    # O primeiro vai até o fim enquanto o segundo ainda espera o diretor.
    for _ in range(12):
        codigo, saida = rodar(tmp_path)
        assert codigo == AGENTE, saida
        if (tmp_path / "saida" / f"{nome}.mp4").exists():
            break
        dirigir(tmp_path, nome)
        if revisao(tmp_path, nome):
            revisar(tmp_path, nome)
    assert "entregar ao usuário" in saida and videos(tmp_path) == [f"{nome}-leve.mp4", f"{nome}.mp4"]
    assert not relatorio_existe(tmp_path, outro)
    (tmp_path / "trabalho/producao" / f"{nome}.json").write_text("{}", encoding="utf-8")
    codigo, saida = rodar(tmp_path)
    assert "está danificado" in saida and outro in saida  # o defeito de um não esconde o outro


def relatorio_existe(pasta, nome):
    return (pasta / "saida" / f"{nome}-relatorio.txt").exists()


def aprovado(pasta, nome):
    ate_a_revisao(pasta, nome)
    revisar(pasta, nome)
    assert "julgar o vídeo" in rodar(pasta)[1]
    revisar(pasta, nome)
    assert "entregar" in rodar(pasta)[1]


def test_approval_is_for_that_file_only(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    aprovado(tmp_path, nome)
    video = tmp_path / "saida" / f"{nome}.mp4"
    # Frase refeita: outro arquivo, sem aprovação, com qualquer comando.
    assert executar("refazer", tmp_path / "pedido-1.json", "--frase", 1)[0] == 0
    novo = relatorio(tmp_path, nome)
    assert not novo["revisao"]["aprovado"] and not aprovacao.aprovado(Pasta(tmp_path), nome, novo["video"]["sha256"])
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "julgar o vídeo" in saida
    assert videos(tmp_path) == [f"{nome}-NAO-APROVADO.mp4"] and not video.exists()
    # O usuário recusa uma cena já aprovada: volta ao diretor, e só ela.
    revisar(tmp_path, nome)
    assert "entregar" in rodar(tmp_path)[1]
    codigo, saida = rodar(tmp_path, "--pedido", "pedido-1.json", "--recusar", "1")
    assert codigo == AGENTE and "(cenas 1)" in saida and videos(tmp_path) == [f"{nome}-NAO-APROVADO.mp4"]
    assert (tmp_path / "saida" / f"{nome}-relatorio.txt").read_text(encoding="utf-8").startswith("NÃO APROVADO")


def test_changed_files_lose_the_approval(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    ate_a_revisao(tmp_path, nome)
    onde = revisar(tmp_path, nome)
    (onde / "cena1.png").write_bytes(b"outra")  # o parecer não vale para um arquivo que mudou
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "a revisão recomeça" in saida and "julgar as imagens" in saida
    revisar(tmp_path, nome)
    assert "julgar o vídeo" in rodar(tmp_path)[1]
    pasta = Pasta(tmp_path)
    aprovacao.aprovar(pasta, nome, "0" * 64, "VÍDEO APROVADO")  # aprovação de outro arquivo
    assert "julgar o vídeo" in rodar(tmp_path)[1] and videos(tmp_path) == [f"{nome}-NAO-APROVADO.mp4"]


def test_video_veto_goes_back_to_the_scene_or_stops_when_it_is_not_an_image(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    ate_a_revisao(tmp_path, nome)
    revisar(tmp_path, nome)
    rodar(tmp_path)
    shutil.copytree(tmp_path, tmp_path.with_name("outra"))
    revisar(tmp_path, nome, [1])
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "vetada pelo revisor-visual, no vídeo (1 de 3)" in saida and "(cenas 1)" in saida
    outra = tmp_path.with_name("outra")
    onde, cenas = revisao(outra, nome)
    (onde / "parecer.md").write_text(tabela(cenas).replace("VÍDEO APROVADO", "VÍDEO VETADO: som estourado"), encoding="utf-8")
    codigo, saida = rodar(outra)
    assert codigo == AGENTE and "não é de imagem" in saida and videos(outra) == [f"{nome}-NAO-APROVADO.mp4"]
    assert "julgar o vídeo" in rodar(outra, "--pedido", "pedido-1.json")[1]  # retoma


def test_slow_computer_asks_first_and_the_answer_is_for_that_order(tmp_path):
    gravar(tmp_path, novo_pedido())
    lento = {"lento": True}
    codigo, saida = rodar(tmp_path, falso=lento)
    assert codigo == RESPOSTA and "PERGUNTE AO USUÁRIO" in saida and "SEM cálculo em 16 bits" in saida
    assert not itens(tmp_path) and "[novo]" not in saida
    assert rodar(tmp_path, falso=lento)[0] == RESPOSTA
    assert rodar(tmp_path, "--mesmo-assim", falso=lento)[0] == AGENTE
    assert rodar(tmp_path, falso=lento)[0] == AGENTE  # a resposta fica guardada
    gravar(tmp_path, novo_pedido(id=2, titulo="Outro"))
    assert rodar(tmp_path, falso=lento)[0] == RESPOSTA


def test_block_ends_in_time_and_the_next_one_continues(tmp_path):
    cenas = tuple((f"Frase {i}.", f"Título {i}", f"sea {i}") for i in range(1, 5))
    nome = gravar(tmp_path, novo_pedido(cenas=cenas))
    lenta = {"demora": {"rascunho": 1.0}}
    rodar(tmp_path)
    escrever_plano(tmp_path, nome, ideias(4))
    blocos, feitos = [], 0
    while True:
        inicio = time.monotonic()
        codigo, saida = rodar(tmp_path, "--minutos", "0.08", falso=lenta)  # 4,8 s
        blocos.append(time.monotonic() - inicio)
        agora = len(list((tmp_path / "trabalho/itens").glob("rascunho/*.png")))
        assert codigo in (BLOCO, AGENTE), saida
        if codigo == AGENTE:
            break
        assert "Fim do bloco" in saida and "FALHA" not in saida and len(blocos) < 15
        feitos = agora
    # O diretor recebe a folha e o zoom de tudo, também do que ficou pronto num bloco que acabou antes da folha.
    d = direcao(tmp_path, nome)
    assert len(list(d.glob("rascunhos-cena*.jpg"))) == 4 and len(list((d / "rascunhos").glob("*-zoom.jpg"))) == 8
    assert len(blocos) >= 3 and 0 < feitos and agora == 8 and max(blocos) < 4.8 + 3
    rel = json.loads((tmp_path / "trabalho/producao" / f"{nome}.json").read_text(encoding="utf-8"))
    assert rel["etapas"]["rascunho"]["novos"] == 8 and rel["etapas"]["rascunho"]["falhas"] == []


def test_what_the_agents_open_is_made_again_if_missing(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    rodar(tmp_path)
    escrever_plano(tmp_path, nome, ideias(2))
    rodar(tmp_path)
    d = direcao(tmp_path, nome)
    (d / "rascunhos-cena1.jpg").unlink()
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and (d / "rascunhos-cena1.jpg").exists() and "a gerar" not in saida
    plano = ler_plano(tmp_path, nome)
    for c in plano.values():
        c["escolha"] = [2, 1]
    escrever_plano(tmp_path, nome, plano)
    rodar(tmp_path)
    shutil.rmtree(d / "finais")
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and (d / "finais" / "cena2-video.jpg").exists() and "imagens:" not in saida


def test_item_longer_than_the_block_is_stopped_at_the_limit(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    rodar(tmp_path)
    escrever_plano(tmp_path, nome, ideias(2))
    rodar(tmp_path, "--minutos", "0.05", falso={"demora": {"rascunho": 60}})
    inicio = time.monotonic()
    codigo, saida = rodar(tmp_path, "--minutos", "0.05", falso={"demora": {"rascunho": 60}})
    assert codigo == BLOCO and time.monotonic() - inicio < 6, saida
    assert "escolher os rascunhos" in rodar(tmp_path)[1]


def test_interrupted_in_the_middle_continues(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    rodar(tmp_path)
    escrever_plano(tmp_path, nome, ideias(2))
    p = iniciar("produzir", tmp_path, "--gerador", "falso", falso={"demora": {"rascunho": 0.7}})
    prontos = tmp_path / "trabalho/itens/rascunho"
    esperar(lambda: len(list(prontos.glob("*.json"))) >= 1)
    p.send_signal(signal.SIGTERM)
    p.communicate(timeout=20)
    antes = {k: v for k, v in itens(tmp_path).items() if k.endswith(".png")}
    assert p.returncode == 130 and 0 < len(antes) < 4
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "reaproveitado" in saida and antes.items() <= itens(tmp_path).items()


@pytest.mark.parametrize("conteudo, motivo", [
    ("{", "não pôde ser lido"), ({"1": {"prompts": []}}, "faltam prompts"), ({"9": {"prompts": ["a"]}}, "não tem imagem"),
    ({"1": {"prompts": ["a"], "escolha": [2, 1]}}, "escolha"), ({"1": {"prompts": ["a"], "sementes": ["x"]}}, "sementes"),
])
def test_bad_plan_goes_back_to_the_director(tmp_path, conteudo, motivo):
    nome = gravar(tmp_path, novo_pedido())
    rodar(tmp_path)
    if isinstance(conteudo, str):
        (direcao(tmp_path, nome) / "plano.json").write_text(conteudo, encoding="utf-8")
    else:
        escrever_plano(tmp_path, nome, conteudo)
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "corrigir o plano" in saida and motivo in saida and "rascunhos:" not in saida


def test_wrong_use_is_explained(tmp_path):
    assert rodar(tmp_path)[0] == 2 and rodar(tmp_path / "nada")[0] == 2
    gravar(tmp_path, novo_pedido())
    assert rodar(tmp_path, "--recusar", "1")[0] == 2 and rodar(tmp_path, "--recusar", "x")[0] == 2
    assert rodar(tmp_path, "--pedido", "pedido-9.json")[0] == 1 and rodar(tmp_path, "--minutos", "0")[0] == 2
    codigo, saida = rodar(tmp_path, "--pedido", "pedido-1.json", "--recusar", "7")
    assert codigo == 1 and "não tem imagem na cena 7" in saida


# ---- o parecer
@pytest.mark.parametrize("estrago, motivo", [
    (lambda t: t.replace("VÍDEO APROVADO", "aprovado"), "última linha"),
    (lambda t: "", "última linha"),
    (lambda t: t + "\n\nMas confira a cena 2.", "última linha"),
    (lambda t: "VÍDEO VETADO: cenas 1\n" + t, "mais de um veredito"),
    (lambda t: re.sub(r"\| 2 .*\n", "", t), "faltam na tabela"),
    (lambda t: t.replace("| 2 |", "| 3 |"), "faltam na tabela|não estavam"),
    (lambda t: t.replace("| 2 |", "| 1 |"), "duas vezes"),
    (lambda t: t.replace("| 9 |", "| 7,5 |"), "abaixo de 8 é veto"),
    (lambda t: t.replace("| 9 |", "| boa |"), "falta a nota"),
    (lambda t: t.replace("**APROVADA**", "**APROVADA COM RESSALVA**"), "um só veredito"),
    (lambda t: t.replace("| 9 | **APROVADA**", "| 9 | VETADA", 1), "tabela tem cena vetada"),
    (lambda t: t.replace("VÍDEO APROVADO", "VÍDEO VETADO: cenas 2"), "não são as mesmas"),
])
def test_doubtful_review_approves_nothing(estrago, motivo):
    with pytest.raises(aprovacao.ParecerInvalido, match=motivo):
        aprovacao.ler_parecer(estrago(tabela([1, 2])), [1, 2])


def test_reviews_that_are_accepted():
    assert aprovacao.ler_parecer(tabela([1, 2]).replace("| 1 |", "| Cena 1 |").replace("| 9 |", "| 8,5/10 |"), [1, 2]) == (True, {})
    ok, vetadas = aprovacao.ler_parecer(tabela([1, 2, 3], [1, 3]), [1, 2, 3])
    assert not ok and set(vetadas) == {1, 3} and "seis dedos" in vetadas[3]
    assert aprovacao.ler_parecer(tabela([1]).replace("VÍDEO APROVADO", "VÍDEO VETADO: som"), [1]) == (False, {})


def test_invalid_review_is_asked_again(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    ate_a_revisao(tmp_path, nome)
    onde, _ = revisao(tmp_path, nome)
    (onde / "parecer.md").write_text("Tudo ótimo!", encoding="utf-8")
    codigo, saida = rodar(tmp_path)
    assert codigo == AGENTE and "[novo] revisor-visual" in saida and "não valeu" in saida and not videos(tmp_path)


# ---- previsão
def test_forecast_for_the_usual_video():
    f = {"frases": 13, "rascunho": 14, "imagem": 7}
    rapido, lento = (int(re.search(r"cerca de (\d+) min", produzir.previsao([f], r))[1]) for r in (True, False))
    assert 30 <= rapido <= 40 and 80 <= lento <= 95


def test_real_images_need_the_approval_in_the_name(tmp_path):
    from producao.fila import Producao
    from producao.pedido import ler_pedido
    gravar(tmp_path, novo_pedido())
    pasta, pedido = Pasta(tmp_path), ler_pedido(tmp_path / "pedido-1.json")
    pasta.preparar()

    def nomear(gerador, sha="a" * 64):
        return Producao(pasta, 0, pedido, tmp_path / "pedido-1.json", None, gerador)._nomear(pedido.nome, sha)
    assert nomear("real") == nomear("imagem=real") == (f"{pedido.nome}-NAO-APROVADO", False)
    assert nomear("falso") == (pedido.nome, False)
    aprovacao.aprovar(pasta, pedido.nome, "a" * 64, "VÍDEO APROVADO")
    assert nomear("real") == (pedido.nome, True) and nomear("real", "b" * 64)[0].endswith("-NAO-APROVADO")
    (tmp_path / "trabalho/aprovacoes" / f"{pedido.nome}.json").write_text("{}", encoding="utf-8")
    assert nomear("real")[0].endswith("-NAO-APROVADO")  # registro danificado não aprova


# ---- um diretor por pedido, e nenhum travamento calado
def gravar_plano(pasta, nome, cenas, **campos):
    (direcao(pasta, nome) / "plano.json").write_text(json.dumps({**campos, "cenas": cenas}, ensure_ascii=False), encoding="utf-8")


def trabalho(saida):
    """O número que o diretor recebeu, igual no texto dele e no que a sessão deve rodar depois."""
    n = int(re.findall(r"“terminei”: (\d+)", saida)[-1])
    assert f"--diretor-terminou pedido-1.json:{n}" in saida
    return n


@pytest.mark.parametrize("campos", [{}, {"terminei": None}])
def test_half_written_plan_never_calls_a_second_director(tmp_path, campos):
    nome = gravar(tmp_path, novo_pedido())
    n = trabalho(rodar(tmp_path)[1])
    assert json.loads((direcao(tmp_path, nome) / "plano.json").read_text(encoding="utf-8")) == {"terminei": None, "cenas": {}}
    plano = ideias(2)
    gravar_plano(tmp_path, nome, {"1": plano["1"]}, **campos)  # só as ideias da cena 1
    for _ in range(2):
        codigo, saida = rodar(tmp_path)
        assert codigo == AGENTE and "[novo]" not in saida and "rascunhos:" not in saida and trabalho(saida) == n
        assert "[já avisado] diretor-visual: escrever as ideias (cenas 1, 2)" in saida and "(cenas 2)" in saida
    gravar_plano(tmp_path, nome, plano, terminei=n)
    codigo, saida = rodar(tmp_path)
    assert saida.count("[novo]") == 1 and "escolher os rascunhos (cenas 1, 2)" in saida and trabalho(saida) > n
    n = trabalho(saida)
    plano["1"].update(escolha=[1, 1])  # só a escolha da cena 1
    gravar_plano(tmp_path, nome, plano, **campos)
    for _ in range(2):
        codigo, saida = rodar(tmp_path)
        assert codigo == AGENTE and "[novo]" not in saida and "imagens:" not in saida and trabalho(saida) == n
    plano["2"].update(escolha=[2, 1])
    gravar_plano(tmp_path, nome, plano, terminei=n)
    codigo, saida = rodar(tmp_path)
    assert saida.count("[novo]") == 1 and "conferir as imagens finais (cenas 1, 2)" in saida


def test_complete_plan_waits_for_the_signal_of_that_job(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    n = trabalho(rodar(tmp_path)[1])
    for terminei in (None, n + 1, True, 0):
        gravar_plano(tmp_path, nome, ideias(2), terminei=terminei)
        codigo, saida = rodar(tmp_path)
        assert codigo == AGENTE and "[novo]" not in saida and "rascunhos:" not in saida and "falta só o diretor" in saida
    assert "escolher os rascunhos" in rodar(tmp_path, "--diretor-terminou", f"pedido-1.json:{n}")[1]
    # O aviso atrasado de um diretor anterior não fecha o trabalho do atual.
    assert "[novo]" not in rodar(tmp_path, "--diretor-terminou", f"pedido-1.json:{n}")[1]
    assert rodar(tmp_path, "--diretor-terminou", "pedido-1.json")[0] == 2
    assert rodar(tmp_path, "--diretor-terminou", "pedido-9.json:1")[0] == 1


def com_dois_vetos(pasta, nome):
    ate_a_revisao(pasta, nome)
    revisar(pasta, nome, [2])
    rodar(pasta)
    plano = ler_plano(pasta, nome)
    plano["2"].update(escolha=[2, 1], final_conferido=[2, 1])
    escrever_plano(pasta, nome, plano)
    assert "julgar as imagens (cenas 2)" in rodar(pasta)[1]
    revisar(pasta, nome, [2])
    codigo, saida = rodar(pasta)
    assert codigo == AGENTE and "[novo] diretor-visual: escrever as ideias (cenas 2)" in saida
    return saida


def test_refused_idea_names_the_word_and_the_third_time_stops(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    saida = com_dois_vetos(tmp_path, nome)
    plano = ler_plano(tmp_path, nome)
    plano["2"]["prompts"].append("old clock face on a stone tower")
    for vez in (1, 2, 3):
        gravar_plano(tmp_path, nome, plano, terminei=trabalho(saida))
        codigo, saida = rodar(tmp_path)
        assert codigo == AGENTE and saida.count("[novo]") == 1 and "rascunhos:" not in saida
        assert "a ideia 3 (“old clock face on a stone tower”) foi recusada pela palavra “face”" in saida
        assert ("este pedido parou" if vez == 3 else f"tentativa {vez} de 3") in saida
    assert "3 vezes seguidas sem resolver" in saida and "diretor-visual:" not in saida
    codigo, saida = rodar(tmp_path)
    assert codigo == 1 and "clock face" in (tmp_path / "saida/resumo.txt").read_text(encoding="utf-8")
    # Retomado, ele tem novas tentativas; com a ideia corrigida, segue.
    codigo, saida = rodar(tmp_path, "--pedido", "pedido-1.json")
    assert codigo == AGENTE and "[novo] diretor-visual" in saida and "tentativa" not in saida and "“face”" in saida
    plano["2"]["prompts"][2] = "old clock dial on a stone tower"
    gravar_plano(tmp_path, nome, plano, terminei=trabalho(saida))
    codigo, saida = rodar(tmp_path)
    assert "rascunhos: 1 a gerar" in saida and "[novo] diretor-visual: escolher os rascunhos (cenas 2)" in saida


def test_no_choice_is_told_and_does_not_hold_the_next_order(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    outro = gravar(tmp_path, novo_pedido(id=2, titulo="Outro"))
    rodar(tmp_path)
    escrever_plano(tmp_path, nome, ideias(2))
    saida = rodar(tmp_path)[1]
    n = max(map(int, re.findall(r"pedido-1.json:(\d+)", saida)))
    for vez in (1, 2, 3):  # o agente acaba sem escrever nada; quem avisa é a sessão
        codigo, saida = rodar(tmp_path, "--diretor-terminou", f"pedido-1.json:{n}")
        assert codigo == AGENTE and saida.count("[novo]") == 1 and "cena 1: nenhuma escolha feita" in saida
        n += 1
    assert "este pedido parou" in saida and "[já avisado] diretor-visual: escrever as ideias" in saida
    escrever_plano(tmp_path, outro, ideias(2, " b"))
    assert "[novo] diretor-visual: escolher os rascunhos" in rodar(tmp_path)[1]


def test_solved_job_clears_the_attempts_and_a_stopped_order_makes_no_voice(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    saida = rodar(tmp_path)[1]
    for _ in range(2):
        saida = rodar(tmp_path, "--diretor-terminou", f"pedido-1.json:{trabalho(saida)}")[1]
    assert "tentativa 2 de 3" in saida and "cena 1: não está no plano.json" in saida
    outra = shutil.copytree(tmp_path, tmp_path.with_name("outra-parada"))
    codigo, saida2 = rodar(outra, "--diretor-terminou", f"pedido-1.json:{trabalho(saida)}")
    assert "este pedido parou" in saida2 and "narração:" not in saida2 and not itens(outra)
    gravar_plano(tmp_path, nome, ideias(2), terminei=trabalho(saida))
    saida = rodar(tmp_path)[1]
    assert "tentativa" not in saida
    assert "tentativa 1 de 3" in rodar(tmp_path, "--diretor-terminou", f"pedido-1.json:{trabalho(saida)}")[1]


def test_second_invalid_review_is_asked_again_too(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    ate_a_revisao(tmp_path, nome)
    onde, _ = revisao(tmp_path, nome)
    for resposta in ("Tudo ótimo!", "Gostei de tudo."):
        (onde / "parecer.md").write_text(resposta, encoding="utf-8")
        assert "[novo] revisor-visual" in rodar(tmp_path)[1]


@pytest.mark.parametrize("gente", ["human", "humans", "figure", "figures", "lady", "ladies", "bride", "teen", "farmer", "astronaut", "woman"])
def test_words_for_people(gente):
    assert produzir._GENTE.search(f"a {gente} near the sea") and not produzir._GENTE.search("humane canteen configured by the shady bridge")


@pytest.mark.parametrize("nota", ["11", "10,5", "95/10"])
def test_score_above_ten_approves_nothing(nota):
    with pytest.raises(aprovacao.ParecerInvalido, match="de 0 a 10"):
        aprovacao.ler_parecer(tabela([1, 2]).replace("| 9 |", f"| {nota} |", 1), [1, 2])
    assert aprovacao.ler_parecer(tabela([1]).replace("| 9 |", "| 10/10 |"), [1]) == (True, {})
