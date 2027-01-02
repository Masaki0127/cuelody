import {tr,locale,isChoice,setLocale,systemLanguage,type Choice} from './i18n.ts'
import {app, BrowserWindow, dialog, ipcMain, Menu, protocol, session, shell} from 'electron'
import {randomUUID} from 'node:crypto'
import {spawn} from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import {createInterface} from 'node:readline'
import type {Project,Request,Library,Loaded,Compose,Proposal,Job,Focus,Instrument,TakePlan,StyleSource} from './model.ts'
import {normalize,strategyLabels,usesScore,usesStyle} from './model.ts'

const NAME='Cuelody'
app.setName(NAME)
app.setAppUserModelId('Cuelody.Editor')
const base=path.join(process.env.LOCALAPPDATA!,NAME)
const python=path.join(base,'env','Scripts','python.exe')
const home=app.isPackaged?path.resolve(path.dirname(process.execPath),'../../..'):path.resolve(__dirname,'../..')
const inTree=!app.isPackaged||path.dirname(process.execPath).toLowerCase()===path.join(home,'editor','dist',NAME+' '+app.getVersion()).toLowerCase()
// An explicit checkout comes first, then the checkout this build belongs to, then the installed engine.
const bridge=[process.env.CUELODY_HOME,inTree?home:undefined].filter((s):s is string=>!!s&&path.isAbsolute(s))
  .map(d=>path.join(d,'engine','mm_bridge.py')).concat(path.join(base,'app','mm_bridge.py')).find(f=>fs.existsSync(f))
