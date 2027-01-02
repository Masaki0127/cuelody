import {locale,tr} from './i18n.ts'
import {active,applyProposals,arrange,asset,bar,changeClip,choose,clamp,compositionPrompt,curve,draft,instructions,kinds,mark,normalize,overlaps,point,promptRows,round,scoreState,setContrast,setGlobalPrompt,setLock,songPlan,songRuns,sourceDraft,split,takeRequests,transfer,uid,updatePrompts,valueAt,within} from './model.ts'
import {takeOptions,trackLabel,usesStyle} from './model.ts'
import type {Action,Compose,Job,Library,Method,Param,Project,Request,SectionEdit,Span,Focus,TakeRow,Strategy,StyleSource,StyleRange} from './model.ts'
import {Player,decode,loadBank} from './audio.ts'
import type {Bank} from './audio.ts'
type Snapshot={model:Project;label:string;focus:Focus}
type Tab='prompt'|'clip'|'drums'|'tokens'|'auto'
const titles=():Record<Action,string>=>({open:tr("プロジェクトを開く"),import:tr("WAV を読み込む"),pending:tr("楽曲を開く"),recent:tr("楽曲を開く"),recovery:tr("編集内容を復元"),save:tr("保存中"),saveAs:tr("別名で保存"),render:tr("WAV 書出し"),add_track:tr("追加する楽器を生成中"),regenerate:tr("選択範囲を再生成中"),regenerate_song:tr("全曲を再生成中"),new:tr("新しい曲を作成中"),preview:tr("書出し音を準備中")})
export function seed(){return crypto.getRandomValues(new Uint32Array(1))[0]%2147483647}
export function errorText(e:unknown){
  return String(e).replace(/^Error: Error invoking remote method '[^']+': (Error: )?/,'').replace(/^Error: /,'')
}
export class Studio {
  revision=0
  listeners=new Set<()=>void>()
  subscribe=(fn:()=>void)=>{this.listeners.add(fn);return ()=>{this.listeners.delete(fn)}}
  snapshot=()=>this.revision
  emit=()=>{this.revision++;for(const cb of this.listeners)cb()}
  library:Library={ready:false,pending:false,recent:[],recovery:[]}
  model!:Project
  bank:Bank=new Map()
  player=new Player()
  filename=''
  saved?:Project
  get dirty(){return !!this.model&&this.saved!==this.model}
  past:Snapshot[]=[]
  future:Snapshot[]=[]
  private lastChange=''
  private timestamp=0
  private autosaveTimer=0
  private toastTimer=0
  private pending=false
  private ready=false
  private asking=false
  private backupState:''|'自動保存待ち'|'復元用に自動保存済み'=''
  get backup(){return this.backupState?tr(this.backupState):''}
  toast=''
  error=''
  busy?:Action|'pickStyle'
  private planning=false
  song?:{source:Project;plan:ReturnType<typeof songPlan>;preview?:Project;seed:number}
  progress=''
  cancelled=false
  dialog:''|'new'|'instrument'|'help'|'open'|'settings'|'section'|'transfer'|'song'=''
  sectionName=''
  target=0
  shift=false
  position=0
  range:Span={start:0,end:1}
  trackId=''
  sectionId=''
  clipId=''
  hitId=''
  kind:typeof kinds[number]='kick'
  sample=''
  velocity=.9
  method:Method='edit'
  tab:Tab='prompt'
  promptTab:'global'|'source'|'ar'|'dit'='source'
  takeTab:'takes'|'history'='takes'
  parameter:Param='gain'
  selectedPoint?:number
  loop=false
  volume=82
  zoom=1
  offset=0
  grid=4
  fade=55
  seed=seed()
  preference:Strategy='cover'
  styleSource?:StyleSource
  styleRange?:StyleRange
  preview?:AudioBuffer
  audition?:{group:string;take:string}
  private temp?:Project
  get playing(){return this.player.playing}
  get track(){return this.model.tracks.find(t=>t.id===this.trackId)??this.model.tracks[0]}
  get clip(){return this.model.clips.find(c=>c.id===this.clipId)}
  get section(){return this.model.sections.find(s=>s.id===this.sectionId)}
  get hit(){return this.model.drums.find(h=>h.id===this.hitId)}
  get points(){return curve(this.model,this.trackId,this.parameter)}
  get drums(){return this.model.tracks.find(t=>t.kind==='drums')}
  get detail(){return instructions(this.model,this.trackId,this.range.start)}
  get promptRows(){return promptRows(this.model,this.trackId,this.range,this.method)}
  get left(){return this.offset}
  get width(){return this.model.duration/this.zoom}
  get snap(){return this.grid?bar(this.model)/this.grid:0}
  get info(){return this.planning?tr("ACE が指示を作成中"):this.busy==='pickStyle'?tr("スタイル参照を読み込み中"):this.busy?titles()[this.busy]:''}
  get audible(){return this.temp||this.model}
  get canCancel(){return this.busy==='new'||this.busy==='regenerate_song'||this.busy==='regenerate'||this.busy==='add_track'}
  get reference(){return Math.max(0,this.range.start-this.detail.history*bar(this.model))}
  private scoreCache?:{model:Project;track:string;range:Span;bank:Bank;locale:string;score:ReturnType<typeof scoreState>}
  get takeOptions(){
    const cached=this.scoreCache
    if(!cached||cached.model!==this.model||cached.track!==this.trackId||cached.range!==this.range||cached.bank!==this.bank||cached.locale!==locale)
      this.scoreCache={model:this.model,track:this.trackId,range:this.range,bank:this.bank,locale,score:scoreState(this.model,this.trackId,this.range,this.bank)}
    return takeOptions(this.preference,this.scoreCache!.score,this.range.end)
  }
  setPassage(part:number,offset=0,frames=500){
    const src=this.styleSource
    if(!src?.parts[part])return
    const total=src.parts[part].frames
    offset=clamp(Math.round(offset),0,total-1)
    this.styleRange={id:src.id,part,offset,frames:clamp(Math.round(frames),1,Math.min(500,total-offset))}
    this.emit()
  }
  get hasHistory(){
    return this.range.start>0&&this.model.clips.some(c=>active(c)&&c.track===this.trackId&&
      c.start<this.range.start&&c.end>=this.range.start-.04&&asset(this.model,c.asset)?.tokens)
  }
  get usingTokens(){
    return this.model.clips.some(c=>active(c)&&c.track===this.trackId&&overlaps(c,this.range)&&asset(this.model,c.asset)?.tokens)
  }
  get locked(){return this.model.clips.some(c=>active(c)&&c.track===this.trackId&&overlaps(c,this.range)&&c.locked)}
  get disabledReason(){
    if(this.track?.kind==='drums')return tr("演奏トラックを選択してください")
    if(this.locked)return tr("選択に固定クリップが含まれます")
    if(this.method==='dit'&&!this.usingTokens)return tr("音声化には元のトークンが必要です")
    if(this.method==='ar'&&usesStyle(this.takeOptions.strategy)&&!this.styleRange)return tr("スタイル参照のファイルを選んでください。")
    for(const row of this.promptRows){
      if((row.needAr||row.needDit)&&!row.source.trim())return tr("元プロンプトを入力してください")
      if((row.lockDit&&!row.dit.trim())||(this.method==='ar'&&row.lockAr&&!row.ar.trim()))
        return tr("空の指示を入力するか、固定を解除してください")
    }
    return ''
  }
  async start(){
    window.music.events((event,text)=>{
      if(event==='progress'){this.progress=text||'';this.emit()}
      if(event==='pending'){
        if(this.busy||this.asking||!this.ready)this.pending=true
        else void this.run('pending')
      }
      if(event==='close')void this.close()
    })
    this.player.volume(this.volume)
    this.library=await window.music.library()
    this.ready=true
    if(this.library.pending||this.pending){this.pending=false;await this.run('pending')}
    this.emit()
    const frame=()=>{
      if(this.player.playing||this.wasPlaying){
        this.position=this.player.position;this.wasPlaying=this.playing
        if(this.zoom>1&&(this.position>this.left+this.width||this.position<this.left))this.offset=clamp(this.position-this.width*.08,0,this.model.duration-this.width)
        this.emit()
      }
      requestAnimationFrame(frame)
    }
    frame()
  }
  private wasPlaying=false
  notify(msg:string){
    this.toast=msg;clearTimeout(this.toastTimer)
    this.toastTimer=window.setTimeout(()=>{this.toast='';this.emit()},3600);this.emit()
  }
  fail(e:unknown){this.error=errorText(e);this.emit()}
  async openLibrary(){this.library=await window.music.library();this.dialog='open';this.emit()}
  private async allowClose(){
    if(this.asking)return false
    if(!this.dirty)return true
    this.asking=true
    try{
      const n=await window.music.confirm()
      if(n===0)return await this.run('save')
      return n===1
    }finally{this.asking=false}
  }
  async close(){
    if(this.busy){this.notify(tr("処理が終わってから閉じてください。"));return}
    if(await this.allowClose()){clearTimeout(this.autosaveTimer);this.player.stop();await window.music.close()}
  }
  async cancel(){if(this.canCancel){this.cancelled=true;this.emit();await window.music.cancel()}}
  private selection():Focus{
    const {range,position,trackId,clipId,hitId,sectionId}=this
    return {range:{start:range.start,end:range.end},position,trackId,clipId,hitId,sectionId}
  }
  private restore(f:Focus){
    if(!f?.range||!(f.range.start>=0&&f.range.end>f.range.start&&f.range.end<=this.model.duration)||
      !Number.isFinite(f.position)||!this.model.tracks.some(t=>t.id===f.trackId))return
    this.range=f.range;this.position=clamp(f.position,0,this.model.duration)
    this.trackId=f.trackId;this.sectionId=f.sectionId;this.clipId=f.clipId;this.hitId=f.hitId
  }
  private remember(){
    clearTimeout(this.autosaveTimer)
    this.backupState=this.dirty?"自動保存待ち":''
    this.autosaveTimer=window.setTimeout(async()=>{
      const m=this.model
      try{await window.music.autosave(this.dirty?m:null,this.selection())
        if(m===this.model){this.backupState=this.dirty?"復元用に自動保存済み":'';this.emit()}
      }catch(e){this.fail(tr("自動保存に失敗しました。")+errorText(e))}
    },380)
  }
  async run(op:Action|'pickStyle',detail:Partial<Request>={}):Promise<boolean>{
    if(this.busy)return false
    const switching=['open','new','import','recovery','recent','pending'].includes(op)
    if(switching&&!await this.allowClose())return false
    this.pause();this.busy=op;this.progress='';this.cancelled=false;this.emit()
    try{
      if(op==='pickStyle'){
        const src=await window.music.pickStyle()
        if(!src)return false
        this.styleSource=src;this.setPassage(0)
        return true
      }
      if(op==='preview'){
        this.preview=await decode(await window.music.preview(this.model))
        this.clearAudition()
        this.play()
        return true
      }
      const res=await window.music.run({op,...detail,model:switching?undefined:this.model})
      if(!res)return false
      if(op==='render'){this.notify(res.filename+tr(" を書き出しました"));return true}
      if(op==='add_track'){
        const p=normalize(res.model),track=p.tracks.at(-1)!
        const first=p.clips.find(c=>c.track===track.id&&active(c))
        if(!first||this.model.tracks.some(t=>t.id===track.id))throw Error(tr("追加した演奏を読み込めませんでした。"))
        const bank=await loadBank(p,this.bank,msg=>{this.progress=msg;this.emit()})
        this.dialog='';this.bank=bank
        this.commit(p,track.name+tr(" を追加"))
        this.mode('edit');this.tab='prompt';this.promptTab='source';this.takeTab='takes';this.parameter='gain'
        this.select({start:first.start,end:p.prompts.find(q=>q.track===track.id)?.end??first.end},track.id,true,first.id)
        const note=p.tracks.some(t=>t.solo)?tr("　聴くにはソロを解除してください。"):
          (p.peak??0)>1?tr("　音量が上限を超えています。フェーダーで調整してください。"):''
        this.notify(track.name+tr(" を追加しました。")+note)
        return true
      }
      this.dialog=''
      if(!switching&&op!=='regenerate'){
        this.model=normalize(res.model);this.filename=res.filename||this.filename;this.saved=this.model
        clearTimeout(this.autosaveTimer);this.backupState=''
        this.notify(this.filename+tr(" を保存しました"))
        return true
      }
      const p=normalize(res.model)
      if(switching){
        clearTimeout(this.autosaveTimer)
        this.saved=res.dirty?undefined:p;this.filename=res.filename||''
        this.past=[];this.future=[];this.lastChange=''
        this.model=p;this.preview=undefined;this.clearAudition();this.bank=new Map()
        this.position=0;this.loop=false;this.zoom=1;this.offset=0;this.promptTab='source'
        this.preference='cover';this.styleRange=undefined;this.styleSource=undefined;this.scoreCache=undefined
        this.trackId=p.tracks.find(t=>t.kind!=='drums')?.id||p.tracks[0]?.id||''
        this.tab='prompt';this.method='edit';this.hitId='';this.sample='';this.parameter=p.mode==='continuous'?'alpha':'gain';this.selectedPoint=undefined
        const alternate=p.clips.find(c=>active(c)&&c.track===this.trackId&&c.takeGroup&&p.clips.some(x=>x.takeGroup===c.takeGroup&&x.take!==c.take))
        const s=alternate?p.sections.find(q=>q.start===alternate.start&&q.end===alternate.end)??alternate:p.sections[0]??{start:0,end:p.duration}
        this.select(s,this.trackId,false)
        if(res.focus)this.restore(res.focus)
        this.remember()
      }else{
        this.commit(p,tr("選択範囲を再生成"));this.seed=seed();this.takeTab='takes'
        this.select(this.range)
      }
      document.title=p.title+'  —  Cuelody'
      this.bank=await loadBank(p,this.bank,s=>{this.progress=s;this.emit()})
      if(op==='regenerate')this.notify(tr("新しいテイクを採用しました。テイク比較から切り替えられます。"))
      return true
    }catch(e){this.fail(e);return false}
    finally{
      this.busy=undefined;this.emit()
      if(this.pending&&!this.asking){this.pending=false;void this.run('pending')}
    }
  }
  compose(options:Compose){void this.run('new',{options})}
  openSong(){
    if(this.busy)return
    this.pause()
    this.song={source:this.model,plan:songPlan(this.model),seed:this.seed}
    this.dialog='song';this.emit()
  }
  async regenerateSong(reviewOnly=false){
    const song=this.song
    if(!song||song.source!==this.model||this.busy||song.plan.problem)return
    this.busy='regenerate_song';this.progress='';this.cancelled=false;this.emit()
    try{
      if(!song.preview){
        this.planning=true
        const next=structuredClone(song.source)
        for(const [i,{track,requests}] of song.plan.tracks.entries()){
          if(!requests.length)continue
          this.progress=trackLabel(track)+tr(" の演奏と音声化の指示を作成中");this.emit()
          const answers=await window.music.proposeTake(song.source,{track:track.id,seed:(song.seed+i)>>>0,rows:requests,wholeSong:true})
          if(this.cancelled||song.source!==this.model)return
          applyProposals(next,track.id,requests,answers)
        }
        song.preview=next
      }
      if(reviewOnly)return
      this.planning=false;this.progress=tr("全トラックの演奏を準備中");this.emit()
      const runs=songRuns(song.preview,song.plan,song.seed,this.fade/1000)
      const result=await window.music.run({op:'regenerate_song',model:song.preview,runs})
      if(!result||this.cancelled||song.source!==this.model)return
      const p=normalize(result.model)
      const bank=await loadBank(p,this.bank,msg=>{this.progress=msg;this.emit()})
      if(this.cancelled)return
      this.bank=bank;this.dialog='';this.song=undefined
      this.commit(p,tr("全曲を再生成"));this.seed=seed();this.takeTab='takes';this.method='edit'
      this.select(this.range,this.trackId,false)
      this.notify(tr("全曲を再生成しました。テイク比較で元の演奏を確認できます。"))
    }catch(e){this.fail(e)}
    finally{
      this.busy=undefined;this.planning=false;this.emit()
      if(this.pending&&!this.asking){this.pending=false;void this.run('pending')}
    }
  }
  async regenerate(){
    if(this.busy||this.method==='edit')return
    if(this.disabledReason){this.notify(this.disabledReason);return}
    const rows=takeRequests(this.promptRows,'auto')
    if(rows.length&&!await this.proposeTake(rows,false))return
    const q=this.detail
    const job:Job={track:this.trackId,start:this.range.start,end:this.range.end,method:this.method==='dit'?'dit':'ar',
      seed:Math.trunc(this.seed),ar:this.method==='dit'?q.ar:q.draftAr,dit:q.draftDit,alpha:q.alpha,history:q.history,fade:this.fade/1000}
    if(job.method==='ar'){
      job.strategy=this.takeOptions.strategy
      if(usesStyle(job.strategy))job.style=this.styleRange
    }
    void this.run('regenerate',{job})
  }
  private commit(p:Project,label:string,key=''){
    if(!key||this.lastChange!==key||Date.now()-this.timestamp>1000){
      this.past.push({model:this.model,label,focus:this.selection()})
      if(this.past.length>80)this.past.shift()
    }
    this.timestamp=Date.now();this.lastChange=key;this.future=[]
    this.apply(p)
  }
  private apply(p:Project,focus?:Focus){
    const on=this.playing
    if(on)this.pause()
    this.model=p;this.preview=undefined;this.clearAudition()
    if(focus)this.restore(focus)
    this.position=clamp(this.position,0,p.duration)
    this.range={start:clamp(this.range.start,0,Math.max(0,p.duration-.005)),end:Math.min(this.range.end,p.duration)}
    this.offset=clamp(this.offset,0,p.duration-this.width)
    if(!this.section)this.sectionId=p.sections.find(s=>within(s,this.range.start))?.id||''
    if(!this.clip||!active(this.clip))this.clipId=p.clips.find(c=>c.track===this.trackId&&active(c)&&within(c,this.range.start))?.id||''
    if(on)this.play()
    this.remember();this.emit()
  }
  edit(label:string,fn:(p:Project)=>void,key=''){
    if(this.busy)return
    try{
      const p=structuredClone(this.model);fn(p)
      if(p.duration>3600||p.duration<=0)throw Error(tr("楽曲の長さを確認してください。"))
      this.commit(p,label,key)
    }catch(e){this.fail(e)}
  }
  undo(redo=false){
    if(this.busy)return
    const e=(redo?this.future:this.past).pop()
    if(!e)return
    const stash=redo?this.past:this.future
    stash.push({model:this.model,label:e.label,focus:this.selection()});this.lastChange='';this.apply(e.model,e.focus)
    this.notify(e.label+(redo?tr(" をやり直しました"):tr(" を取り消しました")))
  }
  select(r:Span,track=this.trackId,seek=true,clip=''){
    if(!this.model)return
    const end=clamp(round(r.end),Math.min(.002,this.model.duration),this.model.duration)
    this.range={start:clamp(round(r.start),0,Math.max(0,end-.001)),end}
    this.trackId=track
    this.sectionId=this.model.sections.find(s=>within(s,this.range.start))?.id||''
    this.clipId=clip||this.model.clips.find(c=>c.track===track&&active(c)&&within(c,this.range.start))?.id||''
    this.hitId='';this.selectedPoint=undefined;this.lastChange=''
    if(seek)this.seek(this.range.start)
    else this.emit()
  }
  mode(m:Method){this.method=m;if(m==='dit'&&this.parameter==='alpha'){this.parameter='gain';this.selectedPoint=undefined}if(m!=='edit'){this.tab='prompt';this.promptTab='source'};this.emit()}
  focus(tab:Tab){this.tab=tab;if(['clip','drums','tokens'].includes(tab))this.method='edit';this.emit()}
  showPrompt(tab:Studio['promptTab'],span?:Span){
    if(this.busy)return
    this.promptTab=tab
    this.tab='prompt'
    if(span)this.select(span)
    else this.emit()
  }
  selectTrack(id:string){
    this.select(this.range,id,false)
    if(this.track.kind==='drums')this.focus('drums')
    else if(this.tab==='drums')this.focus('clip')
  }
  quantize(t:number,bypass=false){return clamp(round(!this.snap||bypass?t:Math.round(t/this.snap)*this.snap),0,this.model.duration)}
  magnify(z:number,center=this.position){
    this.zoom=clamp(z,1,Math.max(1,Math.min(4096,this.model.duration/.12)))
    this.offset=clamp(center-this.width*.5,0,this.model.duration-this.width)
    this.emit()
  }
  play(){this.player.play(this.audible,this.bank,this.position,this.loop?this.range:undefined,this.preview);this.emit()}
  pause(){if(this.playing)this.position=this.player.stop();this.emit()}
  toggle(){this.playing?this.pause():this.play()}
  seek(t:number){
    this.position=clamp(t,0,this.model.duration)
    if(this.playing)this.play()
    else this.emit()
  }
  repeat(){this.loop=!this.loop;if(this.playing)this.play();this.emit()}
  clearAudition(){this.temp=undefined;this.audition=undefined}
  compare(group:string,take:string,apply=false){
    try{
      if(apply){this.edit(tr("テイクを採用"),p=>choose(p,group,take));return}
      const p=structuredClone(this.model);choose(p,group,take)
      this.preview=undefined;this.audition={group,take};this.temp=p
      if(!this.playing||!within(this.range,this.position))this.position=this.range.start
      this.play()
    }catch(e){this.fail(e)}
  }
  resetListen(){this.clearAudition();this.preview=undefined;if(this.playing)this.play();this.emit()}
  async proposeTake(rows:TakeRow[],review=true){
    if(this.busy||!rows.length)return false
    const model=this.model,track=this.trackId
    this.pause();this.planning=true;this.busy='regenerate';this.progress=tr("元プロンプトを準備中");this.cancelled=false;this.emit()
    try{
      const answers=await window.music.proposeTake(model,{track,seed:review?seed():Math.trunc(this.seed),rows})
      if(this.cancelled||this.model!==model)return false
      const next=structuredClone(model)
      applyProposals(next,track,rows,answers)
      if(review)this.promptTab=rows.some(r=>r.ar===null)?'ar':'dit'
      this.commit(next,tr("ACE の指示を作成"))
      return true
    }catch(e){this.fail(e);return false}finally{this.planning=false;this.busy=undefined;this.emit()}
  }
  setSong(text?:string){
    this.edit(text==null?tr("全体プロンプトを原文に戻す"):tr("全体プロンプトを編集"),
      p=>setGlobalPrompt(p,text??compositionPrompt(p)),text==null?'':'songPrompt')
  }
  setSource(text?:string){
    this.edit(tr("元プロンプトを編集"),p=>sourceDraft(p,this.trackId,this.range,text),'source'+this.trackId+this.range.start)
  }
  setDraft(text?:string,span=this.range){
    const key=this.promptTab==='ar'?'draftAr':'draftDit'
    this.edit(tr("プロンプト編集"),p=>draft(p,this.trackId,span,key,text),key+this.trackId+span.start)
  }
  split(){
    this.edit(tr("波形分割"),p=>{const right=split(p,this.clipId,round(this.position));this.clipId=right.id})
    this.focus('clip')
  }
  change(start:number,end:number,id=this.clipId){
    this.edit(tr("クリップ移動・伸縮"),p=>{changeClip(p,id,start,end);this.clipId=id})
    if(this.clip)this.select(this.clip,this.trackId,false,id)
  }
  lock(){this.edit(tr("範囲の固定を変更"),p=>setLock(p,this.trackId,this.range,!this.locked))}
  transfer(){
    let r:Span|undefined
    this.edit(this.shift?tr("範囲を移動"):tr("範囲を複製"),p=>{r=transfer(p,this.trackId,this.range,this.target,this.shift)})
    if(r){this.dialog='';this.select(r)}
  }
  mark(){
    let r:Span|undefined
    this.edit(tr("構成を追加"),p=>{r=mark(p,this.range,this.sectionName.trim()||tr("新しい展開"))})
    if(r){this.dialog='';this.select(r)}
  }
  arrange(op:SectionEdit,width?:number){
    let r:Span|undefined
    this.edit(tr("構成を編集"),p=>{r=arrange(p,this.sectionId,op,width)})
    if(r)this.select(r)
    else if(!this.section)this.select({start:0,end:this.model.duration})
  }
  addHit(t:number,kind=this.kind){
    if(!this.drums)return
    const track=this.drums.id
    const id=this.sample||this.model.drums.find(h=>h.kind===kind&&!h.guide)?.asset||
      this.model.assets.find(a=>a.id.toLowerCase().includes(kind))?.id
    if(!id){this.focus('drums');this.notify(tr("打点に使うサンプルを選んでください。"));return}
    this.trackId=track;this.kind=kind
    const hitId=uid();this.hitId=hitId
    this.edit(tr("打点追加"),p=>{p.drums.push({id:hitId,time:round(clamp(t,0,p.duration-.0001)),kind,track,asset:id,velocity:this.velocity})})
    this.focus('drums')
  }
  removeHit(){this.edit(tr("打点削除"),p=>{p.drums=p.drums.filter(h=>h.id!==this.hitId)});this.hitId=''}
  setPoint(t:number,v:number|null,old=t){
    this.edit(tr("オートメーション編集"),p=>point(p,this.trackId,this.parameter,t,v,old))
    this.selectedPoint=v===null?undefined:round(t);this.focus('auto')
  }
  setting(k:'alpha'|'history',v:number){
    if(k==='alpha'&&this.model.automation.some(a=>a.track===this.trackId&&a.param==='alpha')){
      this.edit(tr("転換時の確率補正を変更"),p=>setContrast(p,this.trackId,this.range,v));return
    }
    if(this.model.automation.some(a=>a.track===this.trackId&&a.param===k&&a.points.length)){
      this.edit(tr("生成条件を変更"),p=>point(p,this.trackId,k,this.range.start,v));return
    }
    this.edit(tr("生成条件を変更"),p=>updatePrompts(p,this.trackId,this.range,{[k]:v}))
  }
  pointValue(t:number,base:number){return valueAt(this.points,t,base)}
}
