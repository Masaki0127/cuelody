import {locale,tr} from './i18n.ts'
import {useEffect,useMemo,useRef,useState,type CSSProperties,type PointerEvent as PE,type ReactNode} from 'react'
import {Activity,AudioLines,Barcode,Drum,Globe,GripVertical,LockKeyhole,MessageSquareText,Piano,ScanLine,SlidersHorizontal,Sparkles,SquaresUnite,Timer} from 'lucide-react'
import {trackLabel,sectionLabel,active,bar,clamp,globalPrompt,isPromptActive,kinds,len,localPrompts,net,overlaps,params,round,sourceAt,time,valueAt,within,tokenRatio,shortPrompt,strategyLabels,usesScore} from './model.ts'
import type {Clip,Span,Track} from './model.ts'
import {amp,envelope,muted,sources} from './audio.ts'
import {Btn,sectionColor} from './controls.tsx'
import {ParameterSelect} from './inspector.tsx'
import type {Studio} from './studio.ts'
type Props={s:Studio}
const teal='#5ae2c3',gold='#f4b570',blue='#76bfff',purple='#b29bfa'
type Lane='ruler'|'region'|'wave'|'hits'|'prompts'|'generated'|'tokens'|'auto'
type Target=Lane|'move'|'start'|'end'
type Drag={target:Target;a:number;b:number;v:number;id?:string;kind?:typeof kinds[number];orig?:number;moved:boolean}
function Canvas({draw}:{draw:(ctx:CanvasRenderingContext2D,w:number,h:number)=>void}){
  const ref=useRef<HTMLCanvasElement>(null)
  useEffect(()=>{
    const c=ref.current!
    function paint(){
      const {width,height}=c.getBoundingClientRect(),d=window.devicePixelRatio||1
      if(!width||!height)return
      c.width=Math.round(width*d);c.height=Math.round(height*d)
      const ctx=c.getContext('2d')!
      ctx.scale(d,d);draw(ctx,width,height)
    }
    const obs=new ResizeObserver(paint);obs.observe(c);paint();return ()=>obs.disconnect()
  },[draw])
  return <canvas ref={ref} />
}
const place=(s:Studio,r:Span):CSSProperties=>({left:(r.start-s.left)/s.width*100+'%',width:len(r)/s.width*100+'%'})
const tone=(color:string):CSSProperties=>({'--tone':color} as CSSProperties)
function Wave({s,track,preview}:{s:Studio;track:Track;preview?:Clip[]}){
  const color=track.kind==='drums'?gold:teal
  return <Canvas draw={(ctx,w,h)=>{
    const top=preview?1:15,bottom=preview?1:4,mid=(top+h-bottom)/2,height=(h-bottom-top)*.49,dx=s.width/w
    const up=new Float32Array(Math.ceil(w)),down=new Float32Array(up.length)
    const clips=preview||sources(s.audible,track.id)
    for(const c of clips){
      if(c.end<s.left||c.start>s.left+s.width||c.mute)continue
      const peaks=s.bank.get(c.asset)?.peaks
      if(!peaks)continue
      const first=Math.max(0,Math.floor((c.start-s.left)/dx)),end=Math.min(w,Math.ceil((c.end-s.left)/dx))
      for(let i=first;i<end;i++){
        const t=Math.max(c.start,s.left+i*dx),g=envelope(c,t)*amp(track.gain)
        const [a,b]=peaks.get(sourceAt(c,t),dx*net(c))
        up[i]+=b*g;down[i]+=a*g
      }
    }
    ctx.fillStyle=color;ctx.globalAlpha=.3;ctx.fillRect(0,mid,w,.7);ctx.globalAlpha=.92
    const peak=up.reduce((v,x,i)=>Math.max(v,x,-down[i]),0)
    const scale=height/(Math.min(1,Math.max(.15,peak)))
    for(let i=0;i<w;i++)if(up[i]||down[i]){
      const a=Math.min(height,scale*up[i]),b=Math.min(height,-scale*down[i])
      ctx.fillRect(i,mid-a,1,Math.max(1,a+b))
    }
  }}/>
}
function TrackLabel({s,track:t}:Props&{track:Track}){
  const drums=t.kind==='drums',color=drums?gold:teal
  const Icon=drums?Drum:t.id==='keys'?Piano:AudioLines
  return <div className={'label trackLabel '+(s.trackId===t.id?'selected':'')} style={tone(color)} onClick={()=>s.selectTrack(t.id)}>
    <div className="row"><Icon/><strong>{trackLabel(t)}</strong><span className="grow"/>
      {(['mute','solo'] as const).map(k=><Btn key={k} className={'ms '+k} tip={trackLabel(t)+(k==='mute'?tr("をミュート"):tr("をソロ"))} on={!!t[k]}
        onClick={e=>{e.stopPropagation();s.edit(tr("トラック設定"),p=>{p.tracks.find(a=>a.id===t.id)![k]=!t[k]})}}>{k==='mute'?'M':'S'}</Btn>)}
    </div>
    <div className="row"><input type="range" min="-48" max="12" step="0.5" title={trackLabel(t)+tr(" 音量")} aria-label={trackLabel(t)+tr(" 音量")} value={t.gain||0}
      onChange={e=>s.edit(tr("音量調整"),p=>{p.tracks.find(a=>a.id===t.id)!.gain=Number(e.target.value)},'gain'+t.id)}/>
      <small>{(t.gain||0)>0?'+':''}{+(t.gain||0).toFixed(1)} dB</small></div>
  </div>
}
function Ruler({s}:Props){
  return <Canvas draw={(ctx,w,h)=>{
    const unit=bar(s.model),n=unit/s.width*w
    const every=2**Math.max(0,Math.ceil(Math.log2(61/n)))
    const small=n>240?1/4:n>65?1:every/4
    ctx.textBaseline='middle'
    for(let i=Math.ceil(s.left/unit/small)*small;i*unit<=s.left+s.width;i+=small){
      const x=(i*unit-s.left)/s.width*w
      ctx.fillStyle='#415060';ctx.fillRect(x,0,1,i%every?5:h)
      if(i%every===0){
        ctx.fillStyle='#d8e1eb';ctx.font='bold 12px Consolas';ctx.fillText(String(i+1),x+6,10)
        ctx.font='11px Consolas';ctx.fillStyle='#95a5b9';ctx.fillText((unit*i).toFixed(2),x+6,25)
      }
    }
  }}/>
}
function Marks({s}:Props){
  return <Canvas draw={(ctx,w,h)=>{
    const dh=h/4
    for(let j=1;j<4;j++){ctx.fillStyle='#ffffff10';ctx.fillRect(0,dh*j,w,.75)}
    for(const e of s.model.drums){
      const x=(e.time-s.left)/s.width*w
      if(x< -5||x>w+5)continue
      const y=dh*kinds.indexOf(e.kind)+1
      ctx.fillStyle=e.id===s.hitId?'white':e.guide?'#a1a8b0':gold
      ctx.globalAlpha=e.mute?.2:clamp((e.velocity||.3)+.05,.3,1)
      ctx.fillRect(x,y,clamp(w/s.width*.035,2,8),dh-2)
    }
  }}/>
}
function Tokens({s}:Props){
  return <Canvas draw={(ctx,w,h)=>{
    for(const c of s.audible.clips)if(c.track===s.trackId&&active(c)){
      const tokens=s.bank.get(c.asset)?.tokens
      if(!tokens)continue
      const hz=tokenRatio(s.model,c)*tokens.rate, l=(c.start-s.left)/s.width*w,r=(c.end-s.left)/s.width*w
      ctx.fillStyle=c.locked?'#98a5b3':blue
      for(let i=Math.max(0,Math.ceil(l));i<Math.min(w,r);){
        const t=sourceAt(c,s.left+i*s.width/w),ix=Math.floor(t*hz+1e-7)
        const next=Math.max(i+1,Math.round(l+((ix+1)/hz-c.in)/net(c)*w/s.width))
        const code=tokens.codes[ix]
        if(code!==undefined) {
          ctx.globalAlpha=.22+.75*(code/32768)
          const d=(h-9)*(.26+.74*(code%31/30))
          ctx.fillRect(i,h-4-d,Math.max(1,Math.min(r,next)-i-1),d)
        }
        i=next
      }
      ctx.globalAlpha=.9;ctx.fillRect(l,3,1,h-6)
    }
  }}/>
}
function Auto({s}:Props){
  return <Canvas draw={(ctx,w,h)=>{
    const [,lo,hi,base]=params[s.parameter],points=s.points
    const x=(t:number)=>(t-s.left)/s.width*w,y=(v:number)=>h-6-(v-lo)/(hi-lo)*(h-12)
    ctx.strokeStyle='#f29dbd';ctx.lineWidth=1.5
    if(!points.length){ctx.setLineDash([4,4]);ctx.globalAlpha=.5}
    ctx.beginPath();ctx.moveTo(0,y(valueAt(points,s.left,base)))
    for(const p of points)if(p.time>=s.left&&p.time<=s.left+s.width)ctx.lineTo(x(p.time),y(p.value))
    ctx.lineTo(w,y(valueAt(points,s.left+s.width,base)));ctx.stroke()
    ctx.lineTo(w,h);ctx.lineTo(0,h);ctx.closePath();ctx.fillStyle='#e979aa13';ctx.fill()
    for(const p of points){
      ctx.beginPath();ctx.arc(x(p.time),y(p.value),p.time===s.selectedPoint?5:3.5,0,Math.PI*2)
      ctx.fillStyle=p.time===s.selectedPoint?'white':'#f29dbd';ctx.fill()
    }
  }}/>
}
function LaneRow({s,type,label,track,children,tip,regions}:{s:Studio;type:Lane;label:ReactNode;track?:Track;children?:ReactNode;tip:string;regions?:Span[]}){
  const [drag,setDrag]=useState<Drag>()
  const dragRef=useRef<Drag|undefined>(undefined)
  const ref=useRef<HTMLDivElement>(null)
  const trackId=track?.id||s.trackId
  function coords(e:PE){
    const r=ref.current!.getBoundingClientRect()
    const t=clamp(s.left+(e.clientX-r.left)/r.width*s.width,0,s.model.duration),y=clamp((e.clientY-r.top)/r.height,0,.999)
    const [,low,high]=params[s.parameter]
    const step=s.parameter==='history'||s.parameter==='lowpass'?1:.01
    const v=round(Math.round((low+(high-low)*clamp((r.bottom-e.clientY-6)/(r.height-12),0,1))/step)*step)
    return {t,q:s.quantize(t,e.altKey),v,tol:7/r.width*s.width,kind:kinds[Math.floor(y*4)]}
  }
  function begin(e:PE){
    if(e.button>0||s.busy)return
    e.preventDefault()
    const {t,v,kind,tol}=coords(e)
    const d:Drag={a:t,b:t,target:type,moved:false,v}
    if(type==='wave'){
      const c=s.model.clips.findLast(c=>c.track===trackId&&active(c)&&within(c,t))
      if(c){
        d.id=c.id
        if(!c.locked&&!e.shiftKey){
          const header=e.clientY-ref.current!.getBoundingClientRect().top<17
          if(Math.abs(t-c.start)<tol*.7)d.target='start'
          else if(Math.abs(t-c.end)<tol*.7)d.target='end'
          else if(header)d.target='move'
        }
      }
    }
    if(type==='hits'){
      d.kind=kind
      const hit=s.model.drums.find(h=>h.kind===kind&&Math.abs(h.time-t)<tol)
      d.id=hit?.id
    }
    if(type==='auto')d.orig=s.points.find(x=>Math.abs(x.time-t)<tol)?.time
    dragRef.current=d;ref.current!.setPointerCapture(e.pointerId)
  }
  function hover(e:PE){
    const {t,q,v,tol,kind}=coords(e)
    const d=dragRef.current
    if(!d){
      if(type==='tokens'){
        const c=s.model.clips.find(c=>active(c)&&c.track===s.trackId&&within(c,t))
        const codes=c&&s.bank.get(c.asset)?.tokens
        if(c&&codes){
          const i=Math.floor(sourceAt(c,t)*codes.rate*tokenRatio(s.model,c)+1e-7)
          ref.current!.title=c.asset+'  #'+i+'   '+(codes.codes[i]??'—')+'   /   '+time(t)
        }else ref.current!.title=tip
      }
      return
    }
    if(Math.abs(t-d.a)>tol*.45||Math.abs(d.v-v)>.05&&type==='auto')d.moved=true
    if(!d.moved)return
    d.b=q;d.v=v;d.kind=kind
    setDrag({...d})
  }
  function proposed(d:Drag,c:Clip){
    if(d.target==='move'){
      const a=clamp(round(c.start+s.quantize(d.b)-s.quantize(d.a)),0,s.model.duration-len(c))
      return {start:a,end:round(a+len(c))}
    }
    return d.target==='start'?{start:Math.min(c.end-.005,d.b),end:c.end}:{start:c.start,end:Math.max(c.start+.005,d.b)}
  }
  function finish(e:PE){
    const d=dragRef.current
    if(!d)return
    dragRef.current=undefined;setDrag(undefined)
    const {q,t,v,kind}=coords(e)
    if(type==='auto'){
      if(d.orig!==undefined&&!d.moved){s.selectedPoint=d.orig;s.focus('auto')}
      else s.setPoint(q,v,d.orig)
      return
    }
    if(type==='hits'){
      if(d.id){
        s.hitId=d.id;s.trackId=s.drums!.id;s.kind=kind
        if(d.moved)s.edit(tr("打点移動"),p=>{const h=p.drums.find(h=>h.id===d.id)!;h.time=q;h.kind=kind})
        s.focus('drums')
      }else s.addHit(q,kind)
      return
    }
    const c=s.model.clips.find(c=>c.id===d.id)
    if(d.moved){
      if(c&&d.target!=='wave'){
        const r=proposed(d,c);s.trackId=c.track;s.change(r.start,r.end,c.id);s.focus('clip')
      }else{
        const a=s.quantize(d.a,e.altKey)
        if(Math.abs(a-q)>.002)s.select({start:Math.min(a,q),end:Math.max(a,q)},trackId)
        if(type==='tokens')s.focus('tokens')
        if(type==='prompts')s.showPrompt('source')
        if(type==='generated')s.focus('prompt')
      }
    }else if(type==='ruler'||type==='region')s.seek(q)
    else if(type==='wave'){
      if(c)s.select(c,trackId,false,c.id)
      else s.select(s.range,trackId,false)
      s.seek(q);s.focus('clip')
    }else if(type==='prompts'||type==='generated'){
      s.showPrompt(type==='prompts'?'source':s.promptTab,regions?.findLast(a=>within(a,t)))
    }else if(type==='tokens'){
      const c=s.model.clips.find(c=>active(c)&&c.track===s.trackId&&within(c,t))
      if(c)s.select(c,trackId,false,c.id)
      s.seek(t);s.focus('tokens')
    }
  }
  function context(e:React.MouseEvent){
    e.preventDefault()
    const {t,tol,kind}=coords(e as PE)
    if(type==='auto'){
      const x=s.points.find(x=>Math.abs(x.time-t)<tol)
      if(x)s.setPoint(x.time,null)
    }
    if(type==='hits'){
      const h=s.model.drums.find(h=>h.kind===kind&&Math.abs(h.time-t)<tol)
      if(h){s.hitId=h.id;s.removeHit()}
    }
  }
  const clip=s.model.clips.find(c=>c.id===drag?.id)
  const r=drag&&(clip&&drag.target!=='wave'?proposed(drag,clip):{start:Math.min(drag.a,drag.b),end:Math.max(drag.a,drag.b)})
  return <div className={'lane '+type}>{label}<div className="bed" ref={ref} onPointerDown={begin} onPointerMove={hover} onPointerUp={finish}
    onPointerCancel={()=>{dragRef.current=undefined;setDrag(undefined)}} onContextMenu={context} title={tip}>
    {children}
    {r&&drag&&<div className="ghost" style={place(s,r)}><span>{type==='auto'?drag.v:time(r.start)+' – '+time(r.end)}</span></div>}
  </div></div>
}
function RowLabel({children,onClick,color}:{children:ReactNode;onClick?:()=>void;color?:string}){
  return <div className="label" style={color?tone(color):undefined} onClick={onClick}>{children}</div>
}
function PromptLanes({s}:Props){
  const p=s.model,global=globalPrompt(p),tab=s.promptTab
  const local=useMemo(()=>localPrompts(p,s.trackId),[p,s.trackId])
  const view={start:s.left,end:s.left+s.width}
  // Clip the label to the viewport but keep the full time span for selection.
  const visible=(r:Span)=>place(s,{start:Math.max(r.start,view.start),end:Math.min(r.end,view.end)})
  const role=s.tab==='prompt'&&s.track?.kind!=='drums'&&(tab==='ar'||tab==='dit')?tab:null
  const generated=role?p.prompts.filter(q=>q.track===s.trackId&&isPromptActive(p,q)):[]
  const captions=generated.map(q=>role&&q[role]||'')
  const openGlobal=()=>s.showPrompt('global')
  return <>
    <div className="lane globalPrompt">
      <RowLabel color={teal} onClick={openGlobal}><Globe/>{tr("全体プロンプト")}<small>{p.plan.editedPrompt!=null?tr("編集済"):tr("全曲")}</small></RowLabel>
      <div className="bed">
        <button className="strip words" data-scope={global?'song':'empty'} aria-pressed={s.tab==='prompt'&&tab==='global'}
          title={global||tr("クリックして全体プロンプトを入力")} onClick={openGlobal}>{global||tr("全体の指示なし")}</button>
      </div>
    </div>
    <LaneRow s={s} type="prompts" regions={local.map(row=>row.span)} tip={tr("クリックで区間を選択 ・ ドラッグで範囲選択")}
      label={<RowLabel color={purple} onClick={()=>s.showPrompt('source')}><MessageSquareText/>{tr("局所プロンプト")}<small title={trackLabel(s.track)}>{trackLabel(s.track)}</small></RowLabel>}>
      {local.map(({span,scope,source,section,sectionCue,partCue,trackCue})=>{
        if(!overlaps(span,view))return null
        const text=scope==='rest'?tr("休止"):scope==='global'?tr("全体を参照"):scope==='empty'?tr("局所指定なし"):
          scope==='draft'?tr("下書き ・ ")+(source||tr("未入力")):scope==='track'?tr("楽器共通 ・ ")+source:source
        const title=[sectionLabel(section?.name)+'  '+time(span.start)+' – '+time(span.end),text,
          sectionCue&&sectionCue!==source&&tr("区間全体　")+sectionCue,
          partCue&&partCue!==source&&tr("楽器の指示　")+partCue,
          trackCue&&trackCue!==source&&tr("楽器共通　")+trackCue].filter(Boolean).join('\n')
        return <button key={span.start} title={title} className="strip words" data-scope={scope} style={visible(span)}
          aria-pressed={s.tab==='prompt'&&tab==='source'&&overlaps(span,s.range)}
          onClick={()=>s.showPrompt('source',span)}>{text}</button>
      })}
    </LaneRow>
    {role&&<LaneRow type="generated" s={s} regions={generated} tip={tr("クリックで生成用の指示を編集 ・ ドラッグで範囲選択")}
      label={<RowLabel color={gold}><Sparkles/>{role==='ar'?tr("AR 演奏"):tr("DiT 音声化")}</RowLabel>}>
      {!generated.length&&<span className="emptyline">{tr("このトラックには指示がありません")}</span>}
      {generated.map((q,i)=>{
        if(!overlaps(q,view))return null
        const draft=role==='ar'?q.draftAr:q.draftDit
        return <button key={q.id} title={draft??captions[i]} className="strip words" style={visible(q)}
          aria-pressed={overlaps(q,s.range)} onClick={()=>s.showPrompt(role,q)}>
          {draft!=null?tr("下書き ・ ")+draft:shortPrompt(captions[i]||tr("未指定"),captions)}
        </button>
      })}
    </LaneRow>}
  </>
}
function Lanes({s}:Props){
  const p=s.model,r=s.range,view={start:s.left,end:s.left+s.width},ref=s.method!=='edit'?s.reference:r.start
  const vis=(span:Span)=>overlaps(span,view)
  const strip=(start:number,end:number,text:string,cls:string)=>end>start&&<div className={'strip '+cls} style={place(s,{start,end})}>{text}</div>
  const strategy=s.method==='ar'?s.takeOptions.strategy:undefined
  const operation=strategy?strategyLabels()[strategy]:s.method==='dit'?tr("トークン固定 ・ 音声化"):tr("編集範囲")
  const context=s.method==='dit'||strategy&&usesScore(strategy)?'DiT':tr("履歴参照")
  return <>
    <LaneRow s={s} type="ruler" label={<RowLabel><Timer/><div>{tr("小節")}<small>{tr("秒")}</small></div></RowLabel>} tip={tr("クリックでシーク ・ ドラッグで範囲選択 ・ Alt でスナップ解除")}><Ruler s={s}/></LaneRow>
    <LaneRow s={s} type="region" label={<RowLabel><ScanLine/>{tr("処理範囲")}</RowLabel>} tip={tr("ドラッグで範囲を変更 ・ 両端は接続部")}>
      {strip(0,ref,tr("固定"),'fixed')}{strip(ref,r.start,context,'reference')}
      {strip(r.start,r.end,operation+'  '+len(r).toFixed(2)+' s','range')}
      {strip(r.end,p.duration,tr("固定"),'fixed')}
      {s.method!=='edit'&&[r.start,r.end-s.fade/1000].map((a,i)=><div key={i} className="join" style={place(s,{start:a,end:a+s.fade/1000})}/>)}
    </LaneRow>
    {p.tracks.map(t=><LaneRow key={t.id} type="wave" s={s} track={t} label={<TrackLabel s={s} track={t}/>} tip={tr("本体をドラッグして範囲選択 ・ 上辺で移動 ・ 左右端で伸縮 ・ S で分割")}>
      <div className={'waveLayer '+(muted(s.audible,t.id)?'muted':'')} style={tone(t.kind==='drums'?gold:teal)}>
        {s.audible.clips.filter(c=>c.track===t.id&&active(c)&&vis(c)).map(c=>
          <div key={c.id} className={'clipbox '+(s.clipId===c.id?'active ':'')+(c.locked?'locked ':'')+(c.mute?'muted':'')} style={place(s,c)}>
            <div className="cliphead">{c.locked?<LockKeyhole/>:<GripVertical/>}<span>{c.take?'TAKE '+c.take+' ・ ':''}{t.overdub?t.name:c.asset}</span></div>
            {!!c.fadeIn&&<div className="fadeIn" style={{width:100*c.fadeIn/len(c)+'%'}}/>}
            {!!c.fadeOut&&<div className="fadeOut" style={{width:100*c.fadeOut/len(c)+'%'}}/>}
          </div>)}
        <Wave s={s} track={t}/>
      </div>
    </LaneRow>)}
    {s.drums&&<LaneRow s={s} type="hits" label={<RowLabel color={gold} onClick={()=>s.selectTrack(s.drums!.id)}><Activity/>{tr("打点")}<small>H / S / K / F</small></RowLabel>} tip={tr("上からハット・スネア・キック・フィル ｜ クリックで追加・選択、ドラッグで移動、右クリックで削除")}><Marks s={s}/></LaneRow>}
    <PromptLanes s={s}/>
    <LaneRow type="tokens" s={s} label={<RowLabel color={blue} onClick={()=>s.focus('tokens')}><Barcode/>{tr("音楽トークン")}<small>25 Hz</small></RowLabel>} tip={tr("ポインターでコードを表示 ・ ドラッグで範囲を指定")}>
      {s.audible.clips.some(c=>active(c)&&c.track===s.trackId&&s.bank.get(c.asset)?.tokens)?<Tokens s={s}/>:<span className="emptyline">{tr("トークンなし")}</span>}
    </LaneRow>
    <LaneRow type="auto" s={s} label={<RowLabel color="#f29dbd"><SlidersHorizontal/><ParameterSelect s={s} label={tr("オートメーション")}/></RowLabel>} tip={tr("クリックで制御点を追加 ・ ドラッグで移動 ・ 右クリックで削除")}><Auto s={s}/></LaneRow>
  </>
}
export function Timeline({s}:Props){
  const p=s.model
  const scroll=useRef<HTMLDivElement>(null)
  const [gutter,setGutter]=useState(0)
  useEffect(()=>{
    const el=scroll.current!
    const watcher=new ResizeObserver(()=>setGutter(el.offsetWidth-el.clientWidth))
    watcher.observe(el)
    return ()=>watcher.disconnect()
  },[])
  useEffect(()=>{
    scroll.current?.querySelector('.trackLabel.selected')?.scrollIntoView({block:'nearest'})
  },[p.tracks.length,s.trackId])
  const rows=useMemo(()=><Lanes s={s}/>,[p,s.bank,s.audible,s.range,s.trackId,s.hitId,s.clipId,s.method,s.preference,s.zoom,s.offset,s.fade,s.parameter,s.selectedPoint,s.promptTab,s.tab,locale])
  const pos=(s.position-s.left)/s.width*100
  const barSize=bar(p)/s.width*100
  return <div className="timeline">
    <div className="lane map" style={{marginRight:gutter}}>
      <RowLabel><SquaresUnite/>{tr("曲の構成")}<small>{p.sections.length}</small></RowLabel>
      <div className="bed">
        {p.sections.map((q,i)=><button key={q.id} title={sectionLabel(q.name)+'  '+time(q.start)+' – '+time(q.end)} aria-pressed={q.id===s.sectionId}
          className="section" style={{...tone(sectionColor(i)),left:q.start/p.duration*100+'%',width:len(q)/p.duration*100+'%'}}
          onClick={()=>{s.select(q);if(s.zoom>1)s.magnify(s.zoom,q.start+len(q)*.5)}}>
          {len(q)/p.duration>.085&&<span>{String(i+1).padStart(2,'0')}</span>}{sectionLabel(q.name)}
        </button>)}
        {s.zoom>1&&<div className="viewport" style={{left:s.left/p.duration*100+'%',width:100/s.zoom+'%'}}/>}
        <div className="cursor" style={{left:s.position/p.duration*100+'%'}}/>
      </div>
    </div>
    <div className="scroll" ref={scroll}>
      <div className="lanes" onWheel={e=>{
        if(e.ctrlKey)s.magnify(s.zoom*(e.deltaY<0?1.4:.714))
        else if(e.shiftKey||e.deltaX){s.offset=clamp(s.left+(e.deltaX||e.deltaY)*s.width/1200,0,p.duration-s.width);s.emit()}
      }}>
        <div className="over grid" style={{backgroundSize:Math.max(.16,barSize)+'% 100%',backgroundPositionX:Math.abs(100-barSize)<1e-6?'0':-s.left/s.width*100/(1-Math.max(.16,barSize)/100)+'%'}}>
          <div className="selection" style={place(s,s.range)}/>
        </div>
        {rows}
        <div className="over front">{pos>=0&&pos<=100&&<div className="cursor" style={{left:pos+'%'}}/>}</div>
      </div>
    </div>
    {s.zoom>1&&<input type="range" className="pan" min={0} max={p.duration-s.width} step="any" value={s.left} aria-label={tr("タイムラインを横に移動")} onChange={e=>{s.offset=Number(e.target.value);s.emit()}}/>}
  </div>
}
