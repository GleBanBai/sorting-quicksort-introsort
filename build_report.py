#!/usr/bin/env python3
"""Сборка пояснительной записки (DOCX -> PDF) по методическим рекомендациям.

Все числа в тексте берутся из results/results.csv (и results/repeat/*.csv),
поэтому текст не расходится с таблицами. Оглавление строится в два прохода:
сначала документ собирается с нулями, затем из PDF считываются страницы заголовков.

Запуск:
    python3 scripts/build_report.py [--student "И.И. Иванов"] [--group "Б24-191-1"]
                                    [--repo https://github.com/логин/репозиторий] [--year 2026]
Без аргументов ФИО, группа и ссылка остаются жёлтыми заглушками.
"""
import argparse
import math
import os
import re
import shutil
import subprocess
import sys

import pandas as pd
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import (WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX, WD_TAB_ALIGNMENT,
                            WD_TAB_LEADER)
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIGS = os.path.join(ROOT, "report", "figs")
OUTDIR = os.path.join(ROOT, "report")
BASENAME = "Kursovaya_Quicksort_vs_Introsort"

ap = argparse.ArgumentParser()
ap.add_argument("--student", default=None)
ap.add_argument("--group", default=None)
ap.add_argument("--repo", default=None)
ap.add_argument("--year", default="2026")
ap.add_argument("--compiler", default=None, help="например: Microsoft C/C++ Optimizing Compiler версии 19.xx.xxxxx (Visual Studio 2022)")
ap.add_argument("--cpu", default=None)
ap.add_argument("--ram", default=None, help="например: 16 ГиБ")
ap.add_argument("--os", default=None, help="например: Windows 11 Home, версия 23H2")
ap.add_argument("--power", default=None, help="например: при подключённом питании в режиме высокой производительности")
args = ap.parse_args()

PH_STUDENT, PH_GROUP = "Х.Х. Ххххххх", "Б24-191-Х"
PH_REPO = "https://github.com/ВАШ_ЛОГИН/sorting-quicksort-introsort"
STUDENT = args.student or PH_STUDENT
GROUP = args.group or PH_GROUP
REPO = args.repo or PH_REPO


def ph(value, text):
    """Значение или жёлтая заглушка [[...]] (в документе подсвечивается)."""
    return value if value else f"[[{text}]]"


COMPILER = ph(args.compiler, "Microsoft C/C++ Optimizing Compiler версии 19.ХХ.ХХХХХ, Visual Studio 2022")
CPU = ph(args.cpu, "модель процессора")
RAM = ph(args.ram, "N ГиБ")
OSN = ph(args.os, "Windows 10/11, версия")
POWER = ph(args.power, "при подключённом питании в режиме высокой производительности — проверьте и исправьте")

NB = " "
TOPIC = ("Сравнительный анализ алгоритмов сортировки: быстрая сортировка (Quicksort) "
         "и интроспективная сортировка (introsort)")

# --------------------------------------------------------------------------- данные
df = pd.read_csv(os.path.join(ROOT, "results", "results.csv"), comment="#")
timer_ns = float(open(os.path.join(ROOT, "results", "results.csv"), encoding="utf-8").readline().split("=")[1])
runs = [df]
for i in (2, 3):
    p = os.path.join(ROOT, "results", "repeat", f"results_run{i}.csv")
    if os.path.exists(p):
        runs.append(pd.read_csv(p, comment="#"))


def get(t, n, alg, col, d=None):
    d = d if d is not None else df
    return float(d[(d.type == t) & (d.n == n) & (d.alg == alg)][col].iloc[0])


def mean_us(t, n, a, d=None): return get(t, n, a, "mean_ns", d) / 1000
def med_us(t, n, a, d=None): return get(t, n, a, "median_ns", d) / 1000


def num(x, d=0):
    s = f"{x:,.{d}f}"
    return s.replace(",", NB).replace(".", ",")


def slope(t, a, col="median_ns", n1=1000, n2=10000):
    return math.log10(get(t, n2, a, col) / get(t, n1, a, col)) / math.log10(n2 / n1)


def H(n): return sum(1 / k for k in range(1, n + 1))


def raz(x, d=0):
    """'363 раза', '12 раз', '1,3 раза' — правильное согласование слова «раз»."""
    if d > 0:
        return f"{num(x, d)} раза"
    k = int(round(x))
    last2, last = k % 100, k % 10
    word = "раз" if (11 <= last2 <= 14 or last in (0, 1, 5, 6, 7, 8, 9)) else "раза"
    return f"{num(k)} {word}"


N = 10000
log2N = math.log2(N)
V = {}
V["sI"] = num(slope("random", "introsort", "mean_ns"), 2)
V["sQ"] = num(slope("random", "quicksort", "mean_ns"), 2)
V["sQsorted"] = num(slope("sorted", "quicksort"), 2)
V["sNG"] = num(slope("median3_killer", "introsort_noguard"), 2)
V["sQk"] = num(slope("median3_killer", "quicksort"), 2)
V["sIk"] = num(slope("median3_killer", "introsort"), 2)
V["nlogn_slope"] = num(math.log10((10000 * math.log2(10000)) / (1000 * math.log2(1000))), 2)

V["Q"], V["I"], V["S"] = (num(mean_us("random", N, a), 1) for a in ("quicksort", "introsort", "std_sort"))
V["Qm"], V["Im"] = (num(med_us("random", N, a), 0) for a in ("quicksort", "introsort"))
V["NGmean"] = num(mean_us("random", N, "introsort_noguard"), 1)
V["gain_mean"] = num((mean_us("random", N, "quicksort") / mean_us("random", N, "introsort") - 1) * 100, 0)
V["gain_med"] = num((med_us("random", N, "quicksort") / med_us("random", N, "introsort") - 1) * 100, 0)
ratios = [med_us("random", N, "quicksort", d) / med_us("random", N, "introsort", d) for d in runs]
V["ratio_runs"] = f"{num(min(ratios), 2)}–{num(max(ratios), 2)}"
V["nruns"] = str(len(runs))

# среднее по прогонам: отклонение между прогонами (случайные данные, n >= 100, средние времена)
devs = []
for a in ("quicksort", "introsort", "std_sort"):
    for n in (100, 200, 500, 1000, 2000, 5000, 10000):
        vals = [mean_us("random", n, a, d) for d in runs]
        m = sum(vals) / len(vals)
        devs.append(max(abs(v - m) / m for v in vals))
V["run_dev"] = num(max(devs) * 100, 0)

# introsort vs std::sort на случайных данных (медианы, n >= 500)
dv = [abs(med_us("random", n, "introsort") / med_us("random", n, "std_sort") - 1)
      for n in (500, 1000, 2000, 5000, 10000)]
V["is_vs_std"] = num(max(dv) * 100, 0)
_g = [(mean_us("random", N, "quicksort") / mean_us("random", N, "introsort") - 1) * 100,
      (med_us("random", N, "quicksort") / med_us("random", N, "introsort") - 1) * 100]
V["gain_lo"], V["gain_hi"] = num(min(_g), 0), num(max(_g), 0)
if len(runs) > 1:
    V["repro"] = (f"; он воспроизводится во всех {V['nruns']} независимых прогонах эксперимента (отношение медиан "
                  f"Quicksort/introsort {V['ratio_runs']}), а средние времена по прогонам различаются не более "
                  f"чем на {V['run_dev']} %")
else:
    V["repro"] = ""
GRAN100 = bool(((df.median_ns % 100) == 0).all())
V["gran_txt"] = (f" Шаг таймера составил 100{NB}нс (все медианы кратны 100{NB}нс), поэтому при n ≤ 200 времена "
                 f"измерены грубо, и для малых размеров следует сравнивать средние значения, а не медианы.") if GRAN100 else ""

# нормированное время
norm = [mean_us("random", n, a) * 1000 / (n * math.log2(n)) for n in (200, 500, 1000, 2000, 5000, 10000)
        for a in ("quicksort", "introsort")]
V["norm_lo"], V["norm_hi"] = num(min(norm), 1), num(max(norm), 1)

