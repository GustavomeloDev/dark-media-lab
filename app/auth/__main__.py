"""Contas pelo terminal.

    python -m app.auth criar-usuario [--usuario NOME]

A senha é digitada duas vezes, sem eco (getpass). Nunca por argumento, variável de ambiente
ou arquivo: o comando recusa entrada não interativa. A senha e o hash nunca são exibidos.
"""
import argparse
import getpass
import sys

from sqlalchemy import func, select

from app.auth.accounts import create_user
from app.auth.passwords import MAX_PASSWORD, MIN_PASSWORD, AccountError, normalize_username
from app.config import get_settings
from app.db import Database
from app.dbtools import migrations as mig
from app.dbtools.sqlite_util import DatabaseToolError
from app.models import User

NOT_READY = {
    "vazio": "O banco ainda não existe. Inicie a aplicação uma vez (python -m app) e tente de novo.",
    "legado": "O banco precisa ser migrado antes. Rode: python -m app.dbtools migrar",
    "pendente": "O banco precisa ser migrado antes. Rode: python -m app.dbtools migrar",
    "desconhecido": "Estrutura do banco não reconhecida. Veja: python -m app.dbtools status",
}


def _fail(msg: str, code: int = 1) -> int:
    print(f"ERRO: {msg}", file=sys.stderr)
    return code


def cmd_criar_usuario(settings, args) -> int:
    if not sys.stdin.isatty():
        return _fail("este comando precisa de um terminal interativo; a senha não pode vir de "
                     "redirecionamento, arquivo ou variável de ambiente.", 2)
    state = mig.inspect_state(settings.database_url)
    if state.kind != "atualizado":
        return _fail(NOT_READY.get(state.kind, "Banco indisponível."), 2)
    db = Database(settings.database_url)
    try:
        with db.SessionLocal() as s:
            if s.scalar(select(func.count()).select_from(User)):
                return _fail("Já existe um administrador. Esta versão permite apenas um usuário.")
            username = normalize_username(args.usuario if args.usuario else input("Nome de usuário: "))
            print(f"Senha: de {MIN_PASSWORD} a {MAX_PASSWORD} caracteres, diferente do nome de usuário.")
            password = getpass.getpass("Senha: ")
            confirm = getpass.getpass("Repita a senha: ")
            if password != confirm:
                return _fail("as senhas digitadas não coincidem. Nada foi criado.")
            try:
                user = create_user(s, username, password)
            finally:
                password = confirm = None  # noqa: F841 - não manter a senha em memória além do necessário
            print(f"Administrador '{user.username}' criado. Só o hash da senha foi guardado.")
            print("Para entrar, inicie o servidor (python -m app) e abra /login no navegador "
                  "com este usuário e a senha que você acabou de definir.")
            return 0
    finally:
        db.engine.dispose()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.auth", description="Contas do DARK MEDIA LAB")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("criar-usuario", help="cria o administrador (único nesta versão)")
    c.add_argument("--usuario", help="nome de usuário (a senha é sempre pedida no terminal)")
    args = p.parse_args(argv)
    try:
        return cmd_criar_usuario(get_settings(), args)
    except AccountError as e:
        return _fail(f"{e} Nada foi criado.")
    except DatabaseToolError as e:
        return _fail(str(e), 2)
    except (KeyboardInterrupt, EOFError):
        print(file=sys.stderr)
        return _fail("operação cancelada. Nada foi criado.")


if __name__ == "__main__":
    sys.exit(main())
