# Fecha o app (ou a Babuxca) e o Neo4j e tira o modelo da memória da placa de vídeo.
# O Ollama continua aberto em segundo plano, gastando muito pouca RAM.
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { ($_.CommandLine -match 'streamlit' -and $_.CommandLine -match 'app\.py') -or
                   $_.CommandLine -match 'babuxca\.servidor' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Get-CimInstance Win32_Process -Filter "Name='java.exe'" |
    Where-Object { $_.CommandLine -match 'neo4j-community' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
$ollama = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
if (Test-Path $ollama) {
    & $ollama stop qwen3:14b 2>$null
    & $ollama stop bge-m3 2>$null
}
Write-Host "Pronto: app, Babuxca e Neo4j fechados, modelos descarregados."
