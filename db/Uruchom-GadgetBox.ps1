[CmdletBinding()]
param(
    [ValidateSet('Start', 'Check', 'Report', 'Sql', 'Reset', 'Stop')]
    [string]$Action = 'Start',
    [ValidatePattern('^[a-z_][a-z0-9_]*$')]
    [string]$Database = 'gadgetbox_dev',
    [string]$PostgresBin,
    [string]$DataDirectory = (Join-Path $env:LOCALAPPDATA 'GadgetBox\PostgreSQL17'),
    [ValidateRange(1024, 65535)]
    [int]$Port = 55432
)

$ErrorActionPreference = 'Stop'
$DataDirectory = [IO.Path]::GetFullPath($DataDirectory)
if (-not $PostgresBin) {
    $portableBin = Join-Path $DataDirectory 'runtime\pgsql\bin'
    $PostgresBin = 'C:\Program Files\PostgreSQL\17\bin'
    if (Test-Path -LiteralPath (Join-Path $portableBin 'postgres.exe')) { $PostgresBin = $portableBin }
}
$initdb = Join-Path $PostgresBin 'initdb.exe'
$pgCtl = Join-Path $PostgresBin 'pg_ctl.exe'
$psql = Join-Path $PostgresBin 'psql.exe'
$createdb = Join-Path $PostgresBin 'createdb.exe'
$cluster = Join-Path $DataDirectory 'cluster'
$config = Join-Path $cluster 'PG_VERSION'
$passwordFile = Join-Path $DataDirectory 'pgpass.conf'
$log = Join-Path $DataDirectory 'postgresql.log'
$role = 'gadgetbox_admin'
$database = $Database
$connection = @('-h', '127.0.0.1', '-p', $Port, '-U', $role, '-w')

if ($Action -eq 'Stop') {
    if (Test-Path -LiteralPath $config) {
        & $pgCtl status -D $cluster | Out-Null
        if ($LASTEXITCODE -eq 0) {
            & $pgCtl stop -D $cluster -m fast -w -t 20
            if ($LASTEXITCODE -ne 0) { throw 'Nie udało się zatrzymać PostgreSQL.' }
        } elseif ($LASTEXITCODE -ne 3) {
            throw 'Nie udało się sprawdzić stanu PostgreSQL.'
        }
    }
    return
}

if ($Action -in 'Start', 'Reset' -and -not (Test-Path -LiteralPath $config)) {
    $catalog = Join-Path (Split-Path -Parent $PostgresBin) 'share\postgres.bki'
    if (-not (Test-Path -LiteralPath $catalog)) { throw "Niekompletne pliki PostgreSQL. Brakuje $catalog" }
    New-Item -ItemType Directory -Force -Path $DataDirectory | Out-Null
    $bytes = New-Object byte[] 24
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $random.GetBytes($bytes) } finally { $random.Dispose() }
    $password = [Convert]::ToBase64String($bytes)
    $initSecret = Join-Path $DataDirectory ('init-' + [Guid]::NewGuid().ToString('N') + '.txt')
    try {
        [IO.File]::WriteAllText($initSecret, $password, [Text.Encoding]::ASCII)
        & $initdb -D $cluster -U $role -A scram-sha-256 --encoding=UTF8 --locale=C --pwfile=$initSecret
        if ($LASTEXITCODE -ne 0) { throw 'Inicjalizacja klastra PostgreSQL nie powiodła się.' }
        [IO.File]::WriteAllText($passwordFile, "127.0.0.1:${Port}:*:${role}:$password`r`n", [Text.Encoding]::ASCII)
    } finally {
        Remove-Item -LiteralPath $initSecret -ErrorAction SilentlyContinue
    }
}

if (-not (Test-Path -LiteralPath $config) -or -not (Test-Path -LiteralPath $passwordFile)) {
    throw 'Brak gotowego klastra i pliku logowania. Uruchom skrypt z argumentem -Action Start.'
}

