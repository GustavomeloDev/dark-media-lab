"""Executa localmente: python -m app  (abre em http://127.0.0.1:8000)."""
import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run("app.main:create_app", factory=True, host=os.getenv("DML_HOST", "127.0.0.1"),
                port=int(os.getenv("DML_PORT", "8000")), reload=os.getenv("DML_RELOAD") == "1")
