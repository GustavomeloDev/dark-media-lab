"""Os dois ouvintes da conferência: Whisper (palavras) e wav2vec2 (som). Só rodam com os modelos já baixados."""
import json
from pathlib import Path

from producao import comparar
from producao.leitura import limpar

HZ = 16000
_VAZIO, _ESPACO = 0, 4  # posições no vocabulário do wav2vec2


class Ouvintes:
    def __init__(self, modelos: Path, threads: int):
        import torch
        from faster_whisper import WhisperModel
        from transformers import Wav2Vec2ForCTC
        torch.set_num_threads(threads)
        self.letras = json.loads((modelos / "w2v" / "vocab.json").read_text(encoding="utf-8"))
        self.som = Wav2Vec2ForCTC.from_pretrained(modelos / "w2v", local_files_only=True).eval()
        self.whisper = WhisperModel(str(modelos / "whisper"), device="cpu", compute_type="int8", cpu_threads=threads,
                                    local_files_only=True)

    # ---- áudio
    def _ler(self, audio: Path):
        import soundfile
        import torch
        import torchaudio
        onda, hz = soundfile.read(audio, dtype="float32")
        return torchaudio.functional.resample(torch.from_numpy(onda), hz, HZ)

    def _chances(self, onda):
        import torch
        onda = (onda - onda.mean()) / (onda.std() + 1e-7)
        with torch.inference_mode():
            return self.som(onda[None]).logits[0].log_softmax(-1).float()

    # ---- wav2vec2
    def _codigos(self, palavras: list[str]) -> list[int]:
        return [_ESPACO if c == " " else self.letras[c] for c in " ".join(palavras) if c == " " or c in self.letras]

    def _notas(self, chances, frases: list[list[str]]):
        """O quanto cada frase explica o som."""
        import torch
        codigos = [torch.tensor(self._codigos(f)) for f in frases]
        n = len(codigos)
        return -torch.nn.functional.ctc_loss(
            chances[:, None].expand(-1, n, -1), torch.cat(codigos), torch.full((n,), len(chances)),
            torch.tensor([len(c) for c in codigos]), blank=_VAZIO, reduction="none").numpy()

    def _tempos(self, chances, palavras: list[str], duracao: float) -> list[list[float]]:
        """[início, fim] de cada palavra do roteiro, em segundos."""
        import torch
        import torchaudio
        codigos, dono = [], []
        for i, p in enumerate(palavras):
            novos = self._codigos([p])
            if novos and codigos:
                codigos.append(_ESPACO)
                dono.append(-1)
            codigos += novos
            dono += [i] * len(novos)
        passo = duracao / len(chances)
        ligacao, _ = torchaudio.functional.forced_align(chances[None], torch.tensor([codigos]), blank=_VAZIO)
        letras = torchaudio.functional.merge_tokens(ligacao[0], torch.zeros(ligacao.shape[1]))
        saida, ultimo = [], 0.0
        for i in range(len(palavras)):
            minhas = [t for t, d in zip(letras, dono, strict=True) if d == i]
            inicio, fim = (minhas[0].start * passo, minhas[-1].end * passo) if minhas else (ultimo, ultimo)
            saida.append([round(inicio, 3), round(fim, 3)])
            ultimo = fim
        return saida

    def _sozinha(self, onda, tempo: list[float], folga: float):
        """As chances só com o som da palavra: sem a frase, o ouvinte não completa pelo sentido nem pela vizinha."""
        import torch
        inicio, fim = tempo
        pedaco = onda[int(max(0, inicio - folga) * HZ):int((fim + folga) * HZ)]
        return self._chances(torch.nn.functional.pad(pedaco, (HZ // 4, HZ // 4)))

    def _fim(self, onda, inicio: float, fim: float) -> dict:
        """Som alto depois da última palavra (`sobra_s`) ou bem no último instante do áudio (`volume_final`)."""
        fala = float(onda[int(inicio * HZ):int(fim * HZ)].pow(2).mean().sqrt()) or 1.0
        depois = onda[int((fim + .1) * HZ):]
        blocos = depois[:len(depois) // 320 * 320].reshape(-1, 320).pow(2).mean(1).sqrt()  # 20 ms cada
        return {"sobra_s": round(int((blocos > .25 * fala).sum()) * .02, 2),
                "volume_final": round(float(onda[-HZ // 33:].pow(2).mean().sqrt()) / fala, 3)}

    # ---- Whisper
    def _transcrever(self, onda) -> str:
        """O Whisper nunca recebe o roteiro, nem o texto de outras frases."""
        partes, _ = self.whisper.transcribe(onda.numpy(), language="pt", beam_size=5, temperature=0.0,
                                            condition_on_previous_text=False, initial_prompt=None, hotwords=None)
        return " ".join(p.text.strip() for p in partes)

    def ouvir(self, audio: Path, texto: str) -> dict:
        """Tudo o que `comparar.decidir` precisa. `texto` é o que a voz devia dizer, já por extenso."""
        onda, dito = self._ler(audio), limpar(texto).split()
        chances, duracao = self._chances(onda), len(onda) / HZ
        tempos = self._tempos(chances, dito, duracao)
        lista = comparar.trocas(dito)
        notas = self._notas(chances, [dito, *(t[3] for t in lista)])
        piores = sorted(((float(notas[0] - n), *t[:3]) for n, t in zip(notas[1:], lista, strict=True)), key=lambda x: x[0])
        duvidas, sozinhas = [], {}
        for margem, tipo, i, troca in piores[:12] + [p for p in piores[12:60] if p[0] < comparar.QUASE]:
            d = {"tipo": tipo, "posicao": i, "palavra": dito[i], "troca": troca, "margem": round(margem, 2)}
            if comparar.ouvir_sozinha(d):
                if i not in sozinhas:
                    sozinhas[i] = [self._sozinha(onda, tempos[i], f) for f in comparar.FOLGAS]
                pares = [self._notas(s, [[dito[i]], [troca]]) for s in sozinhas[i]]
                d["recortes"] = [round(float(certa - trocada), 2) for certa, trocada in pares]
            duvidas.append(d)
        return {"ouvido": self._transcrever(onda), "duvidas": duvidas, "tempos": tempos,
                **self._fim(onda, tempos[0][0], tempos[-1][1])}
