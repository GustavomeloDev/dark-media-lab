"""Voz, conferência, imagem e montagem de verdade, no próprio computador, sem internet.

As bibliotecas (requisitos-real.txt) só são carregadas dentro do processo da etapa: a fila não depende delas."""
import hashlib
import json
import os
from functools import partial
from pathlib import Path

from producao import comparar, modelos
from producao.arquivos import ErroProducao, sha256_arquivo
from producao.geradores import imagens, montagem

VOZ = Path(__file__).resolve().parents[1] / "vozes" / "cadu.wav"
VOZ_SHA256 = "ca893a464ebb3a14f0cb7b9413fa333be19ee349b6b57740c9edfafbeea45e69"
HZ = 24000
# A configuração de narracao-rapida.mp3, escolhida de ouvido na entrega 0.
_VOZ = {"exagero": 0.5, "cfg": 0.5, "temperatura": 0.8, "passos": 6, "referencia_s": 5}
# Por processo, com folga. Medido: uma voz, 4,3 GB; duas, 6,8 GB (dividem parte dos pesos); um conferente, 4 GB.
MEMORIA = {"narracao": 5 * 2**30, "conferencia": 5 * 2**30, "imagem": 8 * 2**30}
FORMATO = {"largura": montagem.L, "altura": montagem.A, "fps": montagem.FPS}


def _versao(*pastas: str) -> str:
    """Muda se algum arquivo dos modelos mudar."""
    return hashlib.sha256("".join(a.sha256 for a in modelos.lista() if a.modelo in pastas).encode()).hexdigest()[:16]


IDENTIDADE = {
    "narracao": {"gerador": "chatterbox", "versao": 1, "modelo": _versao("chatterbox"), "voz": VOZ_SHA256[:16], **_VOZ},
    "conferencia": {"gerador": "whisper+wav2vec2", "versao": comparar.VERSAO, "modelo": _versao("whisper", "w2v")},
    "imagem": {"gerador": "realvisxl-lightning", "versao": 1, "modelo": _versao("realvis"), "passos": imagens.PASSOS,
               "tamanho": list(imagens.TAMANHO)},
    "montagem": {"gerador": "pillow+ffmpeg", "versao": montagem.VERSAO, "fontes": [s[:16] for s in montagem.SHA256.values()]},
}
PASSOS_RASCUNHO = 4  # metade do tempo; a mesma semente dá a mesma composição nos 8 da imagem final
IDENTIDADE["rascunho"] = {**IDENTIDADE["imagem"], "passos": PASSOS_RASCUNHO}
# Tempo máximo do processo: (fixo, por item), em segundos. Medido em 4 núcleos, com dois processos: carregar leva de 15 a
# 40 s; narrar uma frase, até 40 s; conferir, até 15 s; uma imagem
# de 4 passos, de 27 a 150 s, conforme o processador, e o dobro com 8. A folga é de umas 3 vezes, porque a máquina da nuvem varia.
LIMITES = {"narracao": (180, 60), "conferencia": (180, 30), "imagem": (300, 700), "rascunho": (300, 400), "montagem": (180, 30)}
_modelo = None


def verificar(etapas: list[str]) -> None:
    if set(etapas) - {"montagem"}:
        modelos.verificar()
    if "montagem" in etapas:
        if ruins := modelos.bibliotecas_erradas("pillow"):
            raise ErroProducao(f"falta a biblioteca da montagem, ou a versão é outra: {ruins[0]}.\n"
                               "Instale com `python -m pip install --no-deps -r producao/requisitos-real.txt`")
        for nome, sha in montagem.SHA256.items():
            fonte = montagem.FONTES / nome
            if not fonte.is_file() or sha256_arquivo(fonte) != sha:
                raise ErroProducao(f"a fonte producao/fontes/{nome} falta ou foi alterada; recupere-a do Git")
    if "narracao" in etapas and (not VOZ.is_file() or sha256_arquivo(VOZ) != VOZ_SHA256):
        raise ErroProducao("a voz de referência (producao/vozes/cadu.wav) falta ou foi alterada; recupere-a do Git")


