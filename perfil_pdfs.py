from pathlib import Path
import re
from pypdf import PdfReader

base = Path('anteriores')
files = sorted(base.glob('*.pdf'))

print('arquivo|ano|nivel|tipo|inscritos?|resultado?|tem_linha?|tem_orientador?|header')
for f in files:
    m = re.match(r'(\d{4})_([MD])_(AC|COTAS)_inscritos\.pdf$', f.name)
    ano, nivel, tipo = m.groups() if m else ('?', '?', '?')

    text = ''
    reader = PdfReader(str(f))
    for p in reader.pages[:3]:
        text += '\n' + (p.extract_text() or '')

    t = text.lower()
    has_inscritos = 'relação de inscritos' in t or 'relacao de inscritos' in t
    has_resultado = 'resultado final' in t
    has_linha = 'linha de pesquisa' in t or 'linha de\npesquisa' in t
    has_orientador = 'orientador' in t

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    header = ''
    for ln in lines:
        ln_l = ln.lower()
        if 'nº' in ln_l and ('nome' in ln_l or 'candidato' in ln_l):
            header = re.sub(r'\s+', ' ', ln)[:120]
            break

    print(f"{f.name}|{ano}|{nivel}|{tipo}|{int(has_inscritos)}|{int(has_resultado)}|{int(has_linha)}|{int(has_orientador)}|{header}")