# операции
Qc, Ic = get("random", N, "quicksort", "mean_cmp"), get("random", N, "introsort", "mean_cmp")
Qs, Is = get("random", N, "quicksort", "mean_swp"), get("random", N, "introsort", "mean_swp")
Cth = 2 * (N + 1) * H(N) - 4 * N
V["Qc"], V["Ic"], V["Cth"] = num(Qc), num(Ic), num(Cth)
V["cdev"] = num(abs(Qc - Cth) / Cth * 100, 2)
V["Icn"] = num(Ic / (N * log2N), 2)
V["Qcn"] = num(Qc / (N * log2N), 2)
V["less_cmp"] = num((1 - Qc / Ic) * 100, 1)
V["Qs"], V["Is"] = num(Qs), num(Is)
V["sw_ratio"] = num(Qs / Is, 2)
_rr = df[(df.type == "random") & (df.alg == "introsort")]
_tot = int(_rr["runs"].sum())
_k = int(round((_rr["heap_rate"] * _rr["runs"]).sum()))


def _hp(k, tot, g):
    if k == 0:
        return "не срабатывала ни разу" if g == "f" else "не срабатывал ни разу"
    w = "запуске" if (k % 10 == 1 and k % 100 != 11) else "запусках"
    return ("сработала" if g == "f" else "сработал") + f" лишь в {k} {w} из {num(tot)}"


V["heap_f"], V["heap_m"] = _hp(_k, _tot, "f"), _hp(_k, _tot, "m")
V["heap_random_max"] = num(df[(df.type == "random") & (df.alg == "introsort")]["heap_rate"].max() * 100, 0)

# специальные данные (медианы, n = 10 000)
def r(t, a="quicksort", b="introsort"): return med_us(t, N, a) / med_us(t, N, b)


V["Q_sorted_ms"] = num(med_us("sorted", N, "quicksort") / 1000, 1)
V["I_sorted"] = num(med_us("sorted", N, "introsort"), 0)
V["r_sorted"] = num(r("sorted"), 0)
V["r_reversed"] = num(r("reversed"), 0)
V["r_nearly"] = num(r("nearly_sorted"), 0)
V["r_few"] = num(r("few_unique"), 0)
V["cmp_few"] = num(get("few_unique", N, "quicksort", "mean_cmp") / 1e6, 2)
V["cmp_sorted"] = num(get("sorted", N, "quicksort", "mean_cmp"))
V["r_killer"] = num(r("median3_killer"), 0)
V["r_sorted_w"] = raz(r("sorted"))
V["r_nearly_w"] = raz(r("nearly_sorted"))
V["r_few_w"] = raz(r("few_unique"))
V["r_reversed_w"] = raz(r("reversed"))
V["r_killer_w"] = raz(r("median3_killer"))
V["NGc"] = num(get("median3_killer", N, "introsort_noguard", "mean_cmp"))
V["Ick"] = num(get("median3_killer", N, "introsort", "mean_cmp"))
V["rc_killer"] = num(get("median3_killer", N, "introsort_noguard", "mean_cmp") /
                     get("median3_killer", N, "introsort", "mean_cmp"), 0)
V["NG_ms"] = num(med_us("median3_killer", N, "introsort_noguard") / 1000, 1)
V["I_k"] = num(med_us("median3_killer", N, "introsort"), 0)
V["Q_k_ms"] = num(med_us("median3_killer", N, "quicksort") / 1000, 1)
V["r_ng_i"] = num(r("median3_killer", "introsort_noguard", "introsort"), 0)
V["slow_I"] = num(med_us("median3_killer", N, "introsort") / med_us("random", N, "introsort"), 1)
V["slow_Q"] = num(med_us("median3_killer", N, "quicksort") / med_us("random", N, "quicksort"), 0)
V["slow_Q_w"] = raz(med_us("median3_killer", N, "quicksort") / med_us("random", N, "quicksort"))
V["rc_killer_w"] = raz(get("median3_killer", N, "introsort_noguard", "mean_cmp") /
                       get("median3_killer", N, "introsort", "mean_cmp"))
V["r_ng_i_w"] = raz(med_us("median3_killer", N, "introsort_noguard") / med_us("median3_killer", N, "introsort"))
sd_lo = min(med_us(t, N, "introsort") / med_us(t, N, "std_sort") for t in ("sorted", "reversed", "nearly_sorted"))
sd_hi = max(med_us(t, N, "introsort") / med_us(t, N, "std_sort") for t in ("sorted", "reversed", "nearly_sorted"))
V["is_slower_lo"], V["is_slower_hi"] = num((sd_lo - 1) * 100, 0), num((sd_hi - 1) * 100, 0)


def _vs_std(t):
    q = get(t, N, "introsort", "median_ns") / get(t, N, "std_sort", "median_ns")
    return f"время на {num((1 - q) * 100)} % меньше" if q <= 1 else f"время в {raz(q, 1)} больше"


for _t, _k2 in (("sorted", "vs_sorted"), ("reversed", "vs_reversed"), ("nearly_sorted", "vs_nearly"),
                ("few_unique", "vs_few"), ("median3_killer", "vs_killer")):
    V[_k2] = _vs_std(_t)
_rs = [r(t) for t in ("sorted", "reversed", "nearly_sorted", "few_unique")]
V["r_lo"], V["r_hi_w"] = num(min(_rs), 0), raz(max(_rs))
V["depth"] = str(2 * int(math.log2(N)))
V["timer"] = num(timer_ns, 0)

# --------------------------------------------------------------------------- документ
doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21), Cm(29.7)
sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Cm(2)
sec.footer_distance = Cm(1.0)
sec.different_first_page_header_footer = True   # титульный лист считается, но номер не печатается

FONT = "Times New Roman"
MONO = "Courier New"


def set_rfonts(rpr, name):
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for k in list(rf.attrib):
        del rf.attrib[k]
    for k in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(k), name)


def style_font(style, name, size, bold=False):
    style.font.name = name
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.italic = False
    style.font.color.rgb = RGBColor(0, 0, 0)
    set_rfonts(style.element.get_or_add_rPr(), name)


normal = doc.styles["Normal"]
style_font(normal, FONT, 12)
pf = normal.paragraph_format
pf.line_spacing = 1.5
pf.space_before = pf.space_after = Pt(0)
pf.first_line_indent = Cm(1.25)
pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
pf.widow_control = True


def make_heading_style(name, level, align):
    st = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    st.base_style = normal
    style_font(st, FONT, 12, bold=True)
    st.paragraph_format.first_line_indent = Cm(0)
    st.paragraph_format.alignment = align
    st.paragraph_format.keep_with_next = True
    st.paragraph_format.space_before = st.paragraph_format.space_after = Pt(0)
    ppr = st.element.get_or_add_pPr()
    ol = OxmlElement("w:outlineLvl")
    ol.set(qn("w:val"), str(level))
    ppr.append(ol)
    return st


make_heading_style("Глава", 0, WD_ALIGN_PARAGRAPH.CENTER)
make_heading_style("Параграф", 1, WD_ALIGN_PARAGRAPH.LEFT)

# номер страницы: внизу по центру
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
fp.paragraph_format.first_line_indent = Cm(0)
fp.paragraph_format.line_spacing = 1.0
run = fp.add_run()
set_rfonts(run._r.get_or_add_rPr(), FONT)
run.font.size = Pt(12)
for typ, txt in (("begin", None), (None, " PAGE "), ("end", None)):
    if typ:
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), typ)
    else:
        el = OxmlElement("w:instrText")
        el.set(qn("xml:space"), "preserve")
        el.text = txt
    run._r.append(el)

pending_blank = False
TOC_ENTRIES = []   # (уровень, текст)
PAGES = {}         # страницы заголовков: читаются из предыдущего запуска (report/.pages.json)
import json
_PJ = os.path.join(OUTDIR, ".pages.json")
if os.path.exists(_PJ):
    PAGES.update(json.load(open(_PJ, encoding="utf-8")))
_PAGES_BEFORE = dict(PAGES)


def add_runs(par, text, size=None, font=None, highlight=False, bold=False):
    """Разметка: **жирный**, __курсив__."""
    parts = re.split(r"(\*\*.+?\*\*|__.+?__|\[\[.+?\]\])", text)
    for part in parts:
        if not part:
            continue
        b, i, hl = bold, False, highlight
        if part.startswith("**"):
            part, b = part[2:-2], True
        elif part.startswith("__"):
            part, i = part[2:-2], True
        elif part.startswith("[["):
            part, hl = part[2:-2], True
        rn = par.add_run(part)
        rn.bold, rn.italic = b, i
        set_rfonts(rn._r.get_or_add_rPr(), font or FONT)
        if size:
            rn.font.size = Pt(size)
        if hl:
            rn.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return par


