$ErrorActionPreference='Stop'
$version=(Get-Content -LiteralPath (Join-Path $PSScriptRoot '..\package.json') -Raw -Encoding UTF8 | ConvertFrom-Json).version
$folder=Join-Path $PSScriptRoot "..\dist\Cuelody $version"
$zip=Join-Path $PSScriptRoot "..\dist\Cuelody-$version-win-x64.zip"
Add-Type -AssemblyName System.IO.Compression.FileSystem
if(Test-Path -LiteralPath $zip){Remove-Item -LiteralPath $zip}
[IO.Compression.ZipFile]::CreateFromDirectory($folder,$zip,[IO.Compression.CompressionLevel]::Optimal,$true)
$hash=[Security.Cryptography.SHA256]::Create()
$source=[IO.File]::OpenRead($zip)
try{Write-Output ([BitConverter]::ToString($hash.ComputeHash($source)).Replace('-',''))}
finally{$source.Dispose();$hash.Dispose()}
