param(
    [Parameter(Mandatory = $true)][string]$Plan,
    [Parameter(Mandatory = $true)][string]$Label,
    [string]$ExtraArgs = "",
    [switch]$NoReport
)

$ErrorActionPreference = "Stop"

$jdk = (Get-ChildItem "C:\Program Files\Eclipse Adoptium" -Directory |
    Where-Object { $_.Name -like "jdk-21*" } | Select-Object -First 1).FullName
if (-not $jdk) { throw "Temurin JDK 21 not found under C:\Program Files\Eclipse Adoptium" }

$env:JAVA_HOME = $jdk
$env:PATH = "$jdk\bin;D:\tools\apache-jmeter-5.6.3\bin;$env:PATH"
$env:JVM_ARGS = "-Dfile.encoding=UTF-8 -Dsun.jnu.encoding=UTF-8"

$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $planPath = Join-Path "jmeter\plans" $Plan
    if (-not (Test-Path $planPath)) { throw "Plan not found: $planPath" }

    $results = "jmeter\results"
    New-Item -ItemType Directory -Force $results | Out-Null
    $jtl = Join-Path $results "$Label.jtl"
    $log = Join-Path $results "$Label.log"
    $report = Join-Path $results "$Label-report"

    Remove-Item $jtl, $log -ErrorAction SilentlyContinue
    if (Test-Path $report) { Remove-Item $report -Recurse -Force }

    $argList = @("-n", "-t", $planPath, "-l", $jtl, "-j", $log)
    # JDBC driver (J07) lives in testing/jmeter/lib, outside the JMeter install.
    $argList += "-Juser.classpath=$(Join-Path $root 'jmeter\lib')"
    if ($ExtraArgs) { $argList += $ExtraArgs.Split(" ") }
    if (-not $NoReport) { $argList += @("-e", "-o", $report) }

    Write-Host "JMETER $Label -> $Plan"
    & "D:\tools\apache-jmeter-5.6.3\bin\jmeter.bat" @argList
    $code = $LASTEXITCODE
    Write-Host "JMETER $Label exit=$code jtl=$jtl"
    exit $code
}
finally {
    Pop-Location
}