def flush_blank():
    global pending_blank
    if pending_blank:
        b = doc.add_paragraph()
        b.paragraph_format.first_line_indent = Cm(0)
        pending_blank = False


def P(text, indent=True, align=None, keep_next=False, size=None, highlight=False, single=False, bold=False,
      page_break=False, left=None):
    flush_blank()
    par = doc.add_paragraph()
    if not indent:
        par.paragraph_format.first_line_indent = Cm(0)
    if align is not None:
        par.alignment = align
    if keep_next:
        par.paragraph_format.keep_with_next = True
    if single:
        par.paragraph_format.line_spacing = 1.0
    if page_break:
        par.paragraph_format.page_break_before = True
    if left is not None:
        par.paragraph_format.left_indent = Cm(left)
    add_runs(par, text, size=size, highlight=highlight, bold=bold)
    return par


def heading(style, text, toc_level, page_break=False):
    global pending_blank
    par = doc.add_paragraph(style=style)
    if page_break:
        par.paragraph_format.page_break_before = True
    add_runs(par, text, bold=True)
    TOC_ENTRIES.append((toc_level, text))
    pending_blank = True   # после заголовка перед основным текстом — одна пустая строка
    return par


def H1(text, page_break=True): return heading("Глава", text, 0, page_break)
def H2(text): return heading("Параграф", text, 1)


def shade(el_pr, fill):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    el_pr.append(shd)


def code_block(caption, lines):
    flush_blank()
    c = doc.add_paragraph()
    c.paragraph_format.first_line_indent = Cm(0)
    c.paragraph_format.keep_with_next = True
    c.paragraph_format.line_spacing = 1.0
    c.paragraph_format.space_before = Pt(4)
    c.paragraph_format.space_after = Pt(3)
    c.alignment = WD_ALIGN_PARAGRAPH.LEFT
    add_runs(c, caption, size=12)
    for k, ln in enumerate(lines):
        par = doc.add_paragraph()
        pfm = par.paragraph_format
        pfm.first_line_indent = Cm(0)
        pfm.left_indent = Cm(0.3)
        pfm.line_spacing = 1.0
        pfm.keep_together = True
        pfm.keep_with_next = k < len(lines) - 1
        par.alignment = WD_ALIGN_PARAGRAPH.LEFT
        shade(par._p.get_or_add_pPr(), "F2F2F2")
        rn = par.add_run(ln if ln else " ")
        set_rfonts(rn._r.get_or_add_rPr(), MONO)
        rn.font.size = Pt(9.5)
    gap = doc.add_paragraph()
    gap.paragraph_format.first_line_indent = Cm(0)
    gap.paragraph_format.line_spacing = 1.0
    gap.paragraph_format.space_after = Pt(0)
    for rn in gap.runs:
        rn.font.size = Pt(4)


def figure(name, caption, width_cm):
    flush_blank()
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.first_line_indent = Cm(0)
    par.paragraph_format.line_spacing = 1.0
    par.paragraph_format.keep_with_next = True
    par.paragraph_format.space_before = Pt(6)
    par.add_run().add_picture(os.path.join(FIGS, name), width=Cm(width_cm))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.first_line_indent = Cm(0)
    cap.paragraph_format.line_spacing = 1.0
    cap.paragraph_format.space_after = Pt(8)
    add_runs(cap, caption, size=12)


def set_cell(cell, text, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER, fill=None, size=11):
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    par = cell.paragraphs[0]
    par.alignment = align
    par.paragraph_format.first_line_indent = Cm(0)
    par.paragraph_format.line_spacing = 1.0
    add_runs(par, text, size=size, bold=bold)
    if fill:
        shade(cell._tc.get_or_add_tcPr(), fill)


def table(caption, header, rows, widths, note=None, first_left=False):
    flush_blank()
    c = doc.add_paragraph()
    c.paragraph_format.first_line_indent = Cm(0)
    c.paragraph_format.line_spacing = 1.0
    c.paragraph_format.keep_with_next = True
    c.paragraph_format.space_before = Pt(6)
    c.paragraph_format.space_after = Pt(3)
    c.alignment = WD_ALIGN_PARAGRAPH.LEFT
    add_runs(c, caption, size=12)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for j, h in enumerate(header):
        set_cell(t.rows[0].cells[j], h, bold=True, fill="E7E6E6")
    for i, row in enumerate(rows, start=1):
        for j, v in enumerate(row):
            set_cell(t.rows[i].cells[j], v, align=WD_ALIGN_PARAGRAPH.LEFT if (j == 0 and first_left)
                     else WD_ALIGN_PARAGRAPH.CENTER)
    for j, w in enumerate(widths):
        t.columns[j].width = Cm(w)
    for row in t.rows:
        trpr = row._tr.get_or_add_trPr()
        cs = OxmlElement("w:cantSplit")
        trpr.append(cs)
        for j, w in enumerate(widths):
            row.cells[j].width = Cm(w)
    # таблица целиком на одной странице
    for row in t.rows[:-1]:
        for cell in row.cells:
            for par in cell.paragraphs:
                par.paragraph_format.keep_with_next = True
    if note:
        n = doc.add_paragraph()
        n.paragraph_format.first_line_indent = Cm(0)
        n.paragraph_format.line_spacing = 1.0
        n.paragraph_format.space_before = Pt(3)
        n.paragraph_format.space_after = Pt(8)
        n.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        add_runs(n, note, size=11)


# =========================================================================== ТИТУЛЬНЫЙ ЛИСТ
def centered(text, bold=False, highlight_parts=None):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.first_line_indent = Cm(0)
    add_runs(par, text, bold=bold)
    return par


centered("МИНОБРНАУКИ РОССИИ")
centered("ФГБОУ ВО «ИжГТУ имени М.Т. Калашникова»")
centered("Факультет «Информационные технологии»")
centered("Кафедра «Программное обеспечение»")
for _ in range(5):
    doc.add_paragraph().paragraph_format.first_line_indent = Cm(0)
centered("КУРСОВАЯ РАБОТА", bold=True)
centered("по дисциплине:")
centered("«Алгоритмы и структуры данных»")
centered(f"на тему: «{TOPIC}»")
for _ in range(4):
    doc.add_paragraph().paragraph_format.first_line_indent = Cm(0)


def right_block(label, who=None, ph=False):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.LEFT
    par.paragraph_format.first_line_indent = Cm(0)
    par.paragraph_format.left_indent = Cm(7.5)
    add_runs(par, label)
    return par


right_block("Выполнил(а):")
par = doc.add_paragraph()
par.paragraph_format.first_line_indent = Cm(0)
par.paragraph_format.left_indent = Cm(7.5)
par.alignment = WD_ALIGN_PARAGRAPH.LEFT
add_runs(par, "студент гр. ")
add_runs(par, GROUP, highlight=(GROUP == PH_GROUP))
add_runs(par, " ")
add_runs(par, STUDENT, highlight=(STUDENT == PH_STUDENT))
right_block("Проверил:")
right_block("д.э.н, доцент, заведующий кафедрой М.В. Леонов")
for _ in range(3):
    doc.add_paragraph().paragraph_format.first_line_indent = Cm(0)
centered(f"Ижевск, {args.year}")

# =========================================================================== ОГЛАВЛЕНИЕ (заполняется позже)
toc_anchor = doc.add_paragraph()    # заглушка; содержимое вставляется после сборки текста
toc_anchor.paragraph_format.page_break_before = True
toc_anchor.paragraph_format.first_line_indent = Cm(0)

# =========================================================================== ЗАДАНИЕ
H1("ИНДИВИДУАЛЬНОЕ ЗАДАНИЕ НА КУРСОВУЮ РАБОТУ")
P(f"**Тема курсовой работы:** «{TOPIC}»", indent=False)
P("**Цель курсовой работы:** проведение сравнительного анализа выбранных алгоритмов, включая теоретическое "
  "исследование их вычислительной сложности, практическую реализацию и экспериментальное тестирование "
  "производительности.", indent=False)
