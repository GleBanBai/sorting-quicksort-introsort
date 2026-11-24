#!/usr/bin/env python3
"""Строит рисунки для пояснительной записки по results/results.csv."""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(ROOT, "results", "results.csv")
OUT = os.path.join(ROOT, "report", "figs")
os.makedirs(OUT, exist_ok=True)

plt.rcParams.update({
    "font.family": ["Liberation Serif", "DejaVu Serif"],
    "font.size": 10,
    "axes.titlesize": 10,
    "axes.labelsize": 10,
    "legend.fontsize": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": "#d9d9d6",
    "grid.linewidth": 0.5,
    "axes.edgecolor": "#52514e",
    "lines.linewidth": 1.6,
    "lines.markersize": 5,
})

# Алгоритм -> (подпись, цвет, маркер, штрих)
STYLE = {
    "quicksort": ("Quicksort", "#2a78d6", "o", "-"),
    "introsort": ("Introsort", "#eb6834", "s", "-"),
    "introsort_noguard": ("Introsort без защиты", "#1baf7a", "^", "--"),
    "std_sort": ("std::sort", "#52514e", "D", ":"),
}

df = pd.read_csv(CSV, comment="#")
df["mean_us"] = df["mean_ns"] / 1000
df["median_us"] = df["median_ns"] / 1000


def series(t, alg, col):
    d = df[(df.type == t) & (df.alg == alg)].sort_values("n")
    return d["n"].to_numpy(), d[col].to_numpy()


def draw(ax, t, algs, col, norm=None, label=True):
    for a in algs:
        name, c, m, ls = STYLE[a]
        n, y = series(t, a, col)
        if norm == "nlogn":
            y = y / (n * np.log2(n))
        ax.plot(n, y, color=c, marker=m, linestyle=ls, label=name if label else None)


def save(fig, name):
    fig.savefig(os.path.join(OUT, name), dpi=220, bbox_inches="tight")
    plt.close(fig)


# ---- Рис. 1: случайные данные, время ---------------------------------------
fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.7, 2.7))
algs = ["quicksort", "introsort", "std_sort"]
draw(a1, "random", algs, "mean_us")
a1.set_xscale("log"); a1.set_yscale("log")
a1.set_xlabel("Размер массива n"); a1.set_ylabel("Среднее время, мкс")
a1.set_title("(а) время сортировки", loc="left")
a1.legend(frameon=False, loc="upper left")
draw(a2, "random", algs, "mean_ns", norm="nlogn", label=False)
a2.set_xscale("log")
a2.set_xlabel("Размер массива n"); a2.set_ylabel("Время / (n·log₂n), нс")
a2.set_title("(б) нормированное время", loc="left")
a2.set_ylim(bottom=0)
fig.tight_layout()
save(fig, "fig1_random_time.png")

# ---- Рис. 2: случайные данные, число операций ----------------------------------
fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.7, 2.5))
for a in ["quicksort", "introsort"]:
    name, c, m, ls = STYLE[a]
    n, y = series("random", a, "mean_cmp")
    a1.plot(n, y / (n * np.log2(n)), color=c, marker=m, linestyle=ls, label=name)
    n, y = series("random", a, "mean_swp")
    a2.plot(n, y / (n * np.log2(n)), color=c, marker=m, linestyle=ls, label=name)
for ax, ttl, yl in ((a1, "(а) сравнения", "Сравнений / (n·log₂n)"),
                    (a2, "(б) обмены и сдвиги", "Перемещений / (n·log₂n)")):
    ax.set_xscale("log"); ax.set_ylim(bottom=0)
    ax.set_xlabel("Размер массива n"); ax.set_ylabel(yl)
    ax.set_title(ttl, loc="left")
a1.legend(frameon=False, loc="lower right")
fig.tight_layout()
save(fig, "fig2_random_ops.png")

# ---- Рис. 3: разные типы данных, n = 10000 ------------------------------------
types = ["random", "nearly_sorted", "few_unique", "sorted", "reversed", "median3_killer"]
labels = ["случайные", "почти\nотсортир.", "10 разных\nзначений", "отсортир.", "обратные", "«убийца»\nмедианы 3"]
algs = ["quicksort", "introsort", "std_sort"]
fig, ax = plt.subplots(figsize=(6.7, 2.9))
w = 0.26
x = np.arange(len(types))
for i, a in enumerate(algs):
    name, c, m, ls = STYLE[a]
    vals = [df[(df.type == t) & (df.alg == a) & (df.n == 10000)]["median_us"].iloc[0] for t in types]
    ax.bar(x + (i - 1) * w, vals, width=w - 0.03, color=c, label=name)
ax.set_yscale("log")
ax.set_xticks(x); ax.set_xticklabels(labels)
ax.set_ylabel("Медианное время, мкс (log)")
ax.grid(axis="x", visible=False)
ax.legend(frameon=False, ncol=3, loc="upper left")
fig.tight_layout()
save(fig, "fig3_types_bar.png")

# ---- Рис. 4: «убийственная» последовательность -----------------------------------
fig, ax = plt.subplots(figsize=(6.7, 2.8))
for a in ["quicksort", "introsort_noguard", "introsort", "std_sort"]:
    name, c, m, ls = STYLE[a]
    n, y = series("median3_killer", a, "median_us")
    ax.plot(n, y, color=c, marker=m, linestyle=ls, label=name)
n = np.array([100, 10000])
base = df[(df.type == "median3_killer") & (df.alg == "quicksort") & (df.n == 10000)]["median_us"].iloc[0]
ax.plot(n, base * (n / 10000) ** 2, color="#b4b2a9", linewidth=0.9, linestyle="-.")
ax.set_xlim(7, 5e4)  # место справа для подписей линий-ориентиров
ax.text(1.25e4, base * 0.9, "∝ n²", color="#52514e", fontsize=9, va="center")
b2 = df[(df.type == "median3_killer") & (df.alg == "introsort") & (df.n == 10000)]["median_us"].iloc[0]
ax.plot(n, b2 * (n * np.log2(n)) / (10000 * np.log2(10000)), color="#b4b2a9", linewidth=0.9, linestyle="-.")
ax.text(1.25e4, b2 * 0.55, "∝ n·log n", color="#52514e", fontsize=9, va="center")
ax.set_xscale("log"); ax.set_yscale("log")
ax.set_xlabel("Размер массива n"); ax.set_ylabel("Медианное время, мкс")
ax.legend(frameon=False, loc="upper left")
fig.tight_layout()
save(fig, "fig4_killer.png")

print("Рисунки сохранены в", OUT)
