# ADR-006: Pseudonimizacja — dane osobowe tylko w staging, z ograniczonym dostępem

| Pole | Wartość |
| --- | --- |
| Karta | GB-08 (decyzja), GB-13 (role), GB-33 (odbiór) |
| Status | Przyjęta |
| Data | 8.12.2026 |
| Autor / recenzent | C / B |
| Aktualizacja | 8.12.2026, etap 3 projektu bazy: identyfikatory klienta w kanale jako skrót |
| Podstawa | NFR-04 (katalog), NFR-OBS-01 (INT-05), GB-33 |

## Kontekst

Źródła sklepu i RMA zawierają imię, nazwisko, e-mail, telefon, adres i opis zgłoszenia, który często zawiera dane klienta. Raport, podpowiedzi i eksport nie mogą pokazać żadnej z tych wartości; lokalizacja najwyżej do miasta lub kodu pocztowego. Dane są syntetyczne, ale testujemy tak, jakby były prawdziwe.

## Opcje

| Opcja | Ocena |
| --- | --- |
| Ukrywanie kolumn dopiero w raporcie BI | Dane osobowe dalej są w mart; eksport lub nowa miara mogą je ujawnić |
| Nieładowanie danych osobowych w ogóle | Najbezpieczniej, ale nie da się sprawdzić łączenia klienta gościa ani testu NFR-OBS-01 |
| **Dane osobowe tylko w staging, w core i mart wyłącznie identyfikator pseudonimizowany** | Raport technicznie nie ma dostępu do danych osobowych |

## Decyzja

- W `staging` dane wchodzą 1:1. Dostęp: `gb_loader` (zapis) i `gb_transform` (odczyt). `gb_reader` nie ma dostępu do staging.
- W `core` i `mart` klient jest identyfikowany kluczem pseudonimizowanym (skrót z solą przechowywaną poza repozytorium). Identyfikator klienta w kanale (konto sklepu, login marketplace, K-04) też przechowujemy w core tylko jako skrót, bo login bywa imieniem albo adresem e-mail. Lokalizacja: miasto i kod pocztowy. Opisu zgłoszenia nie przenosimy.
- Łączenie klienta gościa odbywa się w transformacji staging → core według reguł GB-17 (nie po samym imieniu lub adresie).

## Konsekwencje

- Test GB-33 i NFR-OBS-01: wpisujemy fikcyjne dane osobowe w pola i opis syntetycznej reklamacji i sprawdzamy, że nie ma ich w żadnej tabeli core i mart ani w eksporcie.
- Sól do pseudonimizacji traktujemy jak sekret (`.gitignore`).
