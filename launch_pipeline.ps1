<#
.SYNOPSIS
    法拍上架產線的本機啟動器。放在 C:，由 Windows 工作排程器呼叫，再去叫 G: 上的 run_pipeline.ps1。

.DESCRIPTION
    為什麼需要它（2026-09-17）：
      9/16 的排程在 11:13:59 補跑（09:07 當下沒人登入，11:08 才登入），
      powershell.exe 啟動 run_pipeline.ps1 後**同一秒就結束，退出碼 0**，
      沒有 log、沒有爬蟲、沒有 commit——排程器回報成功，實際上什麼都沒做。
      最可能的原因是登入才 5 分鐘，Google Drive 已掛上 G: 但檔案內容尚未就緒，
      PowerShell 讀到空內容當成空腳本執行（實測 -File 指向不存在的路徑會回 -196608，
      不是 0，所以不是「找不到檔案」）。

    這支做兩件事，把「假成功」變成看得見的失敗：
      1. 開跑前：等到 G: 上的 run_pipeline.ps1 讀得到**完整內容**（最多 WaitMinutes 分鐘）
      2. 跑完後：確認這次**真的有產生 log**；退出碼 0 卻沒有 log → 回 4

    自己的紀錄寫在本機 %LOCALAPPDATA%\QueenOfAuctions\launcher-logs\，不依賴 G:。

    ⚠️ 正本在 repo（Queen-of-Auctions\launch_pipeline.ps1），排程執行的是 C: 上的複本。
       改了 repo 這份要重新複製過去，見 docs\新電腦設定.md。

.NOTES
    退出碼：沿用 run_pipeline.ps1 的 0～3，另加
      4  產線回報 0 但沒有產生 log（假成功）
      5  等了 WaitMinutes 分鐘，G: 上的腳本仍讀不到完整內容
#>
[CmdletBinding()]
param(
  [string] $PipelineScript = 'G:\我的雲端硬碟\ai agent\Queen-of-Auctions\run_pipeline.ps1',
  [int]    $WaitMinutes    = 20,
  [switch] $DryRun,
  [switch] $SkipCrawl,
  [switch] $NoPush
)

$ErrorActionPreference = 'Stop'

$LOCAL = Join-Path $env:LOCALAPPDATA 'QueenOfAuctions\launcher-logs'
if (-not (Test-Path $LOCAL)) { New-Item -ItemType Directory -Force $LOCAL | Out-Null }
$LLOG = Join-Path $LOCAL ((Get-Date -Format 'yyyyMMdd_HHmmss_fff') + '.log')

function L([string]$m) {
  $line = '[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m
  [IO.File]::AppendAllText($LLOG, $line + "`r`n", (New-Object Text.UTF8Encoding $false))
  Write-Host $line
}

function Notify([string]$title, [string]$body) {
  # 失敗必須看得見。13 天無聲空轉就是因為退出碼只存在工作排程器裡，沒有人會去看。
  # 用內建的 NotifyIcon 汽球提示，不依賴任何額外模組。
  try {
    Add-Type -AssemblyName System.Windows.Forms -ErrorAction Stop
    $ni = New-Object System.Windows.Forms.NotifyIcon
    $ni.Icon = [System.Drawing.SystemIcons]::Warning
    $ni.Visible = $true
    $ni.ShowBalloonTip(30000, $title, $body, [System.Windows.Forms.ToolTipIcon]::Warning)
    # Dispose() 會送出 NIM_DELETE 把圖示移除，連帶讓氣球消失，所以要先等。
    # ⚠ 不能像審查建議的那樣「拿掉 Start-Sleep」——那會讓氣球連顯示都來不及。
    # 但也不能只靠氣球：無人在場時它等於沒發生，持久訊號見 Finish() 寫的狀態檔。
    Start-Sleep -Seconds 30
    $ni.Dispose()
  } catch {
    L "（通知顯示失敗：$($_.Exception.Message)）"
  }
}

# ---------- Telegram 推播 ----------
# 電腦右下角的氣球只有人在電腦前才看得到；狀態檔要自己去開。兩者都是「拉」。
# 推播到手機才是「推」——13 天無聲空轉就是缺這個。
# 設定檔放 C: 啟動器旁：不在 repo、也不在 Google Drive（Drive 會同步上雲）。
$TG_ENV = Join-Path $env:USERPROFILE 'Scripts\QueenOfAuctions\telegram.env'

function Read-TelegramEnv {
  if (-not (Test-Path -LiteralPath $TG_ENV)) { return $null }
  $cfg = @{}
  foreach ($ln in [IO.File]::ReadAllLines($TG_ENV)) {
    if ($ln -match '^\s*([A-Z_]+)\s*=\s*(.*?)\s*$') { $cfg[$Matches[1]] = $Matches[2].Trim('"') }
  }
  return $cfg
}

