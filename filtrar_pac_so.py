#!/usr/bin/env python3
"""
Filtra candidatos únicos que concluíram inscrição nas linhas
Processos Analíticos e Criativos (PAC) e Sonologia (SO),
agrupados por nível e linha, com nome, título e orientador pretendido.
"""
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
FILES = [
    BASE_DIR / "results-survey251219.csv",
    BASE_DIR / "results-survey251219a.csv",
]

LINHAS_ALVO = {
    "Processos Analíticos e Criativos": "PAC",
    "Sonologia": "SO",
}


# ── helpers ──────────────────────────────────────────────────────────────────

def clean_text(value):
    if value is None:
        return ""
    value = str(value).replace("\xa0", " ").strip()
    return re.sub(r"\s+", " ", value)


def norm_key(value):
    return clean_text(value).casefold()


def normalize_cpf(value):
    return re.sub(r"\D", "", clean_text(value))


def is_completed(row):
    if clean_text(row.get("Data de envio", "")):
        return True
    ultima = clean_text(row.get("Última página", ""))
    return ultima.isdigit() and int(ultima) >= 3


def candidate_key(row):
    cpf = normalize_cpf(row.get("CPF", ""))
    if len(cpf) >= 11:
        return f"cpf:{cpf}"
    email = norm_key(row.get("Endereço de e-mail", ""))
    if email and "@" in email:
        return f"email:{email}"
    nome = norm_key(row.get("Nome", ""))
    nasc = clean_text(row.get("Data de nascimento", ""))
    if nome and nasc:
        return f"nome_data:{nome}|{nasc}"
    rid = clean_text(row.get("ID da resposta", ""))
    return f"id:{rid}" if rid else "fallback_sem_id"


def canonical(values):
    cleaned = [clean_text(v) for v in values if clean_text(v)]
    if not cleaned:
        return ""
    counts = Counter(cleaned)
    return sorted(counts.items(), key=lambda x: (-x[1], x[0]))[0][0]


def parse_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        headers = reader.fieldnames or []
    return headers, rows


# ── main ─────────────────────────────────────────────────────────────────────

def main():
    # Carregar e filtrar linhas concluídas
    completed = []
    for file_path in FILES:
        _, rows = parse_csv(file_path)
        for row in rows:
            if is_completed(row):
                completed.append(row)

    # Deduplicar por candidato
    bucket = defaultdict(list)
    for row in completed:
        bucket[candidate_key(row)].append(row)

    unique = []
    for rows in bucket.values():
        nivel = canonical([r.get("Nível", "") for r in rows])
        linha = canonical([r.get("Linha de pesquisa", "") for r in rows])
        nome = canonical([r.get("Nome", "") for r in rows])
        orientador = canonical([r.get("Orientador Pretendido", "") for r in rows])
        titulo = canonical([r.get("Título do Projeto de Pesquisa", "") for r in rows])
        unique.append(
            {
                "nivel": nivel,
                "linha": linha,
                "nome": nome,
                "orientador": orientador,
                "titulo": titulo,
            }
        )

    # Filtrar apenas PAC e SO
    filtrados = [
        c for c in unique
        if clean_text(c["linha"]) in LINHAS_ALVO
    ]

    # Agrupar por (nível, sigla_linha)
    grupos = defaultdict(list)
    for c in filtrados:
        nivel = clean_text(c["nivel"]) or "(não informado)"
        sigla = LINHAS_ALVO[clean_text(c["linha"])]
        grupos[(nivel, sigla)].append(c)

    # Imprimir
    print(f"{'='*70}")
    print("CANDIDATOS ÚNICOS CONCLUÍDOS — PAC e SO")
    print(f"{'='*70}")

    for (nivel, sigla) in sorted(grupos.keys()):
        candidatos = sorted(grupos[(nivel, sigla)], key=lambda c: c["nome"].casefold())
        print(f"\n{nivel} — {sigla} ({len(candidatos)} candidato{'s' if len(candidatos) != 1 else ''})")
        print(f"{'-'*70}")
        for i, c in enumerate(candidatos, 1):
            print(f"{i:>2}. {c['nome'] or '(nome não informado)'}")
            print(f"    Título    : {c['titulo'] or '(não informado)'}")
            print(f"    Orientador: {c['orientador'] or '(não informado)'}")

    print(f"\n{'='*70}")
    total = len(filtrados)
    print(f"Total: {total} candidato{'s' if total != 1 else ''} únicos (PAC + SO)")


if __name__ == "__main__":
    main()
