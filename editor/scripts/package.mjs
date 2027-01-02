import path from 'node:path'
import {createRequire} from 'node:module'
import {cp,mkdir,copyFile,rename,readFile,writeFile,rm,access} from 'node:fs/promises'
import {rcedit} from 'rcedit'
import {createPackage} from '@electron/asar'
import {flipFuses,FuseVersion,FuseV1Options} from '@electron/fuses'
import './icon.mjs'
if(process.platform!=='win32'||process.arch!=='x64')throw Error('Build on Windows x64')
const electron=createRequire(import.meta.url)('electron')
const {productName:name,version}=JSON.parse(await readFile('package.json','utf8'))
const destination=path.resolve('dist',name+' '+version)
const exe=path.join(destination,name+'.exe')
await mkdir(destination,{recursive:true})
// A running copy must be closed before replacing any files.
let exists=false
try{await access(exe);exists=true}catch{}
if(exists)await rm(exe)
await cp(path.dirname(electron),destination,{recursive:true,filter:f=>!f.endsWith('default_app.asar')})
await rename(path.join(destination,'electron.exe'),exe)
await rcedit(exe,{'icon':'scripts/Cuelody.ico','file-version':version,'product-version':version,
  'version-string':{ProductName:name,FileDescription:name,CompanyName:name+' contributors',
    InternalName:name,OriginalFilename:name+'.exe',LegalCopyright:name+' / Electron contributors'}})
await flipFuses(exe,{version:FuseVersion.V1,
  [FuseV1Options.RunAsNode]:false,[FuseV1Options.EnableNodeOptionsEnvironmentVariable]:false,
  [FuseV1Options.EnableNodeCliInspectArguments]:false,[FuseV1Options.OnlyLoadAppFromAsar]:true,
  [FuseV1Options.GrantFileProtocolExtraPrivileges]:false})
await createPackage('build',path.join(destination,'resources','app.asar'))
const licenses=await Promise.all(['react','react-dom','scheduler','lucide-react'].map(async name=>name+'\n\n'+await readFile('node_modules/'+name+'/LICENSE','utf8')))
await writeFile(path.join(destination,'ThirdPartyNotices.txt'),licenses.join('\n\n'))
await copyFile('scripts/Project.ico',path.join(destination,'Project.ico'))
// Electron's own licence files are already in the copied runtime.
for(const f of ['LICENSE','THIRD_PARTY.md','THIRD_PARTY.ja.md','THIRD_PARTY.zh-CN.md','THIRD_PARTY.zh-TW.md'])await copyFile('../'+f,path.join(destination,f==='LICENSE'?'LICENSE.Cuelody.txt':f))
for(const f of ['Register.ps1','Register.cmd','README.md','README.ja.md','README.zh-CN.md','README.zh-TW.md'])await copyFile(f,path.join(destination,f))
console.log(exe)