P("**Задачи курсовой работы:**", indent=False)
for t in (
    "исследовать теоретические основы выбранных алгоритмов: изучить принципы работы каждого алгоритма, "
    "проанализировать вычислительную сложность в лучшем, среднем и худшем случаях, выявить достоинства и "
    "недостатки каждого алгоритма;",
    "реализовать алгоритмы на выбранном языке программирования: обосновать выбор языка программирования, "
    "разработать программную реализацию алгоритмов, обеспечить корректность работы реализаций;",
    "провести экспериментальное исследование эффективности алгоритмов: разработать методику тестирования "
    "алгоритмов, сгенерировать тестовые данные различных типов и объемов, выполнить замеры времени выполнения "
    "алгоритмов;",
    "проанализировать полученные результаты: сравнить экспериментальные данные с теоретическими оценками, "
    "определить оптимальные области применения каждого алгоритма, сформулировать практические рекомендации по "
    "использованию.",
):
    P("– " + t)
P("Пояснительная записка должна быть объемом 10-20 страниц и содержать следующие структурные элементы: "
  "титульный лист, оглавление, индивидуальное задание, ссылку на репозиторий, введение, две основные главы, "
  "заключение и список использованных источников. Дополнительно требуется предоставить программную реализацию "
  "алгоритмов в публичном репозитории и подготовить презентацию для защиты объемом до 10 слайдов.")
P("Сдача курсовой работы в электронном виде должна быть осуществлена не позднее чем за три дня до даты защиты. "
  "Публикация исходного кода в репозитории GitHub также должна быть завершена за три дня до защиты. Защита "
  "работы проводится в соответствии с утвержденным графиком учебного процесса.")
P("При оценке работы учитываются полнота и глубина теоретического исследования, качество программной "
  "реализации алгоритмов, обоснованность методики тестирования, достоверность и наглядность представленных "
  "результатов, а также качество оформления пояснительной записки и презентации для защиты.")

# =========================================================================== ССЫЛКА
H1("ССЫЛКА НА КОД В ПУБЛИЧНОМ РЕПОЗИТОРИИ")
P("Публичный репозиторий: GitHub", indent=False)
P("Ссылка: ", indent=False)
add_runs(doc.paragraphs[-1], REPO, highlight=(REPO == PH_REPO))

# =========================================================================== ВВЕДЕНИЕ
H1("ВВЕДЕНИЕ")
P("Сортировка — упорядочение элементов последовательности по значению ключа — одна из фундаментальных задач "
  "информатики [1, 2]. Её практическая значимость определяется тем, что упорядоченность данных служит условием "
  "применимости других быстрых алгоритмов: бинарного поиска, слияния и соединения таблиц в системах управления "
  "базами данных, построения индексов и выполнения запросов с предложением ORDER BY. Сортировка используется "
  "при удалении дубликатов и группировке записей, при вычислении медиан и квантилей в статистической обработке, "
  "в вычислительной геометрии (построение выпуклой оболочки, метод заметающей прямой), при упорядочении событий "
  "в журналах и очередях. Функция сортировки входит в стандартные библиотеки практически всех языков "
  "программирования и вызывается настолько часто, что даже небольшое улучшение её константного множителя или "
  "гарантий времени работы заметно сказывается на производительности программных систем.")
P("Для сортировки сравнением известна нижняя оценка Ω(n log n) [2], которой удовлетворяют многие алгоритмы. "
  "Наиболее распространены следующие пять: сортировка слиянием (merge sort) — Θ(n log n) в любом случае, но "
  "требует O(n) дополнительной памяти; пирамидальная сортировка (heapsort) — гарантированное O(n log n) на "
  "месте, но с плохой локальностью обращений к памяти; быстрая сортировка (Quicksort), предложенная Хоаром [5], "
  "— в среднем одна из самых быстрых на практике, но с худшим случаем Θ(n²); интроспективная сортировка "
  "(introsort), предложенная Мюссером [7], — быстрая сортировка с переключением на пирамидальную при чрезмерной "
  "глубине рекурсии; Timsort — гибрид слияния и вставок, использующий уже упорядоченные участки данных.")
P("Для сравнительного анализа выбраны Quicksort и introsort. Это пара «базовый алгоритм — его инженерное "
  "усовершенствование»: introsort сохраняет идею быстрой сортировки, но добавляет медиану трёх в качестве "
  "опорного элемента, сортировку вставками на малых подмассивах и страховку от вырождения. Теоретический "
  "интерес состоит в том, что у Quicksort средняя сложность Θ(n log n), а худшая — Θ(n²), тогда как introsort "
  "гарантирует O(n log n) [7]. Практический интерес обусловлен тем, что варианты introsort лежат в основе "
  "реализаций std::sort в C++ [4]: сравнение показывает, чего стоят и что дают такие гарантии в реальных "
  "условиях. Особый интерес представляет поведение на специальных данных — упорядоченных, с большим числом "
  "повторов и специально подобранных «враждебных» входах [6].")
P("**Цель работы** — провести сравнительный анализ алгоритмов сортировки: быстрой сортировки (Quicksort) и "
  "интроспективной сортировки (introsort).")
P("Для достижения цели решаются следующие **задачи**:", keep_next=True)
for t in (
    "изучить теоретические основы алгоритмов и обосновать их вычислительную сложность в лучшем, среднем и "
    "худшем случаях;",
    "реализовать алгоритмы на языке C++ и проверить корректность реализаций;",
    "разработать методику и провести экспериментальные замеры времени работы и числа операций на данных разных "
    "типов и размеров;",
    "проанализировать результаты, сопоставить их с теорией и сформулировать рекомендации по применению каждого "
    "алгоритма.",
):
    P("– " + t)
P("Работа состоит из введения, двух глав, заключения и списка источников. Исходный код реализаций, тестов и "
  "экспериментов опубликован в репозитории GitHub (ссылка приведена в начале работы).")

# =========================================================================== ГЛАВА 1
H1("ГЛАВА 1. ТЕОРЕТИЧЕСКАЯ ЧАСТЬ")
H2("1.1. Быстрая сортировка (Quicksort)")
P("**Принцип работы.** Quicksort относится к алгоритмам «разделяй и властвуй» [2, 5]. В подмассиве выбирается "
  "опорный элемент (pivot); элементы переставляются так, чтобы слева от опорного оказались элементы, не большие "
  "его, а справа — большие; опорный элемент при этом занимает своё окончательное место. Затем левая и правая "
  "части сортируются рекурсивно тем же способом. В классическом варианте [2] опорным берётся последний элемент "
  "подмассива, а разбиение выполняется по схеме Ломуто: индекс i отмечает конец области «малых» элементов, цикл "
  "по j просматривает подмассив слева направо, и каждый элемент, не превосходящий опорный, обменивается с "
  "элементом A[i + 1]; в конце опорный элемент ставится на позицию i + 1.")
P("**Пример.** Пусть A = [5, 2, 9, 1, 7, 3, 8, 4]; опорный элемент x = 4. Элементы 2, 1 и 3 не превосходят x и "
  "поочерёдно переносятся в начало подмассива, после чего опорный элемент обменивается с первым «большим» "
  "элементом: получается [2, 1, 3, 4, 7, 9, 8, 5]. Опорный элемент занял позицию 3 (нумерация с нуля); части "
  "[2, 1, 3] и [7, 9, 8, 5] сортируются рекурсивно, итог — [1, 2, 3, 4, 5, 7, 8, 9].")