def _memoria_livre() -> int:
    for linha in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        if linha.startswith("MemAvailable:"):
            return int(linha.split()[1]) * 1024
    return 0


def processos(etapa: str) -> int:
    """Voz e conferência: dois ao mesmo tempo, se couberem, com metade dos núcleos cada. As etapas nunca se cruzam."""
    if etapa in ("imagem", "rascunho", "montagem"):
        return 1  # um só já usa todos os núcleos
    return max(1, min(2, (os.cpu_count() or 1) // 2, int(_memoria_livre() // MEMORIA[etapa])))


def rapido() -> bool:
    return imagens._faz_16_bits()


def _carregar_voz(pasta: Path):
    """O mesmo que `ChatterboxMultilingualTTS.from_local`, com os pesos lidos direto do arquivo (assign + mmap): os
    processos dividem a mesma memória. O áudio sai idêntico; com duas vozes, o pico cai de 13 para cerca de 7 GB."""
    import torch
    from chatterbox import mtl_tts as c

    def ler(nome: str):
        return torch.load(pasta / nome, map_location="cpu", weights_only=True, mmap=True)
    timbre, frase, som = c.VoiceEncoder(), c.T3(c.T3Config.multilingual()), c.S3Gen()
    timbre.load_state_dict(ler("ve.pt"))
    frase.load_state_dict(c.load_safetensors(pasta / "t3_mtl23ls_v2.safetensors"), assign=True)
    som.load_state_dict(ler("s3gen.pt"), assign=True)
    letras = c.MTLTokenizer(str(pasta / "grapheme_mtl_merged_expanded_v1.json"))
    return c.ChatterboxMultilingualTTS(frase.eval(), som.eval(), timbre.eval(), letras, "cpu")


def preparar(etapa: str, processos: int = 1) -> None:
    global _modelo
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TQDM_DISABLE="1")
    if etapa == "montagem":
        return
    pasta, threads = modelos.pasta_padrao(), max(1, (os.cpu_count() or 1) // processos)
    if etapa == "conferencia":
        from producao.geradores.ouvintes import Ouvintes
        _modelo = Ouvintes(pasta, threads)
        return
    if etapa in ("imagem", "rascunho"):
        if etapa == "rascunho":
            imagens.PASSOS = PASSOS_RASCUNHO
        _modelo = imagens.Pintor(pasta / "realvis")
        return
    import torch
    torch.set_num_threads(threads)
    _modelo = _carregar_voz(pasta / "chatterbox")
    _modelo.DEC_COND_LEN = _VOZ["referencia_s"] * HZ
    _modelo.s3gen.inference = partial(_modelo.s3gen.inference, n_cfm_timesteps=_VOZ["passos"])
    _modelo.prepare_conditionals(str(VOZ), exaggeration=_VOZ["exagero"])


def narrar(texto: str, semente: int) -> bytes:
    """`generate` aplica a marca d'água Perth no áudio; ela é mantida."""
    import io

    import soundfile
    import torch
    torch.manual_seed(semente)
    onda = _modelo.generate(texto, "pt", exaggeration=_VOZ["exagero"], cfg_weight=_VOZ["cfg"],
                            temperature=_VOZ["temperatura"])[0].clamp(-1, 1).numpy()
    saida = io.BytesIO()
    soundfile.write(saida, onda, _modelo.sr, format="WAV", subtype="PCM_16")
    return saida.getvalue()


def conferir(audio: Path, texto: str) -> dict:
    ouvido = _modelo.ouvir(audio, texto)
    print(json.dumps({"audio": audio.stem[:12], "texto": texto, **ouvido}, ensure_ascii=False), flush=True)
    return {**comparar.decidir(texto, ouvido), "ouvido": ouvido["ouvido"], "palavras": ouvido["tempos"]}


def imaginar(prompt: str, semente: int) -> bytes:
    return imagens.png(_modelo.pintar, prompt, semente)


def avisos_da_imagem(prompt: str) -> list[str]:
    return imagens.aviso_de_blocos(_modelo.partes(prompt))


montar = montagem.montar
