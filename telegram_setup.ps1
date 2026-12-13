<#
.SYNOPSIS
    一次性設定：讓排程結果推播到你的 Telegram。

.DESCRIPTION
    事前準備（腳本做不了，要你自己來）：
      1. Telegram 搜尋 @BotFather → 傳 /newbot → 照指示取名 → 拿到一串 token
      2. 建立檔案 %USERPROFILE%\Scripts\QueenOfAuctions\telegram.env，內容一行：
             TELEGRAM_BOT_TOKEN=<貼上 token>
      3. 在 Telegram 打開你剛建的 bot，傳任意一句話給它（例如「hi」）

    然後跑本腳本，它會：
      - 驗證 token 有效（不會把 token 印出來或寫進 log）
      - 從 bot 收到的訊息找出你的 chat_id，寫回 telegram.env
      - 送一則測試訊息到你的手機

    🔴 telegram.env 刻意放在 C:\Users\<你>\Scripts\ 底下：
       不在 repo（不會被 commit）、也不在 Google Drive（不會被同步上雲）。
       它也不在任何備份裡——換電腦要照這份說明重建。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File telegram_setup.ps1
#>
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$f = Join-Path $env:USERPROFILE 'Scripts\QueenOfAuctions\telegram.env'

function Fail([string]$m) { Write-Host "❌ $m" -ForegroundColor Red; exit 1 }
function Hide([string]$s) { $s -replace 'bot\d+:[A-Za-z0-9_-]+', 'bot<token>' }

if (-not (Test-Path -LiteralPath $f)) {
  Fail "找不到 $f`n   請先建立這個檔案，內容一行：TELEGRAM_BOT_TOKEN=<BotFather 給的 token>"
}

# 讀設定（保留原有的每一行，之後只改 CHAT_ID）
$lines = [IO.File]::ReadAllLines($f)
$cfg = @{}
foreach ($ln in $lines) {
  if ($ln -match '^\s*([A-Z_]+)\s*=\s*(.*?)\s*$') { $cfg[$Matches[1]] = $Matches[2].Trim('"') }
}
$token = $cfg['TELEGRAM_BOT_TOKEN']
if (-not $token) { Fail "telegram.env 裡沒有 TELEGRAM_BOT_TOKEN=..." }
if ($token -notmatch '^\d+:[A-Za-z0-9_-]+$') { Fail "token 格式不對（應該像 123456789:AAxxxx…），請從 @BotFather 重新複製" }

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$base = "https://api.telegram.org/bot$token"

# 1. 驗 token
try {
  $me = Invoke-RestMethod -Uri "$base/getMe" -TimeoutSec 15
} catch {
  Fail ("token 無效或連不上 Telegram：" + (Hide $_.Exception.Message))
}
Write-Host "✅ token 有效，bot 是 @$($me.result.username)"

# 2. 找 chat_id
try {
  $u = Invoke-RestMethod -Uri "$base/getUpdates" -TimeoutSec 15
} catch {
  Fail ("讀取 bot 收到的訊息失敗：" + (Hide $_.Exception.Message))
}
$chats = @($u.result | ForEach-Object { $_.message.chat } | Where-Object { $_ -and $_.type -eq 'private' })
if ($chats.Count -eq 0) {
  Fail "bot 還沒收到你的訊息。請在 Telegram 打開 @$($me.result.username)，傳任意一句話，再重跑本腳本"
}
$chat = $chats[-1]
$who  = ("{0} {1}" -f $chat.first_name, $chat.last_name).Trim()
Write-Host "✅ 找到對話：$who（chat_id $($chat.id)）"

# 3. 寫回 chat_id（其餘行原封不動；沒有 NOTIFY_SUCCESS 就補上預設 1）
$out = @(); $wrote = $false
foreach ($ln in $lines) {
  if ($ln -match '^\s*TELEGRAM_CHAT_ID\s*=') { $out += "TELEGRAM_CHAT_ID=$($chat.id)"; $wrote = $true }
  else { $out += $ln }
}
if (-not $wrote) { $out += "TELEGRAM_CHAT_ID=$($chat.id)" }
if (-not $cfg.ContainsKey('NOTIFY_SUCCESS')) {
  $out += '# 成功也推一則摘要（兼作心跳：週三、六沒收到＝排程沒跑）。不想收就改成 0'
  $out += 'NOTIFY_SUCCESS=1'
}
[IO.File]::WriteAllLines($f, $out, (New-Object Text.UTF8Encoding $false))
Write-Host "✅ 已寫回 $f"

# 4. 測試訊息
$json = @{ chat_id = "$($chat.id)"; text = "✅ 法拍上架產線的推播設定完成。`n之後每次排程跑完（週三、六 09:07）都會在這裡通知你。" } | ConvertTo-Json -Compress
try {
  $r = Invoke-RestMethod -Method Post -Uri "$base/sendMessage" -Body ([Text.Encoding]::UTF8.GetBytes($json)) `
         -ContentType 'application/json; charset=utf-8' -TimeoutSec 15
} catch {
  Fail ("測試訊息送不出去：" + (Hide $_.Exception.Message))
}
if ($r.ok) { Write-Host "✅ 測試訊息已送出，請看手機" -ForegroundColor Green } else { Fail "Telegram 回應不是 ok" }
