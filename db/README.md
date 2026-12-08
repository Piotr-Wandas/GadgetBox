# Baza GadgetBox (PostgreSQL 17)

Decyzja o technologii: [ADR-001](../docs/adr/ADR-001-silnik-bazy-postgresql-17.md). Dostęp prowadzącego: [docs/dostep-prowadzacego.md](../docs/dostep-prowadzacego.md).

## Uruchomienie na Windows

Wymagany PostgreSQL 17 (sprawdzono na 17.11) i Windows PowerShell 5.1 lub nowszy. W katalogu `db`:

```powershell
.\Uruchom-GadgetBox.ps1 -Action Start    # instancja 127.0.0.1:55432, baza gadgetbox_dev, migracje, dane demo, test T-INT05-01
.\Uruchom-GadgetBox.ps1 -Action Report   # próbny raport GB-06
.\Uruchom-GadgetBox.ps1 -Action Check    # ponowny test T-INT05-01
.\Uruchom-GadgetBox.ps1 -Action Sql      # konsola psql (\q zamyka)
.\Uruchom-GadgetBox.ps1 -Action Stop     # zatrzymanie instancji projektu
```

Jeśli folder `bin` PostgreSQL jest w innym miejscu, podaj go w `-PostgresBin`. Katalog danych i `pgpass.conf` są w `%LOCALAPPDATA%\GadgetBox\PostgreSQL17`, poza repozytorium. Kolejne uruchomienie `Start` zachowuje dane.

Komunikat `pg_ctl: inny serwer może być uruchomiony` po nieczystym zamknięciu komputera jest niegroźny: serwer i tak startuje.

## Układ katalogu

| Katalog | Zawartość |
| --- | --- |
| `migrations/` | zmiany schematu, wykonywane w kolejności nazw, idempotentne |
| `demo/` | syntetyczne dane demonstracyjne |
| `checks/` | testy i próbne raporty |

Skrypt `Uruchom-GadgetBox.ps1` musi być zapisany w UTF-8 z BOM, inaczej Windows PowerShell 5.1 źle odczyta polskie znaki.

## Model startowy (z GB-06)

| Obiekt | Co reprezentuje jeden wiersz |
| --- | --- |
| `core.sales_order` | jedno zamówienie w danym kanale |
| `core.sales_order_line` | jedna pozycja zamówienia z ilością i wartością netto |
| `core.rma_case` | jedna sprawa: odstąpienie albo reklamacja |
| `core.rma_case_line` | jedna pozycja sprawy powiązana z pozycją zamówienia |
| `mart.v_sales_line` | jedna opłacona, nieanulowana pozycja sprzedaży |
| `mart.v_rma_line` | jedna pozycja sprawy z datą sprzedaży i datami obsługi |

Model startowy liczy datę sprzedaży od złożenia zamówienia. Zmienimy to na dzień pierwszego potwierdzenia płatności w GB-08 (ADR-003). Pełny model powstaje w GB-09, a role i strefy w GB-13.
