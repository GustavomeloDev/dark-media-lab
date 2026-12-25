"""Imagens de verdade: RealVisXL V4.0 Lightning em 8 passos, no processador, sem internet.

As bibliotecas só são carregadas dentro do processo da etapa. O cálculo é feito aqui, passo a passo: a versão do
diffusers que a voz exige não consegue carregar a receita pronta do SDXL junto com a do transformers."""
import io
import os
import re
from pathlib import Path

from producao import midia

TAMANHO = (768, 1344)  # largura, altura
PASSOS = 8  # com 4, pele e tecido saem com grão e manchas
LIMITE = 75  # tokens por bloco que o leitor de texto aceita, fora os de começo e fim


def blocos(prompt: str, contar, limite: int = LIMITE) -> list[str]:
    """Divide o prompt em partes que o gerador lê inteiras, de preferência numa vírgula. Nenhuma palavra se perde."""
    palavras, saida = prompt.split(), []
    while palavras:
        if contar(palavras[0]) > limite:  # uma palavra sozinha não cabe (um endereço, por exemplo)
            meio = len(palavras[0]) // 2
            palavras[:1] = [palavras[0][:meio], palavras[0][meio:]]
            continue
        n = 1
        while n < len(palavras) and contar(" ".join(palavras[:n + 1])) <= limite:
            n += 1
        if n < len(palavras):
            virgulas = [i for i in range(n // 2, n) if palavras[i].endswith((",", ".", ";"))]
            n = virgulas[-1] + 1 if virgulas else n
        saida.append(" ".join(palavras[:n]))
        palavras = palavras[n:]
    return saida or [""]


def aviso_de_blocos(partes: list[str]) -> list[str]:
    if len(partes) < 2:
        return []
    return [f"o prompt passou do limite do gerador de imagem e foi lido em {len(partes)} partes. Nada foi cortado, mas "
            f"o que vem depois pode aparecer menos: “{partes[1][:60]}{'…' if len(partes[1]) > 60 else ''}”"]


def lisa(imagem) -> bool:
    """Vazia ou praticamente de uma cor só. O conteúdo da imagem quem julga é o usuário."""
    from PIL import ImageStat
    return max(ImageStat.Stat(imagem.convert("RGB").resize((96, 168))).stddev) < 4


def _faz_16_bits() -> bool:
    """Só alguns processadores calculam direto em 16 bits; nos outros isso é imitado e fica muitas vezes mais lento.
    DML_SEM_16_BITS=1 faz de conta que este não calcula, para testar o caso lento."""
    if os.environ.get("DML_SEM_16_BITS") == "1":
        return False
    try:
        texto = Path("/proc/cpuinfo").read_text(encoding="ascii", errors="replace")
    except OSError:
        return False
    return bool(re.search(r"\b(amx_bf16|avx512_bf16)\b", texto))


def _calcular_em_32_bits(modelo) -> None:
    """Os pesos continuam em 16 bits na memória (7 GB em vez de 14); cada camada é convertida só enquanto trabalha."""
    def adaptar(camada):
        original = camada.forward

        def forward(*args, **kw):
            pesos = [(p, p.data) for p in camada.parameters(recurse=False)]
            for p, dados in pesos:
                p.data = dados.float()
            try:
                return original(*args, **kw)
            finally:
                for p, dados in pesos:
                    p.data = dados
        camada.forward = forward
    for camada in modelo.modules():
        if any(True for _ in camada.parameters(recurse=False)):
            adaptar(camada)


class Pintor:
    def __init__(self, pasta: Path):
        import torch
        from diffusers import AutoencoderKL, EulerDiscreteScheduler, UNet2DConditionModel
        from transformers import CLIPTextModel, CLIPTextModelWithProjection, CLIPTokenizer
        torch.set_num_threads(os.cpu_count() or 1)
        self.torch = torch
        self.tipo = torch.bfloat16 if _faz_16_bits() else torch.float32

        def ler(classe, nome, tipo=torch.bfloat16):
            return classe.from_pretrained(pasta / nome, torch_dtype=tipo, variant="fp16", use_safetensors=True,
                                          local_files_only=True).eval()
        self.letras = [CLIPTokenizer.from_pretrained(pasta / n, local_files_only=True) for n in ("tokenizer", "tokenizer_2")]
        self.leitores = [ler(CLIPTextModel, "text_encoder"), ler(CLIPTextModelWithProjection, "text_encoder_2")]
        self.rede = self._ler_rede(UNet2DConditionModel, pasta / "unet")
        self.revelador = ler(AutoencoderKL, "vae", self.tipo).to(memory_format=torch.channels_last)
        self.passos = EulerDiscreteScheduler.from_config(EulerDiscreteScheduler.load_config(pasta / "scheduler"),
                                                         timestep_spacing="trailing")
        if self.tipo == torch.float32:
            for modelo in (*self.leitores, self.rede):
                _calcular_em_32_bits(modelo)

    def _ler_rede(self, classe, pasta: Path):
        """Direto do arquivo para o modelo: criar antes um modelo vazio de 10 GB dobraria a memória e o tempo."""
        from safetensors.torch import load_file
        torch = self.torch
        with torch.device("meta"):
            rede = classe.from_config(classe.load_config(pasta))
        pesos = load_file(pasta / "diffusion_pytorch_model.fp16.safetensors")
        for nome in list(pesos):
            pesos[nome] = pesos[nome].to(torch.bfloat16)
        rede.load_state_dict(pesos, assign=True)
        return rede.eval().requires_grad_(False)

    def _contar(self, texto: str) -> int:
        return max(len(t(texto, add_special_tokens=False, verbose=False).input_ids) for t in self.letras)

    def partes(self, prompt: str) -> list[str]:
        return blocos(prompt, self._contar)

    def _ler(self, prompt: str):
        """O texto em números. Cada parte é lida separadamente e elas são emendadas."""
        torch, colunas, geral = self.torch, [], None
        for t, leitor in zip(self.letras, self.leitores):
            lidas = []
            for parte in self.partes(prompt):
                x = t(parte, padding="max_length", max_length=LIMITE + 2, truncation=False, return_tensors="pt").input_ids
                if x.shape[1] != LIMITE + 2:
                    raise ValueError("o prompt não foi dividido direito")
                saida = leitor(x, output_hidden_states=True)
                lidas.append(saida.hidden_states[-2])
                if leitor is self.leitores[1] and geral is None:
                    geral = saida.text_embeds
            colunas.append(torch.cat(lidas, 1))
        return torch.cat(colunas, -1), geral

    def pintar(self, prompt: str, semente: int):
        from PIL import Image
        torch, (largura, altura) = self.torch, TAMANHO
        with torch.inference_mode():
            texto, geral = self._ler(prompt)
            self.passos.set_timesteps(PASSOS)
            acaso = torch.Generator().manual_seed(semente)
            x = torch.randn((1, 4, altura // 8, largura // 8), generator=acaso, dtype=self.tipo)
            x = x * self.passos.init_noise_sigma
            extra = {"text_embeds": geral, "time_ids": torch.tensor([[altura, largura, 0, 0, altura, largura]],
                                                                   dtype=self.tipo)}
            for t in self.passos.timesteps:
                y = self.rede(self.passos.scale_model_input(x, t), t, encoder_hidden_states=texto,
                              added_cond_kwargs=extra).sample
                x = self.passos.step(y, t, x, generator=acaso).prev_sample
            x = self.revelador.decode(x.to(self.tipo) / self.revelador.config.scaling_factor).sample[0].float()
            x = ((x / 2 + 0.5).clamp(0, 1).nan_to_num(0) * 255).round().to(torch.uint8).permute(1, 2, 0)
        return Image.fromarray(x.numpy())


def png(pintar, prompt: str, semente: int) -> bytes:
    """Se a imagem sair lisa, tenta mais uma vez com outro acaso."""
    for k in range(2):
        imagem = pintar(prompt, semente + k)
        if not lisa(imagem):
            saida = io.BytesIO()
            imagem.save(saida, format="PNG", compress_level=3)
            return saida.getvalue()
    raise midia.MidiaInvalida(f"a imagem saiu vazia ou de uma cor só, nas duas tentativas; mude o prompt “{prompt[:60]}”")
