"""Montagem de verdade, com voz e imagens falsas: textos, legendas, som, sincronia e publicação."""
import array
import json
import math
import re
import signal
import subprocess
import sys

import pytest
from PIL import Image

from producao import midia
from producao.arquivos import ErroProducao, Pasta
from producao.fila import Producao
from producao.geradores import montagem as m
from producao.geradores import real
from producao.pedido import ler_pedido

from . import apoio
from .apoio import executar, ffmpeg_de_mentira, gravar, itens, novo_pedido, relatorio, videos
from .test_retomada import MATAR_NA_TROCA

REAL = ("--gerador", "montagem=real")
X0, Y0, X1, Y1 = m.ZONA


def falar(texto, passo=0.3):
    """[[palavra, início, fim]], como a conferência entrega."""
    return [[p, i * passo, (i + 1) * passo] for i, p in enumerate(texto.split())]


def grupos(texto, avisos=None, passo=0.3):
    return [t for t, *_ in m.agrupar(falar(texto, passo), [] if avisos is None else avisos)]


def dentro(caixa):
    return X0 <= caixa[0] and Y0 <= caixa[1] and caixa[2] <= X1 and caixa[3] <= Y1


# ---------------------------------------------------------------- legenda
@pytest.mark.parametrize("texto", [
    "Em testes com vídeo, 45 a 60% dos adultos bocejam junto.",
    "O rio leva 2,5 bilhões de toneladas de sal por ano para o mar, às 1:17.",
    "Outra pista está no cérebro: a área que controla os movimentos ajudou a prever quem bocejava.",
    "Sim.", "“Por quê?” — perguntou ela, em 1998… e ninguém respondeu!",
])
def test_captions_keep_the_original_text_in_groups_of_up_to_four(texto):
    avisos = []
    partes = grupos(texto, avisos)
    assert " ".join(partes) == texto and avisos == []
    for p in partes:
        assert 1 <= m._palavras(p) <= 4
        assert dentro(m._camada_legenda(p)[1]) and m.largura(p, m.FORTE, m.LEGENDA[0]) <= m.LARGURA


def test_captions_change_at_punctuation_and_not_after_small_words():
    assert grupos("Em testes com vídeo, 45 a 60% dos adultos bocejam junto.")[:2] == ["Em testes", "com vídeo,"]
    for texto in ("A água do mar é salgada por causa de um rio", "O bocejo passou mais entre parentes e amigos"):
        assert not [p for p in grupos(texto)[:-1] if p.split()[-1] in ("a", "o", "de", "do", "é", "por", "um", "e")]


def test_long_number_with_several_words_is_split_without_losing_time():
    palavras = [["custou", 0, 1], ["R$ 2,5 milhões de reais por ano", 1, 4], ["ali.", 4, 5]]
    partes = m.agrupar(palavras, [])
    assert " ".join(p[0] for p in partes) == "custou R$ 2,5 milhões de reais por ano ali."
    assert all(m._palavras(p[0]) <= 4 for p in partes)
    assert partes[0][1] == 0 and partes[-1][2] == 5 and all(a[2] == pytest.approx(b[1]) for a, b in zip(partes, partes[1:]))


def test_long_word_shrinks_and_a_huge_one_comes_in_parts_with_a_warning():
    avisos, palavra = [], "inconstitucionalissimamente"
    assert grupos(f"agiu {palavra} ontem", avisos)[1] == palavra and avisos == []
    assert dentro(m._camada_legenda(palavra)[1])
    enorme = "https://www.exemplo.com.br/uma/pagina/com/um/endereco/enorme/que/nao/cabe"
    partes = grupos(f"veja {enorme} já", avisos)
    assert "".join(partes).replace("veja", "").replace("já", "") == enorme and "em partes" in avisos[0]
    assert all(dentro(m._camada_legenda(p)[1]) for p in partes)


def test_captions_do_not_overlap_nor_pass_to_the_next_scene():
    frases = [{"cena": 0, "palavras": falar("Uma frase curta aqui. Mais um pouco dela")}, {"cena": 1, "palavras": falar("Sim.", 0.02)},
              {"cena": 1, "palavras": falar("Outra frase, bem rápida agora.", 0.05)}]
    cortes = [0, 85, 200]
    lista = m.legendas(frases, [0.1, 3.0, 3.4], cortes, [])
    assert all(entra < sai for _, entra, sai in lista)
    assert all(a[2] <= b[1] for a, b in zip(lista, lista[1:]))
    assert not [x for x in lista if x[1] < 85 < x[2]] and lista[-1][2] <= 200


