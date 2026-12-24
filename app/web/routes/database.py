"""Área "Banco de dados": estado, backups e restauração com confirmação."""
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request

from app.auth.sessions import COOKIE_NAME, revoke_all_except
from app.config import BASE_DIR
from app.dbtools import backup as bk
from app.dbtools import migrations as mig
from app.dbtools.sqlite_util import DatabaseToolError, sqlite_path
from app.services.radar import running_collection
from app.web.deps import form_data, get_settings, redirect, render

router = APIRouter()
log = logging.getLogger(__name__)


def _db_file(settings) -> Path | None:
    try:
        return sqlite_path(settings.database_url)
    except DatabaseToolError:
        return None


def _dest_dir(raw: str, settings) -> Path:
    if not raw:
        return settings.backup_dir
    p = Path(raw).expanduser()
    return p if p.is_absolute() else (BASE_DIR / p)


@router.get("/database")
def database_page(request: Request, settings=Depends(get_settings)):
    path = _db_file(settings)
    state = mig.inspect_state(settings.database_url)
    current = bk.verify_file(path, full=False) if path and path.exists() else None
    return render(request, "database.html", state=state, db_path=path,
                  size=path.stat().st_size if path and path.exists() else 0,
                  current=current, backups=bk.list_backups(settings.backup_dir),
                  backup_dir=settings.backup_dir, confirm_word=bk.CONFIRM_WORD)


@router.post("/database/backup")
async def database_backup(request: Request, settings=Depends(get_settings)):
    data = await form_data(request)
    dest = _dest_dir(data.get("destino", ""), settings)
    try:
        b = bk.create_backup(settings.database_url, dest, label=data.get("rotulo") or "manual")
    except (DatabaseToolError, OSError) as e:
        log.warning("backup falhou: %s", e)
        return redirect("/database", err=f"Backup não criado: {e}")
    where = "" if dest == settings.backup_dir else " (fora da pasta padrão: não aparece na lista abaixo)"
    return redirect("/database", ok=f"Backup criado e verificado: {b.path}{where}")


def _backup_or_404(settings, name: str) -> Path:
    try:
        return bk.resolve_backup(settings.backup_dir, name)
    except bk.RestoreError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/database/restore")
def restore_confirm(request: Request, name: str = "", settings=Depends(get_settings)):
    p = _backup_or_404(settings, name)
    info = bk.describe(p, full=True)
    path = _db_file(settings)
    current = bk.verify_file(path, full=False) if path and path.exists() else None
    return render(request, "database_restore.html", info=info, current=current,
                  head=mig.head_revision(), confirm_word=bk.CONFIRM_WORD,
                  password_notice=bk.password_notice(info.check))


@router.post("/database/restore")
async def restore_do(request: Request, settings=Depends(get_settings)):
    data = await form_data(request)
    name = data.get("name", "")
    back = f"/database/restore?name={name}"
    p = _backup_or_404(settings, name)
    if data.get("confirmacao", "").strip() != bk.CONFIRM_WORD or data.get("entendo") != "1":
        return redirect(back, err=f"Restauração cancelada: marque a caixa e digite {bk.CONFIRM_WORD}.")
    db = request.app.state.db
    with db.SessionLocal() as s:
        if running_collection(s):
            return redirect(back, err="Há uma coleta do radar em andamento. Aguarde terminar e tente de novo.")
    db.engine.dispose()  # libera as conexões da aplicação antes de substituir o conteúdo
    try:
        r = bk.restore_backup(p, settings.database_url, settings.backup_dir, data["confirmacao"])
    except (DatabaseToolError, OSError) as e:
        log.warning("restauração recusada/falhou: %s", e)
        return redirect(back, err=str(e))
    finally:
        db.engine.dispose()
    msg = f"Banco restaurado de {p.name} ({r.check.total_rows} registros)."
    if r.safety_backup:
        msg += f" O banco anterior foi salvo em {r.safety_backup.name}."
    # Este aviso termina com um comando para copiar: fica sempre por último e sem ponto depois.
    notice = f" {bk.password_notice(r.check, restored=True)}"
    state = mig.inspect_state(settings.database_url)
    if state.kind == "legado":
        msg += " " + mig.legacy_result_message(mig.migrate(settings.database_url, settings.backup_dir))
        state = mig.inspect_state(settings.database_url)
    if state.kind == "atualizado":
        # Sessões encerradas depois do backup não podem voltar a valer; a de quem restaurou continua.
        with db.SessionLocal() as s:
            revoke_all_except(s, request.app.state.clock(), keep_token=request.cookies.get(COOKIE_NAME))
    elif state.kind == "pendente":
        return redirect("/database", err=msg + " ATENÇÃO: o backup é de uma versão anterior. Pare o servidor e rode "
                                              "`python -m app.dbtools migrar`." + notice)
    return redirect("/database", ok=msg + notice)