code_block("Псевдокод 1 – Быстрая сортировка (схема разбиения Ломуто)", [
    "Алгоритм БЫСТРАЯ_СОРТИРОВКА(A, нач, кон)",
    "1   если нач < кон, то",
    "2       p := РАЗБИЕНИЕ(A, нач, кон)",
    "3       БЫСТРАЯ_СОРТИРОВКА(A, нач, p − 1)",
    "4       БЫСТРАЯ_СОРТИРОВКА(A, p + 1, кон)",
    "",
    "Функция РАЗБИЕНИЕ(A, нач, кон)",
    "1   x := A[кон]",
    "2   i := нач − 1",
    "3   для j от нач до кон − 1 выполнять",
    "4       если A[j] ≤ x, то",
    "5           i := i + 1",
    "6           поменять местами A[i] и A[j]",
    "7   поменять местами A[i + 1] и A[кон]",
    "8   вернуть i + 1",
])
P("**Сложность.** В лучшем случае каждое разбиение делит подмассив пополам: T(n) = 2T(n/2) + Θ(n), откуда "
  "T(n) = Θ(n log n). В худшем случае опорный элемент оказывается наименьшим или наибольшим, одна из частей "
  "пуста: T(n) = T(n − 1) + Θ(n) = Θ(n²), число сравнений равно n(n − 1)/2. При выборе последнего элемента это "
  "происходит на упорядоченных по возрастанию и по убыванию массивах, а также на массивах с большим числом "
  "равных элементов (в схеме Ломуто с условием ≤ все равные опорному элементы уходят в левую часть). В среднем "
  "(для случайной перестановки) ожидаемое число сравнений равно C(n) = 2(n + 1)Hₙ − 4n ≈ 2n ln n ≈ "
  "1,39 n log₂n [1, 2], то есть T(n) = Θ(n log n): даже неравномерное разбиение, например в отношении 1 : 9, "
  "даёт глубину рекурсии O(log n) при Θ(n) работы на каждом уровне. Алгоритм работает на месте; глубина стека "
  "рекурсии в среднем O(log n), в худшем O(n) (её можно ограничить значением log₂n, если рекурсивно "
  "обрабатывать меньшую часть, а большую — циклом).")
P("**Вывод среднего случая.** При равновероятных позициях опорного элемента ожидаемое число сравнений "
  "удовлетворяет соотношению C(n) = (n − 1) + (2/n)·ΣC(k), где суммирование ведётся по k от 0 до n − 1, "
  "C(0) = C(1) = 0: на разбиение уходит n − 1 сравнение, а размеры частей равновероятно принимают значения "
  "от 0 до n − 1. Вычитая из этого соотношения такое же для n − 1 и умножая на n, получаем "
  "nC(n) = (n + 1)C(n − 1) + 2(n − 1), откуда C(n)/(n + 1) = C(n − 1)/n + 2(n − 1)/(n(n + 1)); суммирование "
  "даёт C(n) = 2(n + 1)Hₙ − 4n, где Hₙ ≈ ln n + 0,577 — гармоническое число. Для n = 10⁴ это около "
  "155 772 сравнений, или 1,17 n log₂n; множитель стремится к 1,39 с ростом n.")
P("**Выбор опорного элемента.** Эффективность Quicksort определяется балансом разбиений, а баланс — способом "
  "выбора опорного элемента. Первый или последний элемент прост, но вырождается на упорядоченных данных. "
  "Случайный выбор делает худший случай маловероятным для любых данных, но требует генератора случайных чисел. "
  "Медиана трёх элементов (первого, среднего и последнего) хорошо работает на упорядоченных данных и "
  "уменьшает число сравнений [8], однако существуют специально построенные последовательности, на которых "
  "квадратичное время сохраняется и для неё [6]. Именно такие случаи в introsort перехватываются пределом "
  "глубины рекурсии.")
P("Достоинства Quicksort: простота, отсутствие дополнительного массива, последовательный просмотр памяти. "
  "Недостатки: квадратичное время на неудачных данных, возможная глубокая рекурсия, неустойчивость.")

H2("1.2. Интроспективная сортировка (introsort)")
P("**Принцип работы.** Мюссер [7] предложил гибридный алгоритм, который остаётся быстрой сортировкой, но "
  "«наблюдает» за собственным поведением. Он использует три приёма. Во-первых, опорный элемент выбирается как "
  "медиана трёх элементов подмассива [3, 8], что устраняет вырождение на упорядоченных данных. Во-вторых, "
  "вводится предел глубины рекурсии 2⌊log₂n⌋: если он исчерпан, разбиения оказались неудачными, и оставшийся "
  "подмассив досортировывается пирамидальной сортировкой (heapsort), время которой O(n log n) гарантировано. "
  "В-третьих, подмассивы длиной не более 16 элементов быстрой сортировкой не обрабатываются [8]: после основной "
  "фазы весь массив один раз проходится сортировкой вставками, которая на почти упорядоченных данных работает за "
  "линейное время (каждый элемент смещается не более чем на 15 позиций). Разбиение выполняется по схеме Хоара: "
  "два указателя движутся навстречу друг другу и обменивают элементы, оказавшиеся не с той стороны от опорного.")
P("**Пример.** Для наглядности порог уменьшен с 16 до 3. Пусть A = [6, 3, 9, 1, 8, 2, 7, 4], n = 8, предел "
  "глубины равен 2⌊log₂8⌋ = 6. Из элементов 3, 8 и 4 (второй, средний и последний) медианой является 4; он "
  "обменивается с A[0]: [4, 3, 9, 1, 8, 2, 7, 6]. Указатели движутся навстречу, обменивают пару 9 и 2 и "
  "встречаются на границе 4: [4, 3, 2, 1 | 8, 9, 7, 6]. Обе части длиной 4 больше порога и разбиваются так же: "
  "[2, 1 | 4, 3] и [7, 6 | 8, 9]. Все подмассивы короче порога, основная фаза закончена (использовано 2 уровня "
  "из 6 допустимых, heapsort не потребовался): [2, 1, 4, 3, 7, 6, 8, 9]. Один проход сортировкой вставками даёт "
  "[1, 2, 3, 4, 6, 7, 8, 9].")
code_block("Псевдокод 2 – Интроспективная сортировка", [
    "Алгоритм ИНТРОСОРТ(A, n)",
    "1   если n < 2, то вернуть",
    "2   глубина := 2 · целая_часть(log2 n)",
    "3   ИНТРО_ЦИКЛ(A, 0, n, глубина)",
    "4   СОРТИРОВКА_ВСТАВКАМИ(A, 0, n)",
    "",
    "Процедура ИНТРО_ЦИКЛ(A, нач, кон, глубина)",
    "1   пока кон − нач > 16 выполнять",
    "2       если глубина = 0, то",
    "3           ПИРАМИДАЛЬНАЯ_СОРТИРОВКА(A, нач, кон)",
    "4           вернуть",
    "5       глубина := глубина − 1",
    "6       гр := РАЗБИЕНИЕ_МЕДИАНА3(A, нач, кон)",
    "7       ИНТРО_ЦИКЛ(A, гр, кон, глубина)",
    "8       кон := гр",
    "",
    "Функция РАЗБИЕНИЕ_МЕДИАНА3(A, нач, кон)",
    "1   сред := нач + (кон − нач) div 2",
    "2   выбрать медиану из A[нач + 1], A[сред], A[кон − 1]",
    "    и поменять её местами с A[нач]",
    "3   p := A[нач]",
    "4   л := нач + 1",
    "5   п := кон",
    "6   в цикле выполнять",
    "7       пока A[л] < p выполнять л := л + 1",
    "8       п := п − 1",
    "9       пока p < A[п] выполнять п := п − 1",
    "10      если л ≥ п, то вернуть л",
    "11      поменять местами A[л] и A[п]",
    "12      л := л + 1",
])
P("Границы подмассива в псевдокоде 2 полуоткрытые: подмассив задаётся промежутком [нач, кон), элемент A[кон] в него не входит.")
P("**Сложность.** В лучшем и среднем случаях introsort ведёт себя как быстрая сортировка с медианой трёх: "
  "Θ(n log n); медиана трёх снижает ожидаемое число сравнений до ≈ 1,19 n log₂n против 1,39 n log₂n при "
  "произвольном опорном элементе [1, 8], а финальный проход вставками добавляет лишь O(n) операций. В худшем "
  "случае время равно O(n log n). Действительно, быстрая фаза выполняет не более 2⌊log₂n⌋ уровней, на каждом из "
  "которых суммарно обрабатывается не более n элементов, то есть O(n log n) операций; подмассивы, на которых "
  "предел глубины исчерпан, не пересекаются, их суммарный размер не превышает n, а heapsort подмассива размера m "
  "занимает O(m log m) ≤ O(m log n); финальный проход вставками требует не более 16n сдвигов. По памяти "
  "алгоритм использует O(log n) на стек (глубина рекурсии ограничена 2⌊log₂n⌋), heapsort работает на месте.")
