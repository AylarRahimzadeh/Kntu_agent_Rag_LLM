# Gate-level SAIF capture + power report for one vector.
#
# Usage (from hardware):
#   powershell -ExecutionPolicy Bypass -File .\synth\run_saif_power.ps1
#   powershell -ExecutionPolicy Bypass -File .\synth\run_saif_power.ps1 -Vector corpus/1_text
#
# Prerequisites:
#   data/synth/p13.0/post_route.dcp
#   data/synth/p13.0/text_frontend_funcsim.v  (synth/export_funcsim.tcl)
#
# Outputs:
#   data/saif/frontend_gl.saif
#   data/synth/p13.0/power_saif_gl.rpt

param(
    [string]$Vector = "corpus/2_text",
    [string]$RunDir = "data/synth/p13.0"
)

$ErrorActionPreference = "Stop"
$bin  = "C:\Xilinx\Vivado\2019.1\bin"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$hw   = Split-Path -Parent $root

Push-Location $hw
try {
    $netlist = Join-Path $RunDir "text_frontend_funcsim.v"
    if (-not (Test-Path $netlist)) {
        throw "missing $netlist; run synth/export_funcsim.tcl first"
    }
    if (-not (Test-Path (Join-Path $RunDir "post_route.dcp"))) {
        throw "missing $RunDir/post_route.dcp"
    }

    Write-Host "== compile gate-level netlist =="
    $compile = & "$bin\xvlog.bat" -sv -d GL $netlist tb/tb_text_frontend.sv 2>&1
    $compileText = ($compile | Out-String)
    Write-Host $compileText.TrimEnd()
    if ($LASTEXITCODE -ne 0) { throw "xvlog failed" }

    Write-Host "== elaborate gate-level snapshot =="
    $elab = & "$bin\xelab.bat" -L unisims_ver -debug typical tb_text_frontend glbl -s sim_frontend_gl 2>&1
    $elabText = ($elab | Out-String)
    Write-Host $elabText.TrimEnd()
    if ($LASTEXITCODE -ne 0) { throw "xelab failed" }

    $base = $Vector.Replace("/", "\")
    Copy-Item "data/vectors/$base.bytes.hex"  "data/vectors/current.bytes.hex"  -Force
    Copy-Item "data/vectors/$base.tokens.hex" "data/vectors/current.tokens.hex" -Force
    Copy-Item "data/vectors/$base.sizes"      "data/vectors/current.sizes"      -Force

    Write-Host "== gate-level simulation + SAIF ($Vector) =="
    $sim = & "$bin\xsim.bat" sim_frontend_gl -tclbatch synth/log_saif_gl.tcl 2>&1
    $simText = ($sim | Out-String)
    Write-Host $simText.TrimEnd()
    if (-not ($simText -match "PASS bytes=")) {
        throw "gate-level simulation did not pass"
    }
    if (-not (Test-Path "data/saif/frontend_gl.saif")) {
        throw "SAIF was not created"
    }
    $saifCopy = "data/saif/frontend_gl_" + ($Vector -replace "/", "_") + ".saif"
    Copy-Item "data/saif/frontend_gl.saif" $saifCopy -Force

    Write-Host "== read SAIF + report power =="
    $pow = & "$bin\vivado.bat" -mode batch -source synth/read_saif_gl_power.tcl -nojournal 2>&1
    $powText = ($pow | Out-String)
    Write-Host $powText.TrimEnd()
    if (-not ($powText -match "Design nets matched")) {
        throw "read_saif did not report a match count"
    }

    Write-Host ""
    Write-Host "== summary =="
    Select-String -Path (Join-Path $RunDir "power_saif_gl.rpt") `
        -Pattern 'Total On-Chip|Dynamic \(W\)|Device Static|Confidence Level|Design Nets Matched' |
        ForEach-Object { Write-Host $_.Line.Trim() }
    Write-Host "SAIF: $saifCopy"
} finally {
    Pop-Location
}
