param(
  [switch]$Export4K
)
$ErrorActionPreference = "Continue"
Set-Location (Split-Path -Parent $PSScriptRoot)

New-Item -ItemType Directory -Force out\chunks | Out-Null

# Ensure pre-mixed audio exists (avoids Remotion multi-track mixing crash on 140+ clips)
if (-not (Test-Path out\ep001-audio.wav)) {
  Write-Host "0/4 Mixing master audio track..."
  & .venv-tts\Scripts\python.exe scripts\mix_audio.py
  if ($LASTEXITCODE -ne 0) { throw "mix_audio.py failed" }
}

$TotalFrames = [int](.venv-tts\Scripts\python.exe -c "import json; tl=json.load(open('src/timeline.json',encoding='utf-8')); print(sum(round(s['duration']*24) for s in tl['scenes']))")
$LastFrame = $TotalFrames - 1
$Step = 4500
$ChunkFiles = @()
$idx = 0

Write-Host "1/4 Rendering HistoryVideo in resumable chunks (total $TotalFrames frames @ 24fps, ANGLE GPU + JPEG)..."
for ($start = 0; $start -le $LastFrame; $start += $Step) {
  $end = [Math]::Min($start + $Step - 1, $LastFrame)
  $idx++
  $chunk = "out/chunks/chunk-$idx.mp4"
  $ChunkFiles += $chunk
  if (Test-Path $chunk) {
    Write-Host "  Skipping chunk $idx ($start-$end), already exists."
    continue
  }
  Write-Host "  Rendering chunk $idx ($start-$end)..."
  npx remotion render HistoryVideo $chunk --frames="$start-$end" --muted --concurrency=8 --gl=angle --hardware-acceleration=if-possible --image-format=jpeg --timeout=90000
  if ($LASTEXITCODE -ne 0) { throw "Remotion chunk $idx ($start-$end) failed" }
}

Write-Host "2/4 Concatenating chunks..."
$ConcatList = Join-Path (Resolve-Path "out\chunks") "concat.txt"
$ConcatLines = $ChunkFiles | ForEach-Object { "file '" + (Resolve-Path $_).Path.Replace("'", "'\''") + "'" }
[System.IO.File]::WriteAllLines($ConcatList, $ConcatLines, (New-Object System.Text.UTF8Encoding($false)))
& ffmpeg -v error -y -f concat -safe 0 -i $ConcatList -c copy out\ep001-video.mp4
if ($LASTEXITCODE -ne 0) { throw "ffmpeg concat failed" }

Write-Host "3/4 Muxing master audio and normalizing to -14 LUFS..."
$MeasureRaw = & ffmpeg -hide_banner -i out\ep001-audio.wav -af "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json" -vn -f null NUL 2>&1 | Out-String
if ($MeasureRaw -match '(\{[\s\S]*?"input_i"[\s\S]*?\})') {
  $Stats = $Matches[1] | ConvertFrom-Json
} else {
  throw "Could not parse loudnorm JSON output"
}
$FilterNorm = "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=$($Stats.input_i):measured_TP=$($Stats.input_tp):measured_LRA=$($Stats.input_lra):measured_thresh=$($Stats.input_thresh):offset=$($Stats.target_offset):linear=true"
& ffmpeg -v error -y -i out\ep001-video.mp4 -i out\ep001-audio.wav -map 0:v -map 1:a -c:v copy -af $FilterNorm -c:a aac -b:a 192k -ar 48000 -shortest -movflags +faststart out\ep001-final.mp4
if ($LASTEXITCODE -ne 0) { throw "ffmpeg mux/loudnorm failed" }

if ($Export4K) {
  Write-Host "4/4 Exporting 4K H.264 master via NVIDIA NVENC (GTX 1650)..."
  & ffmpeg -v error -y -i out\ep001-final.mp4 -vf "scale=3840:2160:flags=lanczos" -c:v h264_nvenc -preset p6 -rc vbr -cq 19 -b:v 30M -maxrate 40M -bufsize 60M -c:a copy -movflags +faststart out\ep001-4k-final.mp4
  if ($LASTEXITCODE -ne 0) { throw "4K NVENC export failed" }
}
Write-Host "Done! Master video -> out/ep001-final.mp4"
