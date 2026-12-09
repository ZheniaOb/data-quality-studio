# Studio jakości i wizualizacji danych

Projekt 2 z Programowania V (Lab 6–9). Aplikacja prowadzi użytkownika od wczytania pliku CSV przez diagnozę
i czyszczenie danych aż do interaktywnej wizualizacji i eksportu. Każda operacja jest widoczna w śladzie zmian
(co zrobiono, z jakimi parametrami, ile rekordów dotyczyła), a dane surowe zawsze można przywrócić.

![Zakładka Wykresy](docs/gui_chart.png)

## Wymagania

- Python 3.11+ (testowane na 3.14, Windows 11) z Tkinter (standardowo w instalatorze z python.org)
- Biblioteki: `requirements.txt` (pandas, matplotlib, seaborn, pytest)

## Instalacja

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Uruchomienie

```powershell
python app.py                               # GUI
python data/make_sample.py                  # syntetyczny brudny zbiór -> data/housing_dirty.csv
python lab6_clean.py data/housing_dirty.csv # skrypt: cleaned.csv + raport przed/po -> output/
python lab7_plots.py data/housing_dirty.csv # skrypt: wykresy przed/po + korelacja -> output/plots/
python -m pytest                            # testy automatyczne
```

Zbiór referencyjny od prowadzącej: w GUI „Otwórz CSV…” albo podać ścieżkę w skryptach zamiast `data/housing_dirty.csv`.

## Obsługa GUI (typowy przepływ)

1. **Otwórz CSV…** – separator `,` lub `;` wykrywany automatycznie. Błędny plik → komunikat, poprzednie dane zostają.
2. **Dane / Profil** – podgląd 200 rekordów; profil kolumn: typ, braki (liczba i %), liczba unikalnych, statystyki opisowe; nad tabelą liczba rekordów, kolumn, pełnych duplikatów i pustych komórek.
3. **Czyszczenie i ślad zmian** – duplikaty, braki (median/mean/mode/constant/drop), reguła zakresu i outliery IQR. „Sprawdź” tylko liczy rekordy (dane bez zmian), „Zastosuj” zmienia dane i dopisuje wpis do śladu zmian.
4. **Wykresy** – typ, kolumny X/Y/kolor (listy zawężone do poprawnych typów), dane bieżące lub surowe → **Rysuj**. Wykres osadzony w oknie (z paskiem zoom/przesuwanie).
5. **Eksport** – „Zapisz CSV…”, „Zapisz raport zmian…” (`.md` lub `.csv`), „Zapisz wykres…” (PNG/PDF/SVG).
6. **Reset do danych surowych** – cofa wszystkie operacje bez ponownego uruchamiania.

## Funkcje

| Obszar | Co jest |
|---|---|
| Wczytywanie | `,` i `;`, UTF-8 i Windows-1250, kontrolowane błędy: brak pliku, pusty plik, brak rekordów, wadliwy wiersz |
| Profil | rozmiar, typy, statystyki, braki i %, pełne duplikaty, unikalność |
| Reguły jakości | zakres [min, max] dla dowolnej kolumny liczbowej; outliery IQR z konfigurowalnym współczynnikiem |
| Czyszczenie | duplikaty (pełne lub wg klucza), 5 strategii braków, zakres: nan/clip/drop, outliery: flag/clip/drop |
| Ślad zmian | czas, operacja, parametry, rekordy przed/po, liczba dotkniętych; eksport do `.md`/`.csv`; reset |
| Wykresy | histogram, punktowy, pudełkowy, słupkowy; walidacja typów; tytuły i opisy osi; macierz korelacji |
| Logi | `logs/studio.log`: start/zamknięcie, każda operacja z parametrami, każdy komunikat, ostrzeżenia i błędy (z tracebackiem) |

## Struktura

| Plik | Rola |
|---|---|
| `app.py` | Punkt wejścia GUI. |
| `studio/session.py` | `DataSession`: dane surowe (`raw`, nigdy nie zmieniane), bieżące (`current`) i dziennik operacji. Bez zależności od GUI. |
| `studio/plots.py` | Wykresy zwracające `Figure` (bez pyplot): `build_figure(frame, kind, x, y, hue)`, `compare_figure`, korelacja, `save_figure`. |
| `studio/gui.py` | `StudioApp` (Tkinter/ttk). Cały stan w instancji – brak zmiennych globalnych. Błędy z callbacków → `show_error` (messagebox + log). |
| `lab6_clean.py`, `lab7_plots.py` | Skrypty etapów Lab 6 i Lab 7 (bez GUI). |
| `data/` | `make_sample.py` (generator), `housing_dirty.csv`, `samples/` (przecinek, średnik, wadliwy wiersz). |
| `tests/` | Testy logiki, wykresów i GUI – opis w [TESTS.md](TESTS.md). |
| `output/` | Przykładowe wyniki: `cleaned.csv`, `report.md`, wykresy, `gui_demo/` (eksport z GUI + przykładowy log). |

