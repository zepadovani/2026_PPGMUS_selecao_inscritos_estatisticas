#!/usr/bin/env python3
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

BASE_DIR = Path(__file__).resolve().parent
INPUT_CSV = BASE_DIR / "dados_todos_os_anos.csv"
OUT_DIR = BASE_DIR / "saida"


def load_rows(path: Path):
    rows = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(
                {
                    "ano": int(row["ano"]),
                    "nivel": row["nivel"],
                    "linha_sigla": row["linha_sigla"],
                    "qtd_candidatos": int(row["qtd_candidatos"]),
                }
            )
    return rows


def plot_total_por_nivel(rows, out_path: Path):
    total_por_ano_nivel = defaultdict(int)
    anos = sorted({r["ano"] for r in rows})
    niveis = sorted({r["nivel"] for r in rows})

    for r in rows:
        total_por_ano_nivel[(r["ano"], r["nivel"])] += r["qtd_candidatos"]

    plt.figure(figsize=(10, 5))
    for nivel in niveis:
        y = [total_por_ano_nivel[(ano, nivel)] for ano in anos]
        plt.plot(anos, y, marker="o", linewidth=2, label=nivel)

    plt.title("Evolução total de inscritos por nível")
    plt.xlabel("Ano")
    plt.ylabel("Qtd. de inscritos")
    plt.xticks(anos)
    plt.grid(True, linestyle="--", alpha=0.35)
    plt.legend()
    plt.tight_layout()
    plt.savefig(out_path, dpi=150)
    plt.close()


def plot_por_nivel_linha(rows, out_path: Path):
    anos = sorted({r["ano"] for r in rows})
    niveis = sorted({r["nivel"] for r in rows})

    series = defaultdict(int)
    linhas_por_nivel = defaultdict(set)

    for r in rows:
        key = (r["ano"], r["nivel"], r["linha_sigla"])
        series[key] += r["qtd_candidatos"]
        linhas_por_nivel[r["nivel"]].add(r["linha_sigla"])

    fig, axes = plt.subplots(1, len(niveis), figsize=(14, 5), sharey=True)
    if len(niveis) == 1:
        axes = [axes]

    for ax, nivel in zip(axes, niveis):
        for sigla in sorted(linhas_por_nivel[nivel]):
            y = [series[(ano, nivel, sigla)] for ano in anos]
            ax.plot(anos, y, marker="o", linewidth=1.8, label=sigla)

        ax.set_title(nivel)
        ax.set_xlabel("Ano")
        ax.set_xticks(anos)
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.legend(title="Linha", fontsize=9)

    axes[0].set_ylabel("Qtd. de inscritos")
    fig.suptitle("Evolução de inscritos por nível e linha")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    rows = load_rows(INPUT_CSV)

    out_total = OUT_DIR / "evolucao_total_por_nivel.png"
    out_nivel_linha = OUT_DIR / "evolucao_por_nivel_linha.png"

    plot_total_por_nivel(rows, out_total)
    plot_por_nivel_linha(rows, out_nivel_linha)

    print("Gráficos gerados com sucesso:")
    print(f"- {out_total}")
    print(f"- {out_nivel_linha}")


if __name__ == "__main__":
    main()
