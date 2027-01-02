import test from 'node:test'
import {setLocale,isChoice,systemLanguage,tr} from '../src/i18n.ts'
setLocale('ja')
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {scoreState,trackLabel,sectionLabel,proposalLabel,takeOptions,usesScore,usesStyle,strategyLabels} from '../src/model.ts'
import {arrange,bar,changeClip,choose,curve,draft,instructions,mark,normalize,point,round,setContrast,setLock,shortPrompt,sourceAt,split,tokenRatio,transfer,updatePrompts,valueAt} from '../src/model.ts'
import {applyProposals,compositionPrompt,globalPrompt,localPrompts,promptRows,promptSource,setGlobalPrompt,songPlan,songRuns,sourceDraft,takeRequests} from '../src/model.ts'
const mk=()=>normalize({
 version:2,title:'編集試験',bpm:120,meter:'4/4',duration:8,master:'audio/master.wav',
 plan:{intent:'保持',extra:{nested:['ABC']}},
 tracks:[{id:'t',name:'演奏',kind:'audio'},{id:'d',name:'ドラム',kind:'drums'}],
 sections:[{id:'a',start:0,end:4,name:'A'},{id:'b',start:4,end:8,name:'B'}],
 assets:[{id:'p',duration:12,wav:'audio/p.wav',tokenDuration:6,tokens:'tokens/p.json'}],
 clips:[{id:'c',track:'t',asset:'p',start:0,end:8,in:2,out:12,fadeIn:.25,fadeOut:.5,unknown:1}],
 drums:[{id:'h',track:'d',asset:'p',kind:'kick',time:4,velocity:.75}],
 prompts:[{id:'q1',track:'t',start:0,end:4,ar:'A',seed:5},{id:'q2',track:'t',start:4,end:8,ar:'B',seed:6}],
 automation:[{track:'t',param:'gain',points:[{time:0,value:0},{time:8,value:-8}]}]
})
test('score availability and reasons match the engine fixtures',()=>{
 const data=JSON.parse(readFileSync(new URL('./fixture/score-state.json',import.meta.url),'utf8'))
 const r=data.selection
 for(const {name,patch,reason} of data.cases){
   assert.deepEqual(scoreState({...data.project,...patch},r.track,r),{available:!reason,reason},name)
 }
 const short=new Map([['original',{tokens:{codes:[0]}}]])
 assert.match(scoreState(data.project,r.track,r,short).reason,/途切れ/)
 assert.ok(scoreState(data.project,r.track,{start:0,end:.37}).available)
})
test('retake strategies choose a usable default and keep style and score independent',()=>{
 const ok={available:true,reason:''},missing={available:false,reason:'Missing score'}
 assert.equal(takeOptions('cover',ok,600).strategy,'cover')
 assert.equal(takeOptions('cover',ok,600.01).strategy,'score')
 assert.equal(takeOptions('free',ok,600.01).recommended,'score')
 assert.match(takeOptions('cover',ok,601).reason,/600/)
 const fallback=takeOptions('cover',missing,12)
 assert.equal(fallback.strategy,'free')
 assert.equal(fallback.reason,missing.reason)
 for(const id of Object.keys(strategyLabels())){
   assert.equal(takeOptions(id,ok,12).strategy,id)
   assert.equal(takeOptions(id,ok,12).recommended,'cover')
   assert.equal(takeOptions(id,missing,12).recommended,'free')
   assert.equal(fallback.available[id],!usesScore(id))
   assert.equal(usesStyle(id),['cover_style','style'].includes(id))
 }
 assert.equal(takeOptions('style',missing,12).strategy,'style')
 assert.equal(takeOptions('free',ok,12).strategy,'free')
})
test('editable tempo, mixed meter and fractional beats',()=>{
 assert.equal(bar(mk()),2)
 assert.equal(bar({bpm:180,meter:'6/8'}),1)
 assert.equal(round(3.1415926535),3.141593)
})
test('split preserves media offsets, fades and unknown metadata',()=>{
 const p=mk(),right=split(p,'c',4),left=p.clips[0]
 assert.equal(left.out,7);assert.equal(right.in,7)
 assert.equal(left.fadeIn,.25);assert.equal(left.fadeOut,0)
 assert.equal(right.fadeOut,.5);assert.equal(right.fadeIn,0)
 assert.equal(right.unknown,1);assert.equal(sourceAt(right,6),9.5)
 assert.equal(tokenRatio(p,left),.5)
 assert.throws(()=>split(p,'c',4))
 changeClip(p,right.id,4,6)
 assert.equal(sourceAt(right,5),9.5)
})
test('partial lock rejects overlap and duplication keeps source mapping',()=>{
 const p=mk()
 setLock(p,'t',{start:2,end:4},true)
 assert.equal(p.clips.length,3)
 assert.throws(()=>transfer(p,'t',{start:0,end:2},2,false))
 transfer(p,'t',{start:2,end:4},6,false)
 const c=p.clips.find(e=>e.start===6)
 assert.equal(c.in,4.5);assert.equal(c.out,7);assert.equal(c.locked,false)
 assert.throws(()=>transfer(p,'t',{start:2,end:4},5,true))
 setLock(p,'t',{start:2,end:4},false)
 transfer(p,'t',{start:2,end:4},5,true)
 assert.ok(!p.clips.some(c=>c.start===2))
})
test('section edits move hits on half-open boundaries and stretch audio, prompts, automation',()=>{
 const p=mk()
 arrange(p,'b','left')
 assert.equal(p.drums[0].time,0);assert.equal(p.clips[0].in,7)
 assert.equal(instructions(p,'t',0).ar,'B')
 assert.equal(valueAt(curve(p,'t','gain'),1,0),-5)
 arrange(p,'b','resize',6)
 assert.equal(p.duration,10);assert.equal(p.sections[1].start,6)
 assert.equal(p.clips[0].end,6);assert.equal(p.clips[0].out,12)
 const clone=arrange(p,'b','duplicate')
 assert.equal(p.duration,16);assert.equal(p.drums[1].time,6)
 assert.equal(new Set(p.clips.map(c=>c.id)).size,p.clips.length)
 arrange(p,clone.id,'delete');assert.equal(p.duration,10)
 arrange(p,'a','insert',2);assert.equal(p.duration,12)
 assert.deepEqual(p.plan.extra,{nested:['ABC']})
})
test('mark an existing WAV span without changing media',()=>{
 const p=mk(),before=structuredClone(p.clips)
 mark(p,{start:1,end:6},'中央')
 assert.deepEqual(p.sections.map(x=>[x.start,x.end]),[[0,1],[1,6],[6,8]])
 assert.deepEqual(p.clips,before)
})
test('global, interval and DiT drafts preserve each original prompt and seed',()=>{
 const p=mk(),r={start:1,end:7}
 draft(p,'t',{start:0,end:p.duration},'draftAr','common')
 draft(p,'t',r,'draftAr','local')
 draft(p,'t',r,'draftDit','tone')
 updatePrompts(p,'t',r,{alpha:.6,history:3})
 assert.equal(instructions(p,'t',0).draftAr,'common')
 assert.equal(instructions(p,'t',3).ar,'A')
 const edited=p.prompts.find(q=>q.track==='t'&&q.start<=3&&3<q.end)
 assert.equal(edited.draftLockDit,true)
 assert.equal(edited.draftLockAr,true)
 assert.equal(edited.lockDit??false,false)
 assert.equal(instructions(p,'t',6).ar,'B')
 assert.equal(instructions(p,'t',6).draftDit,'tone')
 assert.equal(instructions(p,'t',6).alpha,.6)
 assert.equal(p.prompts.find(e=>e.start===4).seed,6)
 assert.equal(instructions(p,'t',7).draftAr,'common')
 assert.equal(new Set(p.prompts.map(q=>q.id)).size,p.prompts.length)
 assert.equal(shortPrompt('genre. first phrase',['genre. first phrase','genre. alternative']),'first phrase')
})
test('take selection activates the whole take and its prompt, leaving other groups intact',()=>{
 const p=mk(),a=p.clips[0]
 Object.assign(a,{takeGroup:'g',take:'A'})
 p.clips.push({...a,id:'alt',take:'B',active:false})
 p.prompts[0].takeGroup='g';p.prompts[0].take='A'
 p.prompts.push({...p.prompts[0],id:'new',ar:'alternate',take:'B',active:false})
 choose(p,'g','B')
 assert.equal(instructions(p,'t',1).ar,'alternate')
 assert.equal(a.active,false);assert.equal(p.clips[1].active,true)
 assert.throws(()=>choose(p,'g','C'))
})
test('a single brief updates only the selection and previews stay valid until the next edit',()=>{
 const p=mk(),r={start:2,end:6},rows=(method='ar')=>promptRows(p,'t',r,method)
 p.plan.prompt='whole song'
 p.sections[0].cue='intro'
 for(const q of p.prompts)q.dit='old tone'
 p.prompts[1].lockDit=true
 p.prompts.push({...p.prompts[0],id:'unused',active:false,sourcePrompt:'inactive'})
 assert.deepEqual(rows().map(r=>r.source),['intro','whole song'])
 assert.deepEqual(takeRequests(rows(),'auto'),[])
 sourceDraft(p,'t',r,'弾むピアノ')
 const ask=takeRequests(rows(),'auto')
 assert.deepEqual(ask,[{start:2,end:4,source:'弾むピアノ',ar:null,dit:null},
   {start:4,end:6,source:'弾むピアノ',ar:null,dit:'old tone'}])
 assert.deepEqual(takeRequests(rows('dit'),'auto'),[{start:2,end:4,source:'弾むピアノ',ar:'A',dit:null}])
 applyProposals(p,'t',ask,[{ar:'one',dit:'new tone'},{ar:'two',dit:'ignored'}])
 assert.deepEqual(takeRequests(rows(),'auto'),[])
 assert.deepEqual(rows().map(r=>[r.ar,r.dit]),[['one','new tone'],['two','old tone']])
 assert.equal(instructions(p,'t',1).draftAr,'A')
 assert.equal(instructions(p,'t',7).draftAr,'B')
 assert.equal(p.prompts.find(q=>q.id==='unused').draftSource,undefined)
 assert.equal(p.plan.prompt,'whole song')
 draft(p,'t',r,'draftAr','pinned')
 sourceDraft(p,'t',r,'柔らかく')
 assert.deepEqual(takeRequests(rows(),'auto'),[{start:2,end:4,source:'柔らかく',ar:'pinned',dit:null}])
 assert.equal(takeRequests(rows('dit'),'auto')[0].ar,'A')
 sourceDraft(p,'t',r,undefined)
 assert.deepEqual(rows().map(r=>[r.source,r.ar,r.dit]),[['intro','pinned','old tone'],['whole song','pinned','old tone']])
 assert.deepEqual(takeRequests(rows(),'auto'),[])
})
test('DiT preview never produces AR or blocks an AR request after switching modes',()=>{
 const p=mk(),r={start:0,end:4}
 p.tracks[0].overdub=true
 p.plan.tracks=[{name:'Bass',id:'t',cue:'low and round'}]
 p.sections[0].cue='do not use for a solo'
 assert.equal(promptSource(p,p.prompts[0]).original,'low and round')
 p.prompts[0].cue='short'
 assert.equal(promptSource(p,p.prompts[0]).original,'short')
 sourceDraft(p,'t',r,'暖かく')
 const asks=method=>takeRequests(promptRows(p,'t',r,method),'auto')
 applyProposals(p,'t',asks('dit'),[{ar:'ignore',dit:'warm'}])
 assert.deepEqual(asks('dit'),[])
 assert.deepEqual(asks('ar'),[{...r,source:'暖かく',ar:null,dit:'warm'}])
 assert.equal(instructions(p,'t',0).draftAr,'A')
 sourceDraft(p,'t',r,'別の音へ')
 assert.deepEqual(asks('ar'),[{...r,source:'別の音へ',ar:null,dit:null}])
})
test('global and local lanes split at live section edges without splitting an ACE job',()=>{
 const p=mk()
 assert.equal(globalPrompt(p),'保持')
 p.plan.prompt='Keep the pulse steady.'
 p.sections[0].cue=p.plan.prompt
 p.sections[1].cue='Let the bass enter.'
 p.prompts=[{id:'a',track:'t',start:0,end:8,ar:'one caption',dit:'one tone'}]
 const rows=()=>localPrompts(p,'t').map(({span,scope,source})=>[span.start,span.end,scope,source])
 assert.deepEqual(rows(),[[0,4,'global',p.plan.prompt],[4,8,'section','Let the bass enter.']])
 assert.deepEqual(localPrompts(p,'t',{start:3,end:5}).map(r=>r.span),[{start:3,end:4},{start:4,end:5}])
 assert.equal(promptRows(p,'t',{start:0,end:8},'ar').length,1)
 sourceDraft(p,'t',{start:3,end:6},'Make this quieter.')
 assert.deepEqual(rows(),[[0,3,'global',p.plan.prompt],[3,4,'draft','Make this quieter.'],
   [4,6,'draft','Make this quieter.'],[6,8,'section','Let the bass enter.']])
 assert.equal(globalPrompt(p),'Keep the pulse steady.')
 p.sections=[];p.prompts=[];p.plan={}
 assert.deepEqual(rows(),[[0,8,'empty','']])
})
test('local lane follows the selected instrument, rests, drafts and active takes',()=>{
 const p=mk()
 p.plan={prompt:'Quiet strings',tracks:[{id:'t',name:'Cello',cue:'Warm legato'}]}
 p.sections[0].cue='Build slowly'
 p.sections[0].parts={Cello:{cue:'Short bow strokes'}}
 p.sections[1].parts={Cello:{rest:true}}
 p.prompts=[p.prompts[0],{id:'inactive',track:'t',start:1,end:2,active:false,sourcePrompt:'discarded'},
   {id:'other',track:'d',start:1,end:3,cue:'Drum roll'}]
 const rows=()=>localPrompts(p,'t')
 assert.deepEqual(rows().map(r=>r.scope),['part','rest'])
 assert.equal(rows()[0].sectionCue,'Build slowly')
 assert.equal(rows()[0].source,'Short bow strokes')
 assert.equal(rows()[0].trackCue,'Warm legato')
 Object.assign(p.clips[0],{takeGroup:'group',take:'A'})
 p.prompts.push({id:'take',track:'t',start:0,end:4,takeGroup:'group',take:'B',sourcePrompt:'Pizzicato'})
 assert.equal(rows()[0].scope,'part')
 p.clips[0].take='B'
 assert.equal(rows()[0].source,'Pizzicato')
 assert.equal(rows()[0].scope,'take')
 p.prompts.at(-1).draftSource=''
 assert.equal(rows()[0].scope,'draft')
 assert.equal(rows()[0].source,'')
 p.prompts=[{id:'added',track:'t',start:0,end:4}];p.tracks[0].overdub=true
 assert.equal(rows()[0].scope,'track')
 assert.equal(rows()[0].sectionCue,'')
 assert.equal(rows()[1].scope,'empty')
})
test('global edits retain the original song, local overrides, pins and isolated instruments',()=>{
 const p=mk(),r={start:0,end:8}
 p.plan.prompt='Old piano'
 p.sections[0].cue=p.plan.prompt
 p.sections[1].cue='Let the bass enter'
 p.tracks.push({id:'solo',kind:'audio',name:'Flute',overdub:true})
 p.prompts.push({id:'solo',track:'solo',start:0,end:8,cue:'Long tones',ar:'solo',dit:'dry',draftAutoAr:true,draftAr:'flute'})
 Object.assign(p.prompts[0],{dit:'old tone',draftAutoAr:true,draftAr:'old proposal',draftAutoDit:true,draftDit:'pinned',draftLockDit:true})
 Object.assign(p.prompts[1],{draftSource:'Short notes',draftAr:'manual',draftLockAr:true,dit:'old tone'})
 const ask=(track='t',method='ar')=>takeRequests(promptRows(p,track,r,method),'auto')
 setGlobalPrompt(p,'New piano')
 assert.equal(compositionPrompt(p),'Old piano')
 assert.equal(globalPrompt(p),'New piano')
 assert.deepEqual(localPrompts(p,'t').map(x=>[x.scope,x.source]),[['global','New piano'],['draft','Short notes']])
 assert.equal(p.sections[1].cue,'Let the bass enter')
 assert.equal(p.prompts[0].ar,'A')
 assert.equal(p.prompts[0].draftAr,undefined)
 assert.equal(p.prompts[0].draftDit,'pinned')
 assert.equal(p.prompts.at(-1).draftAr,'flute')
 assert.deepEqual(ask('solo'),[])
 assert.deepEqual(ask(),[{start:0,end:4,source:'New piano',ar:null,dit:'pinned'},
   {start:4,end:8,source:'Short notes',ar:'manual',dit:null}])
 applyProposals(p,'t',ask(),[{ar:'new AR'},{dit:'new DiT'}])
 assert.deepEqual(ask(),[])
 setGlobalPrompt(p,'Another piano')
 assert.equal(ask().length,2)
 setGlobalPrompt(p,compositionPrompt(p))
 assert.equal(p.plan.editedPrompt,undefined)
 assert.deepEqual(ask(),[{start:4,end:8,source:'Short notes',ar:'manual',dit:null}])
})
test('each take remembers which song brief its AR and DiT actually used',()=>{
 const p=mk(),r={start:0,end:4}
 p.plan.prompt='Start'
 Object.assign(p.prompts[0],{dit:'room',cue:'Short phrasing'})
 const ask=(method='ar')=>takeRequests(promptRows(p,'t',r,method),'auto')
 setGlobalPrompt(p,'Change')
 assert.deepEqual(ask('dit'),[{...r,source:'Short phrasing',ar:'A',dit:null}])
 p.prompts[0].songDit='Change'
 assert.deepEqual(ask('dit'),[])
 assert.deepEqual(ask(),[{...r,source:'Short phrasing',ar:null,dit:'room'}])
 p.prompts[0].songAr='Change'
 assert.deepEqual(ask(),[])
 setGlobalPrompt(p,'Start')
 assert.deepEqual(ask(),[{...r,source:'Short phrasing',ar:null,dit:null}])
})
test('an imported song can receive a first global brief and return to empty',()=>{
 const p=mk()
 p.plan={};p.prompts=[];p.sections=[]
 setGlobalPrompt(p,'Felt piano')
 assert.equal(localPrompts(p,'t')[0].source,'Felt piano')
 assert.equal(p.prompts.length,0)
 setGlobalPrompt(p,'')
 assert.equal(globalPrompt(p),'')
 assert.equal(localPrompts(p,'t')[0].scope,'empty')
})
test('whole song prepares both captions for every eligible track and preserves local input and pins',()=>{
 const p=mk()
 p.plan={prompt:'A trio',tracks:[{id:'v',name:'Viola'}]}
 p.sections[0].cue='Open quietly';p.sections[1].parts={Viola:{rest:true}}
 p.tracks.push({id:'v',kind:'audio',name:'Viola'},{id:'o',kind:'audio',name:'Overdub',overdub:true})
 p.clips.push(...['v','o','d'].map(track=>({...p.clips[0],id:track,track})))
 p.prompts=[{id:'line',track:'t',start:0,end:8,ar:'old',dit:'old',lockDit:true},
   {id:'v',track:'v',start:0,end:4,cue:'Soft bow',ar:'a',dit:'d'}]
 setGlobalPrompt(p,'Tight and dry')
 const before=structuredClone(p)
 const plan=songPlan(p)
 assert.equal(plan.problem,'')
 assert.deepEqual(plan.tracks.map(t=>t.track.id),['t','v'])
 assert.deepEqual(plan.tracks.map(t=>t.requests),[
   [{start:0,end:4,source:'Open quietly',ar:null,dit:'old'},{start:4,end:8,source:'Tight and dry',ar:null,dit:'old'}],
   [{start:0,end:4,source:'Soft bow',ar:null,dit:null}]])
 assert.deepEqual(songRuns(p,plan,12,.04).map(r=>[r.track,r.start,r.end,r.seed]),[['t',0,8,12],['v',0,4,13]])
 assert.deepEqual(p,before)
 applyProposals(p,'t',plan.tracks[0].requests,[{ar:'first'},{ar:'second'}])
 assert.deepEqual(localPrompts(p,'t').map(r=>[r.source,r.q.draftAr,r.q.dit]),[['Open quietly','first','old'],['Tight and dry','second','old']])
})
test('whole song excludes protected clips, gaps and inactive alternatives, and respects take boundaries',()=>{
 const p=mk(),c=p.clips[0]
 p.clips=[[0,1,{}],[1,2,{locked:true}],[2,3,{}],[3,4,{mute:true}],[5,6,{}],
   [6,8,{takeGroup:'g',take:'A'}],[6,8,{takeGroup:'g',take:'B',active:false}]].map(([start,end,flags],i)=>({...c,id:String(i),start,end,...flags}))
 sourceDraft(p,'t',{start:2,end:3},'local draft')
 const plan=songPlan(p)
 assert.deepEqual(plan.tracks[0].spans.map(r=>[r.start,r.end]),[[0,1],[2,3],[5,6],[6,8]])
 assert.equal(plan.tracks[0].requests[1].source,'local draft')
 p.clips.forEach(c=>c.locked=true)
 assert.ok(songPlan(p).problem)
})
test('an extended performance splits at the ACE limit without extra proposals',()=>{
 const p=mk()
 p.duration=1180
 p.sections=[{id:'long',name:'Long section',start:0,end:1180,cue:'Stay calm'}]
 p.prompts=[{id:'all',track:'t',start:0,end:1180,ar:'old',dit:'old'}]
 p.clips[0].end=1180
 const plan=songPlan(p)
 assert.equal(plan.problem,'')
 assert.equal(plan.tracks[0].requests.length,1)
 assert.deepEqual(songRuns(p,plan,1,.05).map(r=>[r.start,r.end]),[[0,580],[580,1180]])
 p.tracks[0].mute=true
 assert.equal(songPlan(p).tracks.length,0)
})
test('automation interpolation, moving, clamping and deleting points',()=>{
 const p=mk()
 point(p,'t','alpha',1,.2);point(p,'t','alpha',3,1.7)
 assert.ok(Math.abs(valueAt(curve(p,'t','alpha'),2,0)-.6)<1e-6)
 point(p,'t','alpha',4,.33,3)
 assert.deepEqual(curve(p,'t','alpha')[1],{time:4,value:.33})
 point(p,'t','alpha',4,null);point(p,'t','alpha',1,null)
 assert.equal(curve(p,'t','alpha').length,0)
})

