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
$culture = $env:CUELODY_LANG
if(-not $culture -or $culture -eq 'auto'){$culture = (Get-UICulture).Name}
$index = switch -Regex ($culture.Replace('_','-')) {
  '^ja(-|$)' { 1; break }
  '^zh-hans(-|$)' { 2; break }
  '^zh-.*(hant|tw|hk|mo)(-|$)' { 3; break }
  '^zh(-|$)' { 2; break }
  default { 0 }
}
$strings = @{
  Project = @('Cuelody project', 'Cuelody プロジェクト', 'Cuelody 项目', 'Cuelody 專案')[$index]
  Conflict = @('Existing application ID belongs to a different application.', '別のアプリがこの ID を使用しています。', '此 ID 已被其他应用使用。', '此 ID 已由其他應用程式使用。')[$index]
  Removed = @('Removed the Cuelody registration for this copy.', 'この Cuelody の登録を解除しました。', '已取消此副本的 Cuelody 注册。', '已取消此副本的 Cuelody 註冊。')[$index]
  Shortcut = @('Preserved a different shortcut named Cuelody.lnk.', '既存の別のショートカット Cuelody.lnk を保護しました。', '已保留其他同名快捷方式 Cuelody.lnk。', '已保留其他同名捷徑 Cuelody.lnk。')[$index]
  Preserved = @('Existing association preserved. Added Cuelody to Open with.', '既存の関連付けを保ち「プログラムから開く」に Cuelody を追加しました。', '已保留原文件关联，并将 Cuelody 添加到“打开方式”。', '已保留原檔案關聯，並將 Cuelody 新增至「開啟檔案」。')[$index]
  Registered = @('Registered .aim under HKCU.', 'このユーザーの .aim を登録しました。', '已为当前用户注册 .aim。', '已為目前使用者註冊 .aim。')[$index]
}
$displayName=$strings.Project
$id='Cuelody.Editor.Project.1'
$owner='CuelodyEditorV1'
$classes=[Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Software\Classes')
$prog=$classes.OpenSubKey($id)
$existing=[Microsoft.Win32.Registry]::ClassesRoot.OpenSubKey($id)
if($existing -and $existing.GetValue('CuelodyOwner') -ne $owner){throw $strings.Conflict}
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
  Write-Output $strings.Removed
}else{
  if((Test-Path -LiteralPath $link) -and $shortcut.TargetPath -ne $exe){
    if(-not $prog -or $prog.GetValue('CuelodyOwner') -ne $owner -or $prog.GetValue('CuelodyPath') -ne $shortcut.TargetPath){
      throw $strings.Shortcut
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
    Write-Output $strings.Preserved
  }else{
    $ext.SetValue('',$id)
    Write-Output $strings.Registered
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
