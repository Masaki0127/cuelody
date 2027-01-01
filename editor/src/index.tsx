import {useEffect,useState,useSyncExternalStore,type ReactNode} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowRight,AudioLines,ChevronDown,CircleHelp,Clock3,Disc3,Download,FileAudio,FilePlus2,FolderOpen,Headphones,History,LoaderCircle,Minus,Music2,Pause,Play,Plus,Redo2,Repeat2,Save,SaveAll,Scan,Settings2,Shuffle,SkipBack,Square,Trash2,Undo2,Volume2,WandSparkles,X} from 'lucide-react'
import {bar,beatAt,clamp,globalPrompt,instructions,len,round,time} from './model.ts'
import type {Compose,Instrument,Method,Proposal,Part} from './model.ts'
import {Btn,Field,Logo,Num,sectionColor} from './controls.tsx'
import {Inspector,SectionPanel,Takes} from './inspector.tsx'
import {Timeline} from './timeline.tsx'
import {Studio,seed,errorText} from './studio.ts'
const compositionModes=[
  {id:'auto',label:'自動'},
  {id:'standard',label:'曲全体に指示を出す'},
  {id:'continuous',label:'曲の途中で指示を切り替える'},
  {id:'arrangement',label:'楽器ごとに曲の途中で指示を切り替える'}
] as const
const s=new Studio()
const show=(dialog:Studio['dialog'])=>{if(dialog!=='song')s.song=undefined;s.dialog=dialog;s.emit()}
function Credit(){
  return <button type="button" className="credit" title="https://acemusic.ai を開く" onClick={()=>void window.music.credit()}>ACE Music</button>
}
function Top(){
  return <header>
    <div className="brand"><Logo/>Cuelody</div><i className="sep"/>
    <Btn tip="新規作曲  Ctrl+N" onClick={()=>show('new')}><FilePlus2/>新規</Btn>
    <Btn tip="開く  Ctrl+O" onClick={()=>void s.run('open')}><FolderOpen/>開く</Btn>
    <Btn tip="最近使った楽曲と復元" className="chev" onClick={()=>void s.openLibrary()}><ChevronDown/></Btn>
    <Btn tip="WAV 取込  Ctrl+I" onClick={()=>void s.run('import')}><FileAudio/>取込</Btn>
    {s.model&&<>
      <i className="sep"/>
      <Btn tip="保存  Ctrl+S" onClick={()=>void s.run('save')}><Save/>保存</Btn>
      <Btn tip="別名で保存  Ctrl+Shift+S" onClick={()=>void s.run('saveAs')}><SaveAll/></Btn>
      <i className="sep"/>
      <Btn tip="作曲後に楽器を追加" onClick={()=>{s.pause();show('instrument')}}><Plus/>楽器を追加</Btn>
      <Btn className="project" tip="楽曲設定" onClick={()=>show('settings')}><strong>{s.model.title}</strong>{s.dirty&&<em/>}<Settings2/></Btn>
      <Btn tip="元に戻す  Ctrl+Z" disabled={!s.past.length} onClick={()=>s.undo()}><Undo2/></Btn>
      <Btn tip="やり直す  Ctrl+Y" disabled={!s.future.length} onClick={()=>s.undo(true)}><Redo2/></Btn>
      <i className="sep"/>
      <Btn className="outline" tip="WAV 書出し  Ctrl+E" onClick={()=>void s.run('render')}><Download/>WAV 書出し</Btn>
    </>}
    {!s.model&&<span className="grow"/>}
    <Btn tip="操作ガイド  F1" onClick={()=>show('help')}><CircleHelp/></Btn>
  </header>
}
function Transport(){
  const p=s.model
  return <div className="transport row">
    <div className="row controls">
      <Btn tip="先頭へ  Home" onClick={()=>s.seek(s.loop?s.range.start:0)}><SkipBack/></Btn>
      <Btn tip={s.playing?'一時停止  Space':'再生  Space'} className="play" onClick={()=>s.toggle()}>{s.playing?<Pause/>:<Play/>}</Btn>
      <Btn tip="停止" onClick={()=>{s.pause();s.seek(s.loop?s.range.start:0)}}><Square/></Btn>
      <Btn tip="選択範囲をループ  L" on={s.loop} onClick={()=>s.repeat()}><Repeat2/></Btn>
    </div>
    <div className="readout"><b>{time(s.position)}</b><span>{beatAt(p,s.position)}</span></div>
    <i className="sep"/>
    <Btn tip="テンポと拍子を変更" className="metric" onClick={()=>show('settings')}><b>{p.bpm}</b> BPM</Btn>
    <span className="meter">{p.meter}</span>
    {p.key&&<span className="key">{p.key}</span>}
    <div className="row volume"><Volume2/><input type="range" min="0" max="100" aria-label="試聴音量" value={s.volume} onChange={e=>{s.volume=+e.target.value;s.player.volume(s.volume);s.emit()}}/>
    <div className="vu" aria-label="信号レベル"><div style={{width:clamp(1+20*Math.log10(s.player.peak||.001)/48,0,1)*100+'%'}}/></div></div>
    <span className="grow"/>
    <Btn tip="書出し音を試聴" on={!!s.preview} className="checkMix" onClick={()=>s.preview?s.resetListen():void s.run('preview')}><Headphones/><span>{s.preview?'即時再生へ':'書出し音'}</span></Btn>
    <select title="スナップ" aria-label="スナップ" value={s.grid} onChange={e=>{s.grid=+e.target.value;s.emit()}}>
      {[0,1,2,4,8,16,32,64].map(n=><option key={n} value={n}>{n===0?'自由':n===1?'1 小節':'1 / '+n}</option>)}
    </select>
    <div className="row zoom">
      <Btn tip="縮小  −" disabled={s.zoom<=1} onClick={()=>s.magnify(s.zoom/1.5)}><Minus/></Btn>
      <Btn tip="全曲表示  0" onClick={()=>s.magnify(1)}>{s.zoom===1?'全曲':s.zoom.toFixed(1)+'×'}</Btn>
      <Btn tip="拡大  ＋" onClick={()=>s.magnify(s.zoom*1.5)}><Plus/></Btn>
      <Btn tip="選択範囲にズーム  F" onClick={()=>s.magnify(p.duration/(len(s.range)*1.25),s.range.start+len(s.range)/2)}><Scan/></Btn>
    </div>
  </div>
}
function Toolbar(){
  const r=s.range,mode:Record<Method,string>={edit:'アレンジ編集',ar:'演奏から再生成',dit:'音声化のみ'}
  return <div className="toolbar row">
    <div className="row limits"><Scan/><span>選択</span>
      <Num value={r.start} min={0} max={r.end-.001} unit="秒" label="選択開始" onChange={v=>s.select({...r,start:v})}/>
      <span>–</span><Num value={r.end} min={r.start+.001} max={s.model.duration} unit="秒" label="選択終了" onChange={v=>s.select({...r,end:v})}/>
      <small>{+(len(r)/bar(s.model)).toFixed(2)} 小節</small>
    </div>
    <span className="grow"/>
    <div className="seg modes">{(Object.keys(mode) as Method[]).map(m=><Btn tip={mode[m]} key={m} on={s.method===m} onClick={()=>s.mode(m)}>{mode[m]}</Btn>)}</div>
    {s.method==='edit'?<Btn className="outline action" tip="再生位置で波形を分割  S" disabled={!s.clip||s.clip.locked} onClick={()=>s.split()}><AudioLines/>波形を分割</Btn>:
      <Btn className="primary action" tip={s.disabledReason||'ACE Music v1 Flash で実行'} disabled={!!s.disabledReason} onClick={()=>s.regenerate()}><WandSparkles/>{s.method==='ar'?'再生成':'音声化'}</Btn>}
  </div>
}
function Footer(){
  const p=s.model
  const mode=compositionModes.find(m=>m.id===p.mode)
  return <footer><span className="light"/>ローカル
    {mode&&<><i className="sep"/><span className="modeLabel">{mode.label}</span></>}
      <span>{s.track?.name}</span>
    <span>{(p.rate||48000)/1000} kHz</span><span>{time(p.duration)}</span>
    <i className="sep"/><span className="footerHint">{s.preview?'書出し音を試聴中':s.audition?'テイク '+s.audition.take+' を試聴中':s.method!=='edit'?s.disabledReason||'ACE Music v1 Flash':'ドラッグで範囲選択　 Alt でスナップ解除'}</span>
    <span className="grow"/><span className="made">音楽生成　<Credit/></span><span>{s.backup}</span><span className="file">{s.filename||'未保存'}</span></footer>
}
function Library(){
  const {recent,recovery}=s.library
  return <div className="library">
    {!!recovery.length&&<h3><History/>未保存の編集を復元</h3>}
    {recovery.map(item=><button key={item.id} onClick={()=>void s.run('recovery',{id:item.id})}><History/><span>{item.name}<small>{item.detail}</small></span><ArrowRight/></button>)}
    <h3><Clock3/>最近使った楽曲</h3>
    {recent.length?recent.map(item=><button key={item.id} onClick={()=>void s.run('recent',{id:item.id})}><Disc3/><span>{item.name}<small>{item.detail}</small></span><ArrowRight/></button>):
    <div className="emptyLibrary"><FileAudio/><b>最初のプロジェクトを開きましょう</b><p>作成した楽曲と読み込んだファイルが<br/>ここに並びます。</p></div>}
  </div>
}
function Welcome(){
  return <main className="welcome"><section className="landing">
    <div className="intro">
      <div className="row"><Logo big/><span>Cuelody</span></div>
      <h1>楽曲をつくる</h1>
      <button className="primary" onClick={()=>show('new')}><WandSparkles/>新規作曲<small>Ctrl N</small></button>
      <button onClick={()=>void s.run('open')}><FolderOpen/>プロジェクトを開く<small>Ctrl O</small></button>
      <button onClick={()=>void s.run('import')}><FileAudio/>WAV を取り込む<small>Ctrl I</small></button>
      <div className="row local"><span className="light"/>{s.library.ready?'ローカル編集　・　.aim / WAV':'エンジンが未導入です。docs/SETUP.md を確認してください'}</div>
      <div className="row local">音楽生成　<Credit/></div>
    </div>
    <Library/>
  </section></main>
}
function Modal({title,children,close,wide=false}:{title:string;children:ReactNode;close?:()=>void;wide?:boolean}){
  return <div className="shade"><section role="dialog" aria-label={title} className={'modal '+(wide?'wide':'')}>
    <div className="row modalTitle"><h2>{title}</h2><span className="grow"/>{close&&<Btn tip="閉じる" onClick={close}><X/></Btn>}</div>{children}
  </section></div>
}
function useProposals(shape:string,request:(items:Proposal[]|undefined,rethink:boolean,manual:boolean)=>Promise<Proposal[]>,
                      submit:(items:Proposal[])=>void,label:string){
  const [review,setReview]=useState<Proposal[]>([])
  const [confirmed,setConfirmed]=useState<{key:string;items:Proposal[]}>()
  const [pending,setPending]=useState(false)
  const [problem,setProblem]=useState('')
  const retained=confirmed?.key===shape?confirmed.items:undefined
  function back(){
    const items=review.filter(t=>t.lockAr||t.lockDit).map(t=>({...t,
      ar:t.lockAr?t.ar:'',dit:t.lockDit?t.dit:'',aiAr:t.lockAr?t.aiAr:undefined,aiDit:t.lockDit?t.aiDit:undefined}))
    setConfirmed(items.length?{key:shape,items}:undefined)
    setReview([]);setProblem('')
  }
  useEffect(()=>{
    if(!pending&&!review.length)return
    const onEscape=(e:KeyboardEvent)=>{
      if(e.key!=='Escape'||s.error||s.busy||e.isComposing)return
      e.stopImmediatePropagation()
      if(pending)void window.music.cancel()
      else back()
    }
    window.addEventListener('keydown',onEscape,true)
    return ()=>window.removeEventListener('keydown',onEscape,true)
  },[pending,review,shape])
  async function propose(rethink:boolean,manual=false){
    s.progress='';setProblem('');setPending(true)
    try{
      setReview(await request(review.length?review:retained,rethink,manual))
    }catch(e){setProblem(errorText(e))}
    finally{setPending(false)}
  }
  function revise(index:number,value:Partial<Proposal>){
    setReview(review.map((item,i)=>i===index?{...item,...value}:item))
  }
  function panel(){
    if(s.busy||s.error)return null
    if(pending)return <Modal title="ACE が指示を作成中"><div className="progress"><LoaderCircle/>{s.progress||'準備中…'}</div>
      <Btn tip="提案をキャンセル" onClick={()=>void window.music.cancel()}>キャンセル</Btn></Modal>
    if(review.length)return <Modal title="生成前のプロンプト確認" close={back} wide>
      <div className="composeHint">手修正した文は自動で固定します。再提案は固定していない欄だけを更新します。</div>
      {review.map((item,i)=><div className="proposal" key={i}>
        <strong>{item.instrument}　·　{item.name}</strong>
        {(['ar','dit'] as const).map(k=>{
          const lock=k==='ar'?'lockAr':'lockDit'
          return <div key={k}><div className="row"><small>{k==='ar'?'AR　演奏':'DiT　音声化'}</small><span className="grow"/>
            <Btn tip={item[lock]?'固定を解除':'文を固定'} disabled={!item[k].trim()} on={item[lock]} onClick={()=>revise(i,{[lock]:!item[lock]})}>{item[lock]?'固定中':'自動'}</Btn></div>
            <textarea rows={3} aria-label={item.name+' '+item.instrument+' '+k} value={item[k]} maxLength={2048}
              onChange={e=>revise(i,{[k]:e.target.value,[lock]:!!e.target.value.trim()})}/></div>
        })}
      </div>)}
      {problem&&<small role="alert">{problem}</small>}
      <div className="row reviewFoot"><Btn tip="固定以外を再提案" onClick={()=>void propose(true)}>固定以外を再提案</Btn><span className="grow"/>
        <Btn tip="確定して生成" className="primary" disabled={review.some(item=>!item.ar.trim()||!item.dit.trim())}
           onClick={()=>submit(review)}>{label}</Btn></div>
    </Modal>
    return null
  }
  return {retained,problem,propose,panel:panel()}
}