function Send-Telegram([string]$text) {
  # 🔴 推播失敗絕不能改變退出碼，也不能讓啟動器當掉——整段吞掉例外，只記 log。
  try {
    $cfg = Read-TelegramEnv
    if (-not $cfg) { L '（沒有 telegram.env，略過手機推播）'; return }
    if (-not $cfg['TELEGRAM_BOT_TOKEN'] -or -not $cfg['TELEGRAM_CHAT_ID']) {
      L '（telegram.env 缺 TOKEN 或 CHAT_ID，略過手機推播；先跑 telegram_setup.ps1）'; return
    }
    # PowerShell 5.1 預設可能沒開 TLS 1.2，Telegram API 會拒絕連線
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $json  = @{ chat_id = $cfg['TELEGRAM_CHAT_ID']; text = $text; disable_web_page_preview = $true } |
             ConvertTo-Json -Compress
    # 5.1 直接把字串當 body 送會用錯編碼，中文變亂碼——自己轉成 UTF-8 位元組
    $bytes = [Text.Encoding]::UTF8.GetBytes($json)
    $uri   = 'https://api.telegram.org/bot' + $cfg['TELEGRAM_BOT_TOKEN'] + '/sendMessage'
    $r = Invoke-RestMethod -Method Post -Uri $uri -Body $bytes `
           -ContentType 'application/json; charset=utf-8' -TimeoutSec 15
    if ($r.ok) { L '（手機推播已送出）' } else { L '（Telegram 回應不是 ok）' }
  } catch {
    # 例外訊息可能帶著含 token 的網址，不能原樣寫進 log
    $msg = $_.Exception.Message -replace 'bot\d+:[A-Za-z0-9_-]+', 'bot<token>'
    L "（手機推播失敗：$msg）"
  }
}

function Get-RunSummary([string]$note) {
  # 從這次的 stats.json／purge.json 讀筆數。讀不到就回空字串，摘要照送。
  if ($note -notmatch '\.log$') { return '' }
  $stem = [IO.Path]::GetFileNameWithoutExtension($note)
  $dir  = 'G:\我的雲端硬碟\ai agent\Queen-of-Auctions\output\pipeline-logs'
  $add = 0; $upd = 0; $pur = 0; $ask = ''
  try {
    $s = Get-Content -LiteralPath (Join-Path $dir "$stem.stats.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    # added／updated 跑完是代號陣列；只跑到 dry-run（無異動）時是整數 0
    $add = if ($s.added -is [array]) { $s.added.Count } elseif ($s.added) { [int]$s.added } else { 0 }
    $upd = if ($s.updated -is [array]) { $s.updated.Count } elseif ($s.updated) { [int]$s.updated } else { 0 }
    # 要由人查公告的物件（publish_new.py 的 need_check）。104 上找不到不一定是停拍，所以不自動下架
    $miss = @($s.missing | Where-Object { $_ }); $unsure = @($s.unsure | Where-Object { $_ })
    if ($miss.Count -gt 30)   { $ask += "`n`n⚠ 104 上找不到 $($miss.Count) 筆，數量異常，可能是爬蟲沒抓完整" }
    elseif ($miss.Count)      { $ask += "`n`n⚠ 104 上找不到，請查公告是不是停拍或拍定：$($miss -join '、')" }
    if ($unsure.Count)        { $ask += "`n`n⚠ 看不出有沒有登記，請查公告：$($unsure -join '、')" }
  } catch { }
  try {
    $p = Get-Content -LiteralPath (Join-Path $dir "$stem.purge.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($p.done) { $pur = [int]$p.purge }
  } catch { }
  return "新增 $add｜更新 $upd｜清除 $pur$ask"
}

function Finish([int]$code, [string]$note) {
  $why = switch ($code) {
    0   { '成功或無異動' }
    241 { '護欄觸發（筆數異常）' }
    242 { '執行失敗' }
    243 { '工作區不乾淨，需要人處理' }
    244 { '假成功：回報 0 但沒有 log' }
    245 { '等不到 G: 上的腳本' }
    246 { '已有另一個產線實例在執行，本次略過' }
    default { "未知退出碼 $code" }
  }
  $mark = if ($code -eq 0) { 'OK' } else { 'FAILED' }
  $txt = "{0}  {1}  exit={2}  {3}  {4}" -f `
    (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $mark, $code, $why, $note

  # 🔴 -DryRun 是有人在電腦前測試：不寫狀態檔、不推播。
  # 否則排程失敗後跑一次 -DryRun，就會用 OK 蓋掉真正的 FAILED（產線端 11/25 已同樣處理）。
  if ($DryRun) {
    L "（-DryRun：不寫狀態檔、不推播）$why"
    exit $code
  }

  [IO.File]::WriteAllText((Join-Path $LOCAL 'LAST-RESULT.txt'), $txt, (New-Object Text.UTF8Encoding $false))

  # 再寫一份到 repo 內。
  # %LOCALAPPDATA% 那份沒人會去看——13 天無聲空轉就是這樣沒被發現的。
  # repo 裡的 output\pipeline-logs\ 是開工時一定會經過的地方（output/* 已 gitignore，
  # 不會弄髒工作區）。成功也要寫，否則舊的失敗紀錄會一直留著，分不出新舊。
  try {
    $siteLogDir = 'G:\我的雲端硬碟\ai agent\Queen-of-Auctions\output\pipeline-logs'
    if (Test-Path $siteLogDir) {
      [IO.File]::WriteAllText((Join-Path $siteLogDir 'LAST-RESULT.txt'), $txt,
                              (New-Object Text.UTF8Encoding $false))
    }
  } catch {
    L "（狀態檔寫不進 G:：$($_.Exception.Message)）"   # exit 245 時本來就可能寫不進去
  }

  $now  = Get-Date -Format 'yyyy-MM-dd HH:mm'
  $mins = if ($t0) { " 耗時 $([int]((Get-Date) - $t0).TotalMinutes) 分" } else { '' }

  if ($code -ne 0) {
    L "❌ $why"
    # 手機先推（Notify 會停 30 秒讓氣球顯示）
    Send-Telegram ("🔴 法拍上架產線失敗`n原因：$why`n退出碼：$code`n時間：$now$mins`n`n下一步：跟 Claude Code 說「檢查排程」")
    Notify '法拍上架產線失敗' "$why`n退出碼 $code`n`n下一步：跟 Claude Code 說「檢查排程」`n紀錄：$LLOG"
  } else {
    L "✅ $why"
    # 成功摘要兼作心跳：每週三、六固定收到一則。沒收到＝排程根本沒跑。
    # 不想收成功通知就在 telegram.env 寫 NOTIFY_SUCCESS=0。
    $cfg = Read-TelegramEnv
    if (-not $cfg -or $cfg['NOTIFY_SUCCESS'] -ne '0') {
      $sum = Get-RunSummary $note
      Send-Telegram ("✅ 法拍上架產線完成`n$sum`n時間：$now$mins`n`nhttps://queen-of-auctions.pages.dev/104woo")
    }
  }
  exit $code
}

L "啟動器開始｜目標 $PipelineScript｜最多等 $WaitMinutes 分鐘"

# ---------- 1. 等 G: 上的腳本讀得到完整內容 ----------
# 判斷「完整」：長度夠、而且讀得到 Start-Transcript（產線第一個會留下紀錄的動作）。
# 空檔、半檔、Drive 佔位檔都過不了這關。
$deadline = (Get-Date).AddMinutes($WaitMinutes)
$ready = $false
while ($true) {
  try {
    if (Test-Path -LiteralPath $PipelineScript) {
      $txt = [IO.File]::ReadAllText($PipelineScript)
      if ($txt.Length -gt 2000 -and $txt.Contains('Start-Transcript')) { $ready = $true; break }
      L "腳本讀得到但內容不完整（$($txt.Length) 字元），等 Google Drive 就緒…"
    } else {
      L '找不到腳本（G: 可能尚未掛載），等待…'
    }
  } catch {
    L "讀取失敗：$($_.Exception.Message)，等待…"
  }
  if ((Get-Date) -ge $deadline) { break }
  Start-Sleep -Seconds 30
}
if (-not $ready) {
  L "❌ 等了 $WaitMinutes 分鐘仍讀不到完整腳本，放棄（exit 245）"
  Finish 245 '等不到 G: 上的腳本'
}
L "腳本就緒（$($txt.Length) 字元）"

# ---------- 2. 執行產線 ----------
$logDir = Join-Path (Split-Path -Parent $PipelineScript) 'output\pipeline-logs'
$t0 = Get-Date
$argv = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $PipelineScript)
if ($DryRun)    { $argv += '-DryRun' }
if ($SkipCrawl) { $argv += '-SkipCrawl' }
if ($NoPush)    { $argv += '-NoPush' }
L ('執行：powershell ' + ($argv -join ' '))
& powershell.exe @argv
$rc = $LASTEXITCODE
L "產線結束，退出碼 $rc，耗時 $([int]((Get-Date) - $t0).TotalMinutes) 分鐘"

# ---------- 3. 確認真的有跑：這次的 log 在不在 ----------
# G: 是 Google Drive，剛寫入的檔案偶爾要等一下才列得出來，給 60 秒。
$newLog = $null
for ($i = 0; $i -lt 12 -and -not $newLog; $i++) {
  if (Test-Path -LiteralPath $logDir) {
    $newLog = Get-ChildItem -LiteralPath $logDir -Filter '*.log' -ErrorAction SilentlyContinue |
              Where-Object { $_.LastWriteTime -ge $t0.AddSeconds(-5) } |
              Sort-Object LastWriteTime -Descending | Select-Object -First 1
  }
  if (-not $newLog) { Start-Sleep -Seconds 5 }
}

if (-not $newLog) {
  if ($rc -eq 0) {
    L '❌ 產線回報 0，但沒有產生任何 log——假成功（exit 244）'
    Finish 244 '假成功'
  }
  L "⚠ 沒有找到 log，沿用產線退出碼 $rc"
  Finish $rc '沒有產生 log'
}

L "產線 log：$($newLog.FullName)"
Finish $rc $newLog.Name
