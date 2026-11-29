# RESTORA uçtan uca API testi (Windows PowerShell 5.1+).
# Agent (8001) ve API (3000) çalışıyor olmalı. Tüm akışı yürütür: proje → yükleme → analiz →
# onay 1 (toplu kabul) → senaryolar + eleştirmen → onay 2 → PDF.
#
# Kullanım:
#   powershell -ExecutionPolicy Bypass -File scripts\e2e_api.ps1 -Photo C:\yol\hasar.jpg
#   Kimlik doğrulama açıksa: -Email mimar@ornek.org -Password ****  (veya RESTORA_EMAIL / RESTORA_PASSWORD ortam değişkenleri)
#   (isteğe bağlı) -Scenario A|B|C  -TargetUse "butik otel"  -Typology kagir_anitsal|ahsap_sivil  -Lat 41.01 -Lon 28.97  -AreaM2 420
param(
    [Parameter(Mandatory = $true)][string]$Photo,
    [string]$Api = "http://localhost:3000",
    [ValidateSet("A", "B", "C")][string]$Scenario = "B",
    [string]$TargetUse = "butik otel",
    [ValidateSet("kagir_anitsal", "ahsap_sivil")][string]$Typology = "kagir_anitsal",
    [double]$Lat = 41.0105,
    [double]$Lon = 28.9680,
    [double]$AreaM2 = 0,
    [int]$TimeoutSec = 900,
    [string]$Email = $env:RESTORA_EMAIL,
    [string]$Password = $env:RESTORA_PASSWORD
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$script:Auth = @{}

function Post-Json([string]$Path, $Obj) {
    $json = $Obj | ConvertTo-Json -Depth 10
    return Invoke-RestMethod -Method Post -Uri "$Api$Path" -ContentType "application/json; charset=utf-8" `
        -Body ([System.Text.Encoding]::UTF8.GetBytes($json)) -Headers ($script:Auth + @{ "x-user" = "e2e-test" })
}

function Wait-Status([string]$RunId, [string[]]$Wanted) {
    $t0 = Get-Date
    while ($true) {
        $r = Invoke-RestMethod -Uri "$Api/runs/$RunId" -Headers $script:Auth
        $el = [int]((Get-Date) - $t0).TotalSeconds
        Write-Host ("  [{0,4}s] durum: {1}" -f $el, $r.status)
        if ($Wanted -contains $r.status) { return $r }
        if ($r.status -eq "failed") { throw "Analiz başarısız: $($r.error)" }
        if ($el -gt $TimeoutSec) { throw "Zaman aşımı ($TimeoutSec sn)" }
        Start-Sleep -Seconds 5
    }
}

$photoPath = (Resolve-Path $Photo).Path
Write-Host "1) Sağlık kontrolü"
$h = Invoke-RestMethod -Uri "$Api/health"
Write-Host "   agent modu: $($h.agent.llm_mode) / $($h.agent.model_reasoning) • kimlik doğrulama: $($h.auth)"
if ($h.auth -ne "off") {
    if (-not $Email -or -not $Password) { throw "Sunucuda kimlik doğrulama açık: -Email ve -Password verin." }
    $login = Invoke-RestMethod -Method Post -Uri "$Api/auth/login" -ContentType "application/json; charset=utf-8" `
        -Body ([System.Text.Encoding]::UTF8.GetBytes((@{ email = $Email; password = $Password } | ConvertTo-Json)))
    $script:Auth = @{ Authorization = "Bearer $($login.token)" }
    Write-Host "   giriş: $($login.user.name) ($($login.user.role))"
}

Write-Host "2) Proje oluşturuluyor"
$pb = @{ name = "E2E testi $(Get-Date -Format 'HH:mm')"; lat = $Lat; lon = $Lon; locationLabel = "e2e";
    targetUse = $TargetUse; currentUse = "boş"; typologyHint = $Typology; registrationGroup = "II"; sit = "kentsel sit" }
if ($AreaM2 -gt 0) { $pb.floorAreaM2 = $AreaM2 }
$p = Post-Json "/projects" $pb
Write-Host "   proje: $($p.id)"

Write-Host "3) Fotoğraf yükleniyor: $photoPath"
$authArgs = @(); if ($script:Auth.Authorization) { $authArgs = @("-H", "Authorization: $($script:Auth.Authorization)") }
$up = & curl.exe -s -X POST "$Api/projects/$($p.id)/files" @authArgs -F "kind=damage_photo" -F "files=@$photoPath"
if ($LASTEXITCODE -ne 0) { throw "Yükleme başarısız (curl.exe çıkış kodu $LASTEXITCODE)" }
Write-Host "   yanıt: $up"

Write-Host "4) Analiz başlatılıyor (gerçek modelde birkaç dakika sürebilir)"
$run = Post-Json "/projects/$($p.id)/runs" @{}
$rid = $run.id
$r = Wait-Status $rid @("awaiting_damage_review")

Write-Host "`n--- YAPI ---"
Write-Host "  $($r.building_profile.typology) / $($r.building_profile.building_type) / $($r.building_profile.period) (güven $($r.building_profile.confidence))"
Write-Host "--- HASARLAR ($($r.damages.Count)) ---"
foreach ($d in $r.damages) { Write-Host "  $($d.id) [$($d.severity)/4, güven $($d.confidence)] $($d.label) — $($d.location_text)" }
Write-Host "--- YAPISAL ÖNCELİK: $($r.structural_priority.level) ---"
foreach ($x in $r.structural_priority.reasons) { Write-Host "  • $x" }

Write-Host "`n5) Onay 1: hasarlar toplu kabul ediliyor"
Post-Json "/runs/$rid/damage-review" @{ reviewer = "e2e-test" } | Out-Null
$r = Wait-Status $rid @("awaiting_scenario_selection")

Write-Host "`n--- SENARYOLAR (eleştirmen $($r.critic_rounds) tur) ---"
foreach ($sc in $r.scenarios) {
    Write-Host "  $($sc.id) — $($sc.label): $($sc.steps.Count) adım, ilke skoru $($sc.principle_score)"
    Write-Host "     özet: $($sc.summary)"
    foreach ($v in $sc.violations) { Write-Host "     [$($v.severity)] $($v.code): $($v.message)" }
    foreach ($s in $sc.suggestions) {
        $k = if ($s.accepted) { "KABUL" } else { "RED" }
        Write-Host "     öneri [$k]: $($s.text) — $($s.reason)"
    }
}

Write-Host "`n6) Onay 2: senaryo $Scenario seçiliyor"
Post-Json "/runs/$rid/scenario-selection" @{ reviewer = "e2e-test"; scenario_id = $Scenario; note = "e2e testi" } | Out-Null
$r = Wait-Status $rid @("completed")

$out = Join-Path (Split-Path $PSScriptRoot -Parent) "storage\e2e_$($rid.Substring(0,8)).pdf"
Invoke-WebRequest -Uri "$Api/runs/$rid/pdf" -Headers $script:Auth -OutFile $out
Write-Host "`n7) PDF: $out"
try { Start-Process $out } catch { Write-Host "   (PDF otomatik açılamadı, dosyayı elle aç)" }
$pout = $out -replace "\.pdf$", "_pafta.pdf"
try {
    Invoke-WebRequest -Uri "$Api/runs/$rid/pafta" -Headers $script:Auth -OutFile $pout
    Write-Host "   Müdahale paftası (A3): $pout"
} catch { Write-Host "   (Pafta yok: hasar işaretli fotoğraf bulunmadı)" }
Write-Host "Bitti. Çalıştırma kimliği: $rid"
