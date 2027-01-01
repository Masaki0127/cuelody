[CmdletBinding()]
param([switch]$Remove)
$ErrorActionPreference='Stop'
$exe=Join-Path $PSScriptRoot 'Cuelody.exe'
if(-not (Test-Path -LiteralPath $exe)){
  $version=(Get-Content -LiteralPath (Join-Path $PSScriptRoot 'package.json') -Raw -Encoding UTF8 | ConvertFrom-Json).version
  $exe=Join-Path $PSScriptRoot "dist\Cuelody $version\Cuelody.exe"
}
if(-not $Remove){
  $exe=(Resolve-Path -LiteralPath $exe).ProviderPath
  $icon=(Resolve-Path -LiteralPath (Join-Path (Split-Path -Parent $exe) 'Project.ico')).ProviderPath
}
$displayName='Cuelody プロジェクト'
$id='Cuelody.Editor.Project.1'
$owner='CuelodyEditorV1'
$classes=[Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Software\Classes')
$prog=$classes.OpenSubKey($id)
$existing=[Microsoft.Win32.Registry]::ClassesRoot.OpenSubKey($id)
if($existing -and $existing.GetValue('CuelodyOwner') -ne $owner){throw 'Existing application ID belongs to a different application.'}
$link=Join-Path $PSScriptRoot 'Cuelody.lnk'
$wsh=New-Object -ComObject WScript.Shell
$shortcut=$wsh.CreateShortcut($link)
$ext=$classes.OpenSubKey('.aim',$true)
$openWith=$classes.OpenSubKey('.aim\OpenWithProgids',$true)
if($Remove){
  if($prog -and $prog.GetValue('CuelodyOwner') -eq $owner -and $prog.GetValue('CuelodyPath') -eq $exe) {
    if($ext -and $ext.GetValue('') -eq $id){$ext.DeleteValue('',$false)}
    if($openWith){$openWith.DeleteValue($id,$false)}
    $classes.DeleteSubKeyTree($id,$false)
  }
  if((Test-Path -LiteralPath $link) -and $shortcut.TargetPath -eq $exe){Remove-Item -LiteralPath $link}
  Write-Output 'Removed the Cuelody registration for this copy.'
}else{
  if((Test-Path -LiteralPath $link) -and $shortcut.TargetPath -ne $exe){
    if(-not $prog -or $prog.GetValue('CuelodyOwner') -ne $owner -or $prog.GetValue('CuelodyPath') -ne $shortcut.TargetPath){
      throw 'Preserved a different shortcut named Cuelody.lnk.'
    }
  }
  $key=$classes.CreateSubKey($id)
  $key.SetValue('CuelodyOwner',$owner)
  $key.SetValue('CuelodyPath',$exe)
  $key.SetValue('',$displayName)
  $key.SetValue('FriendlyTypeName',$displayName)
  $key.CreateSubKey('DefaultIcon').SetValue('',('"'+$icon+'",0'))
  $key.CreateSubKey('shell\open\command').SetValue('',('"'+$exe+'" "%1"'))
  $choice=[Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.aim\UserChoice')
  $merged=[Microsoft.Win32.Registry]::ClassesRoot.OpenSubKey('.aim')
  $prior=if($merged){$merged.GetValue('')}
  $customCommand=[Microsoft.Win32.Registry]::ClassesRoot.OpenSubKey('.aim\shell\open\command')
  if(-not $ext){$ext=$classes.CreateSubKey('.aim')}
  $ext.CreateSubKey('OpenWithProgids').SetValue($id,'')
  if(($choice -and $choice.GetValue('ProgId') -ne $id) -or ($prior -and $prior -ne $id) -or $customCommand) {
    Write-Output 'Existing association preserved. Added Cuelody to Open with.'
  }else{
    $ext.SetValue('',$id)
    Write-Output 'Registered .aim under HKCU.'
  }
  $shortcut.TargetPath=$exe
  $shortcut.WorkingDirectory=Split-Path -Parent $exe
  $shortcut.IconLocation=$exe+',0'
  $shortcut.Description='Cuelody'
  $shortcut.Save()
  Write-Output $link
}
if(-not ('CuelodyChange' -as [type])){
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class CuelodyChange {
  [DllImport("shell32.dll")]
  public static extern void SHChangeNotify(int e, uint f, IntPtr a, IntPtr b);
}
'@
}
[CuelodyChange]::SHChangeNotify(0x08000000,0,[IntPtr]::Zero,[IntPtr]::Zero)
