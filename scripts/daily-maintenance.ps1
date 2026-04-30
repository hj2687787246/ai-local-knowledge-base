# 当前文件作用：串联 AI-KB 每日维护 CLI，供 Windows 计划任务调用。

[CmdletBinding()]
param(
    [string]$Config = "configs/default.yaml",
    [string]$KnowledgeRoot = "D:\Develop\Knowledge\AI-KB",
    [string]$Topic = "agent rag",
    [string]$Date = (Get-Date -Format "yyyy-MM-dd"),
    [string]$Python = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe",
    [switch]$EmailDryRun,
    [string]$EvalPath = "eval/questions/kb-eval-seed.yaml",
    [string]$ReportPath = ""
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepoRoot

function Import-EnvFromScopes {
    param(
        [string[]]$Names
    )

    foreach ($Name in $Names) {
        if (-not [string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($Name, "Process"))) {
            continue
        }

        $value = [Environment]::GetEnvironmentVariable($Name, "User")
        if ([string]::IsNullOrWhiteSpace($value)) {
            $value = [Environment]::GetEnvironmentVariable($Name, "Machine")
        }
        if (-not [string]::IsNullOrWhiteSpace($value)) {
            # 只把已有系统环境变量注入当前进程，避免计划任务拿不到新设置的凭据名。
            [Environment]::SetEnvironmentVariable($Name, $value, "Process")
        }
    }
}

Import-EnvFromScopes -Names @("AI_KB_SMTP_PASSWORD", "DASHSCOPE_API_KEY")

if ([string]::IsNullOrWhiteSpace($ReportPath)) {
    $ReportPath = Join-Path $KnowledgeRoot "eval\reports\latest.json"
}

$env:PYTHONPATH = "src"
$env:PYTHONIOENCODING = "utf-8"
$startedAt = (Get-Date).ToString("o")
$steps = @()
$paths = @{}
$failedSources = @()
$email = @{}
$index = @{}
$promotion = @{}
$cards = @{}
$eval = @{}
$controlChar = @{}

function Invoke-AiKbJsonCommand {
    param(
        [string]$Name,
        [string[]]$Arguments,
        [switch]$ContinueOnFailure
    )

    $output = & $Python @Arguments 2>&1
    $exitCode = $LASTEXITCODE
    $text = ($output | Out-String).Trim()
    $payload = $null
    if (-not [string]::IsNullOrWhiteSpace($text)) {
        try {
            $payload = $text | ConvertFrom-Json -Depth 100
        }
        catch {
            $payload = @{ raw_output = $text }
        }
    }

    $step = @{
        name = $Name
        exit_code = $exitCode
        status = $(if ($exitCode -eq 0) { "completed" } else { "failed" })
        payload = $payload
    }
    $script:steps += $step

    if (($exitCode -ne 0) -and (-not $ContinueOnFailure)) {
        throw "$Name failed with exit code $exitCode"
    }

    return $payload
}

try {
    $daily = Invoke-AiKbJsonCommand -Name "daily build" -Arguments @(
        "-m", "ai_local_knowledge_base.cli",
        "daily", "build",
        "--config", $Config,
        "--knowledge-root", $KnowledgeRoot,
        "--topic", $Topic,
        "--date", $Date
    )
    if ($daily) {
        $paths.daily_path = $daily.daily_path
        $paths.sources_path = $daily.sources_path
        $failedSources = @($daily.failed_sources)
    }

    $promotion = Invoke-AiKbJsonCommand -Name "promote daily-to-cards" -Arguments @(
        "-m", "ai_local_knowledge_base.cli",
        "promote", "daily-to-cards",
        "--knowledge-root", $KnowledgeRoot,
        "--sources-path", $paths.sources_path,
        "--topic", $Topic,
        "--confirmed"
    )
    if ($promotion -and $promotion.cards) {
        $paths.card_paths = @($promotion.cards)
    }

    $notifyArgs = @(
        "-m", "ai_local_knowledge_base.cli",
        "notify", "daily-email",
        "--config", $Config,
        "--sources-path", $paths.sources_path
    )
    if ($EmailDryRun) {
        $notifyArgs += "--dry-run"
    }
    $email = Invoke-AiKbJsonCommand -Name "notify daily-email" -Arguments $notifyArgs -ContinueOnFailure

    $index = Invoke-AiKbJsonCommand -Name "index rebuild" -Arguments @(
        "-m", "ai_local_knowledge_base.cli",
        "index", "rebuild",
        "--config", $Config
    )

    $cards = Invoke-AiKbJsonCommand -Name "cards validate" -Arguments @(
        "-m", "ai_local_knowledge_base.cli",
        "cards", "validate",
        "--knowledge-root", $KnowledgeRoot
    )

    $eval = Invoke-AiKbJsonCommand -Name "eval run" -Arguments @(
        "-m", "ai_local_knowledge_base.cli",
        "eval", "run",
        "--config", $Config,
        "--eval-path", $EvalPath,
        "--report-path", $ReportPath,
        "--top-k", "5"
    )
    $paths.eval_report_path = $ReportPath

    $controlChar = Invoke-AiKbJsonCommand -Name "scan_control_chars.py" -Arguments @(
        "scripts\scan_control_chars.py",
        "--knowledge-root", $KnowledgeRoot
    ) -ContinueOnFailure

    $status = if (($steps | Where-Object { $_.status -eq "failed" }).Count -eq 0) { "completed" } else { "completed_with_failures" }
}
catch {
    $status = "failed"
    $steps += @{
        name = "daily-maintenance"
        exit_code = 1
        status = "failed"
        payload = @{ error = $_.Exception.Message }
    }
}
finally {
    $finishedAt = (Get-Date).ToString("o")
    $payloadPath = Join-Path ([System.IO.Path]::GetTempPath()) "ai-kb-run-record-$Date.json"
    $recordPayload = @{
        status = $status
        topic = $Topic
        started_at = $startedAt
        finished_at = $finishedAt
        steps = $steps
        paths = $paths
        failed_sources = $failedSources
        email = $email
        index = $index
        promotion = $promotion
        cards = $cards
        eval = $eval
        control_char = $controlChar
    }
    $recordPayload | ConvertTo-Json -Depth 100 | Set-Content -LiteralPath $payloadPath -Encoding UTF8

    & $Python -m ai_local_knowledge_base.cli ops write-run-record `
        --knowledge-root $KnowledgeRoot `
        --date $Date `
        --payload-path $payloadPath
    if ($LASTEXITCODE -ne 0) {
        throw "ops write-run-record failed with exit code $LASTEXITCODE"
    }
}

if ($status -eq "failed") {
    exit 1
}
exit 0
