#!/usr/bin/env python3
"""
Figura 10 – Evolução de inscrições por linha de pesquisa (área empilhada)
3 painéis, de cima para baixo:
  Row 1 – Mestrado
  Row 2 – Doutorado
  Row 3 – Total (M + D)
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np
import pandas as pd


# ── cores canônicas (mesmas de 01_geragraficos8e9.py) ─────────────────────────
DIC_COLOR_LINHA: dict[str, str] = {
    "EM":  "#66c2a5",
    "MC":  "#fc8d62",
    "MT":  "#8da0cb",
    "PAC": "#e78ac3",
    "PM":  "#a6d854",
    "SO":  "#5f80ac",
}

# Ordem de empilhamento (de baixo para cima nas áreas)
STACK_ORDER = ["EM", "MC", "MT", "PAC", "PM", "SO"]


# ── leitura dos CSVs ───────────────────────────────────────────────────────────

def _year_from_path(p: Path) -> int | None:
    m = re.search(r"(\d{2,4})$", p.stem)
    if not m:
        return None
    raw = int(m.group(1))
    return 2000 + raw if raw < 100 else raw


def _load_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    idx_col = "linha" if "linha" in df.columns else df.columns[0]
    df = df.set_index(idx_col)
    df.index = df.index.astype(str).str.strip()
    for col in ("M_inscritos_total", "D_inscritos_total"):
        if col not in df.columns:
            df[col] = 0
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df


def load_data(csv_dir: Path) -> pd.DataFrame:
    """
    Returns a long DataFrame with columns:
        year, line, m_insc, d_insc, total_insc
    """
    files = {
        _year_from_path(p): p
        for p in sorted(csv_dir.glob("sel*.csv"))
        if _year_from_path(p) is not None
    }
    if not files:
        raise FileNotFoundError(f"Nenhum sel*.csv encontrado em {csv_dir}")

    rows = []
    for year, path in sorted(files.items()):
        df = _load_csv(path)
        for line in STACK_ORDER:
            m = float(df.loc[line, "M_inscritos_total"]) if line in df.index else 0.0
            d = float(df.loc[line, "D_inscritos_total"]) if line in df.index else 0.0
            rows.append({"year": year, "line": line, "m_insc": m, "d_insc": d, "total_insc": m + d})

    return pd.DataFrame(rows)


# ── função auxiliar de painel ──────────────────────────────────────────────────

def _make_area_panel(
    ax: plt.Axes,
    pivot: pd.DataFrame,      # index = year, columns = lines, values = counts
    years: list[int],
    title: str,
    ylabel: str,
    show_xlabel: bool,
) -> None:
    """Draw a single stacked-area panel."""
    colors = [DIC_COLOR_LINHA[line] for line in STACK_ORDER]

    # stackplot needs arrays: one per stack layer
    y_arrays = [pivot[line].values for line in STACK_ORDER]

    ax.stackplot(
        years,
        y_arrays,
        labels=STACK_ORDER,
        colors=colors,
        alpha=0.85,
    )

    # Totals on top of the stack
    totals = pivot[STACK_ORDER].sum(axis=1).values
    for x, total in zip(years, totals):
        ax.text(
            x, total + totals.max() * 0.015,
            str(int(total)),
            ha="center", va="bottom",
            fontsize=9, fontweight="bold",
        )

    ax.set_title(title, fontsize=11, fontweight="bold", loc="left", pad=6)
    ax.set_ylabel(ylabel, fontsize=9)
    ax.set_xticks(years)
    if show_xlabel:
        ax.set_xticklabels(years, fontsize=9)
    else:
        ax.set_xticklabels([])

    ax.yaxis.set_major_locator(ticker.MaxNLocator(integer=True, nbins=5))
    ax.set_xlim(years[0] - 0.4, years[-1] + 0.4)
    ax.set_ylim(0, totals.max() * 1.13)
    ax.grid(axis="y", linestyle=":", linewidth=0.6, alpha=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


# ── geração do gráfico ────────────────────────────────────────────────────────

def generate_figure_10(df: pd.DataFrame, output_dir: Path) -> None:
    years = sorted(df["year"].unique())

    # Pivot tables for each level
    pivot_m = df.pivot_table(index="year", columns="line", values="m_insc", fill_value=0)
    pivot_d = df.pivot_table(index="year", columns="line", values="d_insc", fill_value=0)
    pivot_t = df.pivot_table(index="year", columns="line", values="total_insc", fill_value=0)

    # Ensure all lines present in correct order
    for pv in (pivot_m, pivot_d, pivot_t):
        for line in STACK_ORDER:
            if line not in pv.columns:
                pv[line] = 0.0
        pv.sort_index(inplace=True)

    fig, axes = plt.subplots(3, 1, figsize=(11, 13), sharex=False)

    fig.suptitle(
        f"Figura 10 – Evolução de Inscrições por Linha de Pesquisa ({years[0]}–{years[-1]})",
        fontsize=13, fontweight="bold", y=0.99,
    )

    _make_area_panel(
        axes[0], pivot_m, years,
        title="Mestrado",
        ylabel="Inscritos",
        show_xlabel=False,
    )
    _make_area_panel(
        axes[1], pivot_d, years,
        title="Doutorado",
        ylabel="Inscritos",
        show_xlabel=False,
    )
    _make_area_panel(
        axes[2], pivot_t, years,
        title="Total (M + D)",
        ylabel="Inscritos",
        show_xlabel=True,
    )

    # Single shared legend below all panels
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles, labels,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.005),
        ncol=len(STACK_ORDER),
        title="Linhas de Pesquisa",
        title_fontsize=9,
        fontsize=9,
        frameon=False,
    )

    plt.tight_layout(rect=[0, 0.05, 1, 0.98])

    out = output_dir / "10_evolucao_area_empilhada.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Gráfico salvo em: {out}")


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Figura 10 – área empilhada de inscrições.")
    parser.add_argument("--csv-dir",    type=Path, default=Path("csvs"),    help="Pasta com sel*.csv")
    parser.add_argument("--output-dir", type=Path, default=Path("graficos"), help="Pasta de saída")
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    df = load_data(args.csv_dir)
    generate_figure_10(df, args.output_dir)


if __name__ == "__main__":
    main()
