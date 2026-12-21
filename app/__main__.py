"""Executa localmente: python -m app  (abre em http://127.0.0.1:8000)."""
import os
import sys

import uvicorn

from app.dbtools.sqlite_util import DatabaseToolError

if __name__ == "__main__":
    if os.getenv("DML_RELOAD") != "1":
        # Verifica o banco antes de subir o servidor, para mostrar uma mensagem clara.
        from app.main import create_app
        try:
            app = create_app()
        except DatabaseToolError as e:
            print(f"\nO servidor não foi iniciado: {e}\n"
                  "Veja o estado com: python -m app.dbtools status\n", file=sys.stderr)
            sys.exit(2)
        uvicorn.run(app, host=os.getenv("DML_HOST", "127.0.0.1"), port=int(os.getenv("DML_PORT", "8000")))
    else:
        uvicorn.run("app.main:create_app", factory=True, host=os.getenv("DML_HOST", "127.0.0.1"),
                    port=int(os.getenv("DML_PORT", "8000")), reload=True)
