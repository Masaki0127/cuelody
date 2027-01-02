import {tr} from './i18n.ts'
import {useMemo,useState} from 'react'
import {ArrowLeft,ArrowRight,Check,Copy,FilePlus2,Headphones,History,LockKeyhole,LockKeyholeOpen,MoveHorizontal,Music2,Plus,RotateCcw,Scissors,Shuffle,Sparkles,Trash2} from 'lucide-react'
import {trackLabel,sectionLabel,active,asset,bar,clamp,compositionPrompt,globalPrompt,kinds,len,localPrompts,net,overlaps,params,sourceAt,time,tokenRatio,shortPrompt,instructions,takeRequests,updatePrompts} from './model.ts'
import {strategyLabels,usesScore,type Clip,type Hit,type Param,type Strategy} from './model.ts'
import {estimate} from './audio.ts'
import {Btn,Field,Num,kindLabel,sectionColor} from './controls.tsx'
import {seed,type Studio} from './studio.ts'
type Props={s:Studio}
export function SectionPanel({s}:Props){
  const q=s.section,p=s.model,i=p.sections.findIndex(a=>a.id===s.sectionId)
  const found=useMemo(()=>q?typeof q.detectedAt==='number'?q.detectedAt:typeof q.detected==='number'?q.detected:estimate(p,s.bank,q.start):null,[p,s.bank,q])
  const isEstimate=typeof q?.detectedAt!=='number'&&typeof q?.detected!=='number'
  const interval=q&&found!==null?found-q.start:0
  // A partially typed title can temporarily match a built-in label such as 区間 1.
  const [editing,setEditing]=useState<string>()
  function rename(id:string,name:string){
    setEditing(id)
    s.edit(tr("曲の構成を変更"),m=>{m.sections[i].name=name},'section'+i+'name')
  }
  return <aside className="panel sectionPanel">
    <div className="panelTitle"><b>{tr("曲の構成")}</b><span className="grow"/>
      <Btn tip={tr("選択範囲を曲の構成に登録")} onClick={()=>{s.dialog='section';s.sectionName='';s.emit()}}><Plus/>{tr("範囲を登録")}</Btn>
      <Btn tip={tr("後ろに空の 4 小節を挿入")} onClick={()=>s.arrange('insert')}><FilePlus2/></Btn>
    </div>
    <div className="inside">
      {q?<><div className="row">
        <b className="sectionNum" style={{color:sectionColor(i)}}>{String(i+1).padStart(2,'0')}</b>
        <input className="name" aria-label={tr("曲の構成での名前")} value={editing===q.id?q.name:sectionLabel(q.name)}
          onChange={e=>rename(q.id,e.target.value)} onBlur={()=>setEditing(undefined)}/>
        <Num label={tr("この部分の長さ")} min={.01} max={512} value={len(q)/bar(p)} step={1} unit={tr("小節")} onChange={v=>s.arrange('resize',v*bar(p))}/>
      </div>
      <div className="row actions">
        <Btn tip={tr("この部分を前へ")} onClick={()=>s.arrange('left')} disabled={!i}><ArrowLeft/></Btn>
        <Btn tip={tr("この部分を後ろへ")} onClick={()=>s.arrange('right')} disabled={i===p.sections.length-1}><ArrowRight/></Btn>
        <Btn tip={tr("この部分を音声ごと複製")} onClick={()=>s.arrange('duplicate')}><Copy/>{tr("複製")}</Btn>
        <span className="grow"/>
        <Btn tip={tr("構成ラベルだけを削除")} onClick={()=>s.edit(tr("構成ラベル削除"),m=>{m.sections.splice(i,1)})}>{tr("ラベル解除")}</Btn>
        <Btn tip={tr("この部分を音声ごと削除")} onClick={()=>s.arrange('delete')}><Trash2/></Btn>
      </div>
      <div className="transition">
        <div><small>{tr("指示した転換")}</small><b>{time(q.start)}</b></div><div><small>{isEstimate?tr("音量変化から推定"):tr("検出した転換")}</small><b>{found==null?'—':time(found)}</b></div>
        <span>{found!=null?(interval>=0?'+':'')+Math.round(interval*1000)+' ms':tr("未検出")}</span>
      </div>
      {s.method!=='dit'&&p.mode==='continuous'&&q.switchAt!=null&&q.targetToken!=null&&<div className="switchSummary">
        <div>{tr("初回生成時の AR 切替　")}{time(q.switchAt)}</div>
        {q.alpha&&q.correctionStop!=null?<div>α {q.alpha}　{time(q.targetToken/25)} 〜 {time(q.correctionStop)}</div>:<div>{tr("確率補正なし")}</div>}
      </div>}
      {q.variation_of&&<small>{tr("参照元　")}{sectionLabel(p.sections.find(a=>a.id===q.variation_of)?.name)||q.variation_of}</small>}
      </>:<p className="empty">{tr("タイムラインをドラッグして、選択範囲に構成を登録できます。")}</p>}
    </div>
  </aside>
}
function PromptPanel({s}:Props){
  const p=s.model,d=s.detail,ar=s.method!=='dit'&&s.promptTab==='ar'
  const key=ar?'draftAr':'draftDit',lock=ar?'lockAr':'lockDit',draftLock=ar?'draftLockAr':'draftLockDit'
  const drums=s.track?.kind==='drums',global=s.promptTab==='global'
  const local=useMemo(()=>localPrompts(p,s.trackId,s.range),[p,s.trackId,s.range])
  const usingScore=s.method==='ar'&&usesScore(s.takeOptions.strategy)
  const tabs=<div className="seg">
    <Btn tip={tr("全体プロンプトを編集")} on={global} onClick={()=>s.showPrompt('global')}>{tr("全体")}</Btn>
    <Btn tip={drums?tr("区間の指示を表示"):tr("元プロンプトを編集")} on={!global&&(drums||s.promptTab==='source')} onClick={()=>s.showPrompt('source')}>{tr("局所")}</Btn>
    {!drums&&s.method!=='dit'&&<Btn tip={tr("演奏プロンプト")} on={ar} onClick={()=>s.showPrompt('ar')}>{tr("AR 演奏")}</Btn>}
    {!drums&&<Btn tip={tr("音声化プロンプト")} on={s.promptTab==='dit'} onClick={()=>s.showPrompt('dit')}>{tr("DiT 音声化")}</Btn>}
  </div>
  if(global){
    const edited=p.plan.editedPrompt!=null,original=compositionPrompt(p)
    const review=drums||s.track?.overdub?[]:takeRequests(s.promptRows,'both')
    return <>
      <div className="row wrap promptTabs">{tabs}<span className="grow"/>
        {!!review.length&&<Btn className="accent" tip={tr("選択範囲の指示を事前確認")} disabled={review.some(r=>!r.source.trim())}
          onClick={()=>void s.proposeTake(review)}>{tr("選択範囲を確認")}</Btn>}
        <Btn className="primary" tip={tr("全曲を再生成")} onClick={()=>s.openSong()}><Sparkles/>{tr("全曲を再生成…")}</Btn>
      </div>
      <textarea className="draft songText" aria-label={tr("全体プロンプト")} value={globalPrompt(p)} maxLength={4000}
        placeholder={tr("曲全体に共通する曲調、楽器、音の質感などを入力…")} onChange={e=>s.setSong(e.target.value)}/>
      <div className="row songHint">
        <small>{tr("「全曲を再生成」で局所の指示を保ち、AR・DiTと演奏を作り直せます。")}</small>
        <span className="grow"/>
        {edited&&<Btn tip={tr("全体プロンプトを作曲時の状態に戻す")} onClick={()=>s.setSong()}><RotateCcw/>{original?tr("原文に戻す"):tr("未入力に戻す")}</Btn>}
      </div>
      {edited&&original&&<details><summary>{tr("作曲時の全体プロンプト")}</summary><p>{original}</p></details>}
    </>
  }
  if(drums)return <>
    <div className="row promptTabs">{tabs}</div>
    {local.map(({span,section,sectionCue})=>sectionCue&&<p key={span.start}>{sectionLabel(section?.name)}　{sectionCue}</p>)}
    <small>{tr("「打点」で位置、音、強さを編集できます。")}</small>
  </>
  const rows=s.promptRows,review=takeRequests(rows,'both'),ditOnly=s.method==='dit'
  const mixed=local.some(r=>r.source!==local[0].source),changed=rows.some(r=>r.q.draftSource!=null)
  const pinnedAr=!ditOnly&&rows.some(r=>r.lockAr),pinnedDit=rows.some(r=>r.lockDit)
  const pinned=[pinnedAr?'AR':'',pinnedDit?'DiT':''].filter(Boolean).join('・')
  const pending=takeRequests(rows,'auto')
  const reference=s.hasHistory&&<small>{usingScore?tr("音声化の参照候補"):tr("参照候補")}　{time(s.reference)} 〜 {time(s.range.start)}</small>
  const next=pending.length?pending:review
  const target=[next.some(r=>r.ar===null)?'AR':'',next.some(r=>r.dit===null)?'DiT':''].filter(Boolean).join(tr(" と "))
  const hint=!review.length?tr("自動で指示を作るには、固定を解除してください。"):
    pending.some(r=>!r.source.trim())?tr("選択範囲に使う元プロンプトを入力してください。"):
    s.method==='edit'?tr("音を作り直すには「演奏から再生成」か「音声化のみ」を選びます。"):
    pending.length?tr("実行時に ACE が ")+target+tr(" の指示を作成します。"):
    changed?tr("作成済みの指示を使います。"):tr("元プロンプトを変更すると、ACE が ")+target+tr(" の指示を作成します。")
  return <>
    <div className="row wrap promptTabs">
      {tabs}
      <span className="grow"/>
      {s.promptTab==='source'?<Btn className="accent" tip={tr("元プロンプトから指示を作成")} disabled={!review.length||review.some(r=>!r.source.trim())}
        onClick={()=>void s.proposeTake(review)}><Sparkles/>{tr("指示を事前確認")}</Btn>:<small>{trackLabel(s.track)}</small>}
    </div>
    {s.promptTab==='source'?<div className="sourcePrompt">
      {local.every(r=>r.scope==='global')&&<small>{tr("全体を参照中です。ここでの変更は選択範囲だけに適用されます。")}</small>}
      {local.every(r=>r.scope==='rest')&&<small>{tr("作曲時は休止です。")}{!mixed&&local[0].source&&tr("下の文は再生成用の初期値です。")}</small>}
      {local.every(r=>r.scope==='empty')&&!mixed&&local[0].source&&<small>{tr("局所指定がないため、再生成用の初期値を表示しています。")}</small>}
      <textarea className="draft" value={mixed?'':local[0].source} maxLength={4000} aria-label={tr("元プロンプト")}
        readOnly={!review.length} onChange={e=>s.setSource(e.target.value)}
        placeholder={mixed?tr("区間ごとの指示を使用中。ここに入力すると選択範囲に共通の指示を使います。"):
          ditOnly?tr("例　ピアノを柔らかく、余韻を長めに"):tr("例　ピアノのリズムを細かくして、明るい音色に")}/>
      <div className="row"><small>{hint}{!!pinned&&!!review.length&&tr(" 固定中の ")+pinned+tr(" は保持します。")}</small>
        <span className="grow"/>
        {!review.length&&<Btn tip={tr("選択範囲の指示の固定を解除")} onClick={()=>s.edit(tr("指示の固定を解除"),m=>
          updatePrompts(m,s.trackId,s.range,q=>({
            ...(!ditOnly?{[q.draftAr==null?'lockAr':'draftLockAr']:false}:{}),
            [q.draftDit==null?'lockDit':'draftLockDit']:false
          })))}><LockKeyholeOpen/>{tr("固定を解除")}</Btn>}
        {changed&&<Btn tip={tr("元プロンプトの変更を取り消す")} onClick={()=>s.setSource()}><RotateCcw/>{tr("元に戻す")}</Btn>}
      </div>
      {mixed&&<details><summary>{tr("区間ごとの指示（")}{local.length}{tr("件）")}</summary>
        {local.map(({source,section,span,scope})=><p key={span.start}>{sectionLabel(section?.name)||time(span.start)}　{scope==='rest'?tr("休止"):source||tr("未入力")}</p>)}</details>}
      {local.length===1&&local[0].sectionCue&&local[0].sectionCue!==local[0].source&&
        <details><summary>{tr("作曲時の区間全体の指示")}</summary><p>{local[0].sectionCue}</p></details>}
      {local[0].trackCue&&local[0].trackCue!==local[0].source&&
        <details><summary>{trackLabel(s.track)}{tr(" の共通指示")}</summary><p>{local[0].trackCue}</p></details>}
    </div>:rows.map((row,i)=>{
      const {q,span,name}=row
      const input=instructions(p,s.trackId,span.start),fixed=q[draftLock]??q[lock]??false
      const needsPlan=ar?row.needAr:row.needDit
      return <div key={q.id} className="promptRow">
        <div className="row"><small>{name}　{time(span.start)} – {time(span.end)}</small><span className="grow"/>
          {q[key]!=null&&<Btn tip={tr("下書きを取り消す")} onClick={()=>s.setDraft(undefined,span)}><RotateCcw/></Btn>}
          <Btn tip={fixed?tr("文の固定を解除"):tr("文を固定")} on={fixed} onClick={()=>s.edit(tr("指示の固定を変更"),model=>
            updatePrompts(model,s.trackId,span,{[q[key]==null?lock:draftLock]:!fixed}))}>
            {fixed?<LockKeyhole/>:<LockKeyholeOpen/>}{fixed?tr("固定中"):tr("自動")}</Btn>
          <Btn tip={tr("この文を再提案")} disabled={fixed||!row.source.trim()} onClick={()=>void s.proposeTake(takeRequests([row],ar?'ar':'dit'))}>{tr("再提案")}</Btn>
        </div>
        <textarea className="draft" value={needsPlan?'':input[key]} maxLength={ar?4000:2048} aria-label={i?tr("プロンプトの下書き ")+(i+1):tr("プロンプトの下書き")}
          placeholder={needsPlan&&row.source.trim()?tr("元プロンプトから自動生成します。手入力するとこの指示が固定されます。"):ar?tr("演奏、楽器、展開を入力…"):tr("音色、空間、質感を入力…")} onChange={e=>s.setDraft(e.target.value,span)}/>
        {(q[key]!=null||needsPlan)&&<details><summary>{tr("生成時の文")}</summary><p>{ar?input.ar:input.dit}</p></details>}
      </div>
    })}
    <div className="params">
      <Field label={tr("シード")}><div className="row"><Num label={tr("生成シード")} min={0} max={4294967295} step={1} value={s.seed} onChange={n=>{s.seed=Math.trunc(n);s.emit()}}/>
        <Btn tip={tr("シードを変更")} onClick={()=>{s.seed=seed();s.emit()}}><Shuffle/></Btn></div></Field>
      {s.method!=='dit'&&<Field label="α"><Num label={tr("対比強度")} min={0} max={1} step={.05} value={d.alpha} onChange={n=>s.setting('alpha',n)}/></Field>}
      {s.hasHistory&&<Field label={tr("参照")}><Num label={tr("参照する履歴")} min={0} max={32} step={1} value={d.history} unit={tr("小節")} onChange={n=>s.setting('history',n)}/></Field>}
    </div>
    {reference}
  </>
}
function TransferButtons({s}:Props){
  return <div className="row wrap actions">
    <Btn tip={s.locked?tr("範囲を固定解除"):tr("選択範囲を固定")} onClick={()=>s.lock()} on={s.locked}>{s.locked?<LockKeyholeOpen/>:<LockKeyhole/>}{s.locked?tr("解除"):tr("固定")}</Btn>
    {[false,true].map(move=><Btn key={String(move)} tip={move?tr("範囲を再配置"):tr("範囲を複製")} onClick={()=>{s.dialog='transfer';s.shift=move;s.target=clamp(s.position===s.range.start?s.range.end:s.position,0,s.model.duration-len(s.range));s.emit()}}>
      {move?<MoveHorizontal/>:<Copy/>}{move?tr("再配置"):tr("複製")}</Btn>)}
  </div>
}
function ClipPanel({s}:Props){
  const c=s.clip
  if(!c)return <p>{tr("波形をクリックして、編集するクリップを選択してください。")}</p>
  const a=asset(s.model,c.asset)!
  function change(fields:Partial<Clip>){s.edit(tr("クリップ設定"),m=>Object.assign(m.clips.find(e=>e.id===c!.id)!,fields))}
  return <>
    <div className="row wrap"><TransferButtons s={s}/><Btn tip={tr("再生位置で分割")} disabled={c.locked} onClick={()=>s.split()}><Scissors/>{tr("分割")}</Btn>
      <Btn tip={tr("クリップをミュート")} disabled={c.locked} on={!!c.mute} onClick={()=>change({mute:!c.mute})}>{tr("ミュート")}</Btn>
      <Btn tip={tr("クリップを削除")} disabled={c.locked} onClick={()=>s.edit(tr("クリップ削除"),p=>{p.clips=p.clips.filter(a=>a.id!==c.id)})}><Trash2/></Btn>
    </div>
    <Field label={tr("再生成の接続")}><Num label={tr("クロスフェード")} min={0} max={2000} step={5} value={s.fade} unit="ms" onChange={n=>{s.fade=n;s.emit()}}/></Field>
    <fieldset className="matrix" disabled={c.locked}>
      <Field label={tr("配置")}><Num label={tr("クリップ開始")} min={0} max={s.model.duration-len(c)} value={c.start} unit={tr("秒")} onChange={v=>s.change(v,v+len(c))}/></Field>
      <Field label={tr("長さ")}><Num label={tr("クリップ長")} min={.005} max={s.model.duration-c.start} value={len(c)} unit={tr("秒")} onChange={v=>s.change(c.start,c.start+v)}/></Field>
      <Field label={tr("音量")}><Num label={tr("クリップ音量")} min={-96} max={24} value={c.gain||0} unit="dB" step={.5} onChange={gain=>change({gain})}/></Field>
      <Field label={tr("素材 IN")}><Num label={tr("素材の開始")} min={0} max={c.out-.001} value={c.in} unit={tr("秒")} onChange={v=>change({in:v})}/></Field>
      <Field label={tr("素材 OUT")}><Num label={tr("素材の終端")} min={c.in+.001} max={a.duration} value={c.out} unit={tr("秒")} onChange={out=>change({out})}/></Field>
      <Field label={tr("伸縮")}><b>{(100/net(c)).toFixed(2)} %</b></Field>
      {(['fadeIn','fadeOut'] as const).map((key,i)=><Field label={i?tr("フェードアウト"):tr("フェードイン")} key={key}>
        <Num label={key} min={0} max={len(c)*1000} value={(c[key]||0)*1000} unit="ms" step={5} onChange={v=>change({[key]:v/1000})}/></Field>)}
    </fieldset>
    <small>{a.wav}　{a.model||'WAV'}</small>
    {Math.abs(net(c)-1)>.0001&&<p>{tr("即時再生では音程も変化します。音程を保った結果は「書出し音を試聴」で確認できます。")}</p>}
  </>
}
function HitPanel({s}:Props){
  const h=s.hit
  function change(fields:Partial<Hit>){if(h)s.edit(tr("打点編集"),m=>Object.assign(m.drums.find(e=>e.id===h.id)!,fields));s.emit()}
  if(!s.drums)return <p>{tr("この曲にはドラムトラックがありません。")}</p>
  return <>
    <div className="row"><b>{h?tr("打点を編集"):tr("新規打点")}</b><span className="grow"/>
      <Btn tip={tr("再生位置に打点を追加")} onClick={()=>s.addHit(s.position)}><Plus/>{tr("追加")}</Btn>
      <Btn tip={tr("選択打点を削除")} disabled={!h} onClick={()=>s.removeHit()}><Trash2/>{tr("削除")}</Btn></div>
    <div className="matrix">
      <Field label={tr("種類")}><select value={h?.kind??s.kind} onChange={e=>{s.kind=e.target.value as Hit['kind'];change({kind:s.kind})}}>
        {kinds.map(k=><option key={k} value={k}>{kindLabel()[k]}</option>)}</select></Field>
      <Field label={tr("位置")}><Num label={tr("打点位置")} min={0} max={s.model.duration} unit={tr("秒")} value={h?.time??s.position} onChange={t=>h?change({time:t}):s.seek(t)}/></Field>
      <Field label={tr("強さ")}><Num label={tr("ベロシティ")} value={h?.velocity??s.velocity} min={0} max={2} step={.05} onChange={v=>{s.velocity=v;change({velocity:v})}}/></Field>
    </div>
    <Field label={tr("サンプル")}><select value={h?.asset??s.sample} onChange={e=>{s.sample=e.target.value;change({asset:s.sample,guide:false})}}>
      {!h&&<option value="">{tr("種類から選択")}</option>}{s.model.assets.map(a=><option key={a.id} value={a.id}>{a.wav}</option>)}</select></Field>
    {h&&<div className="row">
      <Btn tip={tr("打点をミュート")} on={!!h.mute} onClick={()=>change({mute:!h.mute})}>{tr("ミュート")}</Btn>
      <Btn tip={tr("ガイドは発音しません")} on={!!h.guide} onClick={()=>change({guide:!h.guide})}>{tr("ガイドのみ")}</Btn>
      <Btn tip={tr("選択を解除")} onClick={()=>{s.hitId='';s.emit()}}>{tr("選択解除")}</Btn>
    </div>}
    <small>{tr("上からハット、スネア、キック、フィル。打点の行をクリックして入力できます。")}</small>
  </>
}

