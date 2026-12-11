param(
  [Parameter(Mandatory=$true)][string]$InputVideo,
  [Parameter(Mandatory=$true)][string]$OutputVideo
)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Tmp = New-Item -ItemType Directory -Force (Join-Path $env:TEMP ("mhv-fin-" + [guid]::NewGuid().ToString("N")))
try {
  $Dur = [double](& ffprobe -v error -show_entries format=duration -of csv=p=0 $InputVideo)
  $Mixed = $InputVideo
  $MusicFiles = Get-ChildItem -Path (Join-Path $Root "assets\music\*.mp3") -ErrorAction SilentlyContinue
  if ($MusicFiles -and $MusicFiles.Count -gt 0) {
    $Bed = Join-Path $Root "assets\music\bed.wav"
    if (-not (Test-Path $Bed)) {
      $ArgsList = @("-v", "error", "-y")
      foreach ($m in $MusicFiles) { $ArgsList += @("-i", $m.FullName) }
      $Filter = "[0:a]anull[a0]"
      for ($k = 1; $k -lt $MusicFiles.Count; $k++) {
        $Filter += ";[a$($k-1)][$k:a]acrossfade=d=4[a$k]"
      }
      $ArgsList += @("-filter_complex", $Filter, "-map", "[a$($MusicFiles.Count-1)]", "-ar", "48000", "-ac", "2", $Bed)
      & ffmpeg @ArgsList
      if ($LASTEXITCODE -ne 0) { throw "ffmpeg bed creation failed" }
    }
    $Fade = [Math]::Max(0, $Dur - 4)
    $MixedMov = Join-Path $Tmp "mixed.mov"
    & ffmpeg -v error -y -i $InputVideo -stream_loop -1 -i $Bed -filter_complex `
      "[0:a]aresample=48000,asplit=2[voice][key];[1:a]volume=0.045,afade=t=in:d=3[m];[m][key]sidechaincompress=threshold=0.015:ratio=6:attack=25:release=450[duck];[voice][duck]amix=inputs=2:duration=first:normalize=0,afade=t=out:st=$($Fade):d=4[a]" `
      -map 0:v -map "[a]" -c:v copy -c:a pcm_s16le -t $Dur $MixedMov
    if ($LASTEXITCODE -ne 0) { throw "ffmpeg music mix failed" }
    $Mixed = $MixedMov
  }

  $MeasureRaw = & ffmpeg -hide_banner -i $Mixed -af "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json" -vn -f null NUL 2>&1 | Out-String
  if ($MeasureRaw -match '(\{[\s\S]*?"input_i"[\s\S]*?\})') {
    $Stats = $Matches[1] | ConvertFrom-Json
  } else {
    throw "Could not parse loudnorm JSON output"
  }

  $FilterNorm = "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=$($Stats.input_i):measured_TP=$($Stats.input_tp):measured_LRA=$($Stats.input_lra):measured_thresh=$($Stats.input_thresh):offset=$($Stats.target_offset):linear=true"
  & ffmpeg -v error -y -i $Mixed -c:v copy -af $FilterNorm -c:a aac -b:a 192k -ar 48000 -movflags +faststart $OutputVideo
  if ($LASTEXITCODE -ne 0) { throw "ffmpeg loudnorm pass 2 failed" }
  Write-Host "Finalized -14 LUFS -> $OutputVideo"
} finally {
  Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
}
