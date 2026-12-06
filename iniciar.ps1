# Inicia a Professora de Russo: Ollama, Neo4j e o app.
# Uso: clique duas vezes em "Babuxca.bat" (o caderno com a conversa, numa janela própria)
#      ou em "Iniciar Professora.bat" (o app antigo, no navegador). Ou rode este script no PowerShell.
param([switch]$Babuxca)
$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
$cfg = @{}
Get-Content "$raiz\.env" | ForEach-Object { if ($_ -match '^\s*([A-Z0-9_]+)=(.*)$') { $cfg[$matches[1]] = $matches[2].Trim() } }
$py = "$env:USERPROFILE\.professora-russo\venv\Scripts\python.exe"

function Test-Porta([int]$porta) {
    try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', $porta); $c.Close(); return $true } catch { return $false }
}

# 1. Ollama (normalmente já inicia com o Windows)
if (-not (Test-Porta 11434)) {
    Write-Host "Iniciando o Ollama..."
    Start-Process "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" -ArgumentList 'serve' -WindowStyle Hidden
    for ($i = 0; $i -lt 30 -and -not (Test-Porta 11434); $i++) { Start-Sleep -Seconds 1 }
}

# 2. Neo4j (abre numa janela minimizada; fechar essa janela desliga o banco)
if (-not (Test-Porta 7687)) {
    Write-Host "Iniciando o Neo4j..."
    $env:JAVA_HOME = $cfg['NEO4J_JAVA_HOME']
    Start-Process "$($cfg['NEO4J_HOME'])\bin\neo4j.bat" -ArgumentList 'console' -WindowStyle Minimized -WorkingDirectory $cfg['NEO4J_HOME']
    for ($i = 0; $i -lt 90 -and -not (Test-Porta 7687); $i++) { Start-Sleep -Seconds 1 }
    if (-not (Test-Porta 7687)) { throw "O Neo4j não respondeu em 90 s. Veja a janela minimizada do Neo4j." }
}

# 3a. Babuxca: o servidor do caderno e uma janela do Edge sem barra de endereço (parece um aplicativo)
if ($Babuxca) {
    $porta = if ($cfg['BABUXCA_PORTA']) { [int]$cfg['BABUXCA_PORTA'] } else { 8600 }
    $abrir = {
        param($url)
        $edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
                  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
        if ($edge) { Start-Process $edge -ArgumentList "--app=$url" } else { Start-Process $url }
    }
    if (Test-Porta $porta) {
        # já estava aberta (outra janela preta): só abre mais uma janela do caderno
        & $abrir "http://localhost:$porta"
        Write-Host "A Babuxca já estava rodando: abri a janela dela de novo."
        exit 0
    }
    Start-Job -ArgumentList $porta, $abrir.ToString() -ScriptBlock {
        param($porta, $abrir)
        for ($i = 0; $i -lt 60; $i++) {
            try {
                $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', $porta); $c.Close()
                & ([scriptblock]::Create($abrir)) "http://localhost:$porta"
                break
            } catch { Start-Sleep -Seconds 1 }
        }
    } | Out-Null
    Write-Host "Babuxca rodando em http://localhost:$porta  (deixe esta janela aberta; fechar ela desliga a Babuxca)"
    Set-Location $raiz
    & $py -X utf8 -m babuxca.servidor --porta $porta
    exit
}

# 3b. App antigo (Streamlit): abre o navegador assim que ele estiver pronto
Start-Job -ScriptBlock {
    for ($i = 0; $i -lt 60; $i++) {
        try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', 8501); $c.Close(); Start-Process 'http://localhost:8501'; break }
        catch { Start-Sleep -Seconds 1 }
    }
} | Out-Null
Write-Host "Professora rodando em http://localhost:8501  (feche esta janela para desligar o app)"
Set-Location $raiz
& $py -m streamlit run "$raiz\app.py"
