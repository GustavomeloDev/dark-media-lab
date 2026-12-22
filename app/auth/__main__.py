"""Contas pelo terminal.

    python -m app.auth criar-usuario [--usuario NOME]
    python -m app.auth redefinir-senha

A senha é digitada duas vezes, sem eco (getpass). Nunca por argumento, variável de ambiente
ou arquivo: os comandos recusam entrada não interativa. A senha e o hash nunca são exibidos.
"""
import argparse
import getpass
import sqlite3
import sys
import warnings

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.auth.accounts import create_user, has_hash, only_account, reset_password
from app.auth.passwords import (MAX_PASSWORD, MIN_PASSWORD, AccountError, hash_password, normalize_username,
                                validate_password)
from app.config import get_settings
from app.db import Database
from app.dbtools import migrations as mig
from app.dbtools.sqlite_util import DatabaseToolError
from app.models import User, utcnow

RESET_WORD = "REDEFINIR"
NOT_READY = {
    "vazio": "O banco ainda não existe. Inicie a aplicação uma vez (python -m app) e tente de novo.",
    "legado": "O banco precisa ser migrado antes. Rode: python -m app.dbtools migrar",
    "pendente": "O banco precisa ser migrado antes. Rode: python -m app.dbtools migrar",
    "desconhecido": "Estrutura do banco não reconhecida. Veja: python -m app.dbtools status",
}


def _fail(msg: str, code: int = 1) -> int:
    print(f"ERRO: {msg}", file=sys.stderr)
    return code


def _not_ready(settings) -> str | None:
    """Motivo para nem começar (sem terminal ou banco não atualizado), ou None. Só leitura."""
    if not sys.stdin.isatty():
        return ("este comando precisa de um terminal interativo; a senha não pode vir de "
                "redirecionamento, arquivo ou variável de ambiente.")
    state = mig.inspect_state(settings.database_url)
    return None if state.kind == "atualizado" else NOT_READY.get(state.kind, "Banco indisponível.")


def _read_new_password(first: str, second: str) -> str:
    """Lê a senha duas vezes, sem eco. Se o terminal não conseguir esconder a digitação, recusa
    (o padrão do getpass seria só avisar e mostrar a senha)."""
    print(f"Senha: de {MIN_PASSWORD} a {MAX_PASSWORD} caracteres, diferente do nome de usuário.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass(first)
            confirm = getpass.getpass(second)
    except getpass.GetPassWarning:
        raise AccountError("Este terminal não consegue esconder a senha digitada. Use outro terminal.") from None
    if password != confirm:
        raise AccountError("As senhas digitadas não coincidem.")
    return password


def cmd_criar_usuario(settings, args) -> int:
    if problem := _not_ready(settings):
        return _fail(problem, 2)
    db = Database(settings.database_url)
    try:
        with db.SessionLocal() as s:
            if s.scalar(select(func.count()).select_from(User)):
                return _fail("Já existe um administrador. Esta versão permite apenas um usuário.")
            username = normalize_username(args.usuario if args.usuario else input("Nome de usuário: "))
            user = create_user(s, username, _read_new_password("Senha: ", "Repita a senha: "))
            print(f"Administrador '{user.username}' criado. Só o hash da senha foi guardado.")
            print("Para entrar, inicie o servidor (python -m app) e abra /login no navegador "
                  "com este usuário e a senha que você acabou de definir.")
            return 0
    finally:
        db.engine.dispose()


def _is_busy(e: BaseException) -> bool:
    code = getattr(getattr(e, "orig", None), "sqlite_errorcode", None)
    return code is not None and code & 0xFF == sqlite3.SQLITE_BUSY


def _write_reset(db: Database, account, new_hash: str) -> int:
    """Grava e, se houver erro ou Ctrl+C, relê a conta para informar o que de fato aconteceu."""
    try:
        with db.SessionLocal() as s:
            reset_password(s, account, new_hash, utcnow())
        return 0
    except (SQLAlchemyError, KeyboardInterrupt) as e:
        error = e
    try:
        with db.SessionLocal() as s:
            applied = has_hash(s, account, new_hash)
    except SQLAlchemyError:
        return _fail("não foi possível confirmar se a senha foi trocada. Tente entrar com a senha nova; "
                     "se não funcionar, rode o comando de novo.")
    if applied:
        return 0
    if _is_busy(error):
        return _fail("o banco está ocupado com outra gravação. Nada foi alterado. Tente de novo.")
    if isinstance(error, KeyboardInterrupt):
        return _fail("operação cancelada. Nada foi alterado.")
    return _fail("não foi possível gravar no banco. Nada foi alterado. Veja: python -m app.dbtools status")


def cmd_redefinir_senha(settings, args) -> int:
    if problem := _not_ready(settings):
        return _fail(problem, 2)
    db = Database(settings.database_url)
    try:
        try:
            with db.SessionLocal() as s:
                account = only_account(s)
        except SQLAlchemyError:
            return _fail("não foi possível ler o banco (pode estar ocupado). Nada foi alterado. Tente de novo.")
        print(f"Banco: {settings.database_url}")
        print(f"Conta: {account.username}")
        password = _read_new_password("Nova senha: ", "Repita a nova senha: ")
        validate_password(password, account.username)
        print("A senha atual deixará de valer e todas as sessões abertas serão encerradas.")
        if input(f"Digite {RESET_WORD} para confirmar: ").strip() != RESET_WORD:
            return _fail("redefinição não confirmada. Nada foi alterado.")
        code = _write_reset(db, account, hash_password(password))
        if code == 0:
            print(f"Senha de '{account.username}' redefinida. Todas as sessões foram encerradas e o bloqueio "
                  "de login, se havia, foi removido.")
            print("Backups antigos guardam a senha antiga: se restaurar um deles, ela volta a valer.")
        return code
    finally:
        db.engine.dispose()


class _Parser(argparse.ArgumentParser):
    """O argparse repete na tela o argumento recusado; se alguém tentar passar a senha ali, ela
    apareceria. Aqui a mensagem é fixa."""

    def error(self, message):  # noqa: ARG002 - a mensagem original não pode ser mostrada
        self.print_usage(sys.stderr)
        self.exit(2, "ERRO: argumentos inválidos (veja --help). A senha nunca é aceita como argumento; se você "
                     "a digitou aqui, ela ficou no histórico do terminal: escolha outra.\n")


def main(argv=None) -> int:
    p = _Parser(prog="python -m app.auth", description="Contas do DARK MEDIA LAB")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("criar-usuario", help="cria o administrador (único nesta versão)")
    c.add_argument("--usuario", help="nome de usuário (a senha é sempre pedida no terminal)")
    c.set_defaults(run=cmd_criar_usuario, nothing="Nada foi criado.")
    r = sub.add_parser("redefinir-senha", help="troca a senha do administrador (pedida no terminal) e encerra as sessões")
    r.set_defaults(run=cmd_redefinir_senha, nothing="Nada foi alterado.")
    args = p.parse_args(argv)
    try:
        return args.run(get_settings(), args)
    except AccountError as e:
        return _fail(f"{e} {args.nothing}")
    except DatabaseToolError as e:
        return _fail(str(e), 2)
    except (KeyboardInterrupt, EOFError):
        print(file=sys.stderr)
        return _fail(f"operação cancelada. {args.nothing}")


if __name__ == "__main__":
    sys.exit(main())