P("**Вспомогательные алгоритмы.** Пирамидальная сортировка строит из участка массива двоичную кучу за O(n), а "
  "затем n раз переставляет максимум в конец участка и восстанавливает свойство кучи просеиванием вниз за "
  "O(log n). Её время равно Θ(n log n) на любых данных, дополнительная память — O(1); однако обращения к "
  "памяти далеки друг от друга, и на практике она медленнее быстрой сортировки, поэтому в introsort служит "
  "лишь запасным вариантом. Сортировка вставками на малых подмассивах эффективна из-за малых накладных расходов "
  "(нет рекурсии, последовательный доступ к памяти): её время Θ(n²) в худшем случае, но Θ(n) на почти "
  "упорядоченных данных. После основной фазы каждый элемент находится в пределах своего подмассива из не более "
  "чем 16 элементов, поэтому финальный проход вставками выполняет не более 15n сдвигов, то есть линеен.")
P("Достоинства introsort: гарантированное O(n log n), малый расход памяти, высокая скорость на практике. "
  "Недостатки: неустойчивость, более сложная реализация; на «враждебных» данных первые 2⌊log₂n⌋ уровней "
  "выполняются впустую, прежде чем включается heapsort, константа которого выше, чем у быстрой сортировки. "
  "Основные теоретические характеристики обоих алгоритмов сведены в табл. 1.", keep_next=True)
table("Таблица 1 – Теоретические характеристики Quicksort и introsort",
      ["Характеристика", "Quicksort (Ломуто)", "Introsort"],
      [["Лучший случай", "Θ(n log n)", "Θ(n log n)"],
       ["Средний случай", "Θ(n log n), ≈ 1,39 n log₂n сравнений", "Θ(n log n), ≈ 1,19 n log₂n сравнений"],
       ["Худший случай", "Θ(n²)", "O(n log n)"],
       ["Дополнительная память", "O(log n) в среднем, O(n) в худшем", "O(log n)"],
       ["Опорный элемент", "последний элемент", "медиана трёх"],
       ["Схема разбиения", "Ломуто", "Хоара"],
       ["Малые подмассивы", "рекурсия до одного элемента", "сортировка вставками (≤ 16)"],
       ["Защита от вырождения", "нет", "предел глубины 2⌊log₂n⌋ и heapsort"],
       ["Устойчивость", "нет", "нет"]],
      [4.4, 6.1, 6.5], first_left=True)

# =========================================================================== ГЛАВА 2
H1("ГЛАВА 2. ПРАКТИЧЕСКАЯ ЧАСТЬ")
H2("2.1. Экспериментальный стенд и инструменты")
P(f"Алгоритмы реализованы на C++20 (компилятор {COMPILER}, флаги /O2 /std:c++20, конфигурация Release, платформа x64). Выбор языка обусловлен тем, "
  "что компилируемый код без интерпретатора и сборщика мусора позволяет измерять время самого алгоритма, а не "
  "накладные расходы среды; кроме того, на C++ написана и встроенная функция std::sort, с которой выполняется "
  "сравнение. Шаблоны и if constexpr позволили подсчитывать операции без влияния на замеры времени. Обработка "
  "результатов и построение графиков выполнены на Python 3.13 (pandas, matplotlib).")
P(f"Испытания проводились на ноутбуке: процессор {CPU}, оперативная память {RAM}, операционная система {OSN}. "
  f"Замеры выполнялись {POWER}. Чтобы условия были одинаковыми для всех алгоритмов, они запускаются на каждом "
  f"наборе в случайном порядке; из-за возможных колебаний тактовой частоты процессора и фоновой нагрузки "
  f"значимыми считаются относительные результаты и порядок роста, а не абсолютные значения.")
P("Методика экспериментов:", keep_next=True, indent=True)
for t in (
    "размеры массивов: n = 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10 000;",
    "типы данных: случайные 31-битные целые (1000 уникальных наборов на каждый размер); упорядоченные по "
    "возрастанию; упорядоченные по убыванию; почти упорядоченные (упорядоченный массив и n/100 случайных "
    "обменов, 500 наборов); массивы из 10 различных значений (500 наборов); «убийственные» для медианы трёх "
    "последовательности, построенные методом адаптивного противника [6]. Детерминированные входы "
    "(упорядоченные, убывающие, «убийственные») повторяются 300 раз;",
    "каждый набор сортируется всеми алгоритмами по очереди, каждый раз на свежей копии одних и тех же исходных "
    "данных, порядок алгоритмов случаен; перед запуском сортируется посторонний массив из 512 элементов, чтобы "
    "предсказатель переходов процессора не «запоминал» последовательность ветвлений предыдущего запуска (без "
    "этого алгоритм, идущий вторым, получал заметное преимущество); эта мера лишь снижает зависимость результата от предыдущих запусков и не устраняет влияние предсказателя переходов полностью;",
    f"измеряется только время вызова сортирующей функции (std::chrono::steady_clock); генерация данных, "
    f"копирование и проверка результата в замер не входят; накладные расходы пары вызовов таймера составили "
    f"{V['timer']}{NB}нс;{V['gran_txt']}",
    "число операций определяется отдельным прогоном на тех же данных: считаются сравнения элементов и "
    "перемещения (обмены и сдвиги элементов, каждое — одна операция);",
    "помимо Quicksort и introsort измеряются «introsort без защиты» (предел глубины отключён) — для оценки "
    "роли страховки — и встроенная функция std::sort (для неё сравнения и перемещения не подсчитывались, так как это библиотечная реализация); по каждой ячейке (тип данных, размер, алгоритм) рассчитываются среднее, выборочное стандартное отклонение (делитель N − 1) и медиана; при чётном числе запусков в качестве медианы берётся верхний из двух средних элементов выборки.",
):
    P("– " + t)

H2("2.2. Реализация алгоритмов")
P("Ниже приведены ключевые фрагменты реализации (полный код — в репозитории). Функции — шаблоны (template <class X>) "
  "и принимают контекст cx типа Ctx с компаратором и счётчиками операций; при COUNT = false счётчики "
  "удаляются на этапе компиляции.",
  keep_next=True)
code_block("Листинг 1 – Quicksort: рекурсия и разбиение Ломуто (src/sort.h)", [
    "void quicksort_rec(X& cx, int* a, long lo, long hi) {",
    "    if (lo >= hi) return;",
    "    const int pivot = a[hi];",
    "    long i = lo - 1;",
    "    for (long j = lo; j < hi; ++j)",
    "        if (!cx.lt(pivot, a[j])) {        // a[j] <= pivot",
    "            ++i;",
    "            cx.sw(a[i], a[j]);",
    "        }",
    "    cx.sw(a[i + 1], a[hi]);               // опорный элемент встаёт на место",
    "    quicksort_rec(cx, a, lo, i);",
    "    quicksort_rec(cx, a, i + 2, hi);",
    "}",
])
P("В Quicksort условие a[j] ≤ pivot записано как !lt(pivot, a[j]), так что используется только операция "
  "«меньше». Обе части обрабатываются рекурсивно, как в псевдокоде 1, без оптимизации хвостовой рекурсии, "
  "поэтому на упорядоченных данных глубина стека достигает n; для n ≤ 10 000 это безопасно.")
