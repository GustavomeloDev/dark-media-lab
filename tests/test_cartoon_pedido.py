"""O pedido baixado no aplicativo continua servindo para fazer um vídeo (cartoon/pedido.py)."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("cartoon_pedido", ROOT / "cartoon" / "pedido.py")
pedido = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pedido)


def test_example_order_becomes_a_video():
    order = pedido.ler(ROOT / "docs" / "exemplo_pedido.json")
    video = pedido.video(order)
    assert video["titulo"] == order["roteiro"]["titulo"]
    assert [f["fala"] for f in video["falas"]] == [s["narracao"] for s in order["cenas"]]
    for line in video["falas"]:
        assert line["legenda"].replace("|", " ") == line["fala"]
        assert all(len(part) <= 20 for part in line["legenda"].split("|"))


def test_changed_or_foreign_file_is_refused(tmp_path):
    order = json.loads((ROOT / "docs" / "exemplo_pedido.json").read_text(encoding="utf-8"))
    order["cenas"][0]["narracao"] += " Mudou."
    changed = tmp_path / "pedido.json"
    changed.write_text(json.dumps(order), encoding="utf-8")
    with pytest.raises(ValueError, match="alterado"):
        pedido.ler(changed)
    changed.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="versão 1"):
        pedido.ler(changed)


def test_every_video_has_its_files():
    videos = [p for p in (ROOT / "cartoon" / "videos").iterdir() if p.is_dir()]
    assert videos
    for folder in videos:
        data = json.loads((folder / "video.json").read_text(encoding="utf-8"))
        assert data["falas"] and data["duracao"] > 0
        if data["estilo"] == "grafico":
            assert "def quadro(t)" in (folder / "filme.py").read_text(encoding="utf-8")
        else:
            assert f"FIM = {data['duracao']:.1f}f" in (folder / "filme.cpp").read_text(encoding="utf-8")
            assert (folder / "som.py").exists()


def test_every_listed_style_has_an_example():
    listed = [line.split("|")[1].strip() for line in (ROOT / "cartoon" / "estilos" / "README.md").read_text(encoding="utf-8").splitlines()
              if line.startswith("| ") and line.split("|")[1].strip().isdigit()]
    assert listed == [f"{i:02d}" for i in range(1, 17)]
    assert all((ROOT / "cartoon" / "estilos" / f"s{n}.h").exists() for n in listed)
