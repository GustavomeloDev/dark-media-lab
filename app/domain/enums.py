"""Vocabulário controlado do sistema (valores gravados no banco + rótulos de UI)."""

PAUTA_STATUS = {
    "ideia": "Ideia",
    "pesquisa": "Em pesquisa",
    "roteiro": "Em roteiro",
    "producao": "Em produção",
    "aprovacao": "Aguardando aprovação",
    "agendada": "Agendada",
    "publicada": "Publicada",
    "arquivada": "Arquivada",
}

FORMATS = {
    "short_narrado": "Short narrado (9:16)",
    "short_lista": "Short em lista / top N",
    "short_pergunta": "Short pergunta-resposta",
    "serie_episodio": "Episódio de série",
    "longo_documentario": "Vídeo longo / documentário",
    "analise": "Análise / opinião editorial",
    "noticia": "Notícia comentada",
}

SOURCE_KINDS = {
    "escritura": "Texto bíblico (indicar tradução)",
    "academico": "Acadêmico / arqueologia / pesquisa",
    "oficial": "Fonte oficial (clube, órgão, instituição)",
    "imprensa": "Imprensa",
    "livro": "Livro",
    "dados": "Base de dados / estatística",
    "outro": "Outro",
}

CLAIM_KINDS = {
    "texto_biblico": "Texto bíblico",
    "tradicao": "Tradição religiosa",
    "hipotese": "Hipótese histórica / interpretação",
    "fato": "Fato verificável",
    "dado_atual": "Dado atual (resultado, notícia, número)",
    "opiniao": "Opinião editorial",
}

LEVELS = {"baixa": "Baixa", "media": "Média", "alta": "Alta", "desconhecida": "Desconhecida"}

OPP_CATEGORIES = {
    "EXPLOSIVO": "Explosivo — prioridade",
    "ALTO_POTENCIAL": "Alto potencial — produzir em breve",
    "EVERGREEN": "Evergreen — relevante por muito tempo",
    "EXPERIMENTAL": "Experimental — testar abordagem",
    "SATURADO": "Saturado — evitar abordagem genérica",
}

PLATFORMS = {
    "youtube_shorts": "YouTube Shorts",
    "tiktok": "TikTok",
    "reels": "Instagram Reels",
    "youtube_longo": "YouTube (longo)",
}

CALENDAR_STATUS = {
    "planejado": "Planejado",
    "pronto": "Pronto para revisão",
    "aprovado": "Aprovado (humano)",
    "publicado": "Publicado",
    "cancelado": "Cancelado",
}

SCRIPT_STATUS = {"rascunho": "Rascunho", "revisao": "Em revisão", "aprovado": "Aprovado"}

SIGNAL_SOURCES = {
    "google_trends": "Google Trends (em alta, diário)",
    "google_news": "Google Notícias (RSS)",
    "wikipedia": "Wikipedia (visualizações de página)",
}
