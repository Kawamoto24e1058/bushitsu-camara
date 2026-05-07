<#
.SYNOPSIS
  部室監視システムを Windows 起動時に自動起動するタスクを登録する。
  PowerShell を「管理者として実行」で使用すること。

.USAGE
  PowerShell（管理者）で:
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    .\deploy\setup_windows_autostart.ps1
#>

# ─── 設定 ───────────────────────────────────────────
$TaskName    = "部室監視システム"
$ProjectRoot = Split-Path -Parent $PSScriptRoot   # このスクリプトの1つ上 = プロジェクトルート
$StartScript = Join-Path $ProjectRoot "start.bat"
# ─────────────────────────────────────────────────────

Write-Host "================================================" -ForegroundColor Cyan
Write-Host " 部室監視システム 自動起動登録" -ForegroundColor Cyan
Write-Host "================================================`n" -ForegroundColor Cyan

# 既存タスクがあれば削除
$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "[削除] 既存タスクを削除しました" -ForegroundColor Yellow
}

# アクション: start.bat を実行
$action = New-ScheduledTaskAction `
    -Execute  "cmd.exe" `
    -Argument "/c `"$StartScript`"" `
    -WorkingDirectory $ProjectRoot

# トリガー: ログオン時（ユーザーがログインしたら起動）
$trigger = New-ScheduledTaskTrigger -AtLogOn

# 設定: 最高権限、バッテリー駆動でも実行
$settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit    (New-TimeSpan -Hours 0) `
    -RestartCount          3 `
    -RestartInterval       (New-TimeSpan -Minutes 1) `
    -StopIfGoingOnBatteries $false `
    -DisallowStartIfOnBatteries $false

# プリンシパル: 現在のユーザーで最高権限
$principal = New-ScheduledTaskPrincipal `
    -UserId    "$env:USERDOMAIN\$env:USERNAME" `
    -RunLevel  Highest `
    -LogonType Interactive

# タスク登録
Register-ScheduledTask `
    -TaskName  $TaskName `
    -Action    $action `
    -Trigger   $trigger `
    -Settings  $settings `
    -Principal $principal `
    -Description "部室入退室監視システムをログオン時に自動起動する"

Write-Host "`n[完了] タスクスケジューラに登録しました" -ForegroundColor Green
Write-Host "  タスク名 : $TaskName"
Write-Host "  起動条件 : $env:USERNAME がログオンしたとき"
Write-Host "  スクリプト: $StartScript"
Write-Host "`n今すぐテスト起動:"
Write-Host "  Start-ScheduledTask -TaskName '$TaskName'" -ForegroundColor Cyan

# 登録確認
Write-Host "`n─── 登録済みタスク確認 ───"
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State | Format-Table