# ---------------------------------------------------------------- título, detalhe e aviso
MAIOR = "MMMMMMMMMM WWWWWWWWWW\n" + "Mais um detalhe comprido, com sessenta letras, no limite dele"


@pytest.mark.parametrize("tela", ["Causa ainda em aberto\nResfriar o cérebro é só uma hipótese", MAIOR, "Curto\nMínimo", "Só título",
                                  "Título com trinta letras aqui!\nÀÇÕÊ gjpqy 45% a 60% (2017); antes dos 4 anos é raro"])
def test_title_caption_and_warning_never_touch_and_stay_out_of_the_buttons(tela):
    camada, avisos = m.texto_da_cena(tela, True)
    assert avisos == [] and dentro(camada.getbbox())
    legenda = m._camada_legenda("ÁÇjgÊqp WMWMW")[1]
    acima, abaixo = camada.crop((0, 0, m.L, legenda[1])).getbbox(), camada.crop((0, legenda[3], m.L, m.A)).getbbox()
    assert dentro(legenda) and camada.crop((0, legenda[1], m.L, legenda[3])).getbbox() is None
    assert acima[3] < legenda[1] - 100 and abaixo is not None


@pytest.mark.parametrize("titulo", ["HHHHH", "HHHHHHHHHHHH HHHHHHHHHHHH"])
def test_texts_are_where_they_were_in_the_approved_video(titulo):
    """A primeira linha do título em y=300, com uma ou duas linhas; a legenda em 1360 e o aviso logo abaixo, em 1440."""
    def meio(camada, de, ate):
        caixa = camada.crop((0, de, m.L, ate)).getbbox()
        return (caixa[0] + caixa[2]) / 2, de + (caixa[1] + caixa[3]) / 2
    camada = m.texto_da_cena(titulo, True)[0]
    tamanho = m.encaixar(titulo, m.FORTE, m.TITULO, 2, m.LARGURA - 16)[1]
    x, y = meio(camada, 0, round(300 + tamanho * 1.15 / 2))
    assert (x, y) == (pytest.approx(540, abs=2), pytest.approx(300, abs=6))
    assert meio(camada, 1200, m.A) == (pytest.approx(540, abs=2), pytest.approx(1440, abs=6))
    esquerda, topo, direita, baixo = m._camada_legenda("HHHHH")[1]
    assert ((esquerda + direita) / 2, (topo + baixo) / 2) == (pytest.approx(540, abs=2), pytest.approx(1360, abs=6))


def test_title_and_detail_use_the_approved_sizes_and_color():
    limite = m.LARGURA - 16
    assert m.encaixar("Curto", m.FORTE, m.TITULO, 2, limite) == (["Curto"], 92)
    linhas, tamanho = m.encaixar("Título com trinta letras aqui!", m.FORTE, m.TITULO, 2, limite)
    assert len(linhas) == 2 and 60 <= tamanho <= 92
    # o maior texto que cabe usa o menor tamanho; uma letra a mais não cabe
    texto = "m"
    while m.encaixar(f"{texto}m {texto}m", m.FORTE, m.TITULO, 2, limite):
        texto += "m"
    linhas, tamanho = m.encaixar(f"{texto} {texto}", m.FORTE, m.TITULO, 2, limite)
    assert linhas == [texto, texto] and tamanho == 60 and m.largura(texto, m.FORTE, 60) <= limite
    camada = m.texto_da_cena("Título\nDetalhe", True)[0]
    cores = {c[:3] for _, c in camada.crop((0, 0, m.L, 420)).getcolors(2**20) if c[3] == 255}
    assert (255, 214, 64) in cores and (0, 0, 0) in cores


@pytest.mark.parametrize("tela, onde", [("Um título comprido demais para caber em duas linhas na tela do vídeo inteiro\nDetalhe", "título"),
                                        ("Título\n" + "detalhe que não acaba nunca " * 5, "detalhe"), ("M" * 40, "título")])
def test_text_that_does_not_fit_is_reported_and_never_cut(tela, onde):
    camada, [aviso] = m.texto_da_cena(tela, True)
    assert aviso.startswith(f"{onde} não coube") and tela.split("\n")[onde == "detalhe"].strip() in aviso
    assert dentro(camada.getbbox())