test('continuous alpha applies to the pulse without changing the lead or the adjacent section',()=>{
 const p=mk()
 p.mode='continuous'
 p.prompts[1].start=3
 p.prompts[0].end=3
 for(const v of [1,.25,0]){
   setContrast(p,'t',p.sections[1],v)
   for(const t of [0,3,3.96,5,7])assert.equal(instructions(p,'t',t).alpha,0)
   for(const t of [4,4.24,4.96])assert.equal(instructions(p,'t',t).alpha,v)
   assert.equal(instructions(p,'t',3).ar,'B')
 }
})

test('OS language order, Chinese script override and English fallback',()=>{
  for(const [input,expected] of [
    [[], 'en'],[['ko-KR'],'en'],[['fr-CA','ja-JP','en-US'],'ja'],[['en-CA','zh-TW'],'en'],
    [['zh-Hans-TW'],'zh-CN'],[['zh_SG'],'zh-CN'],[['zh'],'zh-CN'],[['zh-Hant'],'zh-TW'],
    [['zh-HK'],'zh-TW'],[['zh-MO'],'zh-TW'],[['zh_TW'],'zh-TW']
  ])assert.equal(systemLanguage(input),expected)
  assert.ok(isChoice('auto'))
  for(const invalid of ['__proto__','constructor','zh','',null,[]])assert.equal(isChoice(invalid),false)
})

