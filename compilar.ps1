$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $archives = Join-Path $PSScriptRoot 'build/archives'
    New-Item -ItemType Directory -Force $archives | Out-Null
    $versions = @(
        @{ Name='pokefirered'; Commit='ce6406d8c2eaf46d543c8a2606de0c3cb1951982'; SHA256='D579FAB947760498E9EC1288DF76BC051ED415702ACC11ECDFCC4A391080A218' },
        @{ Name='agbcc'; Commit='da598c1d918402c42c0c0d7128ba14567f3175e9'; SHA256='F69AE187A6133B1D353A01A86C1DA92A9E38DF06C6D3E08E2AE360EA051C1B60' }
    )
    foreach ($v in $versions) {
        $file = Join-Path $archives ($v.Name + '.tar.gz')
        if (!(Test-Path -LiteralPath $file) -or (Get-FileHash $file).Hash -ne $v.SHA256) {
            $url = 'https://codeload.github.com/pret/{0}/tar.gz/{1}' -f $v.Name,$v.Commit
            Invoke-WebRequest -Uri $url -OutFile "$file.part"
            if ((Get-FileHash "$file.part").Hash -ne $v.SHA256) { throw "Hash divergente: $($v.Name)" }
            Move-Item -Force -LiteralPath "$file.part" -Destination $file
        }
    }
    docker build --output 'type=local,dest=build/jogo' .
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao compilar no Docker.' }
} finally {
    Pop-Location
}

