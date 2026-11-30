"""Steady-state page: regime, critical orifice size, design map and flow characteristic."""

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from .. import statics
from . import theme
from .plots import style_axes
from .widgets import label, panel

CHOKE_HELP = "Boğulmuş kısıtta debi karşı basınçtan bağımsızdır."


def _num(value, digits):
    if value is None:
        return "—"
    if value == float("inf"):
        return "∞"
    return f"{value:.{digits}f}"


class StaticsView(QWidget):
    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        side = panel()
        side.setFixedWidth(352)
        frame = QVBoxLayout(side)
        frame.setContentsMargins(0, 2, 0, 2)
        # The list is taller than a small window. It scrolls instead of squeezing.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        frame.addWidget(scroll)
        host = QWidget()
        host.setObjectName("facts")
        host.setStyleSheet("QWidget#facts {background:white}")
        scroll.setWidget(host)
        col = QVBoxLayout(host)
        col.setContentsMargins(16, 12, 16, 12)
        col.setSpacing(4)
        col.addWidget(label("AÇMA BASINCINDA STATİK DURUM", "section"))
        self.regime = label("", "badge")
        col.addSpacing(4)
        col.addWidget(self.regime, 0, Qt.AlignmentFlag.AlignLeft)
        col.addSpacing(6)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(5)
        self.grid.setColumnStretch(0, 1)
        col.addLayout(self.grid)
        col.addStretch()
        self.rows, self.heads = {}, {}
        self._rows(
            [
                ("Pilot çıkış hattı", None, None),
                ("line", "Hat denge basıncı", "bar(a)",
                 "Pilot kuvvet dengesi ile hat debi dengesinin birlikte sağlandığı basınç. "
                 "Pilot aç–kapa çalışıyorsa hattın ulaştığı en yüksek değer."),
                ("crack", "Ana popet açma eşiği", "bar(a)",
                 "Ana popeti yuvasından ayıran piston haznesi basıncı."),
                ("full", "Tam strok eşiği", "bar(a)", "Ana popeti üst dayanağa getiren basınç."),
                ("lift", "Statik strok", "mm", ""),
                ("open_pt", "Ana popeti açan tank basıncı", "bar(a)",
                 "Ana popetin statik olarak yuvadan ayrıldığı en düşük tank basıncı. Açma "
                 "basıncından büyükse tank bu değere kadar basınçlanır, küçükse ana popet "
                 "pilottan önce açar. Açma basıncının üç katına (gösterge) kadar aranır."),
                ("pilot", "Pilot açıklığı", "%",
                 "Açma basıncındaki sürekli pilot açıklığı. Hat basıncı pilotu kararlı bir "
                 "açıklıkta tutamıyorsa pilot aç–kapa çalışır, değer zaman ortalamasıdır."),
                ("choke_p", "Pilot akışı", "", CHOKE_HELP),
                ("choke_b", "Orifis akışı", "", CHOKE_HELP),
                ("Sabit orifis", None, None),
                ("d_crack", "Kritik çap", "mm",
                 "Orifis bundan büyükse hat, ana popeti açacak basınca ulaşamaz."),
                ("d_full", "Tam strok için en büyük çap", "mm", ""),
                ("fill", "Analitik dolum süresi", "ms",
                 "Hattın ve haznenin açma eşiğine dolması. Adyabatik – izotermal sınırlar."),
                ("Kapasite", None, None),
                ("q_main", "Ana yol, tam açık", "g/s", ""),
                ("q_pilot", "Pilot yolu", "g/s", ""),
                ("feed", "Besleme", "g/s", ""),
                ("capacity_ratio", "Tam açık kapasite / besleme", "",
                 "Ana popet üst dayanaktayken ana yol ile pilot yolunun toplamı. Ana popetin "
                 "açıp açmadığını göstermez."),
                ("relief_ratio", "Statik strokta tahliye / besleme", "",
                 "Açma basıncında ana popetin ulaştığı statik strokta tahliye edilen debi. "
                 "1’den küçükse tank basıncı açma basıncının üzerine çıkar."),
                ("steady", "Sürekli beslemede", None,
                 "Tahliye debisi beslemeye eşitlenebiliyorsa valf kararlı bir açıklıkta kalır, "
                 "eşitlenemiyorsa açıp kapayarak çevrim yapar."),
                ("Ana popet dinamiği", None, None),
                ("f_main", "Doğal frekans", "Hz", "Yay ve hazne gaz yayı ile."),
                ("zeta_main", "Sönüm oranı", "", ""),
                ("Pilot dinamiği", None, None),
                ("f_pilot", "Doğal frekans", "Hz", ""),
                ("pilot_preload", "Yay ön yükü", "N", "Açma basıncından hesaplanır."),
                ("pilot_gain", "Etkin alan artışı", "%",
                 "Geri oturma basıncını veren açık konum etkin alan artışı."),
            ]
        )  # fmt: skip
        row.addWidget(side)

        charts = panel()
        grid = QGridLayout(charts)
        grid.setContentsMargins(14, 12, 14, 8)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(10)
        self.cells = []
        for i in range(4):
            cell = QVBoxLayout()
            cell.setSpacing(2)
            head = QLabel()
            head.setTextFormat(Qt.TextFormat.RichText)
            plot = pg.PlotWidget()
            plot.setMinimumSize(120, 100)
            style_axes(plot.getPlotItem(), "", True)
            plot.getAxis("bottom").setHeight(38)
            plot.getAxis("left").setWidth(58)
            plot.setMouseEnabled(x=False, y=False)
            cell.addWidget(head)
            cell.addWidget(plot, 1)
            grid.addLayout(cell, i // 2, i % 2)
            self.cells.append((head, plot.getPlotItem()))
        for i in (0, 1):
            grid.setColumnStretch(i, 1)
            grid.setRowStretch(i, 1)
        row.addWidget(charts, 1)

    def _rows(self, spec):
        for i, (key, name, unit, *tip) in enumerate(spec):
            if name is None:
                head = label(key.upper(), "section")
                head.setContentsMargins(0, 10 if i else 0, 0, 2)
                self.grid.addWidget(head, i, 0, 1, 3)
                self.heads[key] = head
                continue
            text = label(name, "muted")
            text.setToolTip(tip[0] if tip else "")
            value = QLabel("—")
            value.setAlignment(Qt.AlignmentFlag.AlignRight)
            value.setStyleSheet("font-weight:600")
            if unit is None:
                # A sentence instead of a number. It takes the full width so that it
                # cannot squeeze the label column.
                wide = QHBoxLayout()
                wide.addWidget(text)
                wide.addWidget(value, 1)
                self.grid.addLayout(wide, i, 0, 1, 3)
                self.rows[key] = (text, value)
                continue
            suffix = label(unit, "muted")
            self.grid.addWidget(text, i, 0)
            self.grid.addWidget(value, i, 1)
            self.grid.addWidget(suffix, i, 2)
            self.rows[key] = (text, value, suffix)

    def set_settings(self, s):
        try:
            info = statics.summary(s)
        except ValueError:
            return
        self.regime.setText(info["regime"])
        self.regime.setProperty("warn", info["warn"])
        self.regime.style().unpolish(self.regime)
        self.regime.style().polish(self.regime)
        show = lambda key, text: self.rows[key][1].setText(text)
        for key, digits in (
            ("line", 3), ("crack", 3), ("full", 3), ("d_crack", 3), ("d_full", 3), ("q_main", 2),
            ("q_pilot", 3), ("feed", 2), ("capacity_ratio", 2), ("relief_ratio", 2),
            ("open_pt", 3), ("f_main", 1), ("zeta_main", 2),
        ):  # fmt: skip
            show(key, _num(info[key], digits))
        show("pilot", f"{info['pilot_pct']:.0f}" + (" · aç–kapa" if info["pilot_cycles"] else ""))
        show("lift", f"{info['lift']:.2f}  (%{info['lift_pct']:.0f})")
        show("fill", f"{_num(info['fill_adi'], 1)} – {_num(info['fill_iso'], 1)}")
        state = lambda on: "boğulmuş" if on else "ses altı"
        show("choke_p", state(info["choked_pilot"]))
        show("choke_b", state(info["choked_bleed"]))
        mechanical = "f_pilot" in info
        self.heads["Pilot dinamiği"].setVisible(mechanical)
        for key, digits, scale in (
            ("f_pilot", 0, 1),
            ("pilot_preload", 1, 1),
            ("pilot_gain", 1, 100),
        ):
            for w in self.rows[key]:
                w.setVisible(mechanical)
            if mechanical:
                show(key, _num(info[key] * scale, digits))
        self._charts(s, info)

    def _titled(self, index, title, xlabel, ylabel, legend=()):
        head, plot = self.cells[index]
        parts = [f'<span style="font-weight:600">{title}</span>']
        for color, text in legend:
            mark = f'<span style="color:{color}">▬</span> ' if color else ""
            parts.append(f'{mark}<span style="color:{theme.MUTED}">{text}</span>')
        head.setText("&nbsp;&nbsp;&nbsp;".join(parts))
        plot.clear()
        opts = {"color": theme.MUTED, "font-size": "10px"}
        plot.getAxis("left").setLabel(ylabel, **opts)
        plot.getAxis("bottom").setLabel(xlabel, **opts)
        plot.enableAutoRange()
        return plot

    def _hline(self, plot, value, text, color):
        line = pg.InfiniteLine(
            pos=value, angle=0, movable=False,
            pen=pg.mkPen(color, width=1, style=Qt.PenStyle.DashLine), label=text,
            labelOpts={"position": 0.98, "color": color, "anchors": [(1, 1), (1, 1)]},
        )  # fmt: skip
        line.label.setFont(theme.font(9))
        plot.addItem(line, ignoreBounds=True)

    def _vline(self, plot, value, text, position=0.94):
        line = pg.InfiniteLine(
            pos=value, angle=90, movable=False,
            pen=pg.mkPen(theme.FAINT, width=1, style=Qt.PenStyle.DotLine), label=text,
            labelOpts={"position": position, "color": theme.MUTED, "anchors": [(0, 0.5), (0, 0.5)]},
        )  # fmt: skip
        line.label.setFont(theme.font(9))
        plot.addItem(line, ignoreBounds=True)

    def _charts(self, s, info):
        dot = dict(symbol="o", symbolSize=10, symbolBrush="w",
                   symbolPen=pg.mkPen(theme.TEXT, width=2), pen=None)  # fmt: skip

        # Line pressure against bleed diameter
        ds, pl = statics.bleed_curve(s)
        a = self._titled(0, "Orifis çapına göre hat denge basıncı", "Sabit orifis çapı [mm]",
                         "Hat basıncı [bar(a)]")  # fmt: skip
        a.plot(ds, pl, pen=pg.mkPen(theme.SIGNAL["pl"], width=2))
        self._hline(a, info["crack"], "Ana popet açma eşiği", theme.SIGNAL["pc"])
        self._hline(a, info["full"], "Tam strok eşiği", theme.STEEL)
        if info["d_crack"] not in (None, float("inf")) and info["d_crack"] <= ds[-1]:
            self._vline(a, info["d_crack"], f"Kritik çap {info['d_crack']:.2f} mm")
        a.plot([s["bleed_d"]], [info["line"]], **dot)
        a.setYRange(s["ambient"], s["set_p"], padding=0.06)

        # Design map
        bleeds, pilots, level, edges = statics.design_map(s)
        b = self._titled(1, "Tasarım haritası · ana popet statik açıklığı",
                         "Sabit orifis çapı [mm]", "Pilot yuva çapı [mm]")  # fmt: skip
        image = pg.ImageItem(level.T)
        image.setRect(QRectF(0, 0, float(bleeds[-1]), float(pilots[-1])))
        image.setColorMap(pg.ColorMap([0.0, 1.0], ["#f4f6f8", "#58b3ac"]))
        image.setLevels((0.0, 1.0))
        b.addItem(image)
        for edge, color in zip(edges, (theme.SIGNAL["pc"], theme.STEEL)):
            if edge is not None:
                keep = edge <= bleeds[-1]
                b.plot(edge[keep], pilots[keep], pen=pg.mkPen(color, width=1.6))
        for x, y, text, anchor, present in (
            (0.03, 0.96, "Ana popet tam açar", (0, 0), level.max() >= 1),
            (0.97, 0.05, "Yalnız pilot tahliyesi", (1, 1), level.min() <= 0),
        ):
            if not present:
                continue
            item = pg.TextItem(text, color=theme.TEXT, anchor=anchor)
            item.setFont(theme.font(10, True))
            item.setPos(x * bleeds[-1], y * pilots[-1])
            b.addItem(item)
        b.plot([s["bleed_d"]], [s["pilot_d"]], **dot)
        b.setXRange(0, float(bleeds[-1]), padding=0)
        b.setYRange(0, float(pilots[-1]), padding=0)

        # Steady characteristic
        ch = statics.characteristic(s)
        total = ch["qb"] + ch["qm"]
        gap = total - ch["feed"]
        cross = np.flatnonzero((gap[:-1] < 0) & (gap[1:] >= 0))
        point, verdict = None, ""
        if ch["feed"].max() <= 0:
            verdict = "besleme yok"
        elif not len(cross):
            verdict = "kapasite yetersiz" if gap[-1] < 0 else "çevrim yapar"
        else:
            i = cross[0]
            # A sign change across the pilot opening step is not an equilibrium.
            if not ch["open"][i]:
                verdict = "çevrim yapar"
            else:
                u = -gap[i] / (gap[i + 1] - gap[i])
                point = (
                    ch["pt"][i] + u * (ch["pt"][i + 1] - ch["pt"][i]),
                    ch["feed"][i] + u * (ch["feed"][i + 1] - ch["feed"][i]),
                )
                state = "pilot aç–kapa" if ch["cycling"][i : i + 2].any() else "kararlı"
                verdict = f"{state} · {point[0]:.3f} bar(a)"
        self.rows["steady"][1].setText(verdict)
        c = self._titled(
            2, "Sürekli rejim · debi", "Tank basıncı [bar(a)]", "Debi [g/s]",
            [(theme.SIGNAL["qm"], "Tahliye"), (theme.SIGNAL["qin"], "Besleme")],
        )  # fmt: skip
        c.plot(ch["pt"], total, pen=pg.mkPen(theme.SIGNAL["qm"], width=2))
        dashed = pg.mkPen(theme.SIGNAL["qin"], width=1.6, style=Qt.PenStyle.DashLine)
        c.plot(ch["pt"], ch["feed"], pen=dashed)
        self._vline(c, s["reseat_p"], "Geri oturma")
        self._vline(c, s["set_p"], "Açma", 0.86)
        if point:
            c.plot([point[0]], [point[1]], **dot)

        d = self._titled(
            3, "Sürekli rejim · hat ve strok", "Tank basıncı [bar(a)]",
            "Hat basıncı [bar(a)]",
            [(theme.SIGNAL["pl"], "Hat basıncı"), (theme.SIGNAL["z"], "Strok 0 – %100")],
        )  # fmt: skip
        # Where the pilot cycles the line has no steady pressure. Its peak is dotted.
        for mask, style in ((~ch["cycling"], Qt.PenStyle.SolidLine),
                            (ch["cycling"], Qt.PenStyle.DotLine)):  # fmt: skip
            d.plot(ch["pt"], np.where(mask, ch["pl"], np.nan), connect="finite",
                   pen=pg.mkPen(theme.SIGNAL["pl"], width=2, style=style))  # fmt: skip
        if ch["cycling"].any():
            note = pg.TextItem("noktalı: pilot aç–kapa", color=theme.MUTED, anchor=(0, 0))
            note.setFont(theme.font(9))
            note.setPos(ch["pt"][0], ch["pl"].max())
            d.addItem(note, ignoreBounds=True)
        # Lift shares the axes, scaled to the pressure range.
        lo, hi = float(ch["pl"].min()), float(max(ch["pl"].max(), ch["pl"].min() + 1e-6))
        d.plot(ch["pt"], lo + ch["x"] / s["stroke"] * (hi - lo),
               pen=pg.mkPen(theme.SIGNAL["z"], width=1.8, style=Qt.PenStyle.DashLine))  # fmt: skip
        self._vline(d, s["reseat_p"], "")
        self._vline(d, s["set_p"], "")