function TokenPanel({s}:Props){
  const clips=s.model.clips.filter(c=>c.track===s.trackId&&active(c)&&overlaps(c,s.range))
  return <>
    <TransferButtons s={s}/>
    <small>{tr("実素材と対応するトークンを一緒に編集します。番号は素材内の 0 始まりです。")}</small>
    {clips.map(c=>{
      const a=asset(s.model,c.asset)!,tokens=s.bank.get(c.asset)?.tokens
      if(!tokens)return <p key={c.id}>{a.wav}{tr(" は音楽トークンを含みません。")}</p>
      const hz=tokens.rate*tokenRatio(s.model,c), i=Math.floor(sourceAt(c,s.range.start)*hz+1e-7),end=Math.min(tokens.codes.length,Math.round(sourceAt(c,s.range.end)*hz))
      const cur=clamp(Math.floor(sourceAt(c,s.position)*hz+1e-7),i,Math.max(i,end-1))
      return <div key={c.id} className="codeSource">
        <div className="row"><b>{a.tokens}</b><span className="grow"/><small>#{i} – {end-1}　{Math.max(0,end-i)}{tr(" 個")}</small></div>
        <small>{time(c.start)} → {time(c.end)}{tr("　素材 ")}{time(c.in)} → {time(c.out)}{a.sourceAsset?tr("　原列 ")+a.sourceAsset+' / '+a.sourceIn+'s':''}</small>
        <div className="row codes">{tokens.codes.slice(cur,Math.min(end,cur+10)).map((code,n)=><span key={n} title={'#'+(cur+n)}>{code}</span>)}</div>
      </div>
    })}
    {!clips.length&&<p>{tr("範囲内にトークンの参照元がありません。")}</p>}
  </>
}
export function ParameterSelect({s,label}:Props&{label?:string}){
  return <select aria-label={label} value={s.parameter} onChange={e=>{s.parameter=e.target.value as Param;s.selectedPoint=undefined;s.focus('auto')}}>
    {Object.entries(params).filter(([k])=>k!=='alpha'||s.method!=='dit').map(([k,[name]])=><option key={k} value={k}>{name}</option>)}</select>
}
function AutoPanel({s}:Props){
  const point=s.points.find(x=>x.time===s.selectedPoint)
  const [name,min,max,base,unit]=params[s.parameter]
  const t=point?.time??s.position,v=point?.value??s.pointValue(t,base)
  return <>
    <Field label={tr("パラメーター")}><ParameterSelect s={s}/></Field>
    <div className="row wrap actions">
      <Num label={tr("制御点の時刻")} value={t} min={0} max={s.model.duration} unit={tr("秒")} onChange={n=>s.setPoint(n,v,t)}/>
      <Num label={name} value={v} min={min} max={max} unit={unit} step={max>2?1:.05} onChange={n=>s.setPoint(t,n)}/>
      <Btn tip={tr("現在の再生位置に追加")} onClick={()=>s.setPoint(s.position,s.pointValue(s.position,base))}><Plus/>{tr("追加")}</Btn>
      <Btn tip={tr("制御点を削除")} disabled={!point} onClick={()=>s.setPoint(t,null)}><Trash2/></Btn>
    </div>
    <div className="row wrap">{s.points.map(x=><Btn tip={tr("制御点 ")+x.time} key={x.time} on={point===x} onClick={()=>{s.selectedPoint=x.time;s.seek(x.time)}}>{time(x.time)}　{+x.value.toFixed(3)} {unit}</Btn>)}</div>
    <small>{s.parameter==='alpha'||s.parameter==='history'?tr("生成時に適用されます。参照履歴は選択開始時の値を使用します。"):tr("制御点を直線で補間します。タイムラインをクリックして値を指定できます。")}</small>
  </>
}
export function Inspector({s}:Props){
  const tabs={prompt:tr("プロンプト"),clip:tr("波形"),drums:tr("打点"),tokens:tr("トークン"),auto:tr("オートメーション")}
  return <section className="panel editorPanel">
    <div className="panelTitle tabs">
      {(Object.keys(tabs) as (keyof typeof tabs)[]).filter(k=>k!=='drums'||s.drums).map(k=>
        <Btn tip={tabs[k]} on={k===s.tab} key={k} onClick={()=>s.focus(k)}>{tabs[k]}</Btn>)}
    </div>
    <div className="inside" key={s.tab==='prompt'?s.promptTab:s.tab}>
      {s.tab==='prompt'?<PromptPanel s={s}/>:s.tab==='clip'?<ClipPanel s={s}/>:s.tab==='drums'?<HitPanel s={s}/>:s.tab==='tokens'?<TokenPanel s={s}/>:<AutoPanel s={s}/>}
    </div>
  </section>
}
export function Takes({s}:Props){
  const p=s.model
  const grouped=p.clips.filter(c=>c.track===s.trackId&&c.takeGroup&&c.take&&overlaps(c,s.range))
  const groups=[...new Set(grouped.map(c=>c.takeGroup!))]
  const a=asset(p,s.clip?.asset)
  const h=p.history
  const labels=strategyLabels()
  const strategyName=(value:unknown)=>typeof value==='string'&&Object.hasOwn(labels,value)?labels[value as Strategy]:''
  return <aside className="panel takes">
    <div className="panelTitle tabs">
      <Btn tip={tr("テイク比較")} on={s.takeTab==='takes'} onClick={()=>{s.takeTab='takes';s.emit()}}><Headphones/>{tr("テイク比較")}</Btn>
      <Btn tip={tr("生成履歴")} on={s.takeTab==='history'} onClick={()=>{s.takeTab='history';s.emit()}}><History/>{tr("生成履歴 ")}<small>{h.length}</small></Btn>
    </div>
    <div className="inside">
      {s.takeTab==='takes'?<>
        {groups.length?groups.map(group=>{
          const members=p.clips.filter(c=>c.takeGroup===group)
          const start=Math.min(...members.map(c=>c.start)),end=Math.max(...members.map(c=>c.end))
          return <div className="takeGroup" key={group}>
            <Btn tip={tr("テイクの範囲を選択")} className="groupLabel" onClick={()=>s.select({start,end})}>{trackLabel(s.track)}　{time(start)} – {time(end)}</Btn>
            {[...new Set(members.map(c=>c.take!))].map(take=>{
              const list=members.filter(c=>c.take===take),c=list[0],a=asset(p,c.asset)
              const on=list.some(active),listen=s.audition?.group===group&&s.audition.take===take
              const q=p.prompts.find(q=>q.take===take&&q.takeGroup===group)
              const label=strategyName(h.find(e=>e.asset===c.asset&&e.takeGroup===group)?.strategy)
              return <div key={take} className={'take '+(on?'adopted ':'')+(listen?'listening':'')}>
                <Btn tip={tr("テイク ")+take+tr(" を試聴")} onClick={()=>{if(listen&&s.playing)s.pause();else s.compare(group,take)}}>
                  <b>{take}</b><span title={q?.ar||a?.prompt}>{shortPrompt(q?.ar||a?.prompt||a?.id||'',p.prompts.filter(e=>e.takeGroup===group).map(e=>e.ar||''))}<small>{listen?tr("試聴中　"):''}{label&&label+' · '}{a?.seed!=null?'Seed '+a.seed:a?.wav}</small></span>
                  <Headphones/>
                </Btn>
                <Btn tip={tr("テイク ")+take+tr(" を採用")} disabled={on&&!s.audition} onClick={()=>s.compare(group,take,true)}>{on?<><Check/>{tr("採用中")}</>:tr("採用")}</Btn>
              </div>
            })}
          </div>
        }):<div className="original"><Music2/><div><b>{s.track?.overdub?trackLabel(s.track):(a?.wav.split('/').pop()||trackLabel(s.track))}</b><small>{a?.model||tr("オリジナル音源")}{a?.seed!=null?'　Seed '+a.seed:''}</small></div><Check/></div>}
        {!groups.length&&<p>{tr("選択範囲を再生成すると、ここで元の演奏と新しいテイクを聴き比べられます。")}</p>}
        {s.audition&&<Btn tip={tr("元のミックスに戻る")} onClick={()=>s.resetListen()}>{tr("試聴を終了")}</Btn>}
        {a&&<details><summary>{tr("選択中の素材と生成条件")}</summary><pre>{JSON.stringify(a,null,2)}</pre></details>}
      </>:<>
        {!h.length&&<p>{tr("生成の記録はありません。")}</p>}
        {h.slice().reverse().map((event,i)=><details key={i}>
          <summary>{strategyName(event.strategy)||(event.action==='add_track'?String(event.instrument)+tr(" を追加"):String(event.action||tr("記録")))}　{event.method?String(event.method).toUpperCase():''} {event.seed!=null?'Seed '+event.seed:''}</summary>
          {typeof event.start==='number'&&typeof event.end==='number'&&<Btn tip={tr("履歴の位置を選択")} onClick={()=>s.select({start:Number(event.start),end:Number(event.end)})}>{time(event.start)} – {time(event.end)}</Btn>}
          <pre>{JSON.stringify(event,null,2)}</pre>
        </details>)}
      </>}
    </div>
  </aside>
}

