#!/usr/bin/env python3
import csv
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from pypdf import PdfReader

BASE_DIR = Path(__file__).resolve().parent
ANTERIORES_DIR = BASE_DIR / "anteriores"
CSV_2026_FILES = [
    BASE_DIR / "results-survey251219.csv",
    BASE_DIR / "results-survey251219a.csv",
]
OUT_DIR = BASE_DIR / "saida"

SIGLA_TO_LINHA = {
    "EM": "Educação Musical",
    "MC": "Música e Cultura",
    "MT": "Musicoterapia",
    "PM": "Performance Musical",
    "PAC": "Processos Analíticos e Criativos",
    "SO": "Sonologia",
}

LINHA_NORMALIZED_TO_SIGLA = {
    "educacao musical": "EM",
    "musica e cultura": "MC",
    "musicoterapia": "MT",
    "performance musical": "PM",
    "processos analiticos e criativos": "PAC",
    "sonologia": "SO",
}

SIGLAS_ORDERED = sorted(SIGLA_TO_LINHA.keys(), key=len, reverse=True)


def clean_text(value):
    if value is None:
        return ""
    value = str(value).replace("\xa0", " ").strip()
    value = re.sub(r"\s+", " ", value)
    return value


def normalize_text(value):
    value = clean_text(value).casefold()
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return value


def normalize_cpf(value):
    return re.sub(r"\D", "", clean_text(value))


def is_completed_2026(row):
    data_envio = clean_text(row.get("Data de envio", ""))
    ultima_pagina = clean_text(row.get("Última página", ""))
    if data_envio:
        return True
    if ultima_pagina.isdigit() and int(ultima_pagina) >= 3:
        return True
    return False


def candidate_key_2026(row):
    cpf = normalize_cpf(row.get("CPF", ""))
    if len(cpf) >= 11:
        return f"cpf:{cpf}"

    email = normalize_text(row.get("Endereço de e-mail", ""))
    if email and "@" in email:
        return f"email:{email}"

    nome = normalize_text(row.get("Nome", ""))
    nascimento = clean_text(row.get("Data de nascimento", ""))
    if nome and nascimento:
        return f"nome_data:{nome}|{nascimento}"

    resposta_id = clean_text(row.get("ID da resposta", ""))
    return f"id:{resposta_id}" if resposta_id else "id:sem_id"


def canonical_choice(values):
    values = [clean_text(v) for v in values if clean_text(v)]
    if not values:
        return ""
    counts = Counter(values)
    return sorted(counts.items(), key=lambda x: (-x[1], x[0]))[0][0]


def detect_sigla(text):
    text_clean = clean_text(text)
    text_upper = text_clean.upper()
    for sigla in SIGLAS_ORDERED:
        if re.search(rf"\b{re.escape(sigla)}\b", text_upper):
            return sigla

    text_norm = normalize_text(text_clean)
    for linha_norm, sigla in LINHA_NORMALIZED_TO_SIGLA.items():
        if linha_norm in text_norm:
            return sigla

    return ""


def parse_name_from_row_text(row_text):
    body = re.sub(r"^\s*\d+[\.)]?\s*", "", row_text)
    for sigla in SIGLAS_ORDERED:
        m = re.search(rf"\b{re.escape(sigla)}\b", body.upper())
        if m:
            return clean_text(body[: m.start()])
    return clean_text(body)


def parse_historic_pdf(pdf_path):
    m = re.match(r"(\d{4})_([MD])_(AC|COTAS)_inscritos\.pdf$", pdf_path.name)
    if not m:
        return []

    ano, nivel_code, tipo = m.groups()
    nivel = "Mestrado" if nivel_code == "M" else "Doutorado"

    reader = PdfReader(str(pdf_path))
    lines = []
    for page in reader.pages:
        text = page.extract_text() or ""
        page_lines = [clean_text(ln) for ln in text.splitlines() if clean_text(ln)]
        lines.extend(page_lines)

    records = []
    for idx, line in enumerate(lines):
        if not re.match(r"^\d+[\.)]?\s+", line):
            continue

        window = line
        if idx + 1 < len(lines):
            window = f"{line} {lines[idx + 1]}"

        sigla = detect_sigla(window)
        if not sigla:
            continue

        nome = parse_name_from_row_text(line)

        records.append(
            {
                "ano": int(ano),
                "nivel": nivel,
                "tipo": tipo,
                "linha_sigla": sigla,
                "linha_nome": SIGLA_TO_LINHA.get(sigla, ""),
                "candidato_nome": nome,
                "candidate_key": f"pdf:{pdf_path.name}:{line}",
                "origem": "pdf_historico",
                "arquivo_origem": pdf_path.name,
                "status_registro": "inscrito_listado_pdf",
            }
        )

    return records