function AddInstrument(){
  const p=s.model
  const [name,setName]=useState(''),[cue,setCue]=useState(''),[value,setValue]=useState(seed)
  const [selection,setSelection]=useState(false)
  const [parts,setParts]=useState<Record<string,Part>>({})
  const span=selection?s.range:{start:0,end:p.duration}
  const rows=p.sections.filter(r=>r.end>span.start&&r.start<span.end)
  const key=name.trim()
  const reason=p.tracks.length>=32?'楽器は合計32トラックまでです':
    !key?'楽器名を入力してください':key==='合奏'?'「合奏」以外の楽器名を入力してください':
    p.tracks.some(t=>t.name.trim().toLowerCase()===key.toLowerCase())?'同じ楽器名があります。別の名前を指定してください':
    len(span)<.08||len(span)>600?'0.08〜600秒の範囲を選んでください':
    rows.length>64?'一度に64行まで選択できます':
    rows.length&&rows.every(r=>parts[r.id]?.rest)&&rows.reduce((n,r)=>n+Math.min(span.end,r.end)-Math.max(span.start,r.start),0)>=len(span)-.00001?
      '演奏する部分を1つ以上選んでください':''
  const shape=JSON.stringify([key,span.start,span.end,rows.map(r=>[r.id,!!parts[r.id]?.rest])])
  function options(instructions?:Proposal[]):Instrument{
    return {name:key,cue:cue.trim(),seed:value,range:selection?{start:span.start,end:span.end}:undefined,instructions,
      parts:Object.fromEntries(rows.map(r=>[r.id,parts[r.id]?.rest?{rest:true}:{cue:parts[r.id]?.cue?.trim()||''}]))}
  }
  const add=(items?:Proposal[])=>void s.run('add_track',{instrument:options(items)})
  const {retained,problem,propose,panel}=useProposals(shape,(items,rethink,manual)=>{
    const instrument=options(items)
    if(rethink)instrument.seed=seed()
    return window.music.proposeTrack(p,instrument,rethink,manual)
  },add,'この指示で追加')
  if(s.busy||s.error||panel)return panel
  function patch(id:string,next:Part){
    setParts(prev=>({...prev,[id]:{...prev[id],...next}}))
  }
  return <Modal title="楽器を追加" close={()=>show('')} wide>
    <div className="composeHint">指定した楽器だけを生成し、新しいトラックに重ねます。今の演奏と音量はそのまま残ります。</div>
    <Field label="楽器名"><input autoFocus aria-label="追加する楽器名" maxLength={64} placeholder="例　フルート" value={name} onChange={e=>setName(e.target.value)}/></Field>
    <Field label="演奏の指示"><textarea aria-label="追加する楽器の指示" rows={3} value={cue} maxLength={2048}
      placeholder="例　高い音域で、長い音を中心にゆったりと演奏する（任意）" onChange={e=>setCue(e.target.value)}/></Field>
    <Field label="演奏範囲"><select aria-label="追加する楽器の演奏範囲" value={selection?'selection':'all'} onChange={e=>setSelection(e.target.value==='selection')}>
      <option value="all">曲全体　{time(p.duration)}</option>
      <option value="selection">選択範囲だけ　{time(s.range.start)} ～ {time(s.range.end)}</option>
    </select></Field>
    <div className="row"><small>{p.bpm} BPM　{p.meter}　{p.key||'調の指定なし（C major で生成）'}</small><span className="grow"/>
      <small>シード</small><Num label="追加する楽器のシード" min={0} max={2147483647} step={1} value={value} onChange={v=>setValue(Math.trunc(v))}/>
      <Btn tip="シードを変更" onClick={()=>setValue(seed())}><Shuffle/></Btn></div>
    {rows.length>0&&<details className="parts overdub"><summary>曲の途中で指示を切り替える・休止する</summary>
      <small>演奏する部分にチェックを入れます。チェックを外すと、その部分だけ休止します。</small>
      {rows.map(r=><div key={r.id} className="row">
        <label title={r.name}><input type="checkbox" checked={!parts[r.id]?.rest} onChange={e=>patch(r.id,{rest:!e.target.checked})}/>
          <span>{r.name}<small>{time(Math.max(span.start,r.start))} ～ {time(Math.min(span.end,r.end))}</small></span></label>
        {parts[r.id]?.rest?<small>休止</small>:<input aria-label={r.name+' の追加演奏'} placeholder="この部分だけの指示（任意）" maxLength={2048}
          value={parts[r.id]?.cue||''} onChange={e=>patch(r.id,{cue:e.target.value})}/>}
      </div>)}
    </details>}
    {problem&&<small role="alert">{problem}</small>}
    {reason&&<small>{reason}</small>}
    <div className="row reviewFoot">{retained&&<small>手修正を保持中</small>}<span className="grow"/>
      <Btn tip="指示を手入力" disabled={!!reason} onClick={()=>void propose(false,true)}>手入力</Btn>
      <Btn tip="指示を事前確認" disabled={!!reason} onClick={()=>void propose(false)}>指示を事前確認</Btn>
      <Btn tip="この楽器だけ生成" className="primary" disabled={!!reason} onClick={()=>add(retained)}><Plus/>この楽器だけ生成</Btn>
    </div>
  </Modal>
}

