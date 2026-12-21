"""Executa localmente: python -m app  (abre em http://127.0.0.1:8000)."""
import os
import sys

import uvicorn

from app.config import get_settings
from app.dbtools.sqlite_util import DatabaseToolError
from app.security import UnsafeBindError, ensure_loopback_bind

if __name__ == "__main__":
    settings = get_settings()
    try:
        ensure_loopback_bind(settings.host)  # antes de abrir o banco ou a porta
    except UnsafeBindError as e:
        print(f"\nO servidor não foi iniciado: {e}\n", file=sys.stderr)
        sys.exit(2)
    if os.getenv("DML_RELOAD") != "1":
        # Verifica o banco antes de subir o servidor, para mostrar uma mensagem clara.
        from app.main import create_app
        try:
            app = create_app(settings)
        except DatabaseToolError as e:
            print(f"\nO servidor não foi iniciado: {e}\n"
                  "Veja o estado com: python -m app.dbtools status\n", file=sys.stderr)
            sys.exit(2)
        uvicorn.run(app, host=settings.host, port=settings.port)
    else:
        uvicorn.run("app.main:create_app", factory=True, host=settings.host, port=settings.port, reload=True)
