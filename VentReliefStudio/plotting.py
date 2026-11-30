from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

PALETTE = {
    "pt": "#263d59",
    "pl": "#00867d",
    "pc": "#ba672e",
    "x": "#00867d",
    "z": "#92658b",
    "qin": "#72839a",
    "qp": "#00867d",
    "qb": "#ba672e",
    "qm": "#304f72",
    "ql": "#5878ad",
}


class SlimToolbar(NavigationToolbar2QT):
    toolitems = tuple(
        it
        for it in NavigationToolbar2QT.toolitems
        if it[0] in ("Home", "Back", "Forward", "Pan", "Zoom", "Save")
    )

    def __init__(self, canvas, parent):
        super().__init__(canvas, parent, coordinates=False)
        for action, label in zip(
            [a for a in self.actions() if a.text()],
            ["İlk görünüm", "Geri", "İleri", "Kaydır", "Yakınlaştır", "Grafiği kaydet"],
        ):
            action.setToolTip(label)


class Traces(QWidget):
    def __init__(self):
        super().__init__()
        self.result = self.cycle = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(11, 6, 11, 0)
        outer.setSpacing(0)
        row = QHBoxLayout()
        self.kind = QComboBox()
        self.kind.addItems(
            ["Basınç", "Hareket", "Pilot / orifis debisi", "Tüm debiler"]
        )
        self.kind.currentIndexChanged.connect(self.draw)
        self.focus = QPushButton("Çevrime yakınlaş")
        self.focus.setCheckable(True)
        self.focus.setChecked(True)
        self.focus.toggled.connect(self.draw)
        row.addWidget(self.kind)
        row.addWidget(self.focus)
        row.addStretch()
        self.fig = Figure(
            figsize=(7, 3), dpi=100, facecolor="white", layout="constrained"
        )
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setMinimumSize(240, 160)
        self.canvas.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.bar = SlimToolbar(self.canvas, self)
        row.addWidget(self.bar)
        outer.addLayout(row)
        outer.addWidget(self.canvas, 1)

    def set_result(self, result, cycle):
        self.result, self.cycle = result, cycle
        self.draw()

    def draw(self):
        if self.result is None:
            return
        r, cy = self.result, self.cycle
        self.fig.clear()
        ax = self.fig.subplots()
        ax.set_facecolor("white")
        d, s = r.curves, r.settings
        kind = self.kind.currentIndex()
        alt = None
        if kind == 0:
            series = [
                ("pt", "Tank"),
                (
                    "pl",
                    "Pilot hattı"
                    if s["layout"].startswith("Kısıtlı")
                    else "Hat / piston haznesi",
                ),
            ]
            if s["layout"].startswith("Kısıtlı"):
                series.append(("pc", "Piston haznesi"))
            ylabel = "Basınç [bar(a)]"
            ax.axhline(
                s["set_p"], color="#98a7b4", lw=0.8, ls="--", label="Pilot açma eşiği"
            )
        elif kind == 1:
            series = [("x", "Ana strok")]
            ylabel = "Ana strok [mm]"
            alt = ax.twinx()
            alt.plot(
                r.t,
                d["z"],
                color=PALETTE["z"],
                label="Pilot etkin açıklığı",
                lw=1.4,
                ls="--",
            )
            alt.set_ylabel("Pilot açıklığı [%]", fontsize=9, color=PALETTE["z"])
            alt.set_ylim(-4, 108)
            alt.spines["right"].set_color("#d2dae1")
            for side in ("top", "bottom", "left"):
                alt.spines[side].set_visible(False)
            alt.tick_params(labelsize=8, colors=PALETTE["z"], length=0)
        elif kind == 2:
            series = [("qp", "Pilottan hatta"), ("qb", "Orifisten atmosfere")]
            if s["layout"].startswith("Kısıtlı"):
                series.append(("ql", "Hattan hazneye"))
            ylabel = "Debi [g/s]"
        else:
            series = [
                ("qin", "Tank girişi"),
                ("qp", "Pilot"),
                ("qb", "Sabit orifis"),
                ("qm", "Ana tahliye"),
            ]
            ylabel = "Debi [g/s]"
        for key, name in series:
            ax.plot(r.t, d[key], lw=1.65, color=PALETTE[key], label=name)
        if kind == 0 and cy and cy.metrics["drop_t"] is not None:
            ax.scatter(
                [cy.metrics["drop_t"]],
                [cy.metrics["drop_p"]],
                zorder=5,
                facecolor="white",
                edgecolor="#ad6228",
                s=27,
                label="Düşüş başlangıcı",
            )
        if self.focus.isChecked() and cy:
            span = cy.end - cy.start
            stop = next(
                (
                    e.time
                    for e in cy.events
                    if e.key == "seat" and cy.metrics["close"] is not None
                ),
                cy.end,
            )
            width = max(stop - cy.start, min(span, 0.02))
            xlo = max(0.0, cy.start - 0.12 * width)
            xhi = min(r.t[-1], stop + 0.18 * width)
        else:
            xlo, xhi = 0, r.t[-1]
        ax.set_xlim(xlo, max(xhi, xlo + 1e-8))
        ax.set_xlabel("Zaman [s]", fontsize=9, color="#495a68")
        ax.set_ylabel(ylabel, fontsize=9, color="#495a68")
        ax.tick_params(labelsize=8, colors="#627381", length=0, pad=5)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=8, min_n_ticks=3))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6, min_n_ticks=3))
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color("#d2dae1")
        ax.grid(axis="y", lw=0.7, color="#e0e6e9")
        h, l = ax.get_legend_handles_labels()
        if alt:
            h2, l2 = alt.get_legend_handles_labels()
            h += h2
            l += l2
        ax.legend(
            h,
            l,
            loc="upper left",
            ncol=min(4, len(h)),
            bbox_to_anchor=(0.0, 1.17),
            frameon=False,
            fontsize=8,
            handlelength=1.7,
            columnspacing=1,
        )
        self.bar.update()
        self.canvas.draw_idle()
