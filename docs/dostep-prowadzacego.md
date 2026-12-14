# Dostęp prowadzącego do bazy i raportu (GB-06)

Baza działa lokalnie (ADR-001), więc prowadzący nie łączy się z komputerem zespołu przez sieć. Proponujemy dwa sposoby, które się uzupełniają.

## 1. Uruchomienie u siebie z repozytorium

Wymagania środowiska:

| Element | Wymaganie |
| --- | --- |
| System | Windows 10 lub 11, PowerShell 5.1 |
| PostgreSQL | 17.x (sprawdzono na 17.11), pełna instalacja z `initdb`, `pg_ctl` i `psql` |
| Git | dowolna aktualna wersja |
| Wolny port | 55432 (można zmienić parametrem `-Port`) |
| Miejsce na dysku | dane demonstracyjne: kilkadziesiąt MB; pełny wolumen podamy po GB-10 i GB-11 |
| Uprawnienia | zwykły użytkownik; administrator potrzebny tylko do instalacji PostgreSQL |

Kroki:

```powershell
git clone https://github.com/projektWSZIB/GadgetBox
cd GadgetBox\db
.\Uruchom-GadgetBox.ps1 -Action Start    # tworzy instancję, bazę, model i dane demo, uruchamia test T-INT05-01
.\Uruchom-GadgetBox.ps1 -Action Report   # próbny raport GB-06 z bazy
.\Uruchom-GadgetBox.ps1 -Action Stop     # zatrzymuje instancję projektu
```

Jeśli PostgreSQL jest zainstalowany w innym miejscu, wskaż folder `bin` parametrem `-PostgresBin`. Hasło administratora skrypt generuje sam i zapisuje w `pgpass.conf` w katalogu danych, poza repozytorium.

## 2. Pokaz na Sprint Review

Na Review uruchamiamy ten sam skrypt na komputerze zespołu, pokazujemy rekordy źródłowe, wynik `-Action Report` i porównanie z ręcznym obliczeniem. Od GB-15 w tym samym miejscu pokazujemy raport w narzędziu BI.

## Publikacja raportu

Do decyzji na Review (propozycja w ADR-001): plik projektu raportu w repozytorium i eksport raportu do PDF dołączony do karty. Publikacja w usłudze online tylko wtedy, gdy uczelnia zapewnia licencję.

## Potwierdzenie prowadzącego

Potwierdzenie sposobu dostępu, publikacji i wymagań środowiska zapisujemy w komentarzu na karcie GB-06 w Trello (data, sposób, uwagi).
