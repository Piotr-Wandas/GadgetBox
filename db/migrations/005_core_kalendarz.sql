-- Etap 6 projektu bazy (GB-13): kalendarz z dniami roboczymi i świętami w Polsce (FR-06, FR-21).
-- Kalendarz nie jest źródłem: generuje go ta migracja (kontrakty, etap 5).
-- Zakres: 2024–2027, czyli cała historia (24 miesiące, NFR-08) i rok naprzód.
BEGIN;
SET LOCAL client_min_messages TO warning;

CREATE TABLE IF NOT EXISTS core.calendar_day (
    date_day        date          PRIMARY KEY,
    iso_week        smallint      NOT NULL CHECK (iso_week BETWEEN 1 AND 53),
    month_start     date          NOT NULL,
    year            smallint      NOT NULL,
    is_working_day  boolean       NOT NULL,
    is_holiday      boolean       NOT NULL,
    holiday_name    varchar(200),
    CHECK (is_holiday = (holiday_name IS NOT NULL)),
    CHECK (NOT (is_working_day AND is_holiday))
);

-- Niedziela Wielkanocna według algorytmu Meeusa/Jonesa/Butchera (kalendarz gregoriański).
CREATE OR REPLACE FUNCTION core.easter_sunday(p_year integer)
RETURNS date
LANGUAGE sql
IMMUTABLE
AS $$
    WITH s AS (
        SELECT p_year % 19 AS a, p_year / 100 AS b, p_year % 100 AS c
    ), t AS (
        SELECT a, b, c, b / 4 AS d, b % 4 AS e, (b + 8) / 25 AS f, c / 4 AS i, c % 4 AS k FROM s
    ), u AS (
        SELECT a, b, c, d, e, i, k, (b - f + 1) / 3 AS g FROM t
    ), v AS (
        SELECT a, i, k, e, (19 * a + b - d - g + 15) % 30 AS h FROM u
    ), w AS (
        SELECT a, h, (32 + 2 * e + 2 * i - h - k) % 7 AS l FROM v
    ), x AS (
        SELECT h, l, (a + 11 * h + 22 * l) / 451 AS m FROM w
    )
    SELECT make_date(p_year, (h + l - 7 * m + 114) / 31, ((h + l - 7 * m + 114) % 31) + 1) FROM x
$$;

COMMENT ON FUNCTION core.easter_sunday(integer) IS 'Data Niedzieli Wielkanocnej w podanym roku; podstawa świąt ruchomych';

WITH years AS (
    SELECT y, core.easter_sunday(y) AS easter FROM generate_series(2024, 2027) AS y
), holidays AS (
    SELECT make_date(years.y, md.m, md.d) AS date_day, md.name
    FROM years
    CROSS JOIN (VALUES
        (1, 1, 'Nowy Rok'),
        (1, 6, 'Święto Trzech Króli'),
        (5, 1, 'Święto Pracy'),
        (5, 3, 'Święto Narodowe Trzeciego Maja'),
        (8, 15, 'Wniebowzięcie Najświętszej Maryi Panny'),
        (11, 1, 'Wszystkich Świętych'),
        (11, 11, 'Narodowe Święto Niepodległości'),
        (12, 25, 'Boże Narodzenie (pierwszy dzień)'),
        (12, 26, 'Boże Narodzenie (drugi dzień)')
    ) AS md(m, d, name)
    UNION ALL
    -- Wigilia jest dniem wolnym od pracy od 2025 r.
    SELECT make_date(y, 12, 24), 'Wigilia Bożego Narodzenia' FROM years WHERE y >= 2025
    UNION ALL SELECT easter, 'Wielkanoc' FROM years
    UNION ALL SELECT easter + 1, 'Poniedziałek Wielkanocny' FROM years
    UNION ALL SELECT easter + 49, 'Zesłanie Ducha Świętego' FROM years
    UNION ALL SELECT easter + 60, 'Boże Ciało' FROM years
), days AS (
    SELECT d::date AS date_day FROM generate_series(date '2024-01-01', date '2027-12-31', interval '1 day') AS d
)
INSERT INTO core.calendar_day (date_day, iso_week, month_start, year, is_working_day, is_holiday, holiday_name)
SELECT days.date_day,
       extract(WEEK FROM days.date_day)::smallint,
       date_trunc('month', days.date_day)::date,
       extract(YEAR FROM days.date_day)::smallint,
       extract(ISODOW FROM days.date_day) < 6 AND holidays.date_day IS NULL,
       holidays.date_day IS NOT NULL,
       holidays.name
FROM days
LEFT JOIN holidays USING (date_day)
ON CONFLICT (date_day) DO NOTHING;

COMMENT ON TABLE core.calendar_day IS 'Jeden wiersz to dzień kalendarza 2024–2027 z dniem roboczym i świętem w Polsce (FR-06, FR-21)';
COMMENT ON COLUMN core.calendar_day.is_working_day IS 'Poniedziałek–piątek, który nie jest świętem; podstawa terminowości dostaw (FR-21)';

COMMIT;
