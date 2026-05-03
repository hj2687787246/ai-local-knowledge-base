# 当前文件作用：串联 AI-KB 每日维护 CLI，供 Windows 计划任务调用。

[CmdletBinding()]
param(
    [string]$Config = "configs/default.yaml",
    [string]$KnowledgeRoot = "D:\Develop\Knowledge\AI-KB",
    [string]$Topic = "",
    [string[]]$Topics = @(),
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

function Get-DefaultCollectionTopics {
    return @(
        "ai application architecture",
        "llm api structured output streaming",
        "rag evaluation hybrid retrieval rerank",
        "agent tool calling workflow memory",
        "mcp server resources tools",
        "langchain langgraph production",
        "ai app observability evaluation langsmith",
        "ai app deployment cost latency",
        "prompt injection ai security",
        "ai chat frontend sse websocket"
    )
}

function Get-CollectionTopicsFromConfig {
    param(
        [string]$ConfigPath
    )

    if (-not (Test-Path -LiteralPath $ConfigPath)) {
        return @()
    }

    $configLines = Get-Content -LiteralPath $ConfigPath -Encoding UTF8
    for ($index = 0; $index -lt $configLines.Count; $index++) {
        $line = $configLines[$index]
        if ($line -notmatch '^\s*collection_topics\s*:\s*(.*)$') {
            continue
        }

        $inlineValue = $Matches[1].Trim()
        if (-not [string]::IsNullOrWhiteSpace($inlineValue)) {
            return @(
                $inlineValue.Split(",") |
                    ForEach-Object { $_.Trim().Trim('"').Trim("'") } |
                    Where-Object { -not [string]::IsNullOrWhiteSpace($_) }
            )
        }

        $items = @()
        for ($nestedIndex = $index + 1; $nestedIndex -lt $configLines.Count; $nestedIndex++) {
            $nestedLine = $configLines[$nestedIndex]
            if ($nestedLine -match '^\S') {
                break
            }
            if ($nestedLine -match '^\s*-\s*(.+)$') {
                $items += $Matches[1].Trim().Trim('"').Trim("'")
            }
        }
        return @($items | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    }

    return @()
}

function Resolve-CollectionTopics {
    if ($Topics.Count -gt 0) {
        return @($Topics | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    }
    if (-not [string]::IsNullOrWhiteSpace($Topic)) {
        return @($Topic)
    }

    $configuredTopics = Get-CollectionTopicsFromConfig -ConfigPath $Config
    if ($configuredTopics.Count -gt 0) {
        return @($configuredTopics)
    }

    return Get-DefaultCollectionTopics
}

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
$topicRuns = @()
$ActiveTopics = @(Resolve-CollectionTopics)
$cards = @{}
$freshnessAudit = @{}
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

function Write-DigestSourcesJson {
    param(
        [string]$KnowledgeRootPath,
        [string]$DateValue,
        [object[]]$Items,
        [object[]]$FailedSourceItems,
        [object[]]$TopicRunItems,
        [object[]]$CardPathItems
    )

    $digestDir = Join-Path $KnowledgeRootPath "daily\ai-app-development"
    New-Item -ItemType Directory -Force -Path $digestDir | Out-Null
    $sourcesPath = Join-Path $digestDir "sources-$DateValue.json"
    $dailyPath = Join-Path $digestDir "$DateValue.md"

    $payload = @{
        topic = "AI 应用开发"
        date = $DateValue
        items = @($Items)
        failed_sources = @($FailedSourceItems)
        topic_runs = @($TopicRunItems)
        card_paths = @($CardPathItems)
    }
    $payload | ConvertTo-Json -Depth 100 | Set-Content -LiteralPath $sourcesPath -Encoding UTF8

    $lines = @(
        "# AI 应用开发技术日报总览 $DateValue",
        "",
        "## 覆盖主题",
        ""
    )
    foreach ($run in $TopicRunItems) {
        $lines += "- $($run.topic)：$($run.paths.sources_path)"
    }
    $lines += @(
        "",
        "## 说明",
        "",
        "- 本文件是多主题邮件摘要入口，具体主题日报和候选卡片见各 topic 目录。",
        "- 自动沉淀的卡片状态为 candidate，不等同于已审核长期知识。"
    )
    $lines | Set-Content -LiteralPath $dailyPath -Encoding UTF8

    return @{
        sources_path = $sourcesPath
        daily_path = $dailyPath
    }
}

try {
    $allItems = @()
    $allCardPaths = @()
    foreach ($CurrentTopic in $ActiveTopics) {
        $topicPaths = @{}
        $daily = Invoke-AiKbJsonCommand -Name "daily build: $CurrentTopic" -Arguments @(
            "-m", "ai_local_knowledge_base.cli",
            "daily", "build",
            "--config", $Config,
            "--knowledge-root", $KnowledgeRoot,
            "--topic", $CurrentTopic,
            "--date", $Date
        )
        if ($daily) {
            $topicPaths.daily_path = $daily.daily_path
            $topicPaths.sources_path = $daily.sources_path
            $failedSources += @($daily.failed_sources)
            $sourcePayload = Get-Content -LiteralPath $topicPaths.sources_path -Raw -Encoding UTF8 | ConvertFrom-Json -Depth 100
            foreach ($item in @($sourcePayload.items)) {
                $item | Add-Member -NotePropertyName topic -NotePropertyValue $CurrentTopic -Force
                $allItems += $item
            }
        }

        $topicPromotion = Invoke-AiKbJsonCommand -Name "promote daily-to-cards: $CurrentTopic" -Arguments @(
            "-m", "ai_local_knowledge_base.cli",
            "promote", "daily-to-cards",
            "--knowledge-root", $KnowledgeRoot,
            "--sources-path", $topicPaths.sources_path,
            "--topic", $CurrentTopic,
            "--confirmed"
        )
        if ($topicPromotion -and $topicPromotion.cards) {
            $topicPaths.card_paths = @($topicPromotion.cards)
            $allCardPaths += @($topicPromotion.cards)
        }

        $topicRuns += @{
            topic = $CurrentTopic
            paths = $topicPaths
            promotion = $topicPromotion
            failed_sources = @($daily.failed_sources)
        }
    }
    $paths.topic_runs = $topicRuns
    $digest = Write-DigestSourcesJson `
        -KnowledgeRootPath $KnowledgeRoot `
        -DateValue $Date `
        -Items $allItems `
        -FailedSourceItems $failedSources `
        -TopicRunItems $topicRuns `
        -CardPathItems $allCardPaths
    $paths.digest_sources_path = $digest.sources_path
    $paths.digest_daily_path = $digest.daily_path

    $notifyArgs = @(
        "-m", "ai_local_knowledge_base.cli",
        "notify", "daily-email",
        "--config", $Config,
        "--sources-path", $digest.sources_path
    )
    if ($EmailDryRun) {
        $notifyArgs += "--dry-run"
    }
    $email = Invoke-AiKbJsonCommand -Name "notify daily-email" -Arguments $notifyArgs -ContinueOnFailure

    if ($topicRuns.Count -eq 1) {
        $paths.daily_path = $topicRuns[0].paths.daily_path
        $paths.sources_path = $topicRuns[0].paths.sources_path
        $paths.card_paths = $topicRuns[0].paths.card_paths
        $promotion = $topicRuns[0].promotion
    }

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

    $freshnessAudit = Invoke-AiKbJsonCommand -Name "ops freshness-audit" -Arguments @(
        "-m", "ai_local_knowledge_base.cli",
        "ops", "freshness-audit",
        "--config", $Config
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
        topic = ($ActiveTopics -join ", ")
        topics = $ActiveTopics
        topic_runs = $topicRuns
        started_at = $startedAt
        finished_at = $finishedAt
        steps = $steps
        paths = $paths
        failed_sources = $failedSources
        email = $email
        index = $index
        promotion = $promotion
        cards = $cards
        freshness_audit = $freshnessAudit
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
