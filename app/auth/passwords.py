"""Hash e verificação de senhas com scrypt (biblioteca padrão), sem dependências novas.

Formato autodescritivo, para permitir trocar parâmetros no futuro sem invalidar contas:

    scrypt$n=32768,r=8,p=1$<sal em base64>$<hash em base64>

Nenhuma função deste módulo registra, imprime ou inclui em mensagens a senha ou o hash.
"""
import base64
import binascii
import hashlib
import hmac
import re
import secrets
import unicodedata
from functools import lru_cache

ALGORITHM = "scrypt"
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1
SALT_BYTES = 16
DKLEN = 32
MIN_PASSWORD, MAX_PASSWORD = 12, 256

# Limites aceitos ao LER um hash guardado: impede que um valor adulterado no banco
# faça a verificação consumir memória ou tempo absurdos.
MAX_N, MAX_R, MAX_P = 2**20, 32, 16
MAX_MEM = 256 * 1024 * 1024

USERNAME_RE = re.compile(r"[a-z0-9._-]{3,32}")
# Dígitos ASCII com tamanho limitado: int() de um número enorme lançaria ValueError.
_HASH_RE = re.compile(r"scrypt\$n=([0-9]{1,8}),r=([0-9]{1,3}),p=([0-9]{1,3})\$([A-Za-z0-9+/=]{1,128})\$([A-Za-z0-9+/=]{1,128})")


class AccountError(ValueError):
    """Erro com mensagem pronta para o usuário (nunca contém senha nem hash)."""


def _maxmem(n: int, r: int, p: int) -> int:
    # scrypt usa ~128·r·n·p bytes; o padrão do Python (32 MiB) não basta para n=2**15, r=8.
    return 128 * r * n * p + 1024 * 1024


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int, dklen: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=_maxmem(n, r, p), dklen=dklen)


def hash_password(password: str) -> str:
    """Gera o hash autodescritivo com sal aleatório de 16 bytes."""
    if not isinstance(password, str) or not password:
        raise AccountError("Senha inválida.")
    salt = secrets.token_bytes(SALT_BYTES)
    dk = _scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P, DKLEN)
    b64 = lambda b: base64.b64encode(b).decode("ascii")  # noqa: E731
    return f"{ALGORITHM}$n={SCRYPT_N},r={SCRYPT_R},p={SCRYPT_P}${b64(salt)}${b64(dk)}"


def _parse(stored: str):
    """(n, r, p, sal, hash) ou None se o valor guardado for malformado ou fora dos limites."""
    m = _HASH_RE.fullmatch(stored) if isinstance(stored, str) else None
    if not m:
        return None
    n, r, p = (int(x) for x in m.group(1, 2, 3))
    if not (2 <= n <= MAX_N and n & (n - 1) == 0 and 1 <= r <= MAX_R and 1 <= p <= MAX_P):
        return None
    if _maxmem(n, r, p) > MAX_MEM:
        return None
    try:
        salt = base64.b64decode(m.group(4), validate=True)
        dk = base64.b64decode(m.group(5), validate=True)
    except (binascii.Error, ValueError):
        return None
    if len(salt) < 8 or not 16 <= len(dk) <= 64:
        return None
    return n, r, p, salt, dk


def verify_password(password: str, stored: str) -> bool:
    """True só se a senha corresponder ao hash. Hash malformado -> False (nunca exceção)."""
    if not isinstance(password, str) or not password or len(password) > MAX_PASSWORD:
        return False
    parsed = _parse(stored)
    if parsed is None:
        return False
    n, r, p, salt, dk = parsed
    try:
        candidate = _scrypt(password, salt, n, r, p, len(dk))
    except (ValueError, MemoryError):
        return False
    return hmac.compare_digest(candidate, dk)


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return hash_password(secrets.token_urlsafe(24))


def _acceptable(password) -> bool:
    return isinstance(password, str) and 0 < len(password) <= MAX_PASSWORD


def verify_password_or_dummy(password: str, stored: str | None) -> bool:
    """Para o login: SEMPRE executa exatamente um scrypt com os parâmetros atuais, para que o
    tempo de resposta não revele se o nome existe. Usuário inexistente (`stored` None), hash
    guardado malformado ou senha vazia/longa demais: verificação contra um hash descartável e
    False. Assim uma senha vazia também não distingue usuário existente de inexistente."""
    if stored is None or not _acceptable(password) or _parse(stored) is None:
        verify_password(password if _acceptable(password) else "x", _dummy_hash())
        return False
    return verify_password(password, stored)


def normalize_username(raw: str) -> str:
    """Minúsculas, 3 a 32 caracteres: letras a-z, números, ponto, hífen e sublinhado."""
    username = (raw or "").strip().lower()
    if not USERNAME_RE.fullmatch(username):
        raise AccountError("Nome de usuário inválido: use de 3 a 32 caracteres, apenas letras (a-z), "
                           "números, ponto, hífen ou sublinhado.")
    return username


def validate_password(password: str, username: str) -> None:
    """Mínimo de 12 e máximo de 256 caracteres, sem caracteres de controle; diferente do nome de
    usuário. Só ao DEFINIR a senha: o login não usa esta regra, para não trancar contas antigas."""
    # Cc: controle (ex.: 0x16, que alguns terminais enviam no Ctrl+V). Cs: metade de um caractere,
    # que nem pode ser codificada em UTF-8. Verificado antes do tamanho, para a dica ser a certa.
    if isinstance(password, str) and any(unicodedata.category(c) in ("Cc", "Cs") for c in password):
        raise AccountError("A senha contém um caractere de controle ou inválido. Isso costuma acontecer "
                           "quando a colagem falha no terminal: digite a senha em vez de colar.")
    if not isinstance(password, str) or len(password) < MIN_PASSWORD:
        raise AccountError(f"A senha precisa ter pelo menos {MIN_PASSWORD} caracteres.")
    if len(password) > MAX_PASSWORD:
        raise AccountError(f"A senha pode ter no máximo {MAX_PASSWORD} caracteres.")
    if password.strip().lower() == (username or "").strip().lower():
        raise AccountError("A senha não pode ser igual ao nome de usuário.")