const profile=app.getPath('userData')
const bench=path.join(profile,'Work-v2')
const latest=path.join(profile,'Recent-v2.json')
const languageFile=path.join(profile,'language.json')
let preference:Choice='auto'
function language(choice?:unknown){
  if(choice!==undefined){
    if(!isChoice(choice))throw Error('Invalid language')
    atomic(languageFile,{choice})
    preference=choice
  }
  const selected=preference==='auto'
    ?systemLanguage(process.env.CUELODY_LANG&&process.env.CUELODY_LANG.toLowerCase()!=='auto'
      ?[process.env.CUELODY_LANG]:app.getPreferredSystemLanguages())
    :preference
  setLocale(selected)
  return {choice:preference,language:selected}
}
const entry='aim://studio/index.html'
const uuid=/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/
const projectExtension='aim'
const isProject=(s:string)=>path.extname(s).toLowerCase()==='.'+projectExtension
const isWav=(s:string)=>path.extname(s).toLowerCase()==='.wav'
const json=(file:string)=>JSON.parse(fs.readFileSync(file,'utf8'))
function atomic(file:string,value:unknown){
  const tmp=file+'.tmp'
  fs.writeFileSync(tmp,JSON.stringify(value),{flush:true})
  fs.renameSync(tmp,file)
}
function log(s:string){fs.appendFileSync(path.join(profile,'bridge.log'),new Date().toISOString()+' '+s+'\n')}
type Passage={name:string;start:number;codes:number[]}
type Work={dir:string; folder:string; path?:string; rendered?:string; media:Map<string,{wav:string;tokens?:string}>;style?:{id:string;passages:Passage[]}}
let current:Work|undefined,win:BrowserWindow
let working=false,cancellable='',quit=false
let pending=getArg(process.argv)
function getArg(args:string[]){
  return args.slice(1).find(s=>!s.startsWith('-')&&path.isAbsolute(s)&&(isProject(s)||isWav(s))&&fs.existsSync(s))
}
function safeDir(id:string){
  if(!uuid.test(id))throw Error(tr("セッションIDが不正です。"))
  return path.join(bench,id)
}
function work(id:string=randomUUID()):Work{
  const dir=safeDir(id)
  const folder=path.join(dir,'media')
  fs.mkdirSync(folder,{recursive:true})
  if(path.relative(fs.realpathSync(bench),fs.realpathSync(folder))!==path.join(id,'media'))throw Error(tr("作業フォルダーが不正です。"))
  return {dir,folder,media:new Map()}
}
function dispose(s?:Work){
  if(!s||path.resolve(s.dir)!==safeDir(path.basename(s.dir))||!fs.existsSync(s.dir))return
  if(fs.lstatSync(s.dir).isSymbolicLink()||path.relative(fs.realpathSync(bench),fs.realpathSync(s.dir))!==path.basename(s.dir))return
  // The final window may close immediately after this call. Wait for cleanup.
  try{fs.rmSync(s.dir,{recursive:true,force:true,maxRetries:3})}catch(e){log(String(e))}
}
function allow(s:Work,m:Project){
  for(const a of m.assets) {
    for(const k of ['wav','tokens'] as const){
      const name=a[k]
      if(k==='tokens'&&!name)continue
      if(typeof name!=='string'||!(k==='wav'?/^(audio|drums|takes)\/.+\.wav$/i:/^tokens\/.+\.json$/).test(name)||
        name.split('/').some(part=>!part||/[\\:<>?"|*\x00-\x1f]|[. ]$/.test(part)))throw Error(tr("素材のパスを検証できません。"))
    }
    s.media.set(a.id,{wav:a.wav,tokens:a.tokens})
  }
}
function checked(s:Work,m?:Project){
  if(!m||m.version!==2||m.master!=='audio/master.wav')throw Error(tr("プロジェクトがありません。"))
  for(const a of m.assets){
    const allowed=s.media.get(a.id)
    if(!allowed||allowed.wav!==a.wav||allowed.tokens!==a.tokens)throw Error(tr("未登録の素材です。"))
  }
  return m
}
async function media(id:string,kind:'wav'|'tokens'){
  if(!current||typeof id!=='string'||(kind!=='wav'&&kind!=='tokens'))throw Error(tr("無効な要求です。"))
  const name=current.media.get(id)?.[kind]
  if(!name)throw Error(tr("素材がありません。"))
  const folder=current.folder
  const file=await fs.promises.realpath(path.join(folder,name))
  if(path.relative(folder,file)!==path.normalize(name))throw Error(tr("作業フォルダー外です。"))
  return fs.promises.readFile(file)
}
type Recent={id:string;file:string}
function recent():Recent[]{
  try{return json(latest).filter((i:Recent)=>typeof i.file==='string'&&uuid.test(i.id)&&path.isAbsolute(i.file)&&(isProject(i.file)||isWav(i.file)))}catch{return []}
}
function remember(file:string){
  try{atomic(latest,[{id:randomUUID(),file},...recent().filter(i=>i.file!==file)].slice(0,12))}catch(e){log(String(e))}
}
function autosave(m:Project|null,focus?:Focus){
  if(!current)return
  const file=path.join(current.dir,'recovery.json')
  if(!m){fs.rmSync(file,{force:true});return}
  atomic(file,{model:checked(current,m),focus,saved:new Date().toLocaleString(locale)})
}
function library():Library{
  const info:Library={ready:!!bridge&&fs.existsSync(python),pending:!!pending,recovery:[],recent:recent().map(i=>({id:i.id,name:path.basename(i.file),detail:path.dirname(i.file)}))}
  for(const id of fs.readdirSync(bench).filter(id=>uuid.test(id))){
    const dir=safeDir(id)
    if(current?.dir===dir||fs.lstatSync(dir).isSymbolicLink())continue
    const f=path.join(dir,'recovery.json')
    if(!fs.existsSync(f))continue
    try{const r=json(f);info.recovery.push({id,name:r.model.title,detail:r.saved})}catch{log(tr("復元データを読み込めません ")+id)}
  }
  return info
}
function push(event:string,text?:string){if(!win.isDestroyed())win.webContents.send('music:event',event,text)}
type Result={ok:boolean;instructions?:Proposal[];model?:Project;path?:string;error?:string;state?:string;review?:string[];passages?:Passage[]}
async function invoke(s:Work,input:Record<string,unknown>):Promise<Result>{
  if(!bridge||!fs.existsSync(python))throw Error(tr("Cuelody のエンジンが見つかりません。docs/SETUP.md の手順で導入してください。"))
  const req=path.join(s.dir,randomUUID()+'.json')
  if(input.op==='new'||input.op==='regenerate'||input.op==='regenerate_song'||input.op==='propose'||input.op==='add_track')cancellable=req+'.cancel'
  // A preview or a later edit can change the working master before an Undo.
  // Only the last signature confirmed by this workspace can be reused.
  if(input.model)(input.model as Project)._rendered=s.rendered
  s.rendered=undefined
  atomic(req,{...input,folder:s.folder,cancelFile:cancellable||undefined})
  try{
    return await new Promise<Result>((resolve,reject)=>{
      let last:Result|undefined,err=''
      const child=spawn(python,['-I','-B','-X','utf8',bridge,req],{env:{...process.env,CUELODY_LANG:locale},windowsHide:true,cwd:path.dirname(bridge),shell:false})
      const lines=createInterface({input:child.stdout,crlfDelay:Infinity})
      lines.on('line',line=>{
        try{
          const msg=JSON.parse(line)
          if(msg.progress)push('progress',String(msg.progress))
          if(typeof msg.ok==='boolean')last=msg
        }catch{log(line.slice(0,1500))}
      })
      child.stderr.setEncoding('utf8').on('data',data=>{err=(err+data).slice(-1500);log(data)})
      child.on('error',reject)
      child.on('close',code=>{
        if(last?.ok&&code===0){s.rendered=last.model?._rendered;resolve(last)}
        else reject(Error(last?.error||err||tr("処理が停止しました。終了コード ")+code))
      })
    })
  }finally{
    fs.rmSync(req,{force:true})
    if(cancellable)fs.rmSync(cancellable,{force:true})
    cancellable=''
  }
}
function compose(o:Compose){
  if(typeof o.title!=='string'||!o.title.trim()||typeof o.prompt!=='string'||!o.prompt.trim()||/[\\/:*?"<>|]/.test(o.title)||o.title.length>65||
    !Number.isInteger(o.bpm)||!Number.isFinite(o.duration)||!Number.isInteger(o.seed)||o.seed<0||o.seed>2147483647||!/^\d{1,2}\/\d{1,2}$/.test(o.meter)||
    !['arrangement','continuous','auto','standard'].includes(o.composition_mode))throw Error(tr("新規楽曲のタイトルと生成条件を確認してください。"))
  const through=o.composition_mode==='continuous',table=through||o.composition_mode==='arrangement'
  if(o.ending_mode!==undefined&&!['natural','legacy'].includes(o.ending_mode))throw Error(tr("曲末の設定を確認してください。"))
  if(table&&(!Array.isArray(o.structure)||o.structure.length<1||o.structure.length>64))throw Error(tr("曲の構成は1〜64行で指定してください。"))
  const structure=table?o.structure!.map(({name,bars,cue,alpha,lead_bars,parts,drums},index)=>{
    if(typeof name!=='string'||typeof cue!=='string'||!name.trim()||!Number.isInteger(bars)||bars<1)throw Error(tr("曲の構成の名前と小節数を確認してください。"))
    if(typeof alpha!=='number'||!(alpha>=0&&alpha<=1)||![0,1].includes(lead_bars??0)||(!index&&(alpha||lead_bars)))throw Error(tr("先行・確率補正を確認してください。"))
    return {name:name.trim(),bars,cue:cue.trim(),alpha,lead_bars:lead_bars??0,parts,drums}
  }):undefined
  return {title:o.title.trim(),prompt:o.prompt.trim(),bpm:o.bpm,meter:o.meter,seed:o.seed,composition_mode:o.composition_mode,
    ...(table?{structure}:{duration:o.duration}),instructions:o.instructions,instruments:o.instruments,
    drum_mode:o.drum_mode,keyscale:o.keyscale,ending_mode:o.ending_mode??'natural'}
}
async function pickStyle():Promise<StyleSource|null>{
  if(!current||working)throw Error(tr("スタイル参照を読み込めません。"))
  const session=work()
  working=true
  try{
    const result=await dialog.showOpenDialog(win,{properties:['openFile'],filters:[
      {name:tr("演奏データ（.aim または 25 Hz の JSON）"),extensions:[projectExtension,'json']}]})
    if(result.canceled)return null
    const file=result.filePaths[0]
    if(!isProject(file)&&path.extname(file).toLowerCase()!=='.json')throw Error(tr("演奏データ（.aim または 25 Hz の JSON）"))
    const {passages}=await invoke(session,{op:'style_source',path:file})
    if(!passages?.length)throw Error(tr("スタイル参照を読み込めません。"))
    // Keep the validated snapshot in this session. The renderer can request only a slice.
    const id=randomUUID()
    current.style={id,passages}
    return {id,file:path.basename(file),parts:passages.map(({name,start,codes})=>({name,start,frames:codes.length}))}
  }finally{working=false;dispose(session)}
}
function regen(s:Work,j:Job){
  const {track,start,end,method,seed,ar,dit,history,alpha,fade,strategy,style}=j
  if(!['ar','dit'].includes(method)||![start,end,seed,history,alpha,fade].every(Number.isFinite)||
    (method==='ar'?typeof strategy!=='string'||!Object.hasOwn(strategyLabels(),strategy):strategy!==undefined)||
    (style!==undefined)!==!!(strategy&&usesStyle(strategy))||
    ![track,ar,dit].every(s=>typeof s==='string'))throw Error(tr("生成条件が不正です。"))
  const req={track,start,end,method,seed,ar,dit,history,alpha,fade,strategy,keep_score:strategy&&usesScore(strategy)}
  if(style===undefined)return req
  const ref=s.style
  if(!ref||style?.id!==ref.id||![style.part,style.offset,style.frames].every(Number.isInteger))
    throw Error(tr("スタイル参照の設定を確認してください。"))
  const part=ref.passages[style.part]
  if(!part||style.offset<0||style.frames<1||style.frames>500||style.offset+style.frames>part.codes.length)
    throw Error(tr("スタイル参照の設定を確認してください。"))
  return {...req,style:{start:part.start+style.offset/25,codes:part.codes.slice(style.offset,style.offset+style.frames)}}
}
const filter=(wav:boolean)=>wav?{name:tr("WAV オーディオ"),extensions:['wav']}:{name:NAME+tr(" プロジェクト"),extensions:[projectExtension]}
async function run(r:Request):Promise<Loaded|null>{
  if(working)throw Error(tr("別の処理が実行中です。"))
  working=true
  try{
    if(r.op==='recovery'){
      if(!r.id||!library().recovery.some(i=>i.id===r.id))throw Error(tr("復元候補がありません。"))
      const s=work(r.id)
      const data=json(path.join(s.dir,'recovery.json')),model=normalize(data.model)
      allow(s,model)
      dispose(current);current=s
      return {model,dirty:true,focus:data.focus}
    }
    if(['open','import','new','pending','recent'].includes(r.op)){
      let file:string|undefined
      if(r.op==='pending'){file=pending;pending=undefined}
      else if(r.op==='recent')file=recent().find(i=>i.id===r.id)?.file
      else if(r.op!=='new'){
        const res=await dialog.showOpenDialog(win,{properties:['openFile'],filters:[filter(r.op==='import'),filter(r.op!=='import')]})
        if(!res.canceled)file=res.filePaths[0]
      }
      if(r.op!=='new'&&!file)return null
      if(file&&!isProject(file)&&!isWav(file))throw Error(tr("Cuelody プロジェクト（.aim）または WAV を選択してください。"))
      const s=work()
      try{
        const result=await invoke(s,r.op==='new'?{op:'new',options:compose(r.options!)}:{op:isWav(file!)?'import':'open',path:file})
        const model=normalize(result.model!)
        allow(s,model)
        if(file&&isProject(file))s.path=file
        if(r.op==='new'&&result.path&&isProject(result.path)&&path.isAbsolute(result.path)&&fs.existsSync(result.path))s.path=result.path
        if(r.op==='new'&&result.state==='partial'){
          const issues=Array.isArray(result.review)?result.review.slice(0,6).map(String).join('\n'):''
          const report=s.path?tr("\n\n検査記録　")+path.join(path.dirname(s.path),'report.md'):''
          await dialog.showMessageBox(win,{type:'warning',title:tr("構成の確認"),message:tr("曲を保存しました。確認が必要な箇所があります。"),
            detail:(issues||tr("指示した展開を確認できませんでした。"))+report,buttons:[tr("曲を開いて確認")]})
        }
        if(s.path||file)remember(s.path||file!)
        dispose(current);current=s
        return {model,filename:s.path&&path.basename(s.path),dirty:!s.path}
      }catch(e){dispose(s);throw e}
    }
    if(!current)throw Error(tr("先に楽曲を開いてください。"))
    const model=checked(current,r.model)
    if(r.op==='regenerate'||r.op==='regenerate_song'||r.op==='add_track'){
      const request=r.op==='regenerate'?regen(current,r.job!):r.op==='regenerate_song'?{runs:r.runs}:{instrument:r.instrument}
      const res=await invoke(current,{op:r.op,model,...request})
      const next=normalize(res.model!)
      allow(current,next)
      return {model:next,dirty:true,filename:current.path&&path.basename(current.path)}
    }
    if(!['render','save','saveAs'].includes(r.op))throw Error(tr("未対応の操作です。"))
    const wav=r.op==='render'
    let file=r.op==='save'?current.path:undefined
    if(!file){
      const suffix=wav?'.wav':'.'+projectExtension
      const stem=String(model.title).replace(/[\\/:*?"<>|\x00-\x1f]/g,'_').slice(0,110)||NAME
      const chosen=await dialog.showSaveDialog(win,{defaultPath:path.join(current.path?path.dirname(current.path):app.getPath('music'),stem+suffix),
        filters:[filter(wav)],properties:['showOverwriteConfirmation']})
      if(chosen.canceled||!chosen.filePath)return null
      file=chosen.filePath
      if(!file.toLowerCase().endsWith(suffix))throw Error(tr("拡張子 ")+suffix+tr(" を指定してください。"))
    }
    const res=await invoke(current,{op:wav?'render':'save',path:file,model})
    if(!wav){current.path=file;remember(file);autosave(null)}
    return {model:normalize(res.model??model),filename:path.basename(file)}
  }finally{working=false}
}
function register(){
  const handle=(name:string,fn:(...args:any[])=>unknown)=>ipcMain.handle('music:'+name,(e,...args)=>{
    if(win.isDestroyed()||e.sender.isDestroyed())return
    if(e.sender!==win.webContents||e.senderFrame!==win.webContents.mainFrame||e.senderFrame?.url!==entry)throw Error(tr("アクセスを拒否しました。"))
    return fn(...args)
  })
  handle('language',language)
  handle('pickStyle',pickStyle)
  handle('run',run);handle('media',media);handle('library',library);handle('autosave',autosave)
  handle('propose',async (o:Compose,rethink:boolean,manual=false,layer?:{model:Project}&({instrument:Instrument}|{take:TakePlan}))=>{
    if(working)throw Error(tr("別の処理が実行中です。"))
    const session=work()
    working=true
    try{
      if(layer&&!current)throw Error(tr("先に楽曲を開いてください。"))
      const args=layer?{model:checked(current!,layer.model),...('take' in layer?{take:layer.take}:{instrument:layer.instrument})}:{options:compose(o)}
      const result=await invoke(session,{op:'propose',...args,rethink,manual})
      if(!result.instructions?.length)throw Error(tr("ACEの提案を取得できませんでした。"))
      return result.instructions
    }finally{working=false;dispose(session)}
  })
  handle('preview',async (m:Project)=>{
    if(!current||working)throw Error(tr("試聴を開始できません。"))
    working=true
    const s=current,file=path.join(s.dir,'preview.wav')
    try{
      await invoke(s,{op:'render',model:checked(s,m),path:file})
      return await fs.promises.readFile(file)
    }finally{working=false;fs.rmSync(file,{force:true})}
  })
  handle('confirm',async()=> (await dialog.showMessageBox(win,{type:'question',message:tr("変更を保存しますか？"),
    detail:tr("保存せずに続けると、この編集内容と自動保存データは破棄されます。"),buttons:[tr("保存"),tr("保存しない"),tr("キャンセル")],defaultId:0,cancelId:2})).response)
  handle('cancel',()=>{if(cancellable){fs.writeFileSync(cancellable,'cancel');push('progress',tr("キャンセル待機中…"))}})
  // The only outside address. The page cannot pass one of its own.
  handle('credit',()=>shell.openExternal('https://acemusic.ai'))
  handle('close',()=>{if(!working){quit=true;dispose(current);win.close()}})
}
async function launch(){
  if(fs.existsSync(languageFile)){
    try{
      const saved=json(languageFile)?.choice
      if(isChoice(saved))preference=saved
    }catch{log('Ignoring unreadable language preference')}
  }
  language()
  fs.mkdirSync(bench,{recursive:true})
  protocol.handle('aim',async request=>{
    const file=['index.html','ui.js','ui.css'].find(n=>request.url==='aim://studio/'+n)
    if(!file)return new Response('Not found',{status:404})
    const type=file==='ui.js'?'application/javascript':file==='ui.css'?'text/css':'text/html'
    return new Response(new Uint8Array(await fs.promises.readFile(path.join(__dirname,file))),{headers:{'Content-Type':type+'; charset=utf-8','X-Content-Type-Options':'nosniff'}})
  })
  session.defaultSession.setPermissionRequestHandler((_wc,_permission,callback)=>callback(false))
  session.defaultSession.setPermissionCheckHandler(()=>false)
  session.defaultSession.webRequest.onBeforeRequest((d,cb)=>cb({cancel:!d.url.startsWith('aim://studio/')}))
  Menu.setApplicationMenu(null)
  win=new BrowserWindow({width:1510,height:996,minWidth:1020,minHeight:680,backgroundColor:'#11151c',show:false,
    title:NAME,titleBarStyle:'hidden',titleBarOverlay:{color:'#131820',symbolColor:'#c2cfde',height:43},
    webPreferences:{preload:path.join(__dirname,'preload.cjs'),sandbox:true,contextIsolation:true,nodeIntegration:false,
      offscreen:!app.isPackaged&&process.env.AIM_TEST_OFFSCREEN==='1',
      webSecurity:true,webviewTag:false,devTools:!app.isPackaged,backgroundThrottling:false,spellcheck:false}})
  register()
  win.webContents.setWindowOpenHandler(()=>({action:'deny'}))
  win.webContents.on('will-navigate',e=>e.preventDefault())
  win.webContents.on('will-attach-webview',e=>e.preventDefault())
  win.webContents.on('render-process-gone',(_,d)=>{log('renderer '+d.reason);if(!quit){quit=true;win.destroy()}})
  win.webContents.on('before-input-event',(e,k)=>{if(k.key==='F5'||k.control&&k.key.toLowerCase()==='r')e.preventDefault()})
  win.on('close',e=>{if(!quit){e.preventDefault();push('close')}})
  win.once('ready-to-show',()=>win.show())
  await win.loadURL(entry)
}
if(!app.requestSingleInstanceLock())app.quit()
else{
  protocol.registerSchemesAsPrivileged([{scheme:'aim',privileges:{standard:true,secure:true}}])
  app.on('second-instance',(_e,args)=>{
    const file=getArg(args)
    if(file){pending=file; if(win)push('pending')}
    if(win){if(win.isMinimized())win.restore();win.focus()}
  })
  app.on('window-all-closed',()=>app.quit())
  app.whenReady().then(launch).catch(e=>{dialog.showErrorBox(NAME,String(e));app.exit(1)})
}
