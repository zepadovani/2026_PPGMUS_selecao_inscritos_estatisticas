#!/usr/bin/env python3
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
FILES = [
    BASE_DIR / "results-survey251219.csv",
    BASE_DIR / "results-survey251219a.csv",
]


def clean_text(value: str) -> str:
    if value is None:
        return ""
    value = str(value).replace("\xa0", " ").strip()
    value = re.sub(r"\s+", " ", value)
    return value


def norm_key(value: str) -> str:
    return clean_text(value).casefold()


def normalize_cpf(value: str) -> str:
    digits = re.sub(r"\D", "", clean_text(value))
    return digits


def is_completed(row: dict) -> bool:
    data_envio = clean_text(row.get("Data de envio", ""))
    ultima_pagina = clean_text(row.get("Última página", ""))

    if data_envio:
        return True

    if ultima_pagina.isdigit() and int(ultima_pagina) >= 3:
        return True

    return False


def candidate_key(row: dict) -> str:
    cpf = normalize_cpf(row.get("CPF", ""))
    if len(cpf) >= 11:
        return f"cpf:{cpf}"

    email = norm_key(row.get("Endereço de e-mail", ""))
    if email and "@" in email:
        return f"email:{email}"

    nome = norm_key(row.get("Nome", ""))
    nascimento = clean_text(row.get("Data de nascimento", ""))
    if nome and nascimento:
        return f"nome_data:{nome}|{nascimento}"

    resposta_id = clean_text(row.get("ID da resposta", ""))
    return f"fallback_id:{resposta_id}" if resposta_id else "fallback_sem_id"


def parse_csv(file_path: Path):
    with file_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        headers = reader.fieldnames or []
    return headers, rows


def canonical_choice(values):
    cleaned = [clean_text(v) for v in values if clean_text(v)]
    if not cleaned:
        return "(não informado)"
    counts = Counter(cleaned)
    return sorted(counts.items(), key=lambda x: (-x[1], x[0]))[0][0]


def modalidade_candidato(row: dict) -> str:
    ampla = norm_key(row.get("Tipo de vaga [Ampla Concorrencia]", "")) == "sim"
    negro = norm_key(row.get("Tipo de vaga [Autodeclarados Negros]", "")) == "sim"
    indigena = norm_key(row.get("Tipo de vaga [Indígena]", "")) == "sim"
    pcd = norm_key(row.get("Tipo de vaga [Pessoa com Deficiência Física]", "")) == "sim"

    if negro or indigena or pcd:
        return "COTAS"
    if ampla:
        return "AC"
    return "(não informado)"


# Vagas ofertadas conforme edital (ampla concorrência + reserva/cotas)
VAGAS = {
    ("Mestrado", "EM"):  5,
    ("Mestrado", "MC"):  3,
    ("Mestrado", "MT"):  4,
    ("Mestrado", "PM"): 11,
    ("Mestrado", "PAC"): 4,
    ("Mestrado", "SO"):  3,
    ("Doutorado", "EM"):  6,
    ("Doutorado", "MC"):  4,
    ("Doutorado", "MT"):  3,
    ("Doutorado", "PM"):  9,
    ("Doutorado", "PAC"): 4,
    ("Doutorado", "SO"):  4,
}


def linha_sigla(linha: str) -> str:
    normalized = clean_text(linha)
    mapa = {
        "Educação Musical": "EM",
        "Performance Musical": "PM",
        "Processos Analíticos e Criativos": "PAC",
        "Música e Cultura": "MC",
        "Musicoterapia": "MT",
        "Sonologia": "SO",
    }
    if normalized in mapa:
        return mapa[normalized]

    parts = [p for p in re.split(r"\s+", normalized) if p]
    if not parts:
        return "NI"
    return "".join(p[0].upper() for p in parts)


