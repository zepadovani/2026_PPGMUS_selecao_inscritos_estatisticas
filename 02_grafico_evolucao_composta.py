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

# -------------------------------------------------------------------------
# CONSTANTS & CONFIG
# -------------------------------------------------------------------------

DIC_COLOR_LINHA = {
    "EM": "#66c2a5",
    "MC": "#fc8d62",
    "MT": "#8da0cb",
    "PAC": "#e78ac3",
    "PM": "#a6d854",
    "SO": "#5f80ac",
}

ORDERED_LINES = sorted(DIC_COLOR_LINHA.keys())


# -------------------------------------------------------------------------
# DATA LOADING HELPERS
# -------------------------------------------------------------------------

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

    required = ["M_inscritos_total", "D_inscritos_total"]
    # Check for missing columns but allow proceeding if partial data exists (though strict check is better)
    missing = [col for col in required if col not in df.columns]
    if missing:
        print(f"Aviso: Arquivo {path.name} sem colunas solicitadas: {missing}. Serão assumidas como 0.")
        for col in missing:
            df[col] = 0

    for col in required:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    df.index = df.index.astype(str).str.strip()
    return df


def get_data_by_year_line(csv_dir: Path) -> pd.DataFrame:
    """
    Returns DataFrame with columns: [year, line, m_insc, d_insc, total_insc]
    """
    files_map = discover_selection_files(csv_dir)
    years = sorted(files_map.keys())
    
    records = []
    
    for year in years:
        df = load_sel_csv(files_map[year])
        
        for line in ORDERED_LINES:
            if line in df.index:
                m_insc = float(df.loc[line, "M_inscritos_total"])
                d_insc = float(df.loc[line, "D_inscritos_total"])
            else:
                m_insc = 0.0
                d_insc = 0.0
            
            records.append({
                "year": year,
                "line": line,
                "m_insc": m_insc,
                "d_insc": d_insc,
                "total_insc": m_insc + d_insc
            })
            
    return pd.DataFrame(records)


# -------------------------------------------------------------------------
# PLOTTING
# -------------------------------------------------------------------------

def get_colors_for_level(level_type: str) -> dict[str, str]:
    """
    Returns a dictionary of colors for the lines based on the level type.
    'total': base colors
    'mestrado': light colors
    'doutorado': dark colors
    """
    colors = {}
    for line, hex_color in DIC_COLOR_LINHA.items():
        rgb = mcolors.hex2color(hex_color)
        
        if level_type == 'mestrado':
            # Ligher version
            res_color = tuple(min(1.0, c) for c in rgb)
        elif level_type == 'doutorado':
            # Darker version
            res_color = tuple(max(0.0, c - 0.1) for c in rgb)
        else:
            # Base color
            res_color = rgb
            
        colors[line] = res_color
    return colors


def plot_stacked_bar(ax, df, value_col, level_type, title):
    years = sorted(df["year"].unique())
    lines = ORDERED_LINES
    colors = get_colors_for_level(level_type)
    
    # Prepare data for stacking
    # We need a bottom array initialized to zeros
    bottoms = np.zeros(len(years))
    
    for line in lines:
        # Extract values for this line across all years
        line_data = df[df["line"] == line]
        # Align with years (in case missing years)
        values = []
        for y in years:
            val = line_data[line_data["year"] == y][value_col].sum()
            values.append(val)
        
        values = np.array(values)
        
        # Plot bar
        ax.bar(
            years, 
            values, 
            bottom=bottoms, 
            label=line, 
            color=colors[line], 
            edgecolor="white",
            linewidth=0.5,
            width=0.6
        )
        
        # Add text labels for segments > 0
        for idx, val in enumerate(values):
            if val > 0:
                ax.text(
                    years[idx], 
                    bottoms[idx] + val/2, 
                    str(int(val)), 
                    ha='center', 
                    va='center', 
                    fontsize=8, 
                    color='white' if level_type == 'doutorado' else 'black',
                    fontweight='bold'
                )

        bottoms += values

    # Add total on top of bar
    for idx, total in enumerate(bottoms):
        if total > 0:
            ax.text(
                years[idx], 
                total + (max(bottoms)*0.01), 
                str(int(total)), 
                ha='center', 
                va='bottom', 
                fontsize=9, 
                fontweight='bold'
            )

    ax.set_title(title, fontsize=12, fontweight='bold', loc='left')
    ax.set_xticks(years)
    ax.grid(axis='y', linestyle=':', alpha=0.6)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)


def main():
    parser = argparse.ArgumentParser(description="Gera gráfico de evolução composta (3 linhas).")
    parser.add_argument("--csv-dir", type=Path, default=Path("csvs"), help="Diretório dos CSVs")
    parser.add_argument("--output-dir", type=Path, default=Path("graficos"), help="Diretório de saída")
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. Get Data
    df = get_data_by_year_line(args.csv_dir)
    if df.empty:
        print("Nenhum dado encontrado.")
        return

    # 2. Setup Plot
    fig, axes = plt.subplots(3, 1, figsize=(10, 15), sharex=True)
    
    # Row 1: M+D Total
    plot_stacked_bar(
        axes[0], 
        df, 
        value_col="total_insc", 
        level_type="total", 
        title="Evolução Total de Inscrições (Mestrado + Doutorado) por Linha"
    )
    
    # Row 2: Mestrado
    plot_stacked_bar(
        axes[1], 
        df, 
        value_col="m_insc", 
        level_type="mestrado", 
        title="Evolução de Inscrições - Mestrado por Linha"
    )
    
    # Row 3: Doutorado
    plot_stacked_bar(
        axes[2], 
        df, 
        value_col="d_insc", 
        level_type="doutorado", 
        title="Evolução de Inscrições - Doutorado por Linha"
    )

    # Global Legend (using lines from first plot)
    handles, labels = axes[0].get_legend_handles_labels()
    # Reverse to match stack order logic visually if needed, but standard is fine. 
    # Usually stacks build up, legend list matches bottom-up. 
    # Let's put legend outside or at the bottom.
    
    fig.legend(
        handles, 
        labels, 
        loc='lower center', 
        bbox_to_anchor=(0.5, 0.01), 
        ncol=len(ORDERED_LINES), 
        title="Linhas de Pesquisa",
        frameon=False
    )

    plt.tight_layout()
    plt.subplots_adjust(bottom=0.08) # Space for legend

    out_file = args.output_dir / "10_evolucao_inscricoes_composta.png"
    plt.savefig(out_file, dpi=300)
    print(f"Gráfico gerado em: {out_file}")

if __name__ == "__main__":
    main()
