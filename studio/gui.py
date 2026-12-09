"""GUI (Tkinter/ttk): wczytanie CSV, podgląd, profil, czyszczenie i ślad zmian.

Cały stan aplikacji trzyma instancja StudioApp (sesja danych w self.session) – bez zmiennych globalnych.
Logika danych jest w studio.session / studio.plots; GUI tylko ją wywołuje i odświeża widoki.
Błędy z callbacków trafiają do show_error (messagebox) – aplikacja się nie zamyka.
"""

from __future__ import annotations

import logging
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from types import TracebackType

import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from studio.plots import CHART_KINDS, build_figure, categorical_columns, numeric_columns, save_figure
from studio.session import DataSession

PREVIEW_ROWS = 200
PROFILE_STATS = ["mean", "std", "min", "50%", "max", "top"]
MISSING_STRATEGIES = ["median", "mean", "mode", "constant", "drop"]
RANGE_ACTIONS = ["nan", "clip", "drop"]
OUTLIER_ACTIONS = ["flag", "clip", "drop"]
LOG_FILE = Path(__file__).resolve().parent.parent / "logs" / "studio.log"
log = logging.getLogger("studio")
NO_SESSION = "Najpierw wczytaj plik CSV (przycisk „Otwórz CSV…”)."
# typ wykresu -> (lista dla X, Y, koloru/grupy; "" = pole nieużywane, "?" = opcjonalne), podpowiedź
CHART_FIELDS: dict[str, tuple[str, str, str, str]] = {
    "histogram": ("numeric", "", "", "X: kolumna liczbowa."),
    "scatter": ("numeric", "numeric", "category?", "X, Y: dwie różne kolumny liczbowe. Kolor: opcjonalna kategoria."),
    "box": ("numeric", "", "category?", "X: kolumna liczbowa. Grupa: opcjonalna kategoria. Wąsy = 1.5·IQR."),
    "bar": ("category", "numeric?", "", "X: kategoria (≤ 30 wartości). Y puste → liczność, Y liczbowa → średnia."),
}


def _fmt(value: object) -> str:
    return f"{value:.6g}" if isinstance(value, float) else str(value)


def make_table(parent: tk.Misc) -> ttk.Treeview:
    """Tabela z paskami przewijania, wstawiona (pack) do rodzica."""
    box = ttk.Frame(parent)
    box.pack(fill="both", expand=True)
    tree = ttk.Treeview(box, show="headings")
    ysb = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
    xsb = ttk.Scrollbar(box, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
    tree.grid(row=0, column=0, sticky="nsew")
    ysb.grid(row=0, column=1, sticky="ns")
    xsb.grid(row=1, column=0, sticky="ew")
    box.rowconfigure(0, weight=1)
    box.columnconfigure(0, weight=1)
    return tree


def fill_tree(tree: ttk.Treeview, frame: pd.DataFrame) -> None:
    """Zastępuje zawartość tabeli danymi z DataFrame."""
    tree.delete(*tree.get_children())
    columns = [str(col) for col in frame.columns]
    tree["columns"] = columns
    cells = frame.astype(object).where(frame.notna(), "")
    rows = [[_fmt(value) for value in row] for row in cells.itertuples(index=False)]
    for i, col in enumerate(columns):
        longest = max([len(col), *(len(row[i]) for row in rows[:100])])
        tree.heading(col, text=col)
        tree.column(col, width=min(380, max(70, 8 * longest)), stretch=False)
    for row in rows:
        tree.insert("", "end", values=row)


def parse_float(text: str, field: str) -> float:
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"Pole „{field}” musi być liczbą (np. 1.5), a jest: „{text}”.") from None


