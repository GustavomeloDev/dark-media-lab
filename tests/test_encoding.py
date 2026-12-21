"""Regressão: leitura/gravação de texto no projeto não pode depender da codificação do SO.

No Windows o padrão costuma ser cp1252; no Linux, UTF-8. Um `write_text()` sem `encoding`
passa no Linux e quebra no Windows (foi o caso das migrações de teste). Esta verificação
é estática, então detecta o problema em qualquer sistema operacional.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCANNED = [ROOT / "app", ROOT / "tests"]


def _mode(call: ast.Call) -> str | None:
    for kw in call.keywords:
        if kw.arg == "mode":
            return kw.value.value if isinstance(kw.value, ast.Constant) else None
    pos = 1 if isinstance(call.func, ast.Name) else 0  # open(path, mode) / path.open(mode)
    if len(call.args) > pos:
        arg = call.args[pos]
        return arg.value if isinstance(arg, ast.Constant) else None
    return "r"


def text_io_without_encoding(source: str) -> list[int]:
    """Linhas com read_text/write_text/open em modo texto sem `encoding=`."""
    bad = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        if any(kw.arg == "encoding" for kw in node.keywords):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
        if name in ("read_text", "write_text"):
            bad.append(node.lineno)
        elif name == "open" and not (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)
                                     and func.value.id in ("sqlite3", "gzip", "tarfile", "zipfile")):
            mode = _mode(node)
            if mode is None or "b" not in mode:
                bad.append(node.lineno)
    return bad


def test_detector_finds_the_original_bug_pattern():
    assert text_io_without_encoding('p.write_text("Migração")') == [1]
    assert text_io_without_encoding('x = p.read_text()') == [1]
    assert text_io_without_encoding('open(f)\nopen(f, "w")\np.open("a")') == [1, 2, 3]
    assert text_io_without_encoding('p.write_text("Migração", encoding="utf-8")') == []
    assert text_io_without_encoding('open(f, "rb")\nopen(f, "xb")\np.open(mode="wb")') == []


def test_project_text_io_declares_encoding():
    problems = []
    for base in SCANNED:
        for f in sorted(base.rglob("*.py")):
            if "__pycache__" in f.parts:
                continue
            for line in text_io_without_encoding(f.read_text(encoding="utf-8")):
                problems.append(f"{f.relative_to(ROOT)}:{line}")
    assert not problems, "Leitura/gravação de texto sem encoding explícito: " + ", ".join(problems)


def test_python_sources_are_valid_utf8():
    """Os .py do projeto (inclusive as migrações) precisam ser UTF-8 válido."""
    for base in SCANNED:
        for f in base.rglob("*.py"):
            if "__pycache__" not in f.parts:
                f.read_bytes().decode("utf-8", errors="strict")
