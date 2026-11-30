"""PDF report and measured-data import."""

import csv
import html
from datetime import datetime

import numpy as np
from PyQt6.QtCore import QMarginsF, QSizeF, QUrl
from PyQt6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

from .. import __version__, statics
from ..analysis import COLUMNS, LABELS, METRICS, fmt
from ..params import GROUPS, Choice, visible
from . import theme

TIME_NAMES = {"zaman_s", "t", "time", "zaman", "time_s", "t_s"}


def read_measurements(path):
    """Read a CSV of measured curves. The first row names the columns: time
    ('zaman_s', 't' or 'time', in seconds) and any exported curve name or key
    such as 'tank_bar_a' or 'pt'. Comma, semicolon or tab separated. A cell may
    use a decimal comma."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        lines = [line for line in f.read().splitlines() if line.strip()]
    # The header decides the separator. Counting over the whole file would let
    # decimal commas in the data outvote the semicolons.
    head = lines[0] if lines else ""
    delimiter = next((c for c in (";", "\t") if c in head), ",")
    rows = list(csv.reader(lines, delimiter=delimiter))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if len(rows) < 3:
        raise ValueError("Dosyada başlık satırı ve en az iki veri satırı olmalı.")
    names = [c.strip().lower() for c in rows[0]]
    by_name = {v: k for k, v in COLUMNS.items()} | {k: k for k in COLUMNS}
    time_col = next((i for i, n in enumerate(names) if n in TIME_NAMES), None)
    if time_col is None:
        raise ValueError("Zaman sütunu bulunamadı. Başlığı 'zaman_s' veya 't' olmalı.")
    wanted = [i for i, n in enumerate(names) if i != time_col and n in by_name]
    if not wanted:
        known = ", ".join(list(COLUMNS.values())[:4])
        raise ValueError(f"Tanınan eğri sütunu yok. Örnek başlıklar: {known}.")

    def number(row, col, line):
        cell = row[col].strip() if col < len(row) else ""
        if not cell:
            return np.nan
        try:
            return float(cell.replace(",", "."))
        except ValueError:
            raise ValueError(f"Satır {line}: “{cell}” sayı değil.") from None

    data = np.array(
        [[number(r, c, i) for c in (time_col, *wanted)] for i, r in enumerate(rows[1:], 2)]
    )
    out = {}
    for j, col in enumerate(wanted, 1):
        keep = np.isfinite(data[:, 0]) & np.isfinite(data[:, j])
        if keep.any():
            order = np.argsort(data[keep, 0], kind="stable")
            out[by_name[names[col]]] = (data[keep, 0][order], data[keep, j][order])
    if not out:
        raise ValueError("Dosyada sayısal veri yok.")
    return out


def _table(rows, widths=None, head=None):
    out = ['<table cellspacing="0" cellpadding="3" width="100%">']
    if head:
        out.append(
            "<tr>"
            + "".join(
                f'<th align="{"right" if i else "left"}" class="h">{html.escape(c)}</th>'
                for i, c in enumerate(head)
            )
        )
    for row in rows:
        cells = []
        for i, c in enumerate(row):
            width = f' width="{widths[i]}"' if widths else ""
            align = ' align="right"' if i else ""
            cells.append(f"<td{width}{align}>{html.escape(str(c))}</td>")
        out.append("<tr>" + "".join(cells) + "</tr>")
    out.append("</table>")
    return "".join(out)


def write_pdf(path, name, result, cycles, index, images):
    """images: {'valve': QImage, 'plots': QImage}"""
    s, cycle = result.settings, cycles[index]
    info = statics.summary(s)
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(16, 16, 16, 16), QPageLayout.Unit.Millimeter)
    writer.setResolution(120)
    writer.setTitle(f"Vent Relief Studio – {name}")
    doc = QTextDocument()
    doc.setDefaultFont(theme.font(11))
    page = writer.pageLayout().paintRectPixels(writer.resolution())
    doc.setPageSize(QSizeF(page.width(), page.height()))
    for key, image in images.items():
        doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(f"img://{key}"), image)
    plot_w = page.width()
    valve_w = int(page.width() * 0.48)

    parts = [
        f"""<style>
        h1 {{font-size:19px;color:{theme.HEADER};margin-bottom:0}}
        h2 {{font-size:13px;color:{theme.ACCENT};margin-top:14px;margin-bottom:4px}}
        p.sub {{color:{theme.MUTED};margin-top:2px}}
        td {{border-bottom:1px solid {theme.GRID};font-size:10px}}
        th.h {{color:{theme.MUTED};font-size:10px;border-bottom:1px solid {theme.BORDER}}}
        td.g {{color:{theme.MUTED};font-weight:600;border:0;padding-top:8px}}
        </style>""",
        "<h1>Pilot kumandalı vent relief valfi · dinamik analiz</h1>",
        f'<p class="sub">{html.escape(name)} · {datetime.now():%d.%m.%Y %H:%M} · '
        f"Vent Relief Studio {__version__}</p>",
        f"<h2>Sonuç · çevrim {index + 1} / {len(cycles)}</h2>",
        f"<p><b>{html.escape(cycle.status)}</b></p>",
    ]
    group = None
    rows = []
    for key, (label, unit, _, g) in METRICS.items():
        if cycle.metrics[key] is None:
            continue
        if g != group:
            group = g
            rows.append(f'<tr><td class="g" colspan="3">{g}</td></tr>')
        rows.append(
            f'<tr><td width="55%">{label}</td><td align="right" width="25%">'
            f'{fmt(key, cycle.metrics[key])}</td><td width="20%">{unit}</td></tr>'
        )
    metrics = '<table cellspacing="0" cellpadding="3" width="100%">' + "".join(rows) + "</table>"
    parts.append(
        f'<table width="100%"><tr><td width="50%" style="border:0" valign="top">{metrics}</td>'
        f'<td width="50%" style="border:0" align="center" valign="top">'
        f'<img src="img://valve" width="{valve_w}"></td></tr></table>'
    )
    parts.append(
        '<h2 style="page-break-before:always">Zaman eğrileri</h2>'
        f'<img src="img://plots" width="{plot_w}">'
    )

    parts.append("<h2>Olaylar</h2>")
    parts.append(
        _table(
            [
                (
                    LABELS[e.key],
                    f"{e.time:.5f}",
                    f"{(e.time - cycle.start) * 1000:.2f}",
                    f"{e.pt:.4f}",
                    f"{e.pl:.4f}",
                    f"{e.pc:.4f}",
                    f"{e.lift:.3f}",
                )
                for e in cycle.events
            ],
            head=("Olay", "t [s]", "Δt [ms]", "Tank [bar(a)]", "Hat", "Hazne", "Strok [mm]"),
        )
    )

    parts.append("<h2>Açma basıncında statik durum</h2>")
    num = lambda v, d: "—" if v is None else ("∞" if v == float("inf") else f"{v:.{d}f}")
    parts.append(
        _table(
            [
                ("Rejim", info["regime"]),
                ("Hat denge basıncı", f"{num(info['line'], 3)} bar(a)"),
                (
                    "Ana popet açma / tam strok eşiği",
                    f"{num(info['crack'], 3)} / {num(info['full'], 3)} bar(a)",
                ),
                ("Kritik orifis çapı", f"{num(info['d_crack'], 3)} mm"),
                (
                    "Analitik dolum süresi (adyabatik – izotermal)",
                    f"{num(info['fill_adi'], 1)} – {num(info['fill_iso'], 1)} ms",
                ),
                ("Ana popeti açan tank basıncı", f"{num(info['open_pt'], 3)} bar(a)"),
                ("Tam açık kapasite / besleme", num(info["capacity_ratio"], 2)),
                ("Statik strokta tahliye / besleme", num(info["relief_ratio"], 2)),
                (
                    "Ana popet doğal frekansı · sönüm oranı",
                    f"{num(info['f_main'], 1)} Hz · {num(info['zeta_main'], 2)}",
                ),
            ],
            widths=("60%", "40%"),
        )  # fmt: skip
    )

    parts.append("<h2>Parametreler</h2>")
    rows = []
    for g, items in GROUPS.items():
        rows.append(f'<tr><td class="g" colspan="2">{g}</td></tr>')
        for item in items:
            if not visible(item.key, s):
                continue
            if isinstance(item, Choice):
                value = item.options[s[item.key]]
            else:
                value = f"{s[item.key]:.{item.decimals}f} {item.unit}"
            rows.append(
                f'<tr><td width="60%">{html.escape(item.label)}</td>'
                f'<td align="right" width="40%">{html.escape(value)}</td></tr>'
            )
    parts.append(
        '<table cellspacing="0" cellpadding="3" width="100%">' + "".join(rows) + "</table>"
    )
    parts.append(
        f'<p class="sub">Kütle bakiyesi hatası {result.mass_error:.1e} · '
        f"{len(result.t)} nokta · çözüm {result.stats['seconds']:.2f} s</p>"
    )
    doc.setHtml("".join(parts))
    doc.print(writer)