## Reguły i uzasadnienie strategii

Kolejność w skrypcie Lab 6: **duplikaty → wartości błędne → braki → outliery**.

1. **Duplikaty** – usuwane są tylko pełne duplikaty (identyczny cały wiersz); opcjonalnie klucz (`subset`).
2. **Wartości poza zakresem** – zakresy w `RANGE_RULES` (np. `latitude` 32.5–42, `housing_median_age` 1–52, `median_income` 0.5–15). Wartość spoza zakresu to błąd pomiaru, więc zamieniana jest na brak (NaN), a reszta rekordu zostaje. Dostępne też `clip` i `drop`. Wykrywanie niczego nie zmienia – zmiana wymaga decyzji użytkownika („Zastosuj”).
3. **Braki** – liczby: mediana (odporna na outliery, w przeciwieństwie do średniej); tekst: moda. Alternatywa: usunięcie rekordów (`drop`) albo stała. Każda operacja zmienia tylko swoją kolumnę.
4. **Outliery** – IQR (poza `[Q1 − 1.5·IQR, Q3 + 1.5·IQR]`). Domyślnie tylko **oznaczane** kolumną `<kolumna>_outlier`: duża populacja czy wysoki dochód to zwykle prawdziwe dzielnice, a nie błędy. Przycinanie (`clip`) – gdy wartość jest możliwa, ale zaburza model/wykres; usuwanie (`drop`) – tylko gdy rekord jest ewidentnie błędny. Kolumna stała (IQR = 0) → nic nie jest oznaczane.

Wynik jest powtarzalny: operacje są deterministyczne, a generator danych ma stałe ziarno (sprawdzają to testy).

## Wykresy

| Typ | Parametry | Walidacja |
|---|---|---|
| histogram | `x` liczbowa | blokuje kolumnę tekstową, logiczną, pustą i stałą |
| scatter | `x`, `y` liczbowe (różne), kolor: kategoria | jak wyżej + r Pearsona w tytule |
| box | `x` liczbowa, grupa: kategoria (opcjonalnie) | wąsy = 1.5·IQR, ta sama reguła co outliery |
| bar | `x` kategoria (≤ 30 wartości); `y` liczbowa → średnia, puste → liczność | blokuje kolumny o zbyt wielu wartościach |

Interpretacja korelacji (w tym: korelacja ≠ przyczynowość) – `output/plots/correlation.md`.

## Znane ograniczenia

- Separator wykrywany z wiersza nagłówka (`,` albo `;`); separator dziesiętny musi być kropką.
- Podgląd w GUI pokazuje pierwsze 200 rekordów (profil i operacje dotyczą całego zbioru).
- Brak cofania pojedynczej operacji – jest tylko reset do danych surowych.
- `data/housing_dirty.csv` to dane syntetyczne o układzie California Housing, nie zbiór referencyjny.

## Historia pracy

Historia w Git (jeden commit na etap): Lab 6 → Lab 7 → Lab 8 → Lab 9 (`git log --oneline`).

## Źródła i narzędzia

- [pandas.read_csv](https://pandas.pydata.org/docs/reference/api/pandas.read_csv.html), [Pandas User Guide](https://pandas.pydata.org/docs/user_guide/index.html)
- [Matplotlib: Embed in Tk](https://matplotlib.org/stable/gallery/user_interfaces/embedding_in_tk_sgskip.html), [Seaborn tutorial](https://seaborn.pydata.org/tutorial.html)
- Biblioteki: pandas, numpy, matplotlib, seaborn, pytest, tkinter (stdlib), logging (stdlib).
- Narzędzia AI: przy tworzeniu kodu korzystano z asystenta AI (Claude, Anthropic); kod został przeanalizowany i zrozumiany przez autora.

## Autorzy

- Yevhenii Oberniak ([ZheniaOb](https://github.com/ZheniaOb))
