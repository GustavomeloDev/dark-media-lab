"""Põe as falas de um pedido do aplicativo no video.json de um Short.  Uso: python3 cartoon/pedido.py pedido-12.json NOME

O contrato do pedido está em docs/PEDIDO_PRODUCAO.md. O texto falado entra como foi aprovado; só a divisão das legendas é automática.
O prompt de imagem não é usado: as cenas são desenhadas em filme.cpp.
"""
import hashlib, json, sys
from pathlib import Path

def ler(caminho):
    """Lê e confere o pedido; ValueError se ele não puder ser usado."""
    try:
        p = json.loads(Path(caminho).read_text(encoding='utf8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError(f'não consegui ler o pedido: {e}') from None
    if not isinstance(p, dict) or p.get('tipo') != 'dml-pedido-producao' or p.get('versao') != 1:
        raise ValueError('não é um pedido de produção da versão 1')
    resto = json.dumps({k: v for k, v in p.items() if k != 'integridade'}, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    if p.get('integridade') != 'sha256:' + hashlib.sha256(resto.encode('utf8')).hexdigest():
        raise ValueError('o arquivo foi alterado ou está incompleto: baixe o pedido de novo')
    if not p.get('cenas') or not all(any(c.isalnum() for c in s['narracao']) for s in p['cenas']):
        raise ValueError('há cena sem narração')
    return p

def legenda(texto, limite=20):
    """Divide a fala em pedaços curtos, sem quebrar palavra e fechando no fim de cada frase."""
    partes, atual = [], ''
    for palavra in texto.replace('|', ' ').split():
        if atual and len(atual) + 1 + len(palavra) > limite:
            partes.append(atual); atual = ''
        atual = f'{atual} {palavra}'.strip()
        if palavra[-1] in '.!?…':
            partes.append(atual); atual = ''
    return '|'.join(partes + [atual] * bool(atual))

def video(pedido):
    falas = [dict(fala=' '.join(c['narracao'].split()), legenda=legenda(c['narracao']), pausa=.3) for c in pedido['cenas']]
    estimativa = round(sum(len(f['fala']) for f in falas) / 15 + .3 * len(falas) + 1.5, 1)
    return dict(titulo=pedido['roteiro']['titulo'], estilo='cartoon', voz='pm_alex', velocidade=1.1, duracao=estimativa, falas=falas)

if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    destino = Path(__file__).parent / 'videos' / sys.argv[2]
    if not destino.is_dir():
        sys.exit(f'Crie antes o vídeo: bash cartoon/novo.sh {sys.argv[2]}')
    try:
        v = video(ler(sys.argv[1]))
        v['estilo'] = json.loads((destino / 'video.json').read_text(encoding='utf8')).get('estilo', 'cartoon')
    except ValueError as e:
        sys.exit(f'Pedido recusado: {e}')
    (destino / 'video.json').write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding='utf8')
    print(f"{len(v['falas'])} falas em {destino / 'video.json'}. Duração estimada: {v['duracao']} s; ajuste depois de gerar a voz.")
