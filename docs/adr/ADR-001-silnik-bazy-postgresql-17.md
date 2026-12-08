# ADR-001: Silnik bazy — PostgreSQL 17 uruchamiany lokalnie

| Pole | Wartość |
| --- | --- |
| Karta | GB-06 · Wybór technologii i próba dostępu prowadzącego |
| Status | Przyjęta dla bazy; narzędzie BI — propozycja na Sprint Review |
| Data | 8.12.2026 |
| Autor | C (Michał Piszczek), recenzent: B (Michał Gorgoń) |
| Powiązania | NFR-05 i DEL-04 z karty GB-06; katalog NFR: NFR-01, NFR-03, NFR-04, NFR-06, NFR-07 |

## Kontekst

Potrzebujemy bazy, w której trzy źródła (relacyjne, JSON i CSV) przejdą przez strefy staging, core i mart do raportu. Wymagania, które przesądzają o wyborze:

- co najmniej 24 miesiące danych, 100 000 zamówień i 1 mln zdarzeń WWW (GB-10, GB-11), raport poniżej 5 s po zmianie filtra (NFR-01);
- osobne role z różnymi uprawnieniami do stref, bo dane osobowe nie mogą wyjść poza staging (GB-13, NFR-04);
- odtworzenie środowiska przez inną osobę w mniej niż 2 godziny (NFR-07), także u prowadzącego;
- cały kod SQL i skrypty jako tekst w Git (NFR-06);
- zero kosztów licencji; zespół pracuje na Windows.

## Rozważane opcje

| Opcja | Plusy | Minusy |
| --- | --- | --- |
| **PostgreSQL 17 lokalnie** | Pełny SQL, schematy, role i uprawnienia, widoki, partycjonowanie; działa na Windows bez Dockera; skrypt startowy już działa | Każdy uruchamia własną instancję; dostęp prowadzącego przez repozytorium, nie przez sieć |
| PostgreSQL w chmurze (darmowy plan) | Jeden wspólny adres dla zespołu i prowadzącego | Wymaga konta i karty lub kredytów; darmowe plany mają limity miejsca i usypiają bazę; dane wychodzą poza komputer; trudniej pokazać odtworzenie od zera |
| SQL Server Express | Darmowy, dobrze współpracuje z Power BI | Limit rozmiaru bazy (10 GB) i zasobów; brak harmonogramu zadań; mniej przenośny SQL |
| DuckDB | Bardzo szybki do analiz, jeden plik, licencja MIT | Brak użytkowników i uprawnień, więc nie spełnia GB-13 i NFR-04; to baza osadzona, a nie serwer dla kilku narzędzi |

## Decyzja

Wybieramy **PostgreSQL 17** uruchamiany lokalnie skryptem `db/Uruchom-GadgetBox.ps1` z parametrami:

| Parametr | Wartość |
| --- | --- |
| Host / port | 127.0.0.1 / 55432 (osobna instancja, nie koliduje z domyślnym 5432) |
| Baza | gadgetbox_dev |
| Administrator | gadgetbox_admin, scram-sha-256, hasło losowe w `pgpass.conf` poza repozytorium |
| Katalog danych | `%LOCALAPPDATA%\GadgetBox\PostgreSQL17` |
| Binaria | `C:\Program Files\PostgreSQL\17\bin` lub `<katalog danych>\runtime\pgsql\bin` |
| Kodowanie | UTF8, locale C |
| Strefa dat biznesowych | Europe/Warsaw |
| Wersja sprawdzona | PostgreSQL 17.11 |

## Konsekwencje

- Każda osoba ma własną kopię bazy. Wspólne są skrypty i dane z generatorów, więc wynik da się odtworzyć u każdego.
- Zmiany schematu dodajemy jako kolejne pliki w `db/migrations/`. Skrypt wykonuje je w kolejności nazw i jest idempotentny.
- Port 55432 i osobny katalog danych pozwalają mieć na tym samym komputerze inną instalację PostgreSQL.
- Prowadzący nie łączy się z naszą bazą przez sieć. Dostaje repozytorium i instrukcję albo ogląda demo na Review (sekcja „Dostęp prowadzącego”).
- Przy pełnym wolumenie sprawdzimy wydajność (GB-34). Jeśli raport nie zmieści się w 5 s, najpierw dodamy indeksy i tabele zagregowane w mart, a dopiero potem rozważymy inną technologię.

## Koszty i licencje

| Element | Licencja | Koszt dla zespołu |
| --- | --- | --- |
| PostgreSQL 17 | PostgreSQL License (otwarta, liberalna) | 0 zł |
| psql, pg_ctl, initdb (w pakiecie PostgreSQL) | jw. | 0 zł |
| Windows PowerShell 5.1 | część Windows | 0 zł |
| Dane | syntetyczne, wygenerowane przez zespół | 0 zł, brak danych osobowych |

## Narzędzie BI — propozycja do decyzji na Sprint Review

W repozytorium i na Confluence nie ma jeszcze wybranego narzędzia BI. Poniżej rekomendacja C; decyzję podejmuje zespół z PO.

| Opcja | Licencja i koszt | Model jako tekst w Git (NFR-06) | Uwagi |
| --- | --- | --- | --- |
| **Power BI Desktop** | Bezpłatny program na Windows; udostępnianie w usłudze Power BI wymaga licencji Pro lub licencji uczelni | Tak, w formacie projektu (PBIP), który zapisuje model i raport jako pliki tekstowe | Wbudowane połączenie z PostgreSQL; zespół pracuje na Windows |
| Metabase (wersja open source) | AGPL, 0 zł; uruchamiany jako aplikacja Java lub kontener | Nie w wersji bezpłatnej (pytania i pulpity zapisuje we własnej bazie) | Prosty w obsłudze, działa w przeglądarce |
| Apache Superset | Apache 2.0, 0 zł | Częściowo (eksport pulpitów do YAML) | Wymaga Dockera; najwięcej pracy przy instalacji |

**Rekomendacja:** Power BI Desktop z zapisem w formacie PBIP. Spełnia wymóg modelu tekstowego w Git, nie wymaga dodatkowego serwera i działa na komputerach zespołu. Prowadzący dostaje plik projektu w repozytorium i eksport raportu do PDF; publikacja w usłudze Power BI tylko wtedy, gdy uczelnia daje licencję.

## Dostęp prowadzącego

Opis sposobu dostępu: `docs/dostep-prowadzacego.md`. Potwierdzenie prowadzącego zapisujemy na karcie GB-06 w Trello.
