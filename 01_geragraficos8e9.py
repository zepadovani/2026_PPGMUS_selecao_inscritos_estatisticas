#!/usr/bin/env python3

from __future__ import annotations

import argparse
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


DIC_COLOR_LINHA = {
    "EM": "#66c2a5",
    "MC": "#fc8d62",
    "MT": "#8da0cb",
    "PAC": "#e78ac3",
    "PM": "#a6d854",
    "SO": "#5f80ac",
}


def parse_year_from_filename(file_path: Path) -> int | None:
    name = file_path.stem
    match = re.search(r"(\d{2,4})$", name)
    if not match:
        return None

    raw = int(match.group(1))
    if raw < 100:
        return 2000 + raw
    return raw


def discover_selection_files(csv_dir: Path) -> dict[int, Path]:
    files_by_year: dict[int, Path] = {}
    for file_path in sorted(csv_dir.glob("sel*.csv")):
        year = parse_year_from_filename(file_path)
        if year is not None:
            files_by_year[year] = file_path
    return files_by_year


def load_sel_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)

    if "linha" in df.columns:
        df = df.set_index("linha")
    else:
        df = df.set_index(df.columns[0])

    required = ["M_vagas_total", "M_inscritos_total", "D_vagas_total", "D_inscritos_total"]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"Arquivo {path.name} sem colunas obrigatórias: {missing}")

    for col in required:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    df.index = df.index.astype(str).str.strip()
    return df


def build_evolution_dataframe(
    csv_dir: Path,
    years: list[int] | None,
    ordered_lines: list[str],
) -> tuple[pd.DataFrame, list[int]]:
    discovered = discover_selection_files(csv_dir)
    if not discovered:
        raise FileNotFoundError(f"Nenhum arquivo sel*.csv encontrado em {csv_dir}")

    if years is None:
        years = sorted(discovered.keys())
    else:
        missing_years = [year for year in years if year not in discovered]
        if missing_years:
            raise FileNotFoundError(f"CSV(s) ausente(s) para ano(s): {missing_years}. Arquivos encontrados: {sorted(discovered.keys())}")

    rows = []
    for year in years:
        df = load_sel_csv(discovered[year])

        for line in ordered_lines:
            m_vagas = float(df.loc[line, "M_vagas_total"]) if line in df.index else 0.0
            m_insc = float(df.loc[line, "M_inscritos_total"]) if line in df.index else 0.0
            d_vagas = float(df.loc[line, "D_vagas_total"]) if line in df.index else 0.0
            d_insc = float(df.loc[line, "D_inscritos_total"]) if line in df.index else 0.0

            rows.append({"ano": year, "linha": line, "nivel": "Mestrado", "vagas": m_vagas, "inscritos": m_insc})
            rows.append({"ano": year, "linha": line, "nivel": "Doutorado", "vagas": d_vagas, "inscritos": d_insc})

    df_evol = pd.DataFrame(rows)
    df_evol["razao"] = np.where(df_evol["vagas"] > 0, df_evol["inscritos"] / df_evol["vagas"], 0.0)
    return df_evol, years