code_block("Листинг 2 – Introsort: разбиение Хоара с медианой трёх (src/sort.h)", [
    "int* partition_m3(X& cx, int* first, int* last) {",
    "    int* mid = first + (last - first) / 2;",
    "    cx.sw(*first, *median3(cx, first + 1, mid, last - 1));  // опорный -> first",
    "    const int p = *first;",
    "    int* lo = first + 1;",
    "    int* hi = last;",
    "    for (;;) {",
    "        while (cx.lt(*lo, p)) ++lo;",
    "        --hi;",
    "        while (cx.lt(p, *hi)) --hi;",
    "        if (!(lo < hi)) return lo;",
    "        cx.sw(*lo, *hi);",
    "        ++lo;",
    "    }",
    "}",
])
P("В introsort медиана выбирается среди второго, среднего и последнего элементов, а первый элемент в выборку не "
  "входит. Это нетривиальное решение обнаружено при отладке: после разбиения Хоара опорный элемент остаётся в "
  "начале левой части и является её максимумом, поэтому медиана с его участием даёт сильно несбалансированные "
  "разбиения на упорядоченных данных — в первом варианте реализации предел глубины исчерпывался и включался "
  "heapsort в 100 % запусков на убывающих массивах при n ≥ 100. Выбранная тройка элементов одновременно служит "
  "«сторожем», поэтому внутренние циклы разбиения не проверяют границы массива. Функция intro_loop обрабатывает "
  "правую часть рекурсивно, а левую — циклом, что ограничивает глубину стека пределом depth. Порог 16 и предел "
  "2⌊log₂n⌋ совпадают со значениями, используемыми в libstdc++. «Убийственные» последовательности строит "
  "адаптивный противник (src/kill.h). Корректность проверена в src/test.cpp: 16 345 запусков (малые и "
  "большие размеры, упорядоченные, убывающие, «органные трубы», повторяющиеся значения, «убийственные» входы) "
  "сравниваются с результатом std::sort; расхождений нет.")

H2("2.3. Результаты экспериментального тестирования")
P("В табл. 2 приведено среднее время сортировки случайных массивов, на рис. 1 — его зависимость от размера "
  "массива.", keep_next=True)
sizes = [10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000]
rows = [[num(n)] + [num(mean_us("random", n, a), 2 if n < 1000 else 1) for a in ("quicksort", "introsort", "std_sort")]
        for n in sizes]
table("Таблица 2 – Среднее время сортировки случайных массивов, мкс",
      ["Размер набора данных", "Quicksort", "Introsort", "Встроенная функция (std::sort)"],
      rows, [4.2, 3.6, 3.6, 5.2],
      note="Пояснение: среднее время рассчитано на основе 1000 сгенерированных случайным образом уникальных "
           "наборов данных для каждого размера.")
figure("fig1_random_time.png", "Рисунок 1 – Время сортировки случайных массивов: (а) среднее время; "
       "(б) время, нормированное на n·log₂n", 16.2)
P(f"Время обоих алгоритмов растёт как n log n: на отрезке n = 10³…10⁴ угловой коэффициент в двойных "
  f"логарифмических координатах равен {V['sI']} для introsort и {V['sQ']} для Quicksort (для n log n он "
  f"равен {V['nlogn_slope']}, для n² — 2), а нормированное время T/(n log₂n) при n ≥ 200 меняется слабо: "
  f"{V['norm_lo']}–{V['norm_hi']}{NB}нс (рис. 1б). Introsort быстрее Quicksort: при n = 10⁴ средние значения "
  f"равны {V['I']} и {V['Q']}{NB}мкс (медианы — {V['Im']} и {V['Qm']}{NB}мкс), то есть выигрыш составляет "
  f"около {V['gain_lo']}–{V['gain_hi']} %{V['repro']}. Introsort и std::sort (реализация MSVC) по медианам "
  f"различаются не более чем на {V['is_vs_std']} % (n ≥ 500), а отключение предела глубины не меняет время "
  f"({V['I']} и {V['NGmean']}{NB}мкс при n = 10⁴): на случайных данных страховка {V['heap_f']} и обходится "
  f"практически бесплатно.{V['gran_txt']}")
figure("fig2_random_ops.png", "Рисунок 2 – Число операций на случайных данных, отнесённое к n·log₂n: "
       "(а) сравнения; (б) обмены и сдвиги", 16.2)
P(f"Число операций подтверждает теорию. Среднее число сравнений Quicksort при n = 10⁴ равно {V['Qc']}, что "
  f"совпадает с ожидаемым значением 2(n + 1)Hₙ − 4n = {V['Cth']} (отклонение {V['cdev']} %). Для introsort оно "
  f"составляет {V['Ic']} ≈ {V['Icn']} n log₂n, что близко к теоретическим 1,19 n log₂n [8]; небольшое превышение "
  f"вносит финальный проход вставками. Quicksort делает на {V['less_cmp']} % меньше сравнений, но в "
  f"{V['sw_ratio']} раза больше перемещений ({V['Qs']} против {V['Is']}): схема Ломуто обменивает каждый "
  f"элемент, не превосходящий опорный, а схема Хоара — только пары элементов, оказавшиеся по разные стороны от "
  f"опорного. По-видимому, именно это определяет преимущество introsort по времени.")

# таблица 2
types = [("sorted", "Упорядоченные по возрастанию"), ("reversed", "Упорядоченные по убыванию"),
         ("nearly_sorted", "Почти упорядоченные"), ("few_unique", "10 различных значений"),
         ("random", "Случайные"), ("median3_killer", "«Убийственные» для медианы трёх")]
rows2 = []
for t, name in types:
    hr = get(t, N, "introsort", "heap_rate") * 100
    rows2.append([name] + [num(med_us(t, N, a), 0) for a in ("quicksort", "introsort", "introsort_noguard", "std_sort")]
                 + [num(hr, 0)])
table("Таблица 3 – Медианное время сортировки массивов из 10 000 элементов разных типов, мкс",
      ["Тип данных", "Quicksort", "Introsort", "Introsort без защиты", "std::sort", "heapsort в introsort, % запусков"],
      rows2, [4.9, 2.2, 2.2, 2.6, 2.2, 2.9], first_left=True,
      note="Пояснение: для детерминированных данных (упорядоченных, убывающих, «убийственных») — 300 повторов, "
           "для почти упорядоченных и с повторами — 500 наборов, для случайных — 1000 наборов. Приведена медиана "
           "как устойчивая к редким выбросам из-за фоновой нагрузки операционной системы.")
P(f"Квадратичное поведение Quicksort подтверждается экспериментально (табл. 3). На упорядоченном массиве из "
  f"10⁴ элементов он выполняет ровно n(n − 1)/2 = {V['cmp_sorted']} сравнений и работает {V['Q_sorted_ms']}{NB}мс "
  f"— в {V['r_sorted_w']} дольше introsort ({V['I_sorted']}{NB}мкс); на убывающих данных отношение равно "
  f"{V['r_reversed']}, угловой коэффициент для упорядоченных данных на отрезке n = 10³…10⁴ равен "
  f"{V['sQsorted']} (≈ 2). На почти упорядоченных данных Quicksort медленнее в {V['r_nearly_w']}, на массивах из "
  f"10 различных значений — в {V['r_few_w']} ({V['cmp_few']}{NB}млн сравнений ≈ 10·(n/10)²/2: каждая группа равных "
  f"элементов сортируется квадратично). Introsort на этих данных работает за Θ(n log n): медиана трёх делит "
  f"упорядоченные массивы пополам, а в схеме Хоара указатели останавливаются на равных элементах, поэтому группы "
  f"повторов также делятся пополам.")
figure("fig4_killer.png", "Рисунок 3 – Время сортировки «убийственной» последовательности (медиана, "
       "двойной логарифмический масштаб)", 15.2)
P(f"Особый случай — последовательность, построенная адаптивным противником именно против нашей реализации introsort (выбор медианы, схема разбиения и порог 16 учитываются при построении), поэтому она не является универсальным худшим случаем для любой быстрой сортировки: для Quicksort с Ломуто худшим служит, например, упорядоченный массив. Построена против разбиения с медианой трёх "
  f"(рис. 3). Introsort без защиты выполняет на ней {V['NGc']} сравнений (≈ n²/4), то есть становится "
  f"квадратичным (угловой коэффициент {V['sNG']}), и работает {V['NG_ms']}{NB}мс. С защитой число сравнений "
  f"падает до {V['Ick']} (в {V['rc_killer_w']} меньше): после {V['depth']} уровней рекурсии срабатывает heapsort "
  f"(в 100 % запусков при n ≥ 50), и время составляет {V['I_k']}{NB}мкс — в {V['r_ng_i_w']} меньше, чем без "
  f"защиты, и в {V['r_killer_w']} меньше, чем у Quicksort ({V['Q_k_ms']}{NB}мс). Атака замедляет introsort лишь "
  f"в {V['slow_I']} раза по сравнению со случайными данными, а Quicksort — в {V['slow_Q_w']}. "
  f"Для сравнения со встроенной std::sort (реализация MSVC) при n = 10⁴: на упорядоченных данных у нашего "
  f"introsort {V['vs_sorted']}, на убывающих — {V['vs_reversed']}, на почти упорядоченных — {V['vs_nearly']}, "
  f"на данных из 10 различных значений — {V['vs_few']}, на «убийственных» данных — {V['vs_killer']}. Причины "
  f"этих различий не исследовались: они могут быть связаны с особенностями реализации std::sort в библиотеке "
  f"компилятора, например с иной обработкой повторяющихся ключей.")

