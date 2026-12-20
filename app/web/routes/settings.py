from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RunLog
from app.web.deps import get_db, get_settings, render

router = APIRouter()

INTEGRATIONS = [
    # (nome, estado, credencial, observação) — estado reflete o que EXISTE no código.
    ("Google Trends — em alta (RSS)", "ativo", "não requer",
     "Feed público por país. Não é API oficial documentada; pode mudar sem aviso."),
    ("Google Notícias (RSS)", "ativo", "não requer",
     "Uso como radar interno. Termos do feed: leitura pessoal, não republicar conteúdo."),
    ("Wikipedia Pageviews (Wikimedia API)", "ativo", "não requer",
     "Dados oficiais de visualizações. Recomendado informar DML_CONTACT no User-Agent."),
    ("Claude API (geração de ganchos/roteiros)", "opcional", "ant auth login ou ANTHROPIC_API_KEY",
     "Ativar com DML_LLM_PROVIDER=anthropic. Sem ela, use o modo template ou o modo manual (copiar prompt)."),
    ("YouTube Data API v3", "não implementado", "chave de API (Google Cloud)", "Próxima etapa: busca, concorrência e métricas públicas."),
    ("YouTube Analytics API", "não implementado", "OAuth do canal", "Etapa de Analytics."),
    ("TikTok / Instagram (publicação e métricas)", "não implementado", "apps aprovados pelas plataformas",
     "Exigem revisão de app; publicação continuará com aprovação humana."),
    ("ElevenLabs (narração)", "não implementado", "chave de API", "Etapa de produção (narração + tempos reais para legendas)."),
]


@router.get("/settings")
def settings_page(request: Request, db: Session = Depends(get_db), settings=Depends(get_settings)):
    runs = list(db.scalars(select(RunLog).order_by(RunLog.id.desc()).limit(30)))
    return render(request, "settings.html", integrations=INTEGRATIONS, runs=runs, settings=settings)