def generate_figure_8(df_evolucao: pd.DataFrame, years: list[int], ordered_lines: list[str], output_dir: Path) -> None:
    n_lines = len(ordered_lines)
    fig_height = max(9, n_lines * 1.65)

    fig, axes = plt.subplots(n_lines, 2, figsize=(14, fig_height), squeeze=False)
    fig.suptitle(
        f"Evolução de Vagas e Inscritos por Linha de Pesquisa ({years[0]}-{years[-1]})",
        fontsize=14,
        fontweight="bold",
        y=0.98,
    )

    for row_idx, line in enumerate(ordered_lines):
        ax_m = axes[row_idx, 0]
        ax_d = axes[row_idx, 1]

        line_data = df_evolucao[df_evolucao["linha"] == line]
        m_data = line_data[line_data["nivel"] == "Mestrado"].set_index("ano")
        d_data = line_data[line_data["nivel"] == "Doutorado"].set_index("ano")

        m_vagas = [float(m_data.loc[year, "vagas"]) if year in m_data.index else 0.0 for year in years]
        m_inscritos = [float(m_data.loc[year, "inscritos"]) if year in m_data.index else 0.0 for year in years]
        d_vagas = [float(d_data.loc[year, "vagas"]) if year in d_data.index else 0.0 for year in years]
        d_inscritos = [float(d_data.loc[year, "inscritos"]) if year in d_data.index else 0.0 for year in years]

        base_color = DIC_COLOR_LINHA[line]
        rgb = mcolors.hex2color(base_color)
        light_color = tuple(min(1.0, c + 0.2) for c in rgb)
        dark_color = tuple(max(0.0, c - 0.2) for c in rgb)
        darker_line = tuple(max(0.0, c * 0.6) for c in rgb)

        ax_m.bar(years, m_vagas, alpha=0.7, color=light_color, edgecolor="black", linewidth=0.5)
        ax_m.plot(years, m_inscritos, marker="o", linewidth=2, markersize=5, color=darker_line)

        for year, vaga, insc in zip(years, m_vagas, m_inscritos):
            if vaga > 0:
                ax_m.text(year, vaga + 0.35, f"{int(vaga)}", ha="center", va="bottom", fontsize=7, fontweight="bold", color=darker_line)
            if insc > 0:
                ax_m.text(year, insc + 0.35, f"{int(insc)}", ha="center", va="bottom", fontsize=7, fontweight="bold")

        ax_m.set_title(f"{line} - Mestrado", fontsize=9, fontweight="bold", loc="left")
        ax_m.set_ylabel("Quantidade")
        ax_m.grid(True, alpha=0.3)
        ax_m.set_xticks(years)
        max_m = max(max(m_vagas), max(m_inscritos)) if years else 0
        if max_m > 0:
            ax_m.set_ylim(0, max_m * 1.15)

        ax_d.bar(years, d_vagas, alpha=0.7, color=dark_color, edgecolor="black", linewidth=0.5)
        ax_d.plot(years, d_inscritos, marker="o", linewidth=2, markersize=5, color=darker_line)

        for year, vaga, insc in zip(years, d_vagas, d_inscritos):
            if vaga > 0:
                ax_d.text(year, vaga + 0.35, f"{int(vaga)}", ha="center", va="bottom", fontsize=7, fontweight="bold", color=darker_line)
            if insc > 0:
                ax_d.text(year, insc + 0.35, f"{int(insc)}", ha="center", va="bottom", fontsize=7, fontweight="bold")

        ax_d.set_title(f"{line} - Doutorado", fontsize=9, fontweight="bold", loc="left")
        ax_d.set_ylabel("Quantidade")
        ax_d.grid(True, alpha=0.3)
        ax_d.set_xticks(years)
        max_d = max(max(d_vagas), max(d_inscritos)) if years else 0
        if max_d > 0:
            ax_d.set_ylim(0, max_d * 1.15)

    handles = [
        plt.Line2D([0], [0], color="black", linewidth=2, marker="o", label="Inscritos"),
        plt.Rectangle((0, 0), 1, 1, facecolor="gray", alpha=0.7, edgecolor="black", label="Vagas"),
    ]
    fig.legend(
        handles=handles,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.035),
        ncol=2,
        fontsize=10,
        frameon=True,
    )

    plt.tight_layout()
    plt.subplots_adjust(top=0.93, bottom=0.09)

    fig.text(
        0.5,
        0.015,
        f"Figura 8: Evolução de vagas (barras) e inscritos (linhas) por linha e nível ({years[0]}-{years[-1]}).",
        ha="center",
        fontsize=10,
    )

    output_path = output_dir / "8_evolucao_detalhada_por_linha.png"
    plt.savefig(output_path, dpi=300, bbox_inches="tight", facecolor="white", edgecolor="none")
    plt.close(fig)