# =========================================================================== ЗАКЛЮЧЕНИЕ
H1("ЗАКЛЮЧЕНИЕ")
P("В работе проведён сравнительный анализ быстрой сортировки (Quicksort) и интроспективной сортировки "
  "(introsort): изучены принципы работы и вычислительная сложность алгоритмов, выполнена их реализация на C++, "
  "разработана методика и проведены эксперименты на данных шести типов и десяти размеров (до 10 000 элементов), "
  "результаты сопоставлены с теорией.")
P(f"Теоретические оценки подтверждены. Время обоих алгоритмов на случайных данных растёт как n log n; число "
  f"сравнений Quicksort совпадает с формулой 2(n + 1)Hₙ − 4n (отклонение {V['cdev']} %), а на упорядоченном "
  f"массиве равно n(n − 1)/2; специально построенная последовательность превращает introsort без защиты в "
  f"квадратичный алгоритм (≈ n²/4 сравнений). На случайных данных introsort быстрее классического Quicksort "
  f"примерно на {V['gain_lo']}–{V['gain_hi']} % за счёт медианы трёх, схемы Хоара с меньшим числом "
  f"перемещений и сортировки вставками на малых подмассивах, хотя и делает на {V['less_cmp']} % больше "
  f"сравнений; от встроенной std::sort (MSVC) на случайных данных он отличается не более чем на {V['is_vs_std']} %, а на остальных типах данных различия идут в обе стороны (табл. 3). На упорядоченных, почти упорядоченных данных и "
  f"данных с повторами Quicksort проигрывает в {V['r_lo']}–{V['r_hi_w']}, на «убийственных» данных — "
  f"в {V['r_killer_w']}. Предел глубины с переходом на heapsort ограничивает ущерб от плохих данных "
  f"(в {V['r_ng_i_w']} быстрее, чем без него) и на случайных данных практически ничего не стоит: он {V['heap_m']}, "
  f"а время не изменилось.")
P("**Практические рекомендации.** Классический Quicksort с опорным элементом на краю подмассива допустим только "
  "для заведомо случайных (или предварительно перемешанных) данных и в учебных целях: на данных неизвестной "
  "структуры или поступающих извне он недопустим из-за времени Θ(n²) и глубины рекурсии до n. Introsort "
  "целесообразно использовать как алгоритм по умолчанию для сортировки массивов в оперативной памяти, когда не "
  "требуется устойчивость: он быстрее и безопаснее Quicksort, а страховка от худшего случая практически "
  "бесплатна. Если нужна устойчивая сортировка или данные содержат длинные упорядоченные участки, следует "
  "рассмотреть сортировку слиянием и Timsort (в работе они не исследовались).")
P("Ограничения: эксперименты выполнены на одном ноутбуке, с одним компилятором (MSVC), для элементов типа int и "
  "размеров до 10 000, поэтому абсолютные значения времени следует считать ориентировочными. Перспективные "
  "направления: сравнение с сортировкой слиянием, Timsort и pdqsort; тестирование на более крупных массивах, "
  "строках и структурах; исследование многопоточных реализаций; оптимизация реализации (например, финальный "
  "проход вставками без проверки границ); анализ энергоэффективности.")

# =========================================================================== ИСТОЧНИКИ
H1("СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ")
SOURCES = [
    "Кнут, Д. Искусство программирования. Т. 3. Сортировка и поиск / Д. Кнут. – 2-е изд. – М. : Вильямс, 2007. – 824 с.",
    "Кормен, Т. Алгоритмы: построение и анализ / Т. Кормен, Ч. Лейзерсон, Р. Ривест, К. Штайн. – 3-е изд. – М. : Вильямс, 2022. – 1328 с.",
    "Bentley, J. L. Engineering a Sort Function / J. L. Bentley, M. D. McIlroy // Software: Practice and Experience. – 1993. – Vol. 23, No. 11. – P. 1249–1265.",
    "cppreference.com. std::sort [Электронный ресурс]. – URL: https://cppreference.com/cpp/algorithm/sort (дата обращения: 07.11.2026).",
    "Hoare, C. A. R. Quicksort // The Computer Journal. – 1962. – Vol. 5, No. 1. – P. 10–16.",
    "McIlroy, M. D. A Killer Adversary for Quicksort // Software: Practice and Experience. – 1999. – Vol. 29, No. 4. – P. 341–344.",
    "Musser, D. R. Introspective Sorting and Selection Algorithms // Software: Practice and Experience. – 1997. – Vol. 27, No. 8. – P. 983–993.",
    "Sedgewick, R. Implementing Quicksort Programs // Communications of the ACM. – 1978. – Vol. 21, No. 10. – P. 847–857.",
]
for i, s in enumerate(SOURCES, start=1):
    P(f"{i}. {s}", indent=True)

# =========================================================================== ОГЛАВЛЕНИЕ: вставка
def build_toc():
    anchor = toc_anchor
    head = OxmlElement("w:p")
    anchor._p.addprevious(head)
    from docx.text.paragraph import Paragraph
    hp = Paragraph(head, anchor._parent)
    hp.style = doc.styles["Глава"]
    hp.paragraph_format.page_break_before = True
    add_runs(hp, "ОГЛАВЛЕНИЕ", bold=True)
    blank = Paragraph(OxmlElement("w:p"), anchor._parent)
    head.addnext(blank._p)
    blank.paragraph_format.first_line_indent = Cm(0)
    prev = blank._p
    for level, text in TOC_ENTRIES:
        pe = OxmlElement("w:p")
        prev.addnext(pe)
        prev = pe
        par = Paragraph(pe, anchor._parent)
        par.paragraph_format.first_line_indent = Cm(0)
        par.paragraph_format.left_indent = Cm(0.75 * level)
        par.paragraph_format.right_indent = Cm(0)
        par.alignment = WD_ALIGN_PARAGRAPH.LEFT
        par.paragraph_format.tab_stops.add_tab_stop(Cm(17), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        add_runs(par, text + "\t" + str(PAGES.get(text, 0)))
    # убираем заглушку: страничный разрыв перенесён на заголовок «ОГЛАВЛЕНИЕ»
    anchor._p.getparent().remove(anchor._p)


build_toc()

# =========================================================================== сохранение и конвертация
os.makedirs(OUTDIR, exist_ok=True)
DOCX = os.path.join(OUTDIR, BASENAME + ".docx")
PDF = os.path.join(OUTDIR, BASENAME + ".pdf")


def convert():
    prof = "file:///tmp/lo_profile_report"
    subprocess.run(["soffice", f"-env:UserInstallation={prof}", "--headless", "--convert-to", "pdf", "--outdir",
                    OUTDIR, DOCX], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)


def page_texts():
    n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", PDF], capture_output=True, text=True).stdout).group(1))
    out = []
    for i in range(1, n + 1):
        out.append(subprocess.run(["pdftotext", "-layout", "-f", str(i), "-l", str(i), PDF, "-"],
                                  capture_output=True, text=True).stdout)
    return out


def find_pages(texts):
    pages = {}
    for _, text in TOC_ENTRIES:
        key = re.escape(text[:28])
        for pno, t in enumerate(texts, start=1):
            if pno <= 2:
                continue   # титульный лист и оглавление
            if re.search(rf"^\s*{key}", t, flags=re.M):
                pages[text] = pno
                break
    return pages


doc.save(DOCX)
convert()
texts = page_texts()
found = find_pages(texts)
os.makedirs(OUTDIR, exist_ok=True)
json.dump(found, open(_PJ, "w", encoding="utf-8"), ensure_ascii=False)
for k, v in found.items():
    print(f"{v:>3}  {k}")
print("всего страниц:", len(texts))
print("оглавление актуально:", found == _PAGES_BEFORE)