def test_emoji_is_removed_and_reported():
    camada, [aviso] = m.texto_da_cena("Bocejo 🥱 contagioso\nVeja 👩‍🔬 aqui ❗️", True)
    assert "🥱" in aviso and "👩" in aviso and "\u200d" not in aviso
    assert camada.tobytes() == m.texto_da_cena("Bocejo contagioso\nVeja aqui" + (" ❗" if m._desenha("❗") else ""), True)[0].tobytes()
    avisos = []
    assert grupos("Bocejou 🥱 agora?", avisos) == ["Bocejou agora?"] and "🥱" in avisos[0]
    assert m.texto_da_cena("🥱\n", True)[0].tobytes() == m.texto_da_cena("", True)[0].tobytes()
    assert m.limpar("ação e\u0301 — “45 a 60%” 37 °C, 1ª… R$ ½") == ("ação é — “45 a 60%” 37 °C, 1ª… R$ ½", [])


def test_ai_warning_is_on_every_generated_scene_and_the_order_cannot_turn_it_off():
    so_aviso = m.texto_da_cena("", True)[0].crop((0, 1400, m.L, m.A))
    assert so_aviso.getbbox()
    for tela in ("Título\nDetalhe", "Cena ilustrativa criada por IA", "sem aviso", "M" * 40):
        assert m.texto_da_cena(tela, True)[0].crop((0, 1400, m.L, m.A)).tobytes() == so_aviso.tobytes()
    assert m.texto_da_cena("", False)[0].getbbox() is None  # cartão: nada foi gerado por IA


def test_card_without_image_shows_the_text_in_the_middle():
    texto = "Um texto de cartão bem mais comprido, que não caberia em cima de uma imagem\nE o detalhe dele"
    camada, avisos = m.texto_da_cena(texto, False)
    assert avisos == [] and dentro(camada.getbbox()) and camada.getbbox()[3] <= m.CARTAO[1]


# ---------------------------------------------------------------- movimento
def test_image_moves_slowly_and_always_fills_the_screen(tmp_path):
    Image.new("RGB", (768, 1344), (200, 200, 200)).save(tmp_path / "a.png")
    cenas = [{"imagem": str(tmp_path / "a.png"), "tela": ""}] * 3
    q = m.Quadros(cenas, [0, 20, 300, 1500], [])
    for k in (0, 10, 19, 20, 299, 300, 1499):
        quadro = q.quadro(k)
        assert quadro.size == (1080, 1920) and min(quadro.crop((0, 1700, m.L, m.A)).convert("L").getextrema()) >= 195  # sem borda, abaixo da sombra
    for dura in (20, 280, 1200):  # nunca mais de 2% por segundo
        assert min(m.ZOOM, m.ZOOM_S * dura / m.FPS) / (dura / m.FPS) <= 0.02


# ---------------------------------------------------------------- pela fila
CURTAS = (("Eram 21 pessoas, e 45 a 60% bocejaram. Será? Sim.", "Bocejo 🥱\nDetalhe", "a calm sea"),
          ("Sim.", "Cartão", ""),
          ("A última frase fica aqui, no fim.", "Um título comprido demais para caber em duas linhas na tela inteira do vídeo", "a boat"))


@pytest.fixture(scope="module")
def pronto(tmp_path_factory):
    """Pasta com nome difícil: o caminho também não pode virar comando do ffmpeg."""
    pasta = tmp_path_factory.mktemp("fila") / "it's 100%, [a]; b:c"
    nome = gravar(pasta, novo_pedido(cenas=CURTAS))
    codigo, saida = executar("rodar", pasta, *REAL)
    assert codigo == 0, saida
    return pasta, nome


def som_do_video(video):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-map", "0:a", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                       capture_output=True, check=True)
    return array.array("h", r.stdout)


