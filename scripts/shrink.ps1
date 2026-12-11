param(
  [Parameter(Mandatory=$true)][string]$InputVideo,
  [Parameter(Mandatory=$true)][string]$OutputVideo,
  [double]$TargetMB = 8.8
)
$ErrorActionPreference = "Continue"
$Dur = [double](& ffprobe -v error -show_entries format=duration -of csv=p=0 $InputVideo)
$BitrateK = [Math]::Max(300, [Math]::Floor(($TargetMB * 8000.0 / $Dur) - 128))
& ffmpeg -v error -y -i $InputVideo -c:v h264_nvenc -preset p5 -b:v "$($BitrateK)k" -maxrate "$($BitrateK)k" -bufsize "$($BitrateK * 2)k" -c:a aac -b:a 128k -movflags +faststart $OutputVideo
if ($LASTEXITCODE -ne 0) { throw "ffmpeg NVENC shrink failed" }
Write-Host "Compressed ($($BitrateK)k NVENC) -> $OutputVideo"
