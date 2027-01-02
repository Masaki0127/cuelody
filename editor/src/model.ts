import {tr} from './i18n.ts'
export type Span = {start:number; end:number}
interface Section extends Span {
  id:string; name:string; bars?:number; role?:string; cue?:string; intent?:string; variation_of?:string
  parts?:Record<string,Part>
  switchAt?:number;alpha?:number;correctionStop?:number;targetToken?:number
  detected?:number|null; detectedAt?:number|null
}
export interface Track {id:string; name:string; kind:string; overdub?:boolean; gain?:number; mute?:boolean; solo?:boolean}

// These two labels are also engine identifiers. Only translate them for display.
export function trackLabel(track?:{name:string;kind?:string}){
  if(track?.kind==='drums' && track.name==='ドラム')return tr("ドラム")
  if(track?.name==='合奏')return tr("合奏")
  return track?.name??''
}
// Keep the stored section name intact for the planner and for section references.
export function sectionLabel(name=''){
  if(name==='全曲'||name==='選択範囲')return tr(name)
  const number=/^区間 ([1-9]\d*)$/.exec(name)?.[1]
  return number?tr("区間 {0}").replace('{0}',number):name
}
interface Asset {
  id:string; wav:string; tokens?:string; duration:number; seed?:number; ditSeed?:number
  prompt?:string; dit?:string; model?:string;sourceAsset?:string;sourceIn?:number;sourceOut?:number;tokenDuration?:number
  score?:string;scoreStart?:number;scoreDuration?:number
}
type Take = {takeGroup?:string; take?:string; active?:boolean}
export interface Clip extends Span,Take {
  id:string; track:string; asset:string; in:number; out:number; gain?:number
  fadeIn?:number; fadeOut?:number; locked?:boolean; mute?:boolean
}
interface Prompt extends Span,Take {
  id:string; track:string; ar?:string; dit?:string; draftAr?:string; draftDit?:string
  sourcePrompt?:string; draftSource?:string; draftAutoAr?:boolean; draftAutoDit?:boolean
  songAr?:string; songDit?:string
  alpha?:number; history?:number; section?:string; instrument?:string; cue?:string; leadBars?:number
  lockAr?:boolean; lockDit?:boolean; draftLockAr?:boolean; draftLockDit?:boolean; aiAr?:string; aiDit?:string
}
export const kinds = ['hat','snare','kick','fill'] as const
export interface Hit {id:string; time:number; kind:typeof kinds[number]; track:string; asset:string; velocity:number; mute?:boolean;guide?:boolean;pan?:number}
interface Point {time:number; value:number}
export const params = {
  get gain(){return [tr("音量"),-48,12,0,'dB'] as const},get lowpass(){return [tr("フィルター"),80,20000,20000,'Hz'] as const},get reverb(){return [tr("残響"),0,1,0,''] as const},
  get delay(){return [tr("ディレイ"),0,1,0,''] as const},get duck(){return [tr("ダッキング"),0,1,0,''] as const},get alpha(){return ['α',0,1,0,''] as const},get history(){return [tr("参照履歴"),0,32,4,tr("小節")] as const}
} as const
export type Param = keyof typeof params
export interface Project {
  version:2; title:string; bpm:number; meter:string; key?:string; duration:number; mode?:string; rate?:number; peak?:number;_rendered?:string
  master:string; plan:{tracks?:{id?:string;name:string;cue?:string}[];concept?:string;prompt?:string;editedPrompt?:string;intent?:string;dit?:string;draftAr?:string;draftDit?:string;source?:string}
  sections:Section[]; tracks:Track[]; assets:Asset[]; clips:Clip[]; prompts:Prompt[]; drums:Hit[]
  automation:{track:string;param:Param;points:Point[]}[]
  history:Record<string,unknown>[]
}
export interface Codes {rate:number; codes:number[]}
export type Method = 'ar'|'dit'|'edit'
export type Strategy = 'cover'|'cover_style'|'score'|'free'|'style'
export type StyleSource = {id:string;file:string;parts:{name:string;start:number;frames:number}[]}
export type StyleRange = {id:string;part:number;offset:number;frames:number}
export type Job = {track:string;start:number;end:number;method:'ar'|'dit';seed:number;ar:string;dit:string;history:number;alpha:number;fade:number;strategy?:Strategy;style?:StyleRange}
type SongRun = Omit<Job,'method'|'ar'|'dit'|'strategy'|'style'>
export const usesStyle=(strategy:Strategy)=>strategy==='cover_style'||strategy==='style'
export const usesScore=(strategy:Strategy)=>strategy==='cover'||strategy==='cover_style'||strategy==='score'
export const strategyLabels=()=>({
  cover:tr("カバー生成"),cover_style:tr("カバー＋スタイル参照"),score:tr("楽譜＋元の演奏"),
  free:tr("通常の再生成"),style:tr("スタイル参照")
})
export function takeOptions(preference:Strategy,score:{available:boolean;reason:string},end:number){
  const cover=score.available&&end<=600
  const available={cover,cover_style:cover,score:score.available,free:true,style:true}
  const recommended:Strategy=cover?'cover':score.available?'score':'free'
  const strategy=available[preference]?preference:recommended
  const reason=score.reason||(!cover?tr("カバーは選択の終わりが曲頭から600秒以内の場合に使えます。"):'')
  return {available,strategy,recommended,reason}
}
export type Proposal = {instrument:string;section:number;name:string;ar:string;dit:string;lockAr:boolean;lockDit:boolean;aiAr?:string;aiDit?:string}
export function proposalLabel(item:Proposal){
  const drums=item.section===-1
  const instrument=drums?tr("ドラム"):trackLabel({name:item.instrument})
  return instrument+'　·　'+(drums?tr("打点用素材"):sectionLabel(item.name))
}
// null requests an ACE caption. A string supplies context without requesting that role.
export type TakeRow = Span & {source:string;ar:string|null;dit:string|null}
export type TakePlan = {track:string;seed:number;rows:TakeRow[];wholeSong?:boolean}
export type Part = {cue?:string;rest?:boolean}
export type Instrument = {name:string;cue:string;seed:number;range?:Span;parts:Record<string,Part>;instructions?:Proposal[]}
type ComposeSection = {name:string;bars:number;cue:string;alpha?:number;lead_bars?:number;parts?:Record<string,Part>;drums?:string}
export type Compose = {title:string;prompt:string;bpm:number;meter:string;duration:number;composition_mode:string;ending_mode?:'natural'|'legacy';seed:number;structure?:ComposeSection[];instructions?:Proposal[];instruments?:{name:string;cue:string}[];drum_mode?:'ace'|'hits';keyscale?:string}
export type Focus={range:Span;position:number;trackId:string;clipId:string;hitId:string;sectionId:string}
export type Loaded = {model:Project; filename?:string; dirty?:boolean;focus?:Focus}
type ListItem = {id:string;name:string;detail:string}
export type Library = {recent:ListItem[]; recovery:ListItem[];pending:boolean;ready:boolean}
export type Action = 'open'|'import'|'recent'|'recovery'|'pending'|'new'|'save'|'saveAs'|'render'|'regenerate'|'regenerate_song'|'add_track'|'preview'
export type Request = {op:Action; id?:string; options?:Compose; model?:Project; job?:Job; runs?:SongRun[]; instrument?:Instrument}
export type MMAPI = {
  pickStyle:()=>Promise<StyleSource|null>
  language:(choice?:import('./i18n.ts').Choice)=>Promise<import('./i18n.ts').LanguageState>
  propose:(options:Compose,rethink:boolean,manual?:boolean)=>Promise<Proposal[]>
  proposeTrack:(model:Project,instrument:Instrument,rethink:boolean,manual:boolean)=>Promise<Proposal[]>
  proposeTake:(model:Project,take:TakePlan)=>Promise<Proposal[]>
  run:(req:Request)=>Promise<Loaded|null>
  library:()=>Promise<Library>
  media:(id:string,kind:'wav'|'tokens')=>Promise<Uint8Array>
  preview:(m:Project)=>Promise<Uint8Array>
  autosave:(m:Project|null,focus?:Focus)=>Promise<void>
  cancel:()=>Promise<void>
  confirm:()=>Promise<number>
  close:()=>Promise<void>
  credit:()=>Promise<void>
  events:(fn:(event:string,text?:string)=>void)=>()=>void
}
declare global { interface Window {music:MMAPI} }
export const uid=()=>crypto.randomUUID().slice(0,18)
export const round=(n:number)=>Math.round(n*1e6)/1e6
export const clamp=(n:number,a:number,b:number)=>Math.min(b,Math.max(a,n))
export const len=(s:Span)=>round(s.end-s.start)
export const within=(s:Span,t:number)=>s.start<=t && t<s.end
export const overlaps=(a:Span,b:Span)=>a.start<b.end-1e-6&&b.start<a.end-1e-6
export const active=(c:Take)=>c.active!==false
export const net=(c:Clip)=> (c.out-c.in)/(c.end-c.start)
export const sourceAt=(c:Clip,t:number)=>round(c.in+clamp(t-c.start,0,len(c))*net(c))
export const asset=(p:Project,id?:string)=>p.assets.find(a=>a.id===id)
export const tokenRatio=(p:Project,c:Clip)=>{
  const a=asset(p,c.asset)
  return a?.tokenDuration?a.tokenDuration/a.duration:1
}
// Match song_form.read_score(header_only=True). Changes of meter after K: are part of the music.
function scoreClock(text:string){
  if(typeof text!=='string'||new TextEncoder().encode(text).length>65536||
    /[\x00-\x08\x0b\x0c\x0e-\x1f]|<\/?(?:abc|think)>|<\|[^|]*\|>/i.test(text))return
  const lines=text.trim().replace(/\r\n?/g,'\n').split('\n')
  const k=lines.findIndex(line=>line.startsWith('K:'))
  if(k<0||!lines.slice(k+1).some(line=>line.includes('|')))return
  const head=lines.slice(0,k+1)
  if(head.some(line=>line.trim()&&!/^(?:[A-Za-z]:|%)/.test(line)))return
  function field(tag:string){
    const matches=head.filter(line=>line.startsWith(tag+':'))
    return matches.length===1?matches[0].slice(2).trim():''
  }
  const meter=field('M'),bpm=Number(/^(?:1\/4\s*=\s*)?([1-9]\d{0,2})(?:\.0+)?$/.exec(field('Q'))?.[1])
  if(!(bpm>0&&bpm<=300)||!/^([1-9]\d?\/(?:2|4|8|16))$/.test(meter)||
    !/^1\/(?:1|2|4|8|16|32|64)$/.test(field('L'))||!/^[A-G][#♯b♭]?\s*(?:m|min|minor|maj|major)?$/.test(field('K')))return
  return {meter,bpm}
}

// Keep in sync with mm_takes.score_source via test/fixture/score-state.json.
export function scoreState(p:Project,track:string,r:Span,bank?:ReadonlyMap<string,{tokens?:Codes}>){
  const clips=p.clips.filter(c=>c.track===track&&c.start<r.end-1e-7).sort((a,b)=>a.start-b.start)
  const groups=new Map<string,Clip[]>()
  for(const c of clips){
    if(c.end<=r.start+1e-7)continue
    if(!groups.has(c.asset))groups.set(c.asset,[])
    groups.get(c.asset)!.push(c)
  }
  function covers(rows:Clip[]){
    let cursor=r.start
    for(const c of rows){
      if(c.start>cursor+.0001)break
      cursor=Math.max(cursor,c.end)
      if(cursor>=r.end-.0001)return true
    }
    return false
  }
  const current=(c:Clip)=>active(c)&&!c.mute
  const candidates=p.assets.filter(a=>a.score&&a.tokens&&groups.has(a.id)).reverse()
    .sort((a,b)=>Number(groups.get(b.id)!.some(current))-Number(groups.get(a.id)!.some(current)))
  let reason=tr("選択範囲全体に対応する楽譜と演奏トークンがありません。")
  for(const a of candidates){
    const rows=groups.get(a.id)!,origin=a.scoreStart??0
    if(!covers(rows))continue
    if(!Number.isFinite(origin)||!covers(rows.filter(c=>Math.abs(c.start-origin-c.in)<=.0001&&Math.abs(c.end-origin-c.out)<=.0001))){
      reason=tr("移動・複製・伸縮した演奏は楽譜と位置が合いません。")
      continue
    }
    const head=scoreClock(a.score!)
    if(!head){reason=tr("元の楽譜の先頭を読み取れません。");continue}
    if(head.bpm!==p.bpm||head.meter!==p.meter){reason=tr("曲のテンポまたは拍子が楽譜の先頭と異なります。");continue}
    const assets=new Map(p.assets.map(a=>[a.id,a]))
    const gap={available:false,reason:tr("曲の頭から選択範囲までの演奏トークンが途切れています。")}
    let cursor=0
    for(const c of clips){
      if(c.start>=r.start-1e-7)break
      if(!current(c)||c.end<=1e-7)continue
      const src=assets.get(c.asset)
      if(!src?.tokens||c.start>cursor+.0001)return gap
      const to=Math.min(c.end,r.start)
      const count=bank?.get(c.asset)?.tokens?.codes.length
      if(to>cursor&&count!=null&&sourceAt(c,to)*25*(src.tokenDuration??src.duration)/src.duration>count+1)return gap
      cursor=Math.max(cursor,to)
    }
    return cursor<r.start-.0001?gap:{available:true,reason:''}
  }
  return {available:false,reason}
}
export const bar=(p:Pick<Project,'bpm'|'meter'>)=>{
  const [n,d]=p.meter.split('/').map(Number)
  return 60/p.bpm*(n||4)*4/(d||4)
}
export const beatAt=(p:Project,t:number)=>{
  const pos=t/bar(p)+1e-7
  return Math.floor(pos)+1+tr(" 小節  ")+(Math.floor(pos%1*Number(p.meter.split('/')[0]))+1)+tr(" 拍")
}
export function time(t:number) {
  const cs=Math.max(0,Math.round(t*100))
  return [Math.floor(cs/6000),Math.floor(cs/100)%60,cs%100].map(n=>String(n).padStart(2,'0')).join(':').replace(/:(\d\d)$/,'.$1')
}
export function normalize(input:Project):Project {
  const p=structuredClone(input)
  if (p.version!==2||!(p.duration>0)||!Number.isFinite(p.duration)) throw Error(tr("プロジェクトの形式や長さを確認してください。"))
  p.bpm=p.bpm>0?p.bpm:120; p.meter||='4/4'; p.plan??={}; p.sections??=[];p.clips??=[];p.tracks??=[];p.assets??=[]
  p.prompts??=[];p.drums??=[];p.automation??=[];p.history??=[]
  p.sections.sort((a,b)=>a.start-b.start)
  for (const c of p.clips) {c.in??=0;c.out??=c.in+len(c)}
  for (const a of p.automation) a.points.sort((a,b)=>a.time-b.time)
  return p
}
export function curve(p:Project,track:string,param:Param) {
  return p.automation.find(e=>e.track===track&&e.param===param)?.points||[]
}
export function valueAt(points:Point[],t:number,fallback:number) {
  if(!points.length)return fallback
  const i=points.findIndex(e=>e.time>=t)
  if(i<0)return points.at(-1)!.value
  if(!i)return points[0].value
  const a=points[i-1],b=points[i]
  return a.value+(b.value-a.value)*clamp((t-a.time)/(b.time-a.time||1),0,1)
}
export function point(p:Project,track:string,param:Param,t:number,v:number|null,oldTime=t) {
  let entry=p.automation.find(e=>e.track===track&&e.param===param)
  if(!entry) {entry={track,param,points:[]};p.automation.push(entry)}
  entry.points=entry.points.filter(e=>Math.abs(e.time-t)>1e-5&&Math.abs(e.time-oldTime)>1e-5)
  if(v!==null)entry.points.push({time:round(t),value:round(clamp(v,params[param][1],params[param][2]))})
  entry.points.sort((a,b)=>a.time-b.time)
  if(!entry.points.length)p.automation=p.automation.filter(e=>e!==entry)
}
// The numeric control changes a whole transition. The automation lane still edits individual points.
export function setContrast(p:Project,track:string,r:Span,v:number){
  const a=r.start
  const boundary=p.sections.find(q=>Math.abs(q.start-a)<1e-5)
  if(!boundary){point(p,track,'alpha',a,v);return}
  const next=p.prompts.filter(q=>q.track===track&&isPromptActive(p,q)&&q.start>a+1e-5).map(q=>q.start)
  const b=round(Math.min(a+1,boundary.end,r.end,p.duration,...next))
  if(b-a<.002)return
  const pts=curve(p,track,'alpha')
  const left=valueAt(pts,round(a-.001),0),right=valueAt(pts,b,0)
  const line=p.automation.find(q=>q.track===track&&q.param==='alpha')
  if(line)line.points=line.points.filter(t=>t.time<a||t.time>b)
  if(a>=.001)point(p,track,'alpha',a-.001,left)
  point(p,track,'alpha',a,v)
  point(p,track,'alpha',b-.001,v)
  point(p,track,'alpha',b,right)
}
export function isPromptActive(p:Project,q:Prompt){
  return active(q)&&(!q.takeGroup||!q.take||p.clips.some(c=>active(c)&&c.takeGroup===q.takeGroup&&c.take===q.take))
}
function promptAt(p:Project,track:string,t:number) {
  return p.prompts.findLast(q=>q.track===track&&isPromptActive(p,q)&&within(q,t))
}
export function instructions(p:Project,track:string,t:number) {
  const q=promptAt(p,track,t), c=p.clips.find(c=>c.track===track&&active(c)&&within(c,t)), a=asset(p,c?.asset)
  const ar=q?.ar||a?.prompt||p.plan.prompt||'', dit=q?.dit||a?.dit||p.plan.dit||''
  return {ar,dit,draftAr:q?.draftAr??ar,draftDit:q?.draftDit??dit,
    alpha:valueAt(curve(p,track,'alpha'),t,q?.alpha??0),
    history:valueAt(curve(p,track,'history'),t,q?.history??4)}
}
export function draft(p:Project,track:string,r:Span,k:'draftAr'|'draftDit',text?:string) {
  const lock=k==='draftAr'?'draftLockAr':'draftLockDit'
  const auto=k==='draftAr'?'draftAutoAr':'draftAutoDit'
  updatePrompts(p,track,r,{[k]:text,[lock]:text===undefined?undefined:true,[auto]:undefined})
}
export function updatePrompts(p:Project,track:string,r:Span,patch:Partial<Prompt>|((q:Prompt)=>Partial<Prompt>)){
  // Keep every individual generation record even when several prompts share a draft.
  const apply=(q:Prompt)=>({...q,...(typeof patch==='function'?patch(q):patch)})
  const touched:Span[]=[]
  p.prompts=p.prompts.flatMap(q=>{
    if(q.track!==track||!isPromptActive(p,q)||!overlaps(q,r))return [q]
    const segment=trim(q,Math.max(q.start,r.start),Math.min(q.end,r.end))
    segment.id=q.id
    touched.push(segment)
    return [...outside(q,r),apply(segment)]
  })
  let cursor=r.start
  for(const next of [...touched.sort((a,b)=>a.start-b.start),{start:r.end,end:r.end}]){
    if(cursor<next.start-1e-6)p.prompts.push(apply({id:uid(),track,start:cursor,end:next.start}))
    cursor=Math.max(cursor,next.end)
  }
}
// A new brief invalidates previews, but never discards a hand-edited or pinned caption.
function clearPreviews(q:Prompt){
  const patch:Partial<Prompt>={}
  for(const role of ['Ar','Dit'] as const){
    if(!q[`draftAuto${role}`])continue
    patch[`draftAuto${role}`]=undefined
    if(!(q[`draftLock${role}`]??q[`lock${role}`])){
      patch[`draft${role}`]=undefined
      patch[`draftLock${role}`]=undefined
    }
  }
  return patch
}
export function sourceDraft(p:Project,track:string,r:Span,text?:string){
  updatePrompts(p,track,r,q=>({draftSource:text,...clearPreviews(q)}))
}
export function compositionPrompt(p:Project){
  return p.plan.prompt||p.plan.intent||''
}
export function globalPrompt(p:Project){
  return p.plan.editedPrompt??compositionPrompt(p)
}
export function setGlobalPrompt(p:Project,text:string){
  if(text===globalPrompt(p))return
  if(text===compositionPrompt(p))delete p.plan.editedPrompt
  else p.plan.editedPrompt=text
  // This is project metadata. Keep all section edges, local briefs and actual take captions.
  const targets=new Set(p.tracks.filter(t=>!t.overdub&&t.kind!=='drums').map(t=>t.id))
  for(const q of p.prompts){
    if(targets.has(q.track)&&(q.draftAutoAr||q.draftAutoDit))Object.assign(q,clearPreviews(q))
  }
}
export function promptSource(p:Project,q:Prompt,start=q.start,gap=false){
  const track=p.tracks.find(t=>t.id===q.track)
  const section=p.sections.find(s=>within(s,start))
  const instrument=p.plan.tracks?.find(t=>t.id===q.track||t.name===q.instrument)
  const part=track?.overdub?undefined:section?.parts?.[instrument?.name||q.instrument||track?.name||'']
  const song=globalPrompt(p)
  // Some projects copy the global brief onto their sections.
  const inherited=section?.cue===compositionPrompt(p)
  const sectionCue=track?.overdub||inherited?'':section?.cue||''
  const partCue=q.cue||part?.cue||''
  const trackCue=instrument?.cue||''
  const local=q.sourcePrompt||partCue||sectionCue||trackCue
  const fallback=track?.overdub?instrument?.name||q.instrument:song||(p.plan.editedPrompt==null?q.instrument:'')
  const original=local||fallback||''
  const source=q.draftSource??original
  const scope=q.draftSource!=null?'draft':part?.rest&&!q.sourcePrompt&&!q.cue?'rest':
    gap&&track?.overdub?'empty':
    !track?.overdub&&song&&!local?'global':
    q.sourcePrompt?'take':partCue?'part':sectionCue?'section':trackCue?'track':'empty'
  return {section,sectionCue,partCue,trackCue,original,source,scope}
}
function promptSpans(p:Project,track:string,r:Span,boundaries:number[]){
  const prompts=p.prompts.filter(q=>q.track===track&&isPromptActive(p,q)&&overlaps(q,r))
  const points=[...new Set([r.start,r.end,...boundaries,...prompts.flatMap(q=>[Math.max(q.start,r.start),Math.min(q.end,r.end)])])].sort((a,b)=>a-b)
  return points.slice(0,-1).map((start,i)=>{
    const span={start,end:points[i+1]},item=prompts.findLast(q=>within(q,start))
    const q:Prompt=item??{id:'gap-'+start,track,...span}
    return {q,span,...promptSource(p,q,start,!item)}
  })
}
// Section edges belong to the display grid. They must not create extra ACE calls.
export function localPrompts(p:Project,track:string,r:Span={start:0,end:p.duration}){
  const edges=p.sections.flatMap(s=>[s.start,s.end]).filter(t=>t>r.start&&t<r.end)
  return promptSpans(p,track,r,edges)
}
export function promptRows(p:Project,track:string,r:Span,method:Method,wholeSong=false){
  const t=p.tracks.find(t=>t.id===track)
  const usesSong=!t?.overdub&&t?.kind!=='drums'
  const song=globalPrompt(p),originalSong=compositionPrompt(p)
  const spans=wholeSong?localPrompts(p,track,r):promptSpans(p,track,r,[])
  return spans.map(row=>{
    const {q,span,section}=row
    const {start}=span
    const d=instructions(p,track,start)
    const lockAr=method==='dit'||(q.draftLockAr??q.lockAr??false),lockDit=q.draftLockDit??q.lockDit??false
    const ar=method==='dit'?d.ar:d.draftAr,dit=d.draftDit
    // A DiT-only take may still use an AR performance from an earlier global brief.
    const changed=(prior?:string)=>q.draftSource!=null||(usesSong&&(prior??originalSong)!==song)
    const needAr=!lockAr&&((changed(q.songAr)&&!q.draftAutoAr)||!ar.trim())
    const needDit=!lockDit&&((changed(q.songDit)&&!q.draftAutoDit)||!dit.trim())
    return {...row,name:section?.name,ar,dit,lockAr,lockDit,needAr,needDit}
  })
}
export function takeRequests(rows:ReturnType<typeof promptRows>,mode:'auto'|'both'|'ar'|'dit'):TakeRow[]{
  return rows.flatMap(row=>{
    const {span,source,ar,dit,needAr,needDit,lockAr,lockDit}=row
    const askAr=mode==='auto'?needAr:mode!=='dit'&&!lockAr
    const askDit=mode==='auto'?needDit:mode!=='ar'&&!lockDit
    // A pending caption from the superseded brief is not approved context.
    return askAr||askDit?[{...span,source,ar:askAr?null:needAr?'':ar,dit:askDit?null:needDit?'':dit}]:[]
  })
}
// Keep one performance across adjacent sections. Gaps, protected clips and existing
// take groups are boundaries of their own so that old takes can still be auditioned.
export function songPlan(p:Project){
  const tracks=[]
  let problem=p.duration>1200?tr("全曲の再生成は20分以内の曲に対応しています。"):''
  for(const t of p.tracks){
    if(t.kind==='drums'||t.overdub||t.mute)continue
    const clips=p.clips.filter(c=>c.track===t.id&&active(c))
    const rests=localPrompts(p,t.id).filter(row=>row.scope==='rest').map(row=>row.span)
    const edges=[...new Set([...clips,...rests].flatMap(x=>[x.start,Math.min(p.duration,x.end)]))].sort((a,b)=>a-b)
    const spans:Span[]=[]
    let group:string|undefined
    for(const [i,start] of edges.slice(0,-1).entries()){
      const end=edges[i+1],here=clips.filter(c=>within(c,start))
      if(!here.length||here.some(c=>c.locked||c.mute)||rests.some(r=>within(r,start)))continue
      const next=here[0].takeGroup,last=spans.at(-1)
      if(last?.end===start&&group===next)last.end=end
      else spans.push({start,end})
      group=next
    }
    if(!spans.length)continue
    const rows=spans.flatMap(span=>{
      const parts=promptRows(p,t.id,span,'ar',true)
      if(len(span)<.08||parts.some(({span:r})=>Math.round((r.end-span.start)*25)<=Math.round((r.start-span.start)*25))){
        problem||=trackLabel(t)+tr(" に短すぎる区間があります。25 Hz の境界と演奏範囲を確認してください。")
      }
      return parts
    })
    const requests=takeRequests(rows,'both')
    if(requests.some(r=>!r.source.trim()))problem||=trackLabel(t)+tr(" の全体または局所プロンプトを入力してください。")
    if(rows.some(r=>r.lockAr&&!r.ar.trim()||r.lockDit&&!r.dit.trim()))problem||=trackLabel(t)+tr(" の空の指示の固定を解除してください。")
    tracks.push({track:t,spans,rows,requests})
  }
  if(!tracks.length)problem=tr("再生成できる演奏がありません。固定やミュート、休止を確認してください。")
  return {tracks,problem}
}
export function songRuns(p:Project,plan:ReturnType<typeof songPlan>,seed:number,fade:number):SongRun[]{
  let index=0
  return plan.tracks.flatMap(({track,spans,rows})=>spans.flatMap(span=>{
    // ACE accepts 15,000 tokens per run. Split long performances without asking
    // the planner for a second caption when a single section crosses this limit.
    const chunks:Span[]=[]
    let start=span.start
    while(span.end-start>600){
      const boundary=rows.findLast(r=>r.span.end>start+300&&r.span.end<=start+580)
      const end=boundary?.span.end??round(start+580)
      chunks.push({start,end});start=end
    }
    chunks.push({start,end:span.end})
    return chunks
  }).map(span=>{
    const {alpha,history}=instructions(p,track.id,span.start)
    return {...span,track:track.id,seed:(seed+index++)>>>0,fade,alpha,history}
  }))
}
export function applyProposals(p:Project,track:string,rows:TakeRow[],answers:Proposal[]){
  if(answers.length!==rows.length)throw Error(tr("ACE の提案数が一致しません。"))
  rows.forEach((row,i)=>{
    const answer=answers[i]
    const patch:Partial<Prompt>={}
    for(const role of ['Ar','Dit'] as const){
      const k=role==='Ar'?'ar':'dit'
      if(row[k]!==null)continue
      if(!answer[k]?.trim())throw Error(tr("ACE の指示が空です。"))
      patch[`draft${role}`]=answer[k]
      patch[`draftLock${role}`]=false
      patch[`draftAuto${role}`]=true
    }
    updatePrompts(p,track,row,patch)
  })
}
export function shortPrompt(text:string,others:string[]){
  let offset=0
  for(const match of text.matchAll(/[.。！？!?]\s*/g)){
    const end=match.index+match[0].length
    if(text.length-end<8||!others.some(s=>s!==text&&s.startsWith(text.slice(0,end))))break
    offset=end
  }
  return text.slice(offset)
}
export function choose(p:Project,group:string,take:string) {
  if(!p.clips.some(c=>c.takeGroup===group&&c.take===take))throw Error(tr("テイクが見つかりません。"))
  if(p.clips.some(c=>c.takeGroup===group&&c.locked&&active(c)))throw Error(tr("固定を解除してください。"))
  for(const c of [...p.clips,...p.prompts]) if(c.takeGroup===group&&c.take)c.active=c.take===take
}
export function trim<T extends Clip|Prompt>(e:T,start:number,end:number):T {
  const x={...e,id:uid(),start:round(start),end:round(end)}
  if('in'in e && 'in'in x) {
    x.in=sourceAt(e,start);x.out=sourceAt(e,end)
    x.fadeIn=round(clamp((e.fadeIn||0)-(start-e.start),0,len(x)))
    x.fadeOut=round(clamp((e.fadeOut||0)-(e.end-end),0,len(x)))
  }
  return x
}
function outside<T extends Clip|Prompt>(e:T,r:Span) {
  if(!overlaps(e,r))return [e]
  const a:T[]=[]
  if(e.start<r.start-1e-6)a.push(trim(e,e.start,r.start))
  if(e.end>r.end+1e-6)a.push(trim(e,r.end,e.end))
  return a
}
export function split(p:Project,id:string,t:number){
  const c=p.clips.find(c=>c.id===id)
  if(!c||c.locked||t<=c.start+.001||t>=c.end-.001)throw Error(tr("固定されていないクリップの内側に再生位置を移動してください。"))
  const b=trim(c,t,c.end)
  p.clips.splice(p.clips.indexOf(c),1,{...trim(c,c.start,t),id},b)
  return b
}
export function setLock(p:Project,track:string,r:Span,locked:boolean) {
  p.clips=p.clips.flatMap(c=>{
    if(c.track!==track||!active(c)||!overlaps(c,r)||!!c.locked===locked)return [c]
    const x=trim(c,Math.max(c.start,r.start),Math.min(c.end,r.end))
    return [...outside(c,r),{...x,id:c.id,locked}]
  }).sort((a,b)=>a.start-b.start)
}
export function changeClip(p:Project,id:string,start:number,end:number){
  const c=p.clips.find(e=>e.id===id)
  if(!c||c.locked||end-start<.005||start<0||end>p.duration+1e-6)throw Error(tr("クリップの位置または長さを確認してください。"))
  if(p.clips.some(e=>e!==c&&active(e)&&e.track===c.track&&e.locked&&overlaps(e,{start,end})))throw Error(tr("固定範囲と重なります。"))
  c.start=round(start);c.end=round(end)
  c.fadeIn=Math.min(c.fadeIn||0,len(c));c.fadeOut=Math.min(c.fadeOut||0,len(c))
}
export function transfer(p:Project,track:string,r:Span,dest:number,move:boolean) {
  dest=round(dest)
  const target={start:dest,end:round(dest+len(r))}
  if(dest<0||target.end>p.duration+1e-6)throw Error(tr("貼り付け先が曲の範囲を超えています。"))
  const items=p.clips.filter(c=>c.track===track&&active(c))
  const src=items.filter(c=>overlaps(c,r))
  if(!src.length)throw Error(tr("選択内にクリップがありません。"))
  if(items.some(c=>c.locked&&(overlaps(c,target)||move&&overlaps(c,r))))throw Error(tr("固定を解除してから実行してください。"))
  function place<T extends Clip|Prompt>(list:T[],match:(e:T)=>boolean) {
    const copy=list.filter(c=>match(c)&&overlaps(c,r)).map(c=>{
      const x=trim(c,Math.max(r.start,c.start),Math.min(r.end,c.end))
      x.start=round(x.start+dest-r.start);x.end=round(x.end+dest-r.start)
      delete x.takeGroup;delete x.take
      if('locked'in x)x.locked=false
      return x
    })
    return list.flatMap(e=>match(e)? (move?outside(e,r):[e]).flatMap(c=>outside(c,target)):[e]).concat(copy)
  }
  p.prompts=place(p.prompts,q=>q.track===track&&isPromptActive(p,q))
  p.clips=place(p.clips,c=>c.track===track&&active(c))
  return target
}
export function mark(p:Project,r:Span,name:string){
  if(len(r)<.01)throw Error(tr("範囲を選択してください。"))
  const m:Section={id:uid(),start:r.start,end:r.end,name,bars:round(len(r)/bar(p))}
  p.sections=p.sections.flatMap(s=>{
    if(!overlaps(s,r))return [s]
    const pieces:Section[]=[]
    if(s.start<r.start-1e-6)pieces.push({...s,end:r.start,bars:round((r.start-s.start)/bar(p))})
    if(s.end>r.end+1e-6)pieces.push({...s,id:pieces.length?uid():s.id,start:r.end,bars:round((s.end-r.end)/bar(p))})
    return pieces
  }).concat(m).sort((a,b)=>a.start-b.start)
  return m
}
// Reassemble every lane with the same piecewise-linear map. Gaps stay on the timeline.
export type SectionEdit='left'|'right'|'duplicate'|'resize'|'delete'|'insert'
export function arrange(p:Project,id:string,op:SectionEdit,width=bar(p)*4){
  type Piece=Span&{s?:Section;copy?:boolean;blank?:boolean;size?:number}
  const parts:Piece[]=[]
  let t=0
  for(const s of p.sections){
    if(s.start<t-1e-5)throw Error(tr("曲の構成で重なっている部分を整理してください。"))
    if(s.start-t>1e-6)parts.push({start:t,end:s.start})
    parts.push({s,start:s.start,end:s.end});t=s.end
  }
  if(p.duration-t>1e-6)parts.push({start:t,end:p.duration})
  const i=parts.findIndex(a=>a.s?.id===id)
  if(i<0&&op!=='insert')throw Error(tr("「曲の構成」から編集したい部分を選んでください。"))
  let newId=id
  if(op==='insert'){
    const s={id:uid(),start:0,end:width,name:tr("新しい展開"),bars:round(width/bar(p))}
    newId=s.id;parts.splice(i<0?parts.length:i+1,0,{start:0,end:width,s,blank:true})
  }else if(op==='duplicate'){
    newId=uid()
    parts.splice(i+1,0,{...parts[i],s:{...parts[i].s!,id:newId,name:parts[i].s!.name+' 2',variation_of:id},copy:true})
  }else if(op==='resize')parts[i].size=width
  else if(op==='delete'){parts.splice(i,1);newId=parts[i]?.s?.id||parts[i-1]?.s?.id||''}
  else {
    const j=i+(op==='right'?1:-1)
    if(!parts[j])throw Error(tr("これ以上移動できません。"))
    ;[parts[i],parts[j]]=[parts[j],parts[i]]
  }
  if(parts.some(e=>(e.size??len(e))<.001)||!parts.length)throw Error(tr("曲の長さが短すぎます。"))
  const clips:Clip[]=[],prompts:Prompt[]=[],drums:Hit[]=[],sections:Section[]=[]
  const auto=p.automation.map(e=>({...e,points:[] as Point[]}))
  const groupMap=new Map<string,string>()
  t=0
  for(const part of parts) {
    const dt=part.size??len(part), rate=dt/len(part), end=round(t+dt)
    const map=(x:number)=>round(t+(x-part.start)*rate)
    if(part.s) {
      const section={...part.s,start:t,end,bars:round(dt/bar(p))}
      if(t!==part.start||rate!==1||part.copy) {delete section.detected;delete section.detectedAt}
      sections.push(section)
    }
    if(!part.blank){
      function entry<T extends Clip|Prompt>(c:T):T {
        const x=trim(c,Math.max(c.start,part.start),Math.min(c.end,part.end))
        if(!part.copy&&c.start>=part.start)x.id=c.id
        x.start=map(x.start);x.end=map(x.end)
        if('in'in x){x.fadeIn=round((x.fadeIn||0)*rate);x.fadeOut=round((x.fadeOut||0)*rate)}
        if(part.copy&&x.takeGroup){
          if(!groupMap.has(x.takeGroup))groupMap.set(x.takeGroup,uid())
          x.takeGroup=groupMap.get(x.takeGroup)
        }
        return x
      }
      for(const c of p.clips)if(overlaps(c,part))clips.push(entry(c))
      for(const q of p.prompts)if(overlaps(q,part))prompts.push(entry(q))
      for(const d of p.drums)if(within(part,d.time))drums.push({...d,id:part.copy?uid():d.id,time:map(d.time)})
      p.automation.forEach(({points},j)=>{
        if(!points.length)return
        const prev=auto[j].points
        const startValue=valueAt(points,part.start,0)
        if(prev.at(-1)?.time===t){
          if(prev.at(-1)!.value===startValue)prev.pop()
          else {
            const before=round(t-.00001)
            const value=valueAt(prev,before,0)
            prev[prev.length-1]={time:before,value}
          }
        }
        prev.push({time:t,value:startValue})
        for(const x of points)if(x.time>part.start&&x.time<part.end)prev.push({...x,time:map(x.time)})
        prev.push({time:end,value:valueAt(points,part.end,0)})
      })
    }
    t=end
  }
  Object.assign(p,{clips,drums,prompts,sections,automation:auto,duration:t})
  return sections.find(s=>s.id===newId)
}