function NewSong(){
  const [o,set]=useState<Compose>(()=>({title:'新しい楽曲',prompt:'',bpm:120,meter:'4/4',seed:seed(),duration:30,composition_mode:'auto'}))
  const [rows,update]=useState(['イントロ','主題','終止'].map((name,i)=>({name,bars:i===1?8:4,cue:'',alpha:1,lead_bars:0})))
  const split=o.composition_mode==='arrangement',structured=o.composition_mode==='continuous'||split
  const [instruments,assign]=useState(['ピアノ','弦','ドラム'].map(name=>({name,cue:''})))
  const [parts,setParts]=useState<Record<string,Part>>({})
  const [patterns,setPatterns]=useState<Record<string,string>>({})
  const [hits,setHits]=useState(false)
  const audible=instruments.filter(t=>!(hits&&/^(ドラム|ドラムス|drums?|drum kit)$/i.test(t.name.trim())))
  const names=audible.map(t=>t.name.trim())
  const part=(i:number,name:string)=>parts[JSON.stringify([i,name])]||{}
  function changePart(i:number,name:string,value:Part){
    setParts({...parts,[JSON.stringify([i,name])]:value})
  }
  function remove(i:number){
    const next={...parts},beats={...patterns}
    for(let j=i;j<rows.length;j++){
      for(const t of instruments)next[JSON.stringify([j,t.name.trim()])]=part(j+1,t.name.trim())
      beats[j]=patterns[j+1]||'four'
    }
    setParts(next);setPatterns(beats);update(rows.filter((_,j)=>i!==j))
  }
  const total=rows.reduce((n,v)=>n+v.bars,0),seconds=total*bar(o)
  const duration=structured?Math.round(seconds*25)/25:o.duration
  function change(i:number,v:Partial<typeof rows[number]>){update(rows.map((r,j)=>i===j?{...r,...v}:r))}
  const reason=!o.title.trim()?'タイトルを入力してください':!o.prompt.trim()?'楽曲の指示を入力してください':
    seconds>600.000001&&structured||duration<1||duration>600?'合計時間は1〜600秒です':
    structured&&rows.some(r=>!r.name.trim())?'イントロやサビなどの名前を入力してください':
    structured&&new Set(rows.map(r=>r.name.trim().toLowerCase())).size!==rows.length?'曲の構成に同じ名前が使われています':
    split&&(!instruments.length||instruments.some(t=>!t.name.trim()))?'楽器名を入力してください':
    split&&new Set(instruments.map(t=>t.name.trim().toLowerCase())).size!==instruments.length?'楽器名が重複しています':
    structured&&rows.some((r,i)=>i>0&&r.lead_bars>=rows[i-1].bars)?'先行を「なし」に変更してください':''
  // Keep manual overrides when returning from the review sheet to refine the brief.
  const shape=JSON.stringify([o.composition_mode,structured?rows.map(r=>r.name):null,
    split?[names,hits,rows.map((_,i)=>names.map(n=>!!part(i,n).rest)),hits?patterns:null]:null,
    o.composition_mode==='auto'?[o.prompt,o.bpm,o.meter,o.duration]:null])
  function options(instructions?:Proposal[]):Compose{
    return {...o,duration,structure:structured?rows.map((r,i)=>({
      ...r,alpha:i?r.alpha:0,lead_bars:i?r.lead_bars:0,
      parts:split?Object.fromEntries(names.map(n=>[n,part(i,n).rest?{rest:true}:part(i,n)])):undefined,
      drums:split&&hits?patterns[i]||'four':undefined
    })):undefined,instruments:split?instruments:undefined,drum_mode:split?(hits?'hits':'ace'):undefined,
      instructions}
  }
  const {retained,problem,propose,panel}=useProposals(shape,(items,rethink,manual)=>{
    const opts=options(items)
    if(rethink)opts.seed=seed()
    return window.music.propose(opts,rethink,manual)
  },items=>s.compose(options(items)),'この指示で作曲')
  if(s.busy||s.error||panel)return panel
  const hints=['ピアノだけで静かに始める','速いブレイクビーツを加える','ドラムを止め、余韻を残す']
  return <Modal title="新規作曲" close={()=>show('')} wide>
    <div className="row composeTop">
      <Field label="指示の出し方"><select aria-label="指示の出し方" value={o.composition_mode} onChange={e=>set({...o,composition_mode:e.target.value})}>
        {compositionModes.map(({id,label})=><option key={id} value={id}>{label}</option>)}
      </select></Field>
      <Field label="シード"><Num label="シード" min={0} max={2147483647} step={1} value={o.seed} onChange={v=>set({...o,seed:Math.trunc(v)})}/></Field>
    </div>
    <div className="composeHint">{split?'楽器ごとに演奏や休止を指定できます。例えば、ピアノを続けたまま9小節目からドラムだけを加えられます。':
      structured?'全楽器をまとめて演奏します。例えば、最初の8小節は静かに、9小節目からは力強く演奏するよう指定できます。':
      o.composition_mode==='auto'?'曲調だけなら曲全体に指示を出します。「9小節目から」のように書くと、曲の途中で指示を切り替えます。':'演奏と音色の指示を1組だけ作り、曲の最初から最後まで使います。'}</div>
    <Field label="タイトル"><input autoFocus maxLength={65} value={o.title} onChange={e=>set({...o,title:e.target.value})}/></Field>
    <Field label={structured?'全体の指示':'楽曲の指示'}><textarea aria-label="楽曲の指示" rows={structured?2:4} value={o.prompt} maxLength={4000} placeholder={structured?'曲全体に共通するジャンル、楽器、音の質感など':'曲の雰囲気や楽器、展開を入力してください'} onChange={e=>set({...o,prompt:e.target.value})}/></Field>
    <div className="matrix">
      <Field label="テンポ"><Num label="BPM" value={o.bpm} min={30} max={300} step={1} unit="BPM" onChange={bpm=>set({...o,bpm:Math.trunc(bpm)})}/></Field>
      <Field label="拍子"><select value={o.meter} onChange={e=>set({...o,meter:e.target.value})}>{['4/4','3/4','6/8','2/4'].map(n=><option key={n}>{n}</option>)}</select></Field>
      <Field label="長さ"><Num label="長さ" value={duration} min={1} max={600} step={1} unit="秒" disabled={structured} onChange={duration=>set({...o,duration:Math.trunc(duration)})}/></Field>
    </div>
    <label className="endingChoice">
      <input type="checkbox" aria-label="自然なエンディングを生成" checked={o.ending_mode!=='legacy'}
        onChange={e=>set({...o,ending_mode:e.target.checked?'natural':'legacy'})}/>
      自然なエンディングを生成
      <small>{o.ending_mode==='legacy'?'従来の長さ指定を使います。':'長さを目安に、終盤だけ最大2回再試行します。ループ曲はオフにしてください。'}</small>
    </label>
    {split&&<div className="structure">
      <div className="row"><b>楽器</b><span className="grow"/>
        <select aria-label="ドラムの生成方法" value={hits?'hits':'ace'} onChange={e=>setHits(e.target.value==='hits')}>
          <option value="ace">ドラムもACEで演奏</option><option value="hits">ドラムを打点配置</option>
        </select></div>
      {instruments.map((t,j)=><div className="row instrument" key={j}>
        <input aria-label={'楽器名 '+(j+1)} placeholder="楽器名" maxLength={64} value={t.name}
          onChange={e=>assign(instruments.map((a,k)=>k===j?{...a,name:e.target.value}:a))}/>
        {audible.includes(t)?<input aria-label={'楽器の指示 '+(j+1)} value={t.cue} maxLength={400} placeholder="曲全体に共通する楽器の指示（任意）"
          onChange={e=>assign(instruments.map((a,k)=>k===j?{...a,cue:e.target.value}:a))}/>:<small className="grow">下の「楽器ごとの指示」で打点を指定</small>}
        <Btn tip="楽器を削除" disabled={instruments.length===1} onClick={()=>assign(instruments.filter((_,k)=>j!==k))}><Trash2/></Btn>
      </div>)}
      <Btn tip="楽器を追加" disabled={instruments.length>=32} onClick={()=>assign([...instruments,{name:'',cue:''}])}><Plus/>楽器を追加</Btn>
    </div>}
    {structured&&<div className="structure">
      <div className="composeStrip">{rows.map((r,i)=><div key={i} style={{flex:r.bars,color:sectionColor(i)}} title={r.name+'　'+r.bars+'小節'}>{r.name}</div>)}</div>
      <div className="composeRow head"><span>曲の構成</span><span>小節数</span><span>ここで使う指示（任意）</span><span>補正 α</span><span>先行</span></div>
      {rows.map((r,i)=><div className="composeRow" key={i}>
        <input aria-label={'曲の構成 '+(i+1)+' の名前'} maxLength={48} value={r.name} onChange={e=>change(i,{name:e.target.value})}/>
        <Num label={'小節数 '+(i+1)} value={r.bars} min={1} max={512} step={1} onChange={v=>change(i,{bars:Math.trunc(v)})}/>
        <input aria-label={'ここで使う指示 '+(i+1)} maxLength={320} value={r.cue} title={r.cue||hints[i]||'ここで使う指示'} placeholder={hints[i]||'ここで使う指示'} onChange={e=>change(i,{cue:e.target.value})}/>
        {i===0?<><span className="none">—</span><span className="none">—</span></>:<>
          <Num label={'確率補正 '+(i+1)} min={0} max={1} step={.05} value={r.alpha} onChange={v=>change(i,{alpha:v})}/>
          <select aria-label={'指示の先行 '+(i+1)} value={r.lead_bars} onChange={e=>change(i,{lead_bars:Number(e.target.value)})}>
            <option value={0}>なし</option><option value={1} disabled={rows[i-1].bars<2}>1小節</option>
          </select></>}
        <Btn tip={'この行を削除 '+(i+1)} disabled={rows.length<=1} onClick={()=>remove(i)}><Trash2/></Btn>
      </div>)}
      <div className="row"><Btn tip="続きの指示を追加" disabled={rows.length>=64} onClick={()=>update([...rows,{name:'展開 '+(rows.length+1),bars:4,cue:'',alpha:1,lead_bars:0}])}><Plus/>続きの指示を追加</Btn>
        <span className="grow"/><small>{total} 小節　{time(duration)}</small></div>
      <small className="alphaNote">α は 0 で補正なし、1 で最大。転換から最長1秒だけ新しい指示を強めます。先行は指示だけを早めます。実際の展開にはずれが生じます。</small>
      {split&&<details className="parts"><summary>楽器ごとの指示・休止{hits?'・打点パターン':''}</summary>
        {rows.map((r,i)=><div className="proposal" key={i}><strong>{r.name}</strong>
          {names.map((name,j)=><div className="row" key={j}>
            <label><input type="checkbox" checked={!part(i,name).rest} onChange={e=>changePart(i,name,{rest:!e.target.checked})}/>{name}</label>
            {part(i,name).rest?<small>休止</small>:<input placeholder="この部分だけの指示" value={part(i,name).cue||''} onChange={e=>changePart(i,name,{cue:e.target.value})}/>}
          </div>)}
          {hits&&<Field label="ドラム"><select aria-label={r.name+' 打点'} value={patterns[i]||'four'} onChange={e=>setPatterns({...patterns,[i]:e.target.value})}>
            {Object.entries({four:'四つ打ち',breakbeat:'ブレイクビーツ',half:'ハーフ',no_kick:'キックなし',hat:'ハット',kick:'キック',off:'休止'}).map(([k,v])=><option key={k} value={k}>{v}</option>)}
          </select></Field>}
        </div>)}
      </details>}
    </div>}
    {problem&&<small role="alert">{problem}</small>}
    <div className="row modalFoot"><small>{reason||(retained?'手修正を保持中':'ACE が指示を生成')}　<Credit/></small><span className="grow"/>
      <Btn tip="指示を手入力" disabled={!!reason} onClick={()=>void propose(false,true)}>手入力</Btn>
      <Btn tip="指示を事前確認" disabled={!!reason} onClick={()=>void propose(false)}>指示を事前確認</Btn>
      <Btn tip="生成開始" className="primary" disabled={!!reason} onClick={()=>s.compose(options(retained))}><Music2/>作曲を開始</Btn></div>
  </Modal>
}