def test_video_folder_and_report(pronto):
    pasta, nome = pronto
    assert {p.name for p in (pasta / "saida").iterdir()} >= {f"{nome}.mp4", f"{nome}-cenas.jpg", f"{nome}-relatorio.txt"}
    apoio.midia_inteira(pasta / "saida" / f"{nome}.mp4")
    assert not list((pasta / "trabalho" / "tmp").iterdir())
    rel = relatorio(pasta, nome)
    avisos = "\n".join(rel["avisos"])
    assert "FALSO" in avisos and "montagem" not in rel["avisos"][0]
    assert "Cena 1: texto na tela: retirado o que a fonte não desenha: 🥱" in avisos and "Cena 3: título não coube" in avisos
    assert str(pasta) not in json.dumps({k: v for k, v in rel.items() if k != "refazer"})
    texto = (pasta / "saida" / f"{nome}-relatorio.txt").read_text(encoding="utf-8")
    assert f"{nome}-cenas.jpg" in texto and texto.rstrip().endswith("--gerador montagem=real --cena 1")
    with Image.open(pasta / "saida" / f"{nome}-cenas.jpg") as folha:
        assert folha.size == (3 * 376 + 16, 716)


def test_frames_are_regular_and_audio_lasts_as_long_as_the_video(pronto):
    pasta, nome = pronto
    video, dura = pasta / "saida" / f"{nome}.mp4", relatorio(pasta, nome)["video"]["duracao_s"]
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "frame=pts_time", "-of", "csv=p=0", video],
                       capture_output=True, text=True, check=True, encoding="utf-8")
    tempos = [float(x.strip(",")) for x in r.stdout.split()]
    assert len(tempos) == round(dura * 30) and all(t == pytest.approx(i / 30, abs=0.002) for i, t in enumerate(tempos))
    for s in midia.sondar(video)["streams"]:
        assert float(s["duration"]) == pytest.approx(dura, abs=0.05) and float(s["start_time"]) == pytest.approx(0, abs=0.001)


def test_pauses_are_those_of_the_approved_narration(pronto):
    pasta, nome = pronto
    f = relatorio(pasta, nome)["frases"]
    assert f[0]["inicio_s"] == 0.1
    assert [round(b["inicio_s"] - a["fim_s"], 2) for a, b in zip(f, f[1:])] == [0.45, 0.35, 0.45, 0.45]  # 0,35 depois de “Será?”


def test_captions_follow_the_sound(pronto):
    """O começo de cada frase no áudio final, o tempo no relatório e a entrada da legenda são o mesmo instante."""
    pasta, nome = pronto
    rel, som = relatorio(pasta, nome), som_do_video(pronto[0] / "saida" / f"{nome}.mp4")
    limite = max(map(abs, som)) / 5
    for f in rel["frases"]:
        antes = round((f["inicio_s"] - 0.2) * 8000)
        soa = next(i for i in range(max(0, antes), len(som)) if abs(som[i]) > limite) / 8000
        assert soa == pytest.approx(f["inicio_s"], abs=0.04)
        palavra = f["palavras"][0][1]
        assert any(abs(l[1] - (palavra - m.ADIANTA)) <= 0.04 for l in rel["legendas"]), f
    assert " ".join(x[0] for x in rel["legendas"]) == " ".join(f["texto"] for f in rel["frases"])
    assert all(a[2] <= b[1] for a, b in zip(rel["legendas"], rel["legendas"][1:]))
    fim = {i + 1: c["inicio_s"] for i, c in enumerate(rel["cenas"][1:])} | {3: rel["video"]["duracao_s"]}
    for texto, a, b in rel["legendas"]:
        cena = max(c["cena"] for c in rel["cenas"] if c["inicio_s"] <= a + 0.001)
        assert b <= fim[cena] + 0.001, texto


def quadro_do_video(video, k, destino):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", f"select=eq(n\\,{k})", "-frames:v", "1", destino], check=True)
    return Image.open(destino).convert("RGB")


def test_caption_is_on_the_screen_only_in_its_time_and_colors_survive(pronto, tmp_path):
    pasta, nome = pronto
    video, rel = pasta / "saida" / f"{nome}.mp4", relatorio(pasta, nome)
    texto, a, b = rel["legendas"][0]
    faixa = m._camada_legenda(texto)[1]

    def brancos(k):
        return sum(n for n, c in quadro_do_video(video, k, tmp_path / f"{k}.png").crop(faixa).getcolors(2**20) if min(c) > 235)
    com, fim = brancos(round(a * 30) + 3), round(rel["video"]["duracao_s"] * 30) - 2
    assert com > 3000 and brancos(0) < com / 10 and brancos(fim) < com / 10
    amarelos = quadro_do_video(video, 5, tmp_path / "t.png").crop((X0, Y0, X1, 420)).getcolors(2**20)
    assert sum(n for n, c in amarelos if all(abs(x - y) <= 12 for x, y in zip(c, m.AMARELO))) > 2000