class StudioApp(ttk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, padding=8)
        self.session: DataSession | None = None
        self.source: Path | None = None
        self.status = tk.StringVar()
        self.message = tk.StringVar(value="Wczytaj plik CSV (separator , lub ;).")
        self.message.trace_add("write", lambda *_args: log.info(self.message.get()))  # każdy komunikat trafia do logu
        # combobox -> (zmienna, rodzaj listy kolumn: all / numeric / category, "?" = opcjonalna)
        self._column_boxes: dict[str, tuple[ttk.Combobox, tk.StringVar, str]] = {}
        self.figure: Figure | None = None

        self._build_toolbar()
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, pady=(8, 0))
        self._build_data_tab(notebook)
        self._build_profile_tab(notebook)
        self._build_cleaning_tab(notebook)
        self._build_chart_tab(notebook)
        self.pack(fill="both", expand=True)
        self._on_chart_kind()
        self._refresh()

    # ---------- budowa widoków ----------

    def _build_toolbar(self) -> None:
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Button(bar, text="Otwórz CSV…", command=self.open_csv).pack(side="left")
        ttk.Button(bar, text="Reset do danych surowych", command=self.reset).pack(side="left", padx=4)
        ttk.Button(bar, text="Zapisz CSV…", command=self.save_csv).pack(side="left")
        ttk.Button(bar, text="Zapisz raport zmian…", command=self.save_report).pack(side="left", padx=4)
        ttk.Label(bar, textvariable=self.status).pack(side="left", padx=12)
        ttk.Label(self, textvariable=self.message, foreground="#1f4e79").pack(fill="x", pady=(6, 0))

    def _build_data_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=6)
        notebook.add(tab, text="Dane")
        self.preview_info = tk.StringVar()
        ttk.Label(tab, textvariable=self.preview_info).pack(anchor="w")
        self.preview = make_table(tab)

    def _build_profile_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=6)
        notebook.add(tab, text="Profil")
        self.summary = tk.StringVar()
        ttk.Label(tab, textvariable=self.summary).pack(anchor="w")
        self.profile_tree = make_table(tab)

    def _build_cleaning_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=6)
        notebook.add(tab, text="Czyszczenie i ślad zmian")
        controls = ttk.Frame(tab)
        controls.pack(side="left", fill="y", padx=(0, 8))

        dup = ttk.LabelFrame(controls, text="Duplikaty", padding=6)
        dup.pack(fill="x")
        ttk.Button(dup, text="Usuń pełne duplikaty", command=self.drop_duplicates).pack(fill="x")

        self.missing_strategy = tk.StringVar(value="median")
        self.missing_value = tk.StringVar()
        box = ttk.LabelFrame(controls, text="Braki danych", padding=6)
        box.pack(fill="x", pady=6)
        self._row(box, 0, "Kolumna", self._column_combo(box, "missing", "all"))
        self._row(box, 1, "Strategia", self._choice_combo(box, self.missing_strategy, MISSING_STRATEGIES))
        self._row(box, 2, "Wartość (constant)", ttk.Entry(box, textvariable=self.missing_value, width=18))
        ttk.Button(box, text="Zastosuj", command=self.fill_missing).grid(row=3, column=0, columnspan=2, sticky="ew")

        self.range_low, self.range_high = tk.StringVar(value="0"), tk.StringVar(value="100")
        self.range_action = tk.StringVar(value="nan")
        box = ttk.LabelFrame(controls, text="Reguła zakresu", padding=6)
        box.pack(fill="x")
        self._row(box, 0, "Kolumna", self._column_combo(box, "range", "numeric"))
        self._row(box, 1, "Min", ttk.Entry(box, textvariable=self.range_low, width=18))
        self._row(box, 2, "Max", ttk.Entry(box, textvariable=self.range_high, width=18))
        self._row(box, 3, "Akcja", self._choice_combo(box, self.range_action, RANGE_ACTIONS))
        ttk.Button(box, text="Sprawdź (bez zmian)", command=self.check_range).grid(row=4, column=0, sticky="ew")
        ttk.Button(box, text="Zastosuj", command=self.apply_range).grid(row=4, column=1, sticky="ew")

        self.outlier_factor = tk.StringVar(value="1.5")
        self.outlier_action = tk.StringVar(value="flag")
        box = ttk.LabelFrame(controls, text="Outliery (IQR)", padding=6)
        box.pack(fill="x", pady=6)
        self._row(box, 0, "Kolumna", self._column_combo(box, "outlier", "numeric"))
        self._row(box, 1, "Współczynnik", ttk.Entry(box, textvariable=self.outlier_factor, width=18))
        self._row(box, 2, "Akcja", self._choice_combo(box, self.outlier_action, OUTLIER_ACTIONS))
        ttk.Button(box, text="Sprawdź (bez zmian)", command=self.check_outliers).grid(row=3, column=0, sticky="ew")
        ttk.Button(box, text="Zastosuj", command=self.apply_outliers).grid(row=3, column=1, sticky="ew")

        log_box = ttk.LabelFrame(tab, text="Ślad zmian", padding=6)
        log_box.pack(side="left", fill="both", expand=True)
        self.audit_tree = make_table(log_box)

    def _build_chart_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=6)
        notebook.add(tab, text="Wykresy")
        controls = ttk.Frame(tab)
        controls.pack(side="left", fill="y", padx=(0, 8))
        self.chart_kind = tk.StringVar(value="histogram")
        self.chart_source = tk.StringVar(value="current")
        self.chart_hint = tk.StringVar()

        box = ttk.LabelFrame(controls, text="Parametry wykresu", padding=6)
        box.pack(fill="x")
        kind_box = self._choice_combo(box, self.chart_kind, list(CHART_KINDS))
        kind_box.bind("<<ComboboxSelected>>", lambda _event: self._on_chart_kind())
        self._row(box, 0, "Typ", kind_box)
        self._row(box, 1, "X", self._column_combo(box, "chart_x", "numeric"))
        self._row(box, 2, "Y", self._column_combo(box, "chart_y", ""))
        self._row(box, 3, "Kolor / grupa", self._column_combo(box, "chart_hue", ""))
        ttk.Radiobutton(box, text="Dane bieżące (po operacjach)", variable=self.chart_source, value="current").grid(
            row=4, column=0, columnspan=2, sticky="w"
        )
        ttk.Radiobutton(box, text="Dane surowe", variable=self.chart_source, value="raw").grid(
            row=5, column=0, columnspan=2, sticky="w"
        )
        ttk.Button(box, text="Rysuj", command=self.draw_chart).grid(row=6, column=0, columnspan=2, sticky="ew", pady=(6, 2))
        ttk.Button(box, text="Zapisz wykres (PNG/PDF/SVG)…", command=self.save_chart).grid(
            row=7, column=0, columnspan=2, sticky="ew"
        )
        ttk.Label(controls, textvariable=self.chart_hint, wraplength=240, justify="left").pack(fill="x", pady=6)

        self.chart_area = ttk.Frame(tab)
        self.chart_area.pack(side="left", fill="both", expand=True)

    def _row(self, parent: ttk.Frame, row: int, label: str, widget: tk.Widget) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 6), pady=2)
        widget.grid(row=row, column=1, sticky="ew", pady=2)

    def _choice_combo(self, parent: tk.Misc, var: tk.StringVar, values: list[str]) -> ttk.Combobox:
        return ttk.Combobox(parent, textvariable=var, values=values, state="readonly", width=16)

    def _column_combo(self, parent: tk.Misc, name: str, kind: str) -> ttk.Combobox:
        var = tk.StringVar()
        box = ttk.Combobox(parent, textvariable=var, state="readonly", width=16)
        self._column_boxes[name] = (box, var, kind)
        return box

    # ---------- akcje ----------

    def open_csv(self) -> None:
        path = filedialog.askopenfilename(
            title="Wybierz plik CSV", filetypes=[("Pliki CSV", "*.csv"), ("Wszystkie pliki", "*.*")]
        )
        if path:
            self.load_path(Path(path))

    def load_path(self, path: Path) -> None:
        session = DataSession.from_csv(path)  # przy błędzie poprzednia sesja zostaje nietknięta
        self.session, self.source = session, Path(path)
        self._clear_chart()
        self._done(f"Wczytano {self.source.name}.")

    def reset(self) -> None:
        self._session().reset()
        self._done("Przywrócono dane surowe – wszystkie operacje cofnięte.")

    def drop_duplicates(self) -> None:
        removed = self._session().drop_duplicates()
        self._done(f"Usunięto pełne duplikaty: {removed}.")

    def fill_missing(self) -> None:
        session = self._session()
        column = self._selected("missing")
        strategy = self.missing_strategy.get()
        value: float | str | None = None
        if strategy == "constant":
            text = self.missing_value.get()
            if not text:
                raise ValueError("Dla strategii „constant” wpisz wartość do uzupełnienia.")
            numeric = column in numeric_columns(session.current)
            value = parse_float(text, "Wartość") if numeric else text
        count = session.fill_missing(column, strategy, value)
        self._done(f"Braki w „{column}” ({strategy}): zmieniono {count} rekordów.")

    def _range_params(self) -> tuple[str, float, float]:
        low = parse_float(self.range_low.get(), "Min")
        high = parse_float(self.range_high.get(), "Max")
        return self._selected("range"), low, high

    def check_range(self) -> None:
        column, low, high = self._range_params()
        count = int(self._session().range_mask(column, low, high).sum())
        self.message.set(f"Reguła {column} ∈ [{low:g}, {high:g}]: {count} rekordów poza zakresem (dane bez zmian).")

    def apply_range(self) -> None:
        column, low, high = self._range_params()
        action = self.range_action.get()
        count = self._session().apply_range_rule(column, low, high, action)
        self._done(f"Reguła zakresu {column} ({action}): zmieniono {count} rekordów.")

    def _outlier_params(self) -> tuple[str, float]:
        return self._selected("outlier"), parse_float(self.outlier_factor.get(), "Współczynnik")

    def check_outliers(self) -> None:
        column, factor = self._outlier_params()
        session = self._session()
        low, high = session.iqr_bounds(column, factor)
        count = int(session.iqr_mask(column, factor).sum())
        self.message.set(
            f"Outliery {column} (IQR×{factor:g}, poza [{low:.4g}, {high:.4g}]): {count} rekordów (dane bez zmian)."
        )

    def apply_outliers(self) -> None:
        column, factor = self._outlier_params()
        action = self.outlier_action.get()
        count = self._session().handle_outliers(column, action, factor)
        self._done(f"Outliery {column} ({action}): {count} rekordów.")

    # ---------- wykresy ----------

    def _on_chart_kind(self) -> None:
        x_kind, y_kind, hue_kind, hint = CHART_FIELDS[self.chart_kind.get()]
        for name, kind in (("chart_x", x_kind), ("chart_y", y_kind), ("chart_hue", hue_kind)):
            box, var, _ = self._column_boxes[name]
            self._column_boxes[name] = (box, var, kind)
            box.configure(state="readonly" if kind else "disabled")
        self.chart_hint.set(hint)
        self._refresh_column_boxes(self.session.current if self.session else pd.DataFrame())

    def _column(self, name: str) -> str | None:
        return self._column_boxes[name][1].get() or None

    def draw_chart(self) -> None:
        session = self._session()
        frame = session.raw if self.chart_source.get() == "raw" else session.current
        # build_figure waliduje typy kolumn; przy błędzie poprzedni wykres zostaje
        fig = build_figure(frame, self.chart_kind.get(), self._column("chart_x"), self._column("chart_y"), self._column("chart_hue"))
        self._clear_chart()
        canvas = FigureCanvasTkAgg(fig, master=self.chart_area)
        NavigationToolbar2Tk(canvas, self.chart_area, pack_toolbar=False).pack(side="bottom", fill="x")
        canvas.get_tk_widget().pack(fill="both", expand=True)
        canvas.draw()
        self.figure = fig
        source = "surowe" if self.chart_source.get() == "raw" else "bieżące"
        self.message.set(f"Narysowano: {fig.axes[0].get_title()} (dane {source}).")

    def _clear_chart(self) -> None:
        """Usuwa poprzedni canvas i pasek narzędzi, żeby widżety się nie mnożyły."""
        for child in self.chart_area.winfo_children():
            child.destroy()
        self.figure = None

    # ---------- eksport ----------

    def save_csv(self) -> None:
        self._session()
        path = filedialog.asksaveasfilename(
            title="Zapisz dane", defaultextension=".csv", initialfile="cleaned.csv", filetypes=[("CSV", "*.csv")]
        )
        if path:
            self.export_csv(Path(path))

    def export_csv(self, path: Path) -> None:
        self._session().current.to_csv(path, index=False)
        self.message.set(f"Zapisano dane: {path}")

    def save_report(self) -> None:
        self._session()
        path = filedialog.asksaveasfilename(
            title="Zapisz raport zmian", defaultextension=".md", initialfile="raport_zmian.md",
            filetypes=[("Markdown", "*.md"), ("CSV (dziennik operacji)", "*.csv")],
        )
        if path:
            self.export_report(Path(path))

    def export_report(self, path: Path) -> None:
        session = self._session()
        if path.suffix.lower() == ".csv":
            session.audit_frame().to_csv(path, index=False)
        else:
            path.write_text(session.change_report(), encoding="utf-8")
        self.message.set(f"Zapisano raport zmian: {path}")

    def save_chart(self) -> None:
        self._figure()
        path = filedialog.asksaveasfilename(
            title="Zapisz wykres", defaultextension=".png", initialfile="wykres.png",
            filetypes=[("PNG", "*.png"), ("PDF", "*.pdf"), ("SVG", "*.svg")],
        )
        if path:
            self.export_chart(Path(path))

    def export_chart(self, path: Path) -> None:
        save_figure(self._figure(), path)
        self.message.set(f"Zapisano wykres: {path}")

    def _figure(self) -> Figure:
        if self.figure is None:
            raise ValueError("Najpierw narysuj wykres (zakładka „Wykresy”, przycisk „Rysuj”).")
        return self.figure

    # ---------- stan i odświeżanie ----------

    def _session(self) -> DataSession:
        if self.session is None:
            raise ValueError(NO_SESSION)
        return self.session

    def _selected(self, name: str) -> str:
        value = self._column_boxes[name][1].get()
        if not value:
            raise ValueError("Nie wybrano kolumny – wybierz ją z listy.")
        return value

    def _done(self, message: str) -> None:
        self.message.set(message)
        self._refresh()

    def _refresh(self) -> None:
        """Odświeża wszystkie widoki i listy kolumn po każdej zmianie zbioru."""
        session = self.session
        frame = session.current if session else pd.DataFrame()
        fill_tree(self.preview, frame.head(PREVIEW_ROWS))
        self.preview_info.set(f"Podgląd: {min(len(frame), PREVIEW_ROWS)} z {len(frame)} rekordów (dane bieżące)")
        fill_tree(self.profile_tree, self._profile_table())
        fill_tree(self.audit_tree, session.audit_frame() if session else pd.DataFrame())
        if session and self.source:
            stats = session.summary()
            self.summary.set(" | ".join(f"{key}: {value}" for key, value in stats.items()))
            self.status.set(f"{self.source.name}: {stats['rekordy']} × {stats['kolumny']}, operacji: {len(session.audit_log)}")
        else:
            self.summary.set(NO_SESSION)
            self.status.set("Brak danych")
        self._refresh_column_boxes(frame)

    def _refresh_column_boxes(self, frame: pd.DataFrame) -> None:
        options = {
            "all": [str(col) for col in frame.columns],
            "numeric": numeric_columns(frame),
            "category": categorical_columns(frame),
        }
        for box, var, kind in self._column_boxes.values():
            if not kind:  # pole nieużywane przez wybrany typ wykresu
                box["values"] = []
                var.set("")
                continue
            optional = kind.endswith("?")
            values = ([""] if optional else []) + options[kind.rstrip("?")]
            box["values"] = values
            if var.get() not in values:
                var.set("" if optional or not values else values[0])

    def _profile_table(self) -> pd.DataFrame:
        if self.session is None:
            return pd.DataFrame()
        stats = self.session.describe().reindex(columns=PROFILE_STATS)
        return self.session.profile().join(stats).rename_axis("kolumna").reset_index()