$originalPassfile = $env:PGPASSFILE
$originalEncoding = $env:PGCLIENTENCODING
$env:PGPASSFILE = $passwordFile
$env:PGCLIENTENCODING = 'UTF8'
try {
    & $pgCtl status -D $cluster | Out-Null
    $status = $LASTEXITCODE
    if ($status -eq 3 -and $Action -in 'Start', 'Reset') {
        & $pgCtl start -D $cluster -l $log -o "-h 127.0.0.1 -p $Port" -w -t 25
        if ($LASTEXITCODE -ne 0) { throw "Start PostgreSQL nie powiódł się. Sprawdź $log" }
    } elseif ($status -ne 0) {
        throw 'Klaster projektu nie jest uruchomiony. Użyj -Action Start.'
    }

    $activeDirectory = & $psql @connection -X -qAt -v ON_ERROR_STOP=1 -d postgres -c 'SHOW data_directory'
    if ($LASTEXITCODE -ne 0) { throw 'Połączenie nie działa. Użyj portu podanego przy pierwszym uruchomieniu.' }
    if ([IO.Path]::GetFullPath($activeDirectory) -ne $cluster) { throw 'Port wskazuje inną instancję PostgreSQL.' }

    if ($Action -eq 'Sql') {
        & $psql @connection -X -d $database
        if ($LASTEXITCODE -ne 0) { throw 'Konsola SQL zakończyła się błędem.' }
        return
    }

    if ($Action -eq 'Reset') {
        # Usuwa tylko bazę wskazaną parametrem -Database; klaster, role i plik logowania zostają.
        & $psql @connection -X -q -v ON_ERROR_STOP=1 -d postgres -c "DROP DATABASE IF EXISTS $database WITH (FORCE)"
        if ($LASTEXITCODE -ne 0) { throw "Nie udało się usunąć bazy $database." }
        Write-Information -InformationAction Continue -MessageData "Baza $database usunięta. Tworzę ją od nowa."
    }

    if ($Action -in 'Start', 'Reset') {
        $exists = & $psql @connection -X -qAt -v ON_ERROR_STOP=1 -d postgres -c "SELECT 1 FROM pg_database WHERE datname = '$database'"
        if ($LASTEXITCODE -ne 0) { throw 'Nie udało się sprawdzić, czy baza już istnieje.' }
        if ($exists -ne '1') {
            & $createdb @connection --maintenance-db=postgres $database
            if ($LASTEXITCODE -ne 0) { throw 'Nie udało się utworzyć bazy projektu.' }
        }
        # Baza z modelu startowego albo sprzed poprawki lejka produktu (units_ordered) ma inne tabele o tych samych
        # nazwach, a migracje IF NOT EXISTS by ich nie poprawiły.
        $oldModel = & $psql @connection -X -qAt -v ON_ERROR_STOP=1 -d $database -c "SELECT 1 WHERE EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'core' AND tablename = 'product_variant') OR EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'mart' AND column_name = 'units_ordered')"
        if ($LASTEXITCODE -ne 0) { throw 'Nie udało się sprawdzić wersji modelu w bazie.' }
        if ($oldModel -eq '1') {
            throw "Baza $database ma starszą wersję modelu. Uruchom skrypt z -Action Reset: usunie bazę $database i utworzy ją od nowa z danymi demo."
        }
        foreach ($file in Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'migrations') -Filter '*.sql' | Sort-Object Name) {
            & $psql @connection -X -q -v ON_ERROR_STOP=1 -d $database -f $file.FullName
            if ($LASTEXITCODE -ne 0) { throw "Błąd przy wykonywaniu $($file.Name)" }
        }
        # Pliki demo nie mają własnej transakcji: każdy wykonujemy w jednej (-1), więc błąd nie zostawi połowy danych.
        foreach ($file in Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'demo') -Filter '*.sql' | Sort-Object Name) {
            & $psql @connection -X -q -1 -v ON_ERROR_STOP=1 -d $database -f $file.FullName
            if ($LASTEXITCODE -ne 0) { throw "Błąd przy wykonywaniu $($file.Name)" }
        }
    }

    if ($Action -eq 'Report') {
        & $psql @connection -X -P pager=off -v ON_ERROR_STOP=1 -d $database -f (Join-Path $PSScriptRoot 'checks\gb06_probny_raport.sql')
        if ($LASTEXITCODE -ne 0) { throw 'Próbny raport GB-06 zakończył się błędem.' }
        return
    }

    # Testy t_*.sql działają w transakcjach zakończonych ROLLBACK, więc nie zmieniają danych.
    # Komunikaty błędów psql idą od razu na ekran; pełny wynik testów pokazuje przełącznik -Verbose.
    $tests = @(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'checks') -Filter 't_*.sql' | Sort-Object Name)
    foreach ($test in $tests) {
        $output = & $psql @connection -X -q -P pager=off -v ON_ERROR_STOP=1 -d $database -f $test.FullName
        $failed = $LASTEXITCODE -ne 0
        if ($failed -or $VerbosePreference -eq 'Continue') { $output | ForEach-Object { Write-Information -InformationAction Continue -MessageData $_ } }
        if ($failed) { throw "Test $($test.BaseName) zakończył się błędem." }
        Write-Information -InformationAction Continue -MessageData "$($test.BaseName) OK"
    }
    Write-Information -InformationAction Continue -MessageData "Testy OK ($($tests.Count)). Baza $database na 127.0.0.1:$Port. Użytkownik $role."
} finally {
    $env:PGPASSFILE = $originalPassfile
    $env:PGCLIENTENCODING = $originalEncoding
}