def volume(video):
    texto = midia.ffmpeg_mensagens("-i", str(video), "-af", "ebur128=peak=true", "-f", "null", "-")
    fim = texto[texto.rindex("Summary"):]
    return float(re.search(r"I:\s+(-?[\d.]+) LUFS", fim)[1]), float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", fim)[1])


def test_volume_is_even_and_never_clips(pronto, tmp_path):
    pasta, nome = pronto
    geral, pico = volume(pasta / "saida" / f"{nome}.mp4")
    assert geral == pytest.approx(m.VOLUME, abs=1.5) and pico <= -1
    # uma frase gravada baixinho e outra no máximo saem com a mesma força
    frases = []
    for i, forca in enumerate((300, 32000, 5000)):
        onda = array.array("h", (int(forca * math.sin(i / 7)) for i in range(24000)))
        (tmp_path / f"{i}.wav").write_bytes(__import__("producao.geradores.falso", fromlist=["x"])._wav(onda, 24000))
        frases.append({"cena": 0, "texto": "Um tom.", "audio": str(tmp_path / f"{i}.wav"), "palavras": [["Um", 0, 0.5], ["tom.", 0.5, 1]]})
    tempos, quadros = m.juntar_som(frases, tmp_path / "junto.wav")
    import wave
    with wave.open(str(tmp_path / "junto.wav")) as w:
        som = array.array("h", w.readframes(w.getnframes()))
    assert len(som) == quadros * 800
    rms = [math.sqrt(sum(x * x for x in som[int(a * 24000):int(b * 24000)]) / ((b - a) * 24000)) for a, b, _ in tempos]
    assert max(rms) / min(rms) < 1.03 and max(map(abs, som)) < 32767


def test_silent_audio_does_not_stop_the_assembly(tmp_path):
    from producao.geradores import falso
    (tmp_path / "a.wav").write_bytes(falso._wav(array.array("h", bytes(9600)), 24000))
    r = real.montar({"frases": [{"cena": 0, "texto": "Oi.", "audio": str(tmp_path / "a.wav"), "palavras": [["Oi.", 0, 0.2]]}],
                     "cenas": [{"imagem": None, "tela": ""}]}, tmp_path / "v.mp4")
    midia.conferir_video(tmp_path / "v.mp4", **real.FORMATO, quadros=r["quadros"])