def main():
    datasets = []
    all_headers = []

    for file_path in FILES:
        headers, rows = parse_csv(file_path)
        datasets.append((file_path.name, headers, rows))
        all_headers.append(set(headers))

    # Estrutura
    common_headers = set.intersection(*all_headers) if all_headers else set()
    all_union = set.union(*all_headers) if all_headers else set()

    print("=== ESTRUTURA DOS ARQUIVOS ===")
    for name, headers, rows in datasets:
        print(f"\nArquivo: {name}")
        print(f"- Linhas (respostas): {len(rows)}")
        print(f"- Colunas: {len(headers)}")

    print("\nColunas em comum entre os dois arquivos:", len(common_headers))
    only_first = sorted(all_headers[0] - all_headers[1]) if len(all_headers) >= 2 else []
    only_second = sorted(all_headers[1] - all_headers[0]) if len(all_headers) >= 2 else []
    print(f"Colunas só no primeiro: {len(only_first)}")
    for c in only_first:
        print(f"  - {c}")
    print(f"Colunas só no segundo: {len(only_second)}")
    for c in only_second:
        print(f"  - {c}")

    # Consolidação de inscrições concluídas
    merged_completed = []
    total_raw_rows = 0
    total_completed_rows = 0

    for name, _headers, rows in datasets:
        total_raw_rows += len(rows)
        completed_rows = [r for r in rows if is_completed(r)]
        total_completed_rows += len(completed_rows)
        print(f"\n{name}: concluídas = {len(completed_rows)} / {len(rows)}")
        for r in completed_rows:
            r_copy = dict(r)
            r_copy["__source_file"] = name
            merged_completed.append(r_copy)

    # Deduplicação por candidato
    bucket = defaultdict(list)
    for row in merged_completed:
        bucket[candidate_key(row)].append(row)

    unique_candidates = []
    for key, rows in bucket.items():
        nivel = canonical_choice([r.get("Nível", "") for r in rows])
        linha = canonical_choice([r.get("Linha de pesquisa", "") for r in rows])
        modalidade = canonical_choice([modalidade_candidato(r) for r in rows])
        nome = canonical_choice([r.get("Nome", "") for r in rows])
        unique_candidates.append(
            {
                "candidate_key": key,
                "nome": nome,
                "nivel": nivel,
                "linha": linha,
                "modalidade": modalidade,
                "sources": sorted({r.get("__source_file", "") for r in rows}),
                "n_inscricoes": len(rows),
            }
        )

    by_nivel = Counter()
    by_nivel_linha = Counter()
    by_nivel_linha_modalidade = Counter()
    nomes_por_grupo = defaultdict(list)
    for c in unique_candidates:
        nivel = clean_text(c["nivel"]) or "(não informado)"
        linha = clean_text(c["linha"]) or "(não informado)"
        modalidade = clean_text(c["modalidade"]) or "(não informado)"
        nome = clean_text(c["nome"]) or "(nome não informado)"
        by_nivel[nivel] += 1
        by_nivel_linha[(nivel, linha)] += 1
        by_nivel_linha_modalidade[(nivel, linha, modalidade)] += 1
        nomes_por_grupo[(nivel, linha, modalidade)].append(nome)

    print("\n=== RESUMO DE INSCRIÇÕES CONCLUÍDAS (CONSOLIDADO) ===")
    print(f"Total de linhas (somando os dois CSVs): {total_raw_rows}")
    print(f"Total de linhas concluídas (antes da deduplicação): {total_completed_rows}")
    print(f"Candidatos únicos concluídos: {len(unique_candidates)}")

    print("\n--- Candidatos únicos por nível ---")
    for nivel, count in sorted(by_nivel.items(), key=lambda x: (-x[1], x[0])):
        print(f"{nivel}: {count}")

    # print("\n--- Candidatos únicos por nível e linha de pesquisa ---")
    # for (nivel, linha), count in sorted(by_nivel_linha.items(), key=lambda x: (-x[1], x[0][0], x[0][1])):
    #     print(f"{nivel} | {linha}: {count}")

    print("\n=== FORMATO POR NÍVEL E SIGLA (ORDEM ALFABÉTICA) ===")
    by_level_sigla = defaultdict(Counter)
    for (nivel, linha), count in by_nivel_linha.items():
        sigla = linha_sigla(linha)
        by_level_sigla[nivel][sigla] += count

    for nivel in sorted(by_level_sigla.keys()):
        print(f"\n{nivel}:")
        for sigla in sorted(by_level_sigla[nivel].keys()):
            print(f"{sigla}: {by_level_sigla[nivel][sigla]}")

    print("\n=== CANDIDATOS POR NÍVEL, LINHA E MODALIDADE ===")
    for nivel, linha, modalidade in sorted(by_nivel_linha_modalidade.keys()):
        nomes = sorted(set(nomes_por_grupo[(nivel, linha, modalidade)]), key=lambda x: x.casefold())
        print(f"\n{nivel} | {linha} | {modalidade} ({len(nomes)})")
        for i, nome in enumerate(nomes, 1):
            print(f"  {i:>2}. {nome}")

    print("\n=== RELAÇÃO CANDIDATOS / VAGA (por nível e linha) ===")
    header = f"{'Nível':<12} {'Sigla':<6} {'Candidatos':>11} {'Vagas':>6} {'Cand/Vaga':>10}"
    print(header)
    print("-" * len(header))

    total_cand = 0
    total_vagas = 0
    for (nivel, sigla), vagas in sorted(VAGAS.items()):
        cand = by_level_sigla.get(nivel, Counter()).get(sigla, 0)
        ratio = f"{cand/vagas:.2f}" if vagas else "—"
        print(f"{nivel:<12} {sigla:<6} {cand:>11} {vagas:>6} {ratio:>10}")
        total_cand += cand
        total_vagas += vagas
    print("-" * len(header))
    total_ratio = f"{total_cand/total_vagas:.2f}" if total_vagas else "—"
    print(f"{'TOTAL':<12} {'':6} {total_cand:>11} {total_vagas:>6} {total_ratio:>10}")


if __name__ == "__main__":
    main()
