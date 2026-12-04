param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$generator = Join-Path $PSScriptRoot "generar_pdf.py"
& $Python $generator
if ($LASTEXITCODE -ne 0) {
    throw "Falló la generación del PDF. Instala las dependencias con: pip install -r docs/requirements.txt"
}