def show_error(
    exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None
) -> None:
    """Każdy błąd w callbacku Tk kończy się komunikatem, a nie zamknięciem aplikacji."""
    if isinstance(exc, (ValueError, OSError)):
        log.warning("%s: %s", exc_type.__name__, exc)
    else:
        log.error("Nieoczekiwany błąd", exc_info=(exc_type, exc, tb))
    if isinstance(exc, ValueError):
        messagebox.showerror("Błąd", str(exc))
    elif isinstance(exc, OSError):
        messagebox.showerror(
            "Błąd pliku",
            f"{exc}\n\nSprawdź, czy plik nie jest otwarty w innym programie i czy masz prawo zapisu.",
        )
    else:
        messagebox.showerror("Nieoczekiwany błąd", f"{exc_type.__name__}: {exc}")


def setup_logging(path: Path = LOG_FILE) -> None:
    """Log aplikacji: operacje, komunikaty, ostrzeżenia i błędy (z tracebackiem)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=path, encoding="utf-8", level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )


def main() -> None:
    setup_logging()
    log.info("Start aplikacji")
    root = tk.Tk()
    root.title("Studio jakości i wizualizacji danych")
    root.geometry("1200x760")
    root.report_callback_exception = show_error
    StudioApp(root)
    root.mainloop()
    log.info("Zamknięcie aplikacji")
