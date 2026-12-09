# Raport zmian

## Podsumowanie przed / po

```
                 przed    po
rekordy           2030  2000
kolumny             10    11
pełne duplikaty     30     0
puste komórki      141   140
```

## Operacje (w kolejności)

```
               time            operation                                             params  rows_before  rows_after  affected
2026-12-09T12:04:59 usunięcie duplikatów                                 klucz=pełny wiersz         2030        2000        30
2026-12-09T12:05:00          zakres: nan            kolumna=housing_median_age, [1.0, 52.0]         2000        2000        13
2026-12-09T12:05:00        braki: median           kolumna=housing_median_age, wartość=27.0         2000        2000        13
2026-12-09T12:05:00       outliery: flag kolumna=population, IQR×1.5, granice=[-1973, 6502]         2000        2000        10
```