def generate_figure_9(df_evolucao: pd.DataFrame, years: list[int], ordered_lines: list[str], output_dir: Path) -> None:
    n_years = len(years)
    fig_width = max(12, n_years * 3.8)

    fig, axes = plt.subplots(1, n_years, figsize=(fig_width, 6), sharey=True, squeeze=False)
    axes = axes[0]

    fig.suptitle(
        f"Relação Candidato/Vaga por Linha de Pesquisa e Nível ({years[0]}-{years[-1]})",
        fontsize=15,
        fontweight="bold",
    )

    x = np.arange(len(ordered_lines))
    width = 0.35

    for idx, year in enumerate(years):
        ax = axes[idx]
        year_data = df_evolucao[df_evolucao["ano"] == year]

        m_ratios = []
        d_ratios = []
        for line in ordered_lines:
            m = year_data[(year_data["linha"] == line) & (year_data["nivel"] == "Mestrado")]
            d = year_data[(year_data["linha"] == line) & (year_data["nivel"] == "Doutorado")]
            m_ratios.append(float(m["razao"].values[0]) if not m.empty else 0.0)
            d_ratios.append(float(d["razao"].values[0]) if not d.empty else 0.0)

        for i, line in enumerate(ordered_lines):
            rgb = mcolors.hex2color(DIC_COLOR_LINHA[line])
            light = tuple(min(1.0, c + 0.3) for c in rgb)
            dark = tuple(max(0.0, c - 0.2) for c in rgb)

            ax.bar(x[i] - width / 2, m_ratios[i], width, color=light, alpha=0.85, edgecolor="black", linewidth=0.5)
            ax.bar(x[i] + width / 2, d_ratios[i], width, color=dark, alpha=0.85, edgecolor="black", linewidth=0.5)

            if m_ratios[i] > 0:
                ax.text(x[i] - width / 2, m_ratios[i] + 0.08, f"{m_ratios[i]:.1f}", ha="center", va="bottom", fontsize=7, fontweight="bold")
            if d_ratios[i] > 0:
                ax.text(x[i] + width / 2, d_ratios[i] + 0.08, f"{d_ratios[i]:.1f}", ha="center", va="bottom", fontsize=7, fontweight="bold")

        ax.set_title(f"{year}", fontsize=12, fontweight="bold")
        if idx == 0:
            ax.set_ylabel("Razão Candidato/Vaga")

        ax.set_xticks(x)
        ax.set_xticklabels(ordered_lines, rotation=45, ha="right", fontsize=8)
        ax.grid(True, alpha=0.3, axis="y")

        if idx < n_years - 1:
            ax.spines["right"].set_visible(False)
        if idx > 0:
            ax.spines["left"].set_visible(False)
            ax.tick_params(left=False)

    legend_elements = [
        plt.Rectangle((0, 0), 1, 1, facecolor="lightgray", alpha=0.85, edgecolor="black", label="Mestrado"),
        plt.Rectangle((0, 0), 1, 1, facecolor="darkgray", alpha=0.85, edgecolor="black", label="Doutorado"),
    ]
    fig.legend(handles=legend_elements, loc="upper right", bbox_to_anchor=(0.985, 0.98), fontsize=10)

    plt.tight_layout()
    plt.subplots_adjust(top=0.85, bottom=0.16)

    fig.text(
        0.5,
        0.02,
        f"Figura 9: Razão candidato/vaga por linha de pesquisa e nível ({years[0]}-{years[-1]}).",
        ha="center",
        fontsize=10,
    )

    output_path = output_dir / "9_relacao_candidato_vaga_por_linha.png"
    plt.savefig(output_path, dpi=300, bbox_inches="tight", facecolor="white", edgecolor="none")
    plt.close(fig)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gera os gráficos dos slides 8 e 9 a partir de arquivos sel*.csv.")
    parser.add_argument(
        "--csv-dir",
        type=Path,
        default=Path("csvs"),
        help="Pasta com arquivos sel*.csv (ex.: sel21.csv ... sel26.csv)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("graficos"),
        help="Pasta de saída para PNGs",
    )
    parser.add_argument(
        "--anos",
        type=str,
        default="",
        help="Lista de anos separados por vírgula (ex.: 2021,2022,2023,2024,2025,2026). Se vazio, detecta automaticamente.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    if args.anos.strip():
        years = [int(x.strip()) for x in args.anos.split(",") if x.strip()]
    else:
        years = None

    ordered_lines = list(DIC_COLOR_LINHA.keys())
    df_evolucao, used_years = build_evolution_dataframe(
        csv_dir=args.csv_dir,
        years=years,
        ordered_lines=ordered_lines,
    )

    generate_figure_8(df_evolucao, used_years, ordered_lines, args.output_dir)
    generate_figure_9(df_evolucao, used_years, ordered_lines, args.output_dir)

    print("✅ Gráficos gerados com sucesso:")
    print(f" - {args.output_dir / '8_evolucao_detalhada_por_linha.png'}")
    print(f" - {args.output_dir / '9_relacao_candidato_vaga_por_linha.png'}")


if __name__ == "__main__":
    main()
