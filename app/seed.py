"""Canais iniciais. São dados (editáveis na tela Canais), não código fixo."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Channel

CHANNELS = [
    dict(
        slug="biblia-fe-misterios", name="Bíblia, Fé e Mistérios", color="#c9a227",
        niche="Histórias bíblicas pouco conhecidas, personagens, profecias, contexto histórico e arqueológico",
        editorial_goal="Despertar curiosidade, emoção, reflexão e identificação.",
        guidelines=("- Citar livro, capítulo e versículo, indicando a tradução usada.\n"
                    "- Diferenciar SEMPRE: texto bíblico, tradição religiosa e hipótese histórica/acadêmica.\n"
                    "- Nunca inventar versículos, profecias ou interpretações como fatos comprovados.\n"
                    "- Tom respeitoso com diferentes tradições; evitar sensacionalismo sobre fé."),
        keywords=["bíblia", "biblico", "bíblico", "jesus", "cristo", "profecia", "apocalipse", "evangelho",
                  "arqueologia bíblica", "manuscritos do mar morto", "papa", "vaticano", "igreja", "anjo",
                  "moisés", "jerusalém", "páscoa"],
        news_queries=["arqueologia bíblica", "descoberta arqueológica Jerusalém", "manuscritos antigos Bíblia"],
        wiki_articles=["pt:Bíblia", "pt:Jesus", "pt:Manuscritos_do_Mar_Morto", "pt:Natal"],
        requires_claim_classification=True,
    ),
    dict(
        slug="corinthians", name="Corinthians e Universo do Futebol", color="#e5e5e5",
        niche="História, ídolos, torcida, bastidores, conquistas e atualidades do Corinthians",
        editorial_goal="Criar comunidade apaixonada: comentários, compartilhamentos e fidelização.",
        guidelines=("- Notícias, resultados e escalações: só com fonte confiável e data verificada.\n"
                    "- Direitos autorais: NÃO usar transmissões, cortes de partidas ou fotos de terceiros sem licença.\n"
                    "- Priorizar narração original, gráficos, animações, ilustrações e imagens licenciadas.\n"
                    "- Opinião editorial deve ser apresentada como opinião."),
        keywords=["corinthians", "timão", "timao", "neo química arena", "neo quimica arena",
                  "brasileirão", "brasileirao", "libertadores", "paulistão", "paulistao", "copa do brasil",
                  "palmeiras", "são paulo fc", "santos fc", "dérbi", "majestoso"],
        news_queries=["Corinthians", "Neo Química Arena"],
        wiki_articles=["pt:Sport_Club_Corinthians_Paulista", "pt:Neo_Química_Arena"],
    ),
    dict(
        slug="curiosidades", name="Curiosidades Gerais", color="#38bdf8",
        niche="Mistérios, ciência, psicologia, história, espaço, animais, corpo humano, tecnologia e IA",
        editorial_goal="Maximizar descoberta, compartilhamento e retenção: 'como eu não sabia disso?'",
        guidelines=("- Cada curiosidade precisa de fonte confiável (artigo científico, instituição, imprensa séria).\n"
                    "- Separar descoberta confirmada de hipótese ou estudo preliminar.\n"
                    "- Evitar 'fatos' virais sem origem rastreável."),
        keywords=["nasa", "cientistas", "descoberta", "estudo", "universo", "planeta", "espaço", "asteroide",
                  "eclipse", "cometa", "dinossauro", "inteligência artificial", "cérebro", "psicologia",
                  "oceano", "terremoto", "vulcão", "espécie", "arqueólogos", "múmia", "fóssil"],
        news_queries=["descoberta científica", "cientistas descobrem", "NASA", "inteligência artificial"],
        wiki_articles=["pt:Inteligência_artificial", "pt:Buraco_negro", "pt:Sistema_Solar"],
    ),
]


def seed_channels(db: Session) -> int:
    if db.scalar(select(Channel.id).limit(1)) is not None:
        return 0
    for c in CHANNELS:
        db.add(Channel(**c))
    db.commit()
    return len(CHANNELS)