test('Editor catalogs, built-in track labels and project data are independent',()=>{
  const p=mk(),before=JSON.stringify(p)
  const load=lang=>JSON.parse(readFileSync(new URL('../src/locales/'+lang+'.json',import.meta.url),'utf8'))
  const en=load('en')
  try{
    for(const lang of ['en','zh-CN','zh-TW']){
      const messages=load(lang)
      assert.deepEqual(Object.keys(messages).sort(),Object.keys(en).sort())
      setLocale(lang)
      for(const [key,value] of Object.entries(messages)){
        assert.ok(value.trim(),key)
        if(key.includes('docs/SETUP.md'))assert.ok(value.includes('docs/SETUP.'+lang+'.md'),value)
        assert.equal(tr(key),value)
      }
      assert.equal(trackLabel(p.tracks[1]),messages['ドラム'])
      assert.equal(trackLabel({kind:'audio',name:'ドラム'}),'ドラム')
      assert.equal(trackLabel({name:'合奏'}),messages['合奏'])
      const short=mk()
      short.tracks[0].name='合奏'
      short.clips[0].end=.04
      assert.ok(songPlan(short).problem.startsWith(messages['合奏']))
      assert.equal(sectionLabel('全曲'),messages['全曲'])
      assert.equal(sectionLabel('選択範囲'),messages['選択範囲'])
      assert.equal(sectionLabel('区間 12'),messages['区間 {0}'].replace('{0}','12'))
      assert.equal(sectionLabel('区間 12 · Coda'),'区間 12 · Coda')
      assert.equal(proposalLabel({section:-1,instrument:'ドラム',name:'打点用素材'}),messages['ドラム']+'　·　'+messages['打点用素材'])
      assert.equal(proposalLabel({section:0,instrument:'合奏',name:'打点用素材'}),messages['合奏']+'　·　打点用素材')
      assert.equal(JSON.stringify(p),before)
    }
  }finally{setLocale('ja')}
})
