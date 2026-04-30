# 当前文件作用：串联 CLI 生成或发送每日邮件摘要，便于单独调试通知链路。

[CmdletBinding()]
param(
    [string]$Config = "configs/default.yaml",
    [Parameter(Mandatory = $true)]
    [string]$SourcesPath,
    [string]$PreviewPath = "",
    [string]$Python = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONPATH = "src"
$env:PYTHONIOENCODING = "utf-8"

$argsList = @(
    "-m", "ai_local_knowledge_base.cli",
    "notify", "daily-email",
    "--config", $Config,
    "--sources-path", $SourcesPath
)

if ($DryRun) {
    $argsList += "--dry-run"
}

if (-not [string]::IsNullOrWhiteSpace($PreviewPath)) {
    $argsList += @("--preview-path", $PreviewPath)
}

& $Python @argsList
exit $LASTEXITCODE
