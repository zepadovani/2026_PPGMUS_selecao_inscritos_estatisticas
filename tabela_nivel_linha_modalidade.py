#!/usr/bin/env python3
"""
Tabela de inscrições únicas por Nível / Linha / Modalidade (AC ou COTAS).
Exibe 0 quando não há candidatos em uma combinação.

O lookup de colunas usa slug (sem acentos/maiúsculas) para tolerar variações
de encoding e capitalização entre os dois arquivos CSV do LimeSurvey.
"""

import csv
import re
import unicodedata
from collections import Counter
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
FILES = [
    BASE_DIR / "results-survey251219.csv",
    BASE_DIR / "results-survey251219a.csv",
]

NIVEIS = ["Doutorado", "Mestrado"]
LINHAS_ORDEM = ["EM", "MC", "MT", "PM", "PAC", "SO"]
LINHAS_NOMES = {
    "EM":  "Educação Musical",
    "MC":  "Música e Cultura",
    "MT":  "Musicoterapia",
    "PM":  "Performance Musical",
    "PAC": "Processos Analíticos e Criativos",
    "SO":  "Sonologia",
}
MODALIDADES = ["AC", "COTAS"]

# ── helpers gerais ───────────────────────────────────────────────────────────

def clean_text(v):
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ").strip())

def norm_key(v):
    return clean_text(v).casefold()

def slug(s: str) -> str:
    """Remove acentos e pontuação; retorna apenas letras/dígitos ASCII em minúsculo."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s.lower())

# ── índice de colunas tolerante a variações ───────────────────────────────────

def build_col_index(fieldnames) -> dict:
    """Mapeia slug → nome_original para lookup insensível a acento/capitalização."""
    return {slug(h): h for h in (fieldnames or [])}

def col_get(row: dict, ci: dict, *candidates) -> str:
    """
    Retorna o valor da primeira coluna candidata encontrada.
    Tenta busca exata primeiro; depois por slug (sem acentos/maiúsculas).
    """
    for name in candidates:
        if name in row:
            return clean_text(row[name])
        s = slug(name)
        if s in ci:
            return clean_text(row.get(ci[s], ""))
    return ""

# ── filtros e classificação ───────────────────────────────────────────────────

def is_completed(row: dict, ci: dict) -> bool:
    if col_get(row, ci, "Data de envio"):
        return True
    ultima = col_get(row, ci, "Última página", "Ultima pagina")
    return ultima.isdigit() and int(ultima) >= 3

def candidate_key(row: dict, ci: dict) -> str:
    cpf = re.sub(r"\D", "", col_get(row, ci, "CPF"))
    if len(cpf) >= 11:
        return f"cpf:{cpf}"
    email = norm_key(col_get(row, ci, "Endereço de e-mail", "Email"))
    if email and "@" in email:
        return f"email:{email}"
    nome = norm_key(col_get(row, ci, "Nome"))
    nasc = col_get(row, ci, "Data de nascimento")
    if nome and nasc:
        return f"nome_data:{nome}|{nasc}"
    rid = col_get(row, ci, "ID da resposta")
    return f"fallback:{rid}" if rid else "fallback_sem_id"

def get_modalidade(row: dict, ci: dict) -> str:
    """
    COTAS = candidato marcou Autodeclarados Negros, Indígena ou PcD com 'Sim'.
    AC    = candidato marcou Ampla Concorrência com 'Sim'.
    Valores possíveis nos CSVs do LimeSurvey: 'Sim', 'Não', 'N/A'.
    O slug() garante que colunas com acentos (Indígena, Deficiência) sejam
    encontradas independentemente de variações de encoding no cabeçalho.
    """
    negro = norm_key(col_get(row, ci,
        "Tipo de vaga [Autodeclarados Negros]")) == "sim"
    ind   = norm_key(col_get(row, ci,
        "Tipo de vaga [Indígena]",
        "Tipo de vaga [Indigena]")) == "sim"
    pcd   = norm_key(col_get(row, ci,
        "Tipo de vaga [Pessoa com Deficiência Física]",
        "Tipo de vaga [Pessoa com Deficiencia Fisica]")) == "sim"
    if negro or ind or pcd:
        return "COTAS"
    ampla = norm_key(col_get(row, ci,
        "Tipo de vaga [Ampla Concorrencia]")) == "sim"
    if ampla:
        return "AC"
    return "(não informado)"

def get_sigla(linha: str) -> str:
    mapa = {
        "Educação Musical":                 "EM",
        "Performance Musical":              "PM",
        "Processos Analíticos e Criativos": "PAC",
        "Música e Cultura":                 "MC",
        "Musicoterapia":                    "MT",
        "Sonologia":                        "SO",
    }
    return mapa.get(clean_text(linha), clean_text(linha))

def canonical_choice(values):
    cleaned = [v for v in values if v]
    if not cleaned:
        return "(não informado)"
    return sorted(Counter(cleaned).items(), key=lambda x: (-x[1], x[0]))[0][0]

# ── leitura e deduplicação ────────────────────────────────────────────────────

rows_by_key: dict[str, list] = {}   # key → [(row, col_index), ...]

for f in FILES:
    with f.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        ci = build_col_index(reader.fieldnames)
        for row in reader:
            if not is_completed(row, ci):
                continue
            key = candidate_key(row, ci)
            rows_by_key.setdefault(key, []).append((row, ci))

# Para cada candidato único, escolhe o valor canônico de cada campo relevante
unique_candidates = []
for key, entries in rows_by_key.items():
    nivel = canonical_choice([
        col_get(r, ci, "Nível", "Nível de candidatura", "Nivel")
        for r, ci in entries
    ])
    linha = canonical_choice([
        col_get(r, ci, "Linha de pesquisa", "Linha de Pesquisa")
        for r, ci in entries
    ])
    modalidade = canonical_choice([get_modalidade(r, ci) for r, ci in entries])
    unique_candidates.append({
        "key":        key,
        "nivel":      nivel,
        "linha":      get_sigla(linha),
        "modalidade": modalidade,
    })

# ── contagem por (nível, linha, modalidade) ───────────────────────────────────

contagem: dict[tuple, int] = {}
for c in unique_candidates:
    k = (c["nivel"], c["linha"], c["modalidade"])
    contagem[k] = contagem.get(k, 0) + 1

# ── saída ─────────────────────────────────────────────────────────────────────

print(f"Total de inscrições únicas (concluídas): {len(unique_candidates)}")
print()

for nivel in NIVEIS:
    print(f"{'─'*50}")
    print(f"  {nivel.upper()}")
    print(f"{'─'*50}")
    total_nivel = 0
    for sigla in LINHAS_ORDEM:
        nome_linha = LINHAS_NOMES[sigla]
        ac    = contagem.get((nivel, sigla, "AC"),    0)
        cotas = contagem.get((nivel, sigla, "COTAS"), 0)
        ni    = contagem.get((nivel, sigla, "(não informado)"), 0)
        total_linha = ac + cotas + ni
        total_nivel += total_linha
        print(f"\n  Nível:      {nivel}")
        print(f"  Linha:      {nome_linha} ({sigla})")
        print(f"  Modalidade: AC      →  {ac:>3} candidato(s)")
        print(f"  Modalidade: COTAS   →  {cotas:>3} candidato(s)")
        if ni:
            print(f"  Modalidade: (não informado) →  {ni:>3} candidato(s)")
        print(f"  Subtotal {sigla}: {total_linha}")
    print(f"\n  TOTAL {nivel.upper()}: {total_nivel}")
    print()
