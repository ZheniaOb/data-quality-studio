"""Testy GUI (bez okien dialogowych: wywołujemy metody, które stoją za przyciskami)."""

import tkinter as tk
from collections.abc import Iterator
from pathlib import Path

import pandas as pd
import pytest

from studio.gui import StudioApp
from studio.session import CsvLoadError, DataSession

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module")
def root() -> Iterator[tk.Tk]:
    # Jeden Tk na moduł: wielokrotne tk.Tk() na Windows losowo zgłasza "Can't find a usable init.tcl".
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"brak środowiska graficznego: {exc}")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def app(root: tk.Tk) -> Iterator[StudioApp]:
    window = tk.Toplevel(root)
    window.withdraw()
    yield StudioApp(window)
    window.destroy()


def values(app: StudioApp, name: str) -> tuple[str, ...]:
    return tuple(app._column_boxes[name][0]["values"])


def test_actions_without_data_show_hint(app: StudioApp) -> None:
    for action in (app.drop_duplicates, app.reset, app.draw_chart, app.save_csv):
        with pytest.raises(ValueError, match="Najpierw wczytaj"):
            action()


def test_column_lists_refresh_after_loading(app: StudioApp) -> None:
    app.load_path(DATA / "samples" / "comma.csv")
    assert values(app, "missing") == ("city", "price", "rooms")
    assert values(app, "range") == ("price", "rooms")  # tylko liczbowe
    app.load_path(DATA / "housing_dirty.csv")
    assert "ocean_proximity" in values(app, "missing")
    assert "ocean_proximity" not in values(app, "range")
    assert app._column_boxes["range"][1].get() in values(app, "range")


def test_bad_file_keeps_previous_session(app: StudioApp) -> None:
    app.load_path(DATA / "samples" / "comma.csv")
    with pytest.raises(CsvLoadError):
        app.load_path(DATA / "samples" / "bad_row.csv")
    assert app.source.name == "comma.csv"
    assert len(app.preview.get_children()) == 4


def test_check_does_not_modify_and_apply_logs(app: StudioApp) -> None:
    app.load_path(DATA / "housing_dirty.csv")
    app._column_boxes["range"][1].set("housing_median_age")
    app.range_low.set("1")
    app.range_high.set("52")
    app.check_range()
    assert "14 rekordów" in app.message.get()
    assert app.session.audit_log == []
    app.apply_range()
    assert len(app.audit_tree.get_children()) == 1


def test_invalid_rule_parameter(app: StudioApp) -> None:
    app.load_path(DATA / "housing_dirty.csv")
    app.range_low.set("abc")
    with pytest.raises(ValueError, match="musi być liczbą"):
        app.check_range()


def test_chart_kind_switches_column_lists(app: StudioApp) -> None:
    app.load_path(DATA / "housing_dirty.csv")
    app.chart_kind.set("bar")
    app._on_chart_kind()
    assert values(app, "chart_x") == ("ocean_proximity",)
    assert values(app, "chart_y")[0] == ""  # Y opcjonalne
    assert str(app._column_boxes["chart_hue"][0]["state"]) == "disabled"


def test_chart_is_embedded_and_replaced(app: StudioApp) -> None:
    app.load_path(DATA / "housing_dirty.csv")
    app.draw_chart()
    first = app.figure
    app.draw_chart()
    assert app.figure is not first
    assert len(app.chart_area.winfo_children()) == 2  # canvas + pasek narzędzi, bez duplikatów


def test_constant_column_chart_blocked(app: StudioApp, tmp_path: Path) -> None:
    path = tmp_path / "const.csv"
    path.write_text("a,b\n1,5\n2,5\n3,5\n")
    app.load_path(path)
    app._column_boxes["chart_x"][1].set("b")
    with pytest.raises(ValueError, match="stała"):
        app.draw_chart()
    assert app.figure is None


def test_exports_can_be_reopened(app: StudioApp, tmp_path: Path) -> None:
    app.load_path(DATA / "housing_dirty.csv")
    with pytest.raises(ValueError, match="narysuj"):
        app.export_chart(tmp_path / "x.png")
    app.drop_duplicates()
    app.export_csv(tmp_path / "cleaned.csv")
    reloaded = DataSession.from_csv(tmp_path / "cleaned.csv").raw
    assert reloaded.shape == app.session.current.shape
    app.export_report(tmp_path / "raport.md")
    assert "usunięcie duplikatów" in (tmp_path / "raport.md").read_text(encoding="utf-8")
    app.export_report(tmp_path / "raport.csv")
    assert len(pd.read_csv(tmp_path / "raport.csv")) == 1
    app.draw_chart()
    for suffix in (".png", ".pdf", ".svg"):
        app.export_chart(tmp_path / f"wykres{suffix}")
        assert (tmp_path / f"wykres{suffix}").stat().st_size > 0


def test_reset_restores_raw(app: StudioApp) -> None:
    app.load_path(DATA / "housing_dirty.csv")
    app.drop_duplicates()
    app.reset()
    pd.testing.assert_frame_equal(app.session.current, app.session.raw)


def test_operations_and_errors_are_logged(app: StudioApp, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO", logger="studio")
    app.load_path(DATA / "housing_dirty.csv")
    app.drop_duplicates()
    messages = caplog.text
    assert "Wczytano housing_dirty.csv" in messages
    assert "usunięcie duplikatów" in messages  # log z warstwy sesji (parametry, rekordy przed/po)
    assert "Usunięto pełne duplikaty: 30" in messages