function Settings(){
  const p=s.model
  const [o,set]=useState({title:p.title,bpm:p.bpm,meter:p.meter,key:p.key||''})
  return <Modal title="楽曲設定" close={()=>show('')}>
    <Field label="タイトル"><input autoFocus value={o.title} onChange={e=>set({...o,title:e.target.value})}/></Field>
    <div className="matrix">
      <Field label="テンポ"><Num label="BPM" min={1} max={999} step={1} value={o.bpm} onChange={bpm=>set({...o,bpm})}/></Field>
      <Field label="拍子"><input value={o.meter} onChange={e=>set({...o,meter:e.target.value})}/></Field>
      <Field label="キー"><input value={o.key} onChange={e=>set({...o,key:e.target.value})}/></Field>
    </div>
    <p>現在の配置時刻を保ち、小節と拍のグリッドを更新します。</p>
    <Btn tip="設定を適用" className="primary" disabled={!o.title.trim()||!/^([1-9]|1[0-9])\/(1|2|4|8|16)$/.test(o.meter)} onClick={()=>{
      s.edit('楽曲設定',m=>{Object.assign(m,o);for(const q of m.sections)q.bars=round(len(q)/bar(m))});show('')
    }}>適用</Btn>
  </Modal>
}
function SongDialog(){
  const {source,plan,preview}=s.song!
  const {tracks,problem}=plan
  const rows=tracks.flatMap(t=>t.rows)
  const ar=rows.filter(r=>!r.lockAr).length,dit=rows.filter(r=>!r.lockDit).length
  return <Modal title="全曲を再生成" close={()=>show('')} wide>
    <div className="songOverview">
      <div className="row"><strong>全体プロンプト</strong><span className="grow"/><small>{time(source.duration)}　{tracks.length} トラック</small></div>
      <p>{globalPrompt(source)||'全体の指示なし'}</p>
    </div>
    <div className="songScope">
      <div className="row"><b>{preview?'作成した指示':'作り直す指示'}</b>
        <span className="grow"/><span>AR　{ar} 件</span><span>DiT　{dit} 件</span></div>
      <p>選択範囲にかかわらず、曲全体の演奏を新しいテイクにします。局所プロンプトと固定した文は維持します。</p>
      <small>休止区間、固定クリップ、ミュート中の演奏、打点、後から追加した楽器はそのまま残ります。</small>
    </div>
    <div className="songList">
      {tracks.map(({track,rows},i)=><details key={track.id} open={i===0}>
        <summary>{track.name}<small>{rows.length} 区間</small></summary>
        {rows.map(({name,span,scope,source:brief,lockAr,lockDit,ar,dit})=>{
          const text=preview&&instructions(preview,track.id,span.start)
          return <div className="songPart" key={span.start}>
            <div className="row"><b>{name||track.name}</b><small>{time(span.start)} – {time(span.end)}</small>
              <span className="grow"/>{lockAr&&<small>AR 固定</small>}{lockDit&&<small>DiT 固定</small>}</div>
            <p>{scope==='global'?'全体を参照':brief||'未入力'}</p>
            {(text||lockAr)&&<p className="caption"><b>AR</b>{text?.draftAr??ar}</p>}
            {(text||lockDit)&&<p className="caption"><b>DiT</b>{text?.draftDit??dit}</p>}
          </div>
        })}
      </details>)}
    </div>
    {problem&&<p className="songIssue">{problem}</p>}
    <div className="row wrap songFooter">
      <Btn tip="全曲の再生成を閉じる" onClick={()=>show('')}>戻る</Btn><span className="grow"/>
      {!preview&&!!(ar+dit)&&<Btn tip="全区間の指示を事前確認" className="outline" disabled={!!problem}
        onClick={()=>void s.regenerateSong(true)}>指示を事前確認</Btn>}
      <Btn tip="全曲の再生成を実行" className="primary" disabled={!!problem} onClick={()=>void s.regenerateSong()}>
        <WandSparkles/>{preview?'この指示で全曲を再生成':ar+dit?'指示を作り直して全曲を再生成':'固定した指示で全曲を再生成'}</Btn>
    </div>
  </Modal>
}
function Dialogs(){
  const close=()=>show('')
  if(s.error)return <Modal title="処理を完了できませんでした" close={()=>{s.error='';s.emit()}}><pre>{s.error}</pre></Modal>
  if(s.busy)return <Modal title={s.info}>
    <div className="progress"><LoaderCircle/>{s.progress||'準備中…'}</div>
    {s.canCancel&&<Btn tip="キャンセル" disabled={s.cancelled} onClick={()=>void s.cancel()}>キャンセル</Btn>}
  </Modal>
  if(!s.dialog)return null
  if(s.dialog==='song'&&s.song)return <SongDialog/>
  if(s.dialog==='settings')return <Settings/>
  if(s.dialog==='new'||s.dialog==='instrument')return null
  if(s.dialog==='open')return <Modal title="楽曲を開く" close={close}><Library/></Modal>
  if(s.dialog==='section')return <Modal title="選択範囲を曲の構成に登録" close={close}>
    <p>{time(s.range.start)} から {time(s.range.end)} までの構成ラベルを置き換えます。音声はそのまま残ります。</p>
    <Field label="名前"><input autoFocus value={s.sectionName} onChange={e=>{s.sectionName=e.target.value;s.emit()}} onKeyDown={e=>{if(e.key==='Enter'&&!e.nativeEvent.isComposing)s.mark()}}/></Field>
    <Btn tip="登録" className="primary" onClick={()=>s.mark()}>登録</Btn>
  </Modal>
  if(s.dialog==='transfer')return <Modal title={s.shift?'選択範囲を再配置':'選択範囲を複製'} close={close}>
    <p>{s.track.name} の音声・指示・トークンをまとめて配置します。移動先の同じトラックを {len(s.range).toFixed(3)} 秒間置き換えます。</p>
    <Field label="配置先"><Num label="配置先" min={0} max={s.model.duration-len(s.range)} value={s.target} unit="秒" onChange={v=>{s.target=v;s.emit()}}/></Field>
    <Btn tip="配置を実行" className="primary" onClick={()=>s.transfer()}>配置を実行</Btn>
  </Modal>
  return <Modal title="操作ガイド" close={close} wide>
    <div className="help">
      {Object.entries({'Space ・ Home ・ L':'再生と一時停止 ・ 先頭へ ・ 選択範囲をループ','ドラッグ ・ Alt':'波形本体や目盛りで範囲選択 ・ スナップを一時解除','上辺 ・ 左右端 ・ S':'波形の移動 ・ 伸縮 ・ 再生位置で分割','＋ / − ・ F ・ 0':'ズーム ・ 選択範囲へ ・ 全曲表示','Ctrl / Shift ＋ ホイール':'ズーム ・ 横スクロール','＋ 楽器を追加':'元の演奏を残して曲全体または選択範囲に重ねる','全体プロンプト':'曲全体の文を編集し、局所の文を保って全曲を再生成','局所プロンプト':'クリックで区間を編集、ドラッグで範囲を選択','打点、制御点':'クリックで追加、ドラッグで移動、右クリックで削除','Ctrl Z ・ Ctrl Y':'元に戻す ・ やり直す','Ctrl N ・ O ・ I':'新規作曲 ・ 開く ・ WAV 取込','Ctrl S ・ Ctrl Shift S ・ Ctrl E':'保存 ・ 別名で保存 ・ WAV 書出し'}).map(([k,v])=><div key={k}><b>{k}</b><span>{v}</span></div>)}
    </div>
    <p>音楽生成　<Credit/>　acemusic.ai</p>
    <p>即時再生では時間伸縮に伴い音程が変わります。ヘッドホンの「書出し音」で共通ミキサーの処理結果を確認できます。</p>
  </Modal>
}
function keys(e:KeyboardEvent){
  if(e.isComposing||s.busy)return
  const k=e.key.toLowerCase(),ctrl=e.ctrlKey
  if(k==='escape'){if(s.error){s.error='';s.emit()}else if(s.dialog)show('');else if(s.model)s.resetListen();return}
  if(s.dialog||s.error)return
  if((e.target as HTMLElement)?.matches('input,textarea,select,[contenteditable=true]')&&!(ctrl&&['s','o','n','e'].includes(k)))return
  const files:Record<string,()=>unknown>={n:()=>show('new'),i:()=>s.run('import'),o:()=>s.run('open')}
  const editing:Record<string,()=>unknown>={e:()=>s.run('render'),s:()=>s.run(e.shiftKey?'saveAs':'save'),z:()=>s.undo(e.shiftKey),y:()=>s.undo(true)}
  const shortcuts:Record<string,()=>unknown>={
    ' ':()=>s.toggle(),home:()=>s.seek(s.loop?s.range.start:0),l:()=>s.repeat(),s:()=>s.split(),
    '0':()=>s.magnify(1),'+':()=>s.magnify(s.zoom*1.5),'=':()=>s.magnify(s.zoom*1.5),'-':()=>s.magnify(s.zoom/1.5),
    f:()=>s.magnify(s.model.duration/(len(s.range)*1.25),s.range.start+len(s.range)/2),
    arrowleft:()=>s.seek(s.position-(s.snap||.04)),arrowright:()=>s.seek(s.position+(s.snap||.04)),
    delete:()=>{if(s.tab==='drums'&&s.hit)s.removeHit();if(s.tab==='auto'&&s.selectedPoint!==undefined)s.setPoint(s.selectedPoint,null)}
  }
  const fn=k==='f1'?()=>show('help'):ctrl?files[k]||(s.model&&editing[k]):s.model&&shortcuts[k]
  if(fn){e.preventDefault();if(!e.repeat||k.startsWith('arrow'))fn()}
}
function App(){
  useSyncExternalStore(s.subscribe,s.snapshot)
  const [height,set]=useState(0)
  useEffect(()=>{window.addEventListener('keydown',keys);void s.start().catch(e=>s.fail(e));return ()=>window.removeEventListener('keydown',keys)},[])
  return <>
    <Top/>
    {s.model?<main className="work">
      <Transport/>
      <Timeline s={s}/>
      <div className="resize" title="下部パネルの高さを変更" onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId)}}
        onPointerMove={e=>{if(e.currentTarget.hasPointerCapture(e.pointerId))set(clamp(window.innerHeight-e.clientY-78,145,window.innerHeight-435))}}/>
      <Toolbar/>
      <div className="dock" style={height?{height}:undefined}><SectionPanel s={s}/><Inspector s={s}/><Takes s={s}/></div>
      <Footer/>
    </main>:<Welcome/>}
    {s.dialog==='new'&&<NewSong/>}{s.dialog==='instrument'&&<AddInstrument/>}<Dialogs/>{s.toast&&<div className="toast" role="status">{s.toast}</div>}
  </>
}
createRoot(document.getElementById('root')!).render(<App/>)