# ---------------------------------------------------------------- reaproveitar, retomar e publicar
def test_only_the_assembly_is_redone_when_only_it_changes(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    assert executar("rodar", tmp_path, *REAL)[0] == 0
    antes, sha = itens(tmp_path), relatorio(tmp_path, nome)["video"]["sha256"]
    assert "nada foi refeito" in executar("rodar", tmp_path, *REAL)[1]
    codigo = ("import sys\nfrom producao.geradores import real\nreal.IDENTIDADE['montagem']['versao'] = 99\n"
              f"from producao.__main__ import main\nsys.exit(main(['rodar', {str(tmp_path)!r}, '--gerador', 'montagem=real']))")
    r = subprocess.run([sys.executable, "-c", codigo], cwd=apoio.RAIZ, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and "montagem" in r.stdout, r.stdout + r.stderr
    assert itens(tmp_path) == antes
    novos = {e["nome"]: e["novos"] for e in relatorio(tmp_path, nome)["etapas"]}
    assert novos == {"narração": 0, "conferência da fala": 0, "imagens": 0, "montagem": 1}
    assert relatorio(tmp_path, nome)["video"]["sha256"] == sha  # o mesmo plano dá o mesmo arquivo
    # sem a folha de cenas, o pedido não está pronto; com o gerador falso, a folha antiga não pode ficar
    folha = tmp_path / "saida" / f"{nome}-cenas.jpg"
    folha.unlink()
    assert executar("rodar", tmp_path, *REAL)[0] == 0 and folha.exists() and itens(tmp_path) == antes
    assert executar("rodar", tmp_path)[0] == 0 and not folha.exists() and relatorio(tmp_path, nome)["folha"] is None


def test_word_times_are_part_of_the_video_identity(tmp_path, monkeypatch):
    gravar(tmp_path, novo_pedido())
    caminho, vistas = tmp_path / "pedido-1.json", []
    executar("rodar", tmp_path)
    for desvio in (0, 0.1):
        p = Producao(Pasta(tmp_path), -1, ler_pedido(caminho), caminho, None, "falso")
        narrar = p._narrar
        monkeypatch.setattr(p, "_narrar", lambda f, d=desvio, n=narrar: [
            {**x, "palavras": [[t, a + d, b + d] for t, a, b in x["palavras"]]} for x in n(f)])
        monkeypatch.setattr(p, "_ja_publicado", lambda chave, nome: vistas.append(chave) or {"x": 1})
        p.executar()
    assert vistas[0] != vistas[1]


@pytest.mark.parametrize("n, momento", [(2, "depois"), (3, "antes"), (3, "depois"), (5, "antes"), (5, "depois")])
def test_kill_around_the_publication_never_leaves_a_broken_order(tmp_path, n, momento):
    """8 publicações: registro da escolha, frase... folha, dois relatórios, MP4, registro e dois resumos."""
    nome = gravar(tmp_path, novo_pedido())
    assert executar("rodar", tmp_path, *REAL)[0] == 0
    video = tmp_path / "saida" / f"{nome}.mp4"
    antigo = video.read_bytes()
    r = subprocess.run([sys.executable, "-c", MATAR_NA_TROCA, str(n), momento, "refazer", str(tmp_path / "pedido-1.json"),
                        "--frase", "2", *REAL], cwd=apoio.RAIZ, capture_output=True)
    assert r.returncode == -signal.SIGKILL
    apoio.midia_inteira(video)
    assert (video.read_bytes() != antigo) == ((n, momento) == (5, "depois"))  # o MP4 é o último dos quatro a aparecer
    apoio.esperar(lambda: executar("rodar", tmp_path, *REAL)[0] == 0, 20)
    apoio.midia_inteira(video)
    rel = relatorio(tmp_path, nome)
    assert rel["frases"][1]["versao"] == 2 and (tmp_path / "saida" / rel["folha"]["arquivo"]).exists()


@pytest.mark.parametrize("corpo, erro", [("echo 'x: No space left on device' >&2; exit 1", "disco está cheio"),
                                         ("echo 'algo deu errado' >&2; exit 1", "algo deu errado"),
                                         (': > "$saida"', "falhou")])
def test_broken_ffmpeg_never_publishes(tmp_path, corpo, erro):
    nome = gravar(tmp_path, novo_pedido())
    codigo, saida = executar("rodar", tmp_path, *REAL, caminho=ffmpeg_de_mentira(tmp_path / "bin", corpo))
    assert codigo == 1 and erro in relatorio(tmp_path, nome)["erro"], saida
    assert videos(tmp_path) == [] and not list((tmp_path / "saida").glob("*.jpg")) and not list((tmp_path / "trabalho/tmp").iterdir())


def test_killed_worker_is_noticed_at_once(tmp_path, monkeypatch):
    import os
    from producao.geradores import falso
    (tmp_path / "a.wav").write_bytes(falso.narrar("Oi.", 1))
    monkeypatch.setattr(m, "_codificar", lambda *a: os.kill(os.getpid(), signal.SIGKILL))
    with pytest.raises(midia.MidiaInvalida, match="falta de memória"):
        m.montar({"frases": [{"cena": 0, "texto": "Oi.", "audio": str(tmp_path / "a.wav"), "palavras": [["Oi.", 0, 0.2]]}],
                  "cenas": [{"imagem": None, "tela": ""}]}, tmp_path / "v.mp4")


def test_assembly_needs_only_pillow_and_the_fonts(monkeypatch, tmp_path):
    monkeypatch.setattr(real.modelos, "verificar", lambda: pytest.fail("a montagem não usa modelos"))
    real.verificar(["montagem"])
    licenca = (m.FONTES / "OFL.txt").read_text(encoding="utf-8")
    assert "The Inter Project Authors" in licenca and "SIL OPEN FONT LICENSE Version 1.1" in licenca
    monkeypatch.setattr(m, "FONTES", tmp_path)
    with pytest.raises(ErroProducao, match="fonte"):
        real.verificar(["montagem"])
    monkeypatch.setattr(real.modelos, "bibliotecas_erradas", lambda *a: ["pillow 12.3.0"])
    with pytest.raises(ErroProducao, match="pillow"):
        real.verificar(["montagem"])