def classify_tipo_2026(row):
    ac = normalize_text(row.get("Tipo de vaga [Ampla Concorrencia]", "")) == "sim"
    negro = normalize_text(row.get("Tipo de vaga [Autodeclarados Negros]", "")) == "sim"
    indigena = normalize_text(row.get("Tipo de vaga [Indígena]", "")) == "sim"
    pcd = normalize_text(row.get("Tipo de vaga [Pessoa com Deficiência Física]", "")) == "sim"

    cotas = negro or indigena or pcd

    if cotas:
        return "COTAS"
    if ac:
        return "AC"
    return ""


def parse_2026_csvs():
    merged_completed = []

    for csv_file in CSV_2026_FILES:
        with csv_file.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if is_completed_2026(row):
                    row_copy = dict(row)
                    row_copy["__source_file"] = csv_file.name
                    merged_completed.append(row_copy)

    buckets = defaultdict(list)
    for row in merged_completed:
        buckets[candidate_key_2026(row)].append(row)

    records = []
    for candidate_key, rows in buckets.items():
        nivel = canonical_choice([r.get("Nível", "") for r in rows])
        linha_nome_raw = canonical_choice([r.get("Linha de pesquisa", "") for r in rows])
        tipo = canonical_choice([classify_tipo_2026(r) for r in rows])
        nome = canonical_choice([r.get("Nome", "") for r in rows])
        sigla = detect_sigla(linha_nome_raw)

        if not nivel or not sigla or not tipo:
            continue

        records.append(
            {
                "ano": 2026,
                "nivel": nivel,
                "tipo": tipo,
                "linha_sigla": sigla,
                "linha_nome": SIGLA_TO_LINHA.get(sigla, linha_nome_raw),
                "candidato_nome": nome,
                "candidate_key": candidate_key,
                "origem": "csv_2026",
                "arquivo_origem": "results-survey251219*.csv",
                "status_registro": "inscricao_concluida_unica",
            }
        )

    return records


def write_csv(path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    all_records = []

    pdf_files = sorted(ANTERIORES_DIR.glob("*.pdf"))
    for pdf_path in pdf_files:
        all_records.extend(parse_historic_pdf(pdf_path))

    all_records.extend(parse_2026_csvs())

    unified_fields = [
        "ano",
        "nivel",
        "tipo",
        "linha_sigla",
        "linha_nome",
        "candidato_nome",
        "candidate_key",
        "origem",
        "arquivo_origem",
        "status_registro",
    ]

    unified_sorted = sorted(
        all_records,
        key=lambda r: (r["ano"], r["nivel"], r["tipo"], r["linha_sigla"], r["candidato_nome"]),
    )

    out_unified = OUT_DIR / "inscricoes_unificadas_2019_2026.csv"
    write_csv(out_unified, unified_sorted, unified_fields)

    agg = Counter()
    for r in unified_sorted:
        agg[(r["ano"], r["nivel"], r["tipo"], r["linha_sigla"], r["linha_nome"])] += 1

    agg_rows = []
    for (ano, nivel, tipo, sigla, linha_nome), qtd in sorted(agg.items()):
        agg_rows.append(
            {
                "ano": ano,
                "nivel": nivel,
                "tipo": tipo,
                "linha_sigla": sigla,
                "linha_nome": linha_nome,
                "qtd_candidatos": qtd,
            }
        )

    out_agg = OUT_DIR / "evolucao_inscricoes_ano_nivel_tipo_linha.csv"
    write_csv(
        out_agg,
        agg_rows,
        ["ano", "nivel", "tipo", "linha_sigla", "linha_nome", "qtd_candidatos"],
    )

    print("=== CONSOLIDAÇÃO CONCLUÍDA ===")
    print(f"Registros unificados: {len(unified_sorted)}")
    print(f"Arquivo detalhado: {out_unified}")
    print(f"Arquivo agregado: {out_agg}")

    print("\n=== AMOSTRA AGREGADA (2026) ===")
    for row in agg_rows:
        if row["ano"] == 2026:
            print(
                f"{row['ano']} | {row['nivel']} | {row['tipo']} | "
                f"{row['linha_sigla']} ({row['linha_nome']}): {row['qtd_candidatos']}"
            )


if __name__ == "__main__":
    main()
