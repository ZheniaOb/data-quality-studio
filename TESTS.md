# Raport testów

Uruchomienie: `python -m pytest` → **51 passed** (Windows 11, Python 3.14, pandas 3.1).

| Plik | Zakres |
|---|---|
| `tests/test_session.py` | wczytywanie, profil, czyszczenie, ślad zmian, reset, powtarzalność |
| `tests/test_plots.py` | 4 typy wykresów, walidacja kolumn, korelacja, eksport PNG/SVG/PDF |
| `tests/test_gui.py` | GUI bez okien dialogowych: odświeżanie list, błędne pliki, osadzenie wykresu, eksport, logi |

## Minimalna macierz testów (z instrukcji)

| Przypadek | Oczekiwany rezultat | Dowód | Wynik |
|---|---|---|---|
| CSV z przecinkiem i średnikiem | poprawna liczba kolumn | `test_separators_give_same_columns` (`data/samples/comma.csv`, `semicolon.csv`) | ✅ |
| Braki liczbowe i tekstowe | strategia działa, raport podaje liczbę zmian | `test_median_fill_changes_only_target_column`, `test_mode_fill_text_and_drop_strategy` | ✅ |
| Duplikaty | usuwane tylko pełne duplikaty | `test_only_full_duplicates_removed` (kontrolowana para rekordów) | ✅ |
| Wartość poza zakresem | reguła wykrywa, nie zmienia bez decyzji | `test_range_rule_detects_without_changing`, `test_check_does_not_modify_and_apply_logs` | ✅ |
| Stała / nienumeryczna kolumna | wykres zablokowany z komunikatem | `test_invalid_charts_are_blocked`, `test_constant_column_chart_blocked` | ✅ |
| Eksport | CSV da się wczytać, PNG/PDF/SVG otworzyć | `test_exports_can_be_reopened`, `test_exported_csv_reloads`, `test_export_formats` | ✅ |

## Walidacja i obsługa błędów

| Scenariusz | Komunikat (przykład) | Test |
|---|---|---|
| błędny plik | „Wadliwy wiersz w pliku: … Popraw liczbę pól w tym wierszu.” | `test_bad_row_is_controlled_error`, `test_bad_file_keeps_previous_session` |
| puste dane | „Plik nie zawiera rekordów – dodaj dane pod nagłówkiem.” | `test_empty_and_missing_file` |
| zły typ kolumny | „Kolumna 'b' nie jest liczbowa … – wybierz kolumnę liczbową.” | `test_numeric_strategy_on_text_column_rejected` |
| brak wyboru / brak danych | „Najpierw wczytaj plik CSV …”, „Nie wybrano kolumny …” | `test_actions_without_data_show_hint` |
| błąd zapisu | „Sprawdź, czy plik nie jest otwarty w innym programie …” (`show_error`) | test ręczny (poniżej, ✅) |
| niepoprawne parametry reguły | „Pole „Min” musi być liczbą …”, „Dolna granica … większa od górnej …” | `test_invalid_rule_parameter`, `test_invalid_range_parameters` |

## Testy ręczne GUI (`python app.py`)

Wszystkie kroki sprawdzone 9.12.2026: przez kliknięcia w oknie aplikacji (oba okna błędów) lub skryptem sterującym `StudioApp`. Plik „otwarty w innym programie” zasymulowano blokadą wyłączną (`[System.IO.File]::Open(..., 'None')` w PowerShell). Oba błędy trafiły też do `logs/studio.log` (poziom WARNING).

| Krok | Oczekiwane | Wynik |
|---|---|---|
| Otwórz `data/samples/bad_row.csv` | okno „Błąd”: „Wadliwy wiersz w pliku … Popraw liczbę pól w tym wierszu.”, aplikacja działa dalej ([zrzut](docs/test_bad_row.jpg)) | ✅ |
| Otwórz `data/housing_dirty.csv`, zakładka Profil | 2030 rekordów, 30 duplikatów, braki w 3 kolumnach | ✅ |
| Reguła zakresu `housing_median_age` [1, 52] → Sprawdź | „14 rekordów poza zakresem (dane bez zmian)”, ślad zmian pusty | ✅ |
| Zastosuj (nan), potem braki → median | 2 wpisy w śladzie zmian z liczbą rekordów | ✅ |
| Wykresy: bar → lista X zawiera tylko `ocean_proximity` | listy zawężone do poprawnych typów | ✅ |
| Rysuj dwa razy | jeden wykres w oknie (poprzedni canvas usunięty) | ✅ |
| Zapisz wykres do pliku otwartego w innym programie (PDF) | okno „Błąd pliku”: „[Errno 13] Permission denied … Sprawdź, czy plik nie jest otwarty w innym programie …”, po zamknięciu wykres można narysować ponownie ([zrzut](docs/test_save_error.jpg)) | ✅ |
| Reset do danych surowych | 2030 rekordów, wpis „reset” w śladzie | ✅ |

Przykładowe wyniki eksportu z GUI: `output/gui_demo/` (cleaned.csv, raport_zmian.md, scatter.png/pdf/svg, studio.log).
