"""Ferramentas do banco pela linha de comando.

    python -m app.dbtools status
    python -m app.dbtools migrar [--permitir-destrutiva]
    python -m app.dbtools backup [--destino PASTA] [--rotulo TEXTO]
    python -m app.dbtools backups [--destino PASTA]
    python -m app.dbtools verificar ARQUIVO
    python -m app.dbtools restaurar ARQUIVO [--confirmar RESTAURAR]

O banco usado é o de DML_DATABASE_URL (ou .env); a pasta de backups é DML_BACKUP_DIR.
"""
import argparse
import sys
from pathlib import Path

from app.config import get_settings
from app.dbtools import backup as bk
from app.dbtools import migrations as mig
from app.dbtools.sqlite_util import DatabaseToolError, human_size as _size


def cmd_status(s, a):
    st = mig.inspect_state(s.database_url)
    print(f"Banco:     {s.database_url}")
    print(f"Estado:    {st.label}")
    print(f"Revisão:   {st.current or '-'} (mais recente no código: {st.head})")
    for rev, doc, d in st.pending:
        print(f"  pendente {rev}: {doc} [{'DESTRUTIVA' if d else 'não destrutiva' if d is False else 'NÃO CLASSIFICADA'}]")
    for p in st.problems:
        print(f"  problema: {p}")
    try:
        path = bk.sqlite_path(s.database_url)
        if path.exists():
            v = bk.verify_file(path, full=True)
            print(f"Arquivo:   {path} ({_size(path.stat().st_size)})")
            print(f"Integridade: {'OK' if v.ok else 'FALHA'}; registros: {v.total_rows}")
            for e in v.errors:
                print(f"  erro: {e}")
    except DatabaseToolError as e:
        print(e)
    return 0 if st.kind in ("atualizado", "legado", "vazio") else 1


def cmd_migrar(s, a):
    r = mig.migrate(s.database_url, s.backup_dir, allow_destructive=a.permitir_destrutiva)
    msg = {"nenhuma": "Banco já está atualizado; nada a fazer.",
           "criado": "Banco novo criado.",
           "marcado": "Banco da v0.1 marcado com a linha de base (nenhuma tabela alterada).",
           "migrado": "Migrações aplicadas."}[r["action"]]
    print(f"{msg} Revisão: {r['revision']}")
    if r["backup"]:
        print(f"Backup prévio: {r['backup'].path}")
    return 0


def cmd_backup(s, a):
    dest = Path(a.destino).expanduser() if a.destino else s.backup_dir
    b = bk.create_backup(s.database_url, dest, label=a.rotulo)
    print(f"Backup criado e verificado: {b.path} ({_size(b.size)}, {b.check.total_rows} registros)")
    return 0


def cmd_backups(s, a):
    dest = Path(a.destino).expanduser() if a.destino else s.backup_dir
    items = bk.list_backups(dest)
    if not items:
        print(f"Nenhum backup em {dest}")
        return 0
    print(f"Backups em {dest}:")
    for b in items:
        status = "válido" if b.check.ok else "INVÁLIDO: " + "; ".join(b.check.errors)
        print(f"  {b.created_at:%d/%m/%Y %H:%M:%S}  {_size(b.size):>9}  {b.name}  [{status}]")
    return 0


def cmd_verificar(s, a):
    v = bk.verify_file(Path(a.arquivo).expanduser(), full=True)
    if v.ok:
        rev = v.revision or ("v0.1 sem versão" if v.legacy else "-")
        print(f"Válido. Revisão: {rev}. Registros: {v.total_rows}")
        for t, n in v.counts.items():
            print(f"  {t}: {n}")
        return 0
    print("INVÁLIDO:")
    for e in v.errors:
        print(f"  - {e}")
    return 1


def cmd_restaurar(s, a):
    arq = Path(a.arquivo).expanduser()
    v = bk.verify_file(arq, full=True)
    if not v.ok:
        print("Backup inválido; nada foi alterado:\n  - " + "\n  - ".join(v.errors))
        return 1
    print(f"Backup: {arq} ({v.total_rows} registros, revisão {v.revision or 'v0.1 sem versão'})")
    print(f"Isto SUBSTITUI todo o conteúdo de {s.database_url}.")
    print("Um backup do banco atual será criado antes. Pare o servidor (python -m app) antes de continuar.")
    print(f"ATENÇÃO: {bk.password_notice(v)}")
    conf = a.confirmar
    if conf is None:
        conf = input(f"Digite {bk.CONFIRM_WORD} para confirmar: ")
    r = bk.restore_backup(arq, s.database_url, s.backup_dir, conf)
    if r.safety_backup:
        print(f"Backup do banco anterior: {r.safety_backup.path}")
    print(f"Restaurado com sucesso ({r.check.total_rows} registros).")
    print(bk.password_notice(r.check, restored=True))
    st = mig.inspect_state(s.database_url)
    if st.kind == "legado":
        print(mig.legacy_result_message(mig.migrate(s.database_url, s.backup_dir)))
        st = mig.inspect_state(s.database_url)
    if st.kind == "atualizado":
        if n := _revoke_restored_sessions(s.database_url):
            print(f"Sessões de login vindas do backup encerradas: {n}. Entre de novo na aplicação.")
    elif st.kind == "pendente":
        print("Este backup é de uma versão anterior: rode `python -m app.dbtools migrar`.")
    return 0


def _revoke_restored_sessions(url: str) -> int:
    """Sessões que estavam no backup não podem voltar a valer (podem ter sido encerradas depois)."""
    from app.auth.sessions import revoke_all_except
    from app.db import Database
    from app.models import utcnow
    db = Database(url)
    try:
        with db.SessionLocal() as session:
            return revoke_all_except(session, utcnow())
    finally:
        db.engine.dispose()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.dbtools", description="Migrações e backups do DARK MEDIA LAB")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="estado do banco, revisão e integridade")
    m = sub.add_parser("migrar", help="aplica migrações pendentes (faz backup antes)")
    m.add_argument("--permitir-destrutiva", action="store_true", help="aceita migrações marcadas como destrutivas")
    b = sub.add_parser("backup", help="cria um backup verificado")
    b.add_argument("--destino", help="pasta de destino (padrão: DML_BACKUP_DIR)")
    b.add_argument("--rotulo", default="manual", help="texto curto no nome do arquivo")
    ls = sub.add_parser("backups", help="lista backups com data, tamanho e status")
    ls.add_argument("--destino")
    v = sub.add_parser("verificar", help="valida um arquivo de backup")
    v.add_argument("arquivo")
    r = sub.add_parser("restaurar", help="restaura um backup (pede confirmação)")
    r.add_argument("arquivo")
    r.add_argument("--confirmar", help=f"digite {bk.CONFIRM_WORD} para pular a pergunta")
    a = p.parse_args(argv)
    s = get_settings()
    handler = {"status": cmd_status, "migrar": cmd_migrar, "backup": cmd_backup, "backups": cmd_backups,
               "verificar": cmd_verificar, "restaurar": cmd_restaurar}[a.cmd]
    try:
        return handler(s, a)
    except DatabaseToolError as e:
        print(f"ERRO: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
