$ErrorActionPreference = 'Stop'
$rom = Join-Path $PSScriptRoot 'build/jogo/pallet-agente.gba'
if (!(Test-Path -LiteralPath $rom)) { & "$PSScriptRoot/compilar.ps1" }
$folder = Join-Path $PSScriptRoot 'build/emulador'
$exe = Join-Path $folder 'mGBA-0.10.5-win64/mGBA.exe'
if (!(Test-Path -LiteralPath $exe)) {
    New-Item -ItemType Directory -Force $folder | Out-Null
    $archive = Join-Path $folder 'mgba.7z'
    $url = 'https://github.com/mgba-emu/mgba/releases/download/0.10.5/mGBA-0.10.5-win64.7z'
    Invoke-WebRequest -Uri $url -OutFile $archive
    if ((Get-FileHash $archive).Hash -ne 'B497A57C7D9093834DADC64F33A90F7C411439C21FDB8A0143255A45EA37563A') {
        throw 'Hash do mGBA diferente do esperado.'
    }
    tar -xf $archive -C $folder
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao extrair o mGBA.' }
}
Start-Process -FilePath $exe -ArgumentList ('"' + $rom + '"') -WorkingDirectory $folder -WindowStyle Normal

