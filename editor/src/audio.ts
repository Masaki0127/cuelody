import {tr} from './i18n.ts'
import {active, asset, clamp, curve, len, net, sourceAt, valueAt} from './model.ts'
import type {Project, Span, Clip, Codes, Param} from './model.ts'

export const amp=(db=0)=>10**(clamp(db,-120,36)/20)
export function envelope(c:Clip,t:number){
  const f=(x:number,d?:number)=>d&&d>0?Math.sin(Math.PI/2*clamp(x/d,0,1))**2:1
  return f(t-c.start,c.fadeIn)*f(c.end-t,c.fadeOut)*amp(c.gain)
}
export const muted=(p:Project,id:string)=>!!p.tracks.find(t=>t.id===id)?.mute||p.tracks.some(t=>t.solo)&&!p.tracks.find(t=>t.id===id)?.solo

// Min/max over real PCM. Two levels prevent aliasing when the entire song is visible.
class Peaks {
  channels:Float32Array[]
  low:Float32Array
  high:Float32Array
  rate:number
  constructor(b:AudioBuffer){
    this.rate=b.sampleRate
    this.channels=Array.from({length:Math.min(2,b.numberOfChannels)},(_,i)=>b.getChannelData(i))
    this.low=new Float32Array(Math.ceil(b.length/128));this.high=new Float32Array(this.low.length)
    for(const ch of this.channels){
      for(let i=0,j=0;i<ch.length;i+=128,j++){
        let a=this.low[j],b=this.high[j]
        for(let n=i;n<Math.min(i+128,ch.length);n++){a=Math.min(a,ch[n]);b=Math.max(b,ch[n])}
        this.low[j]=a;this.high[j]=b
      }
    }
  }
  get(t:number,d:number) {
    const from=Math.max(0,Math.floor(t*this.rate)),to=Math.min(this.channels[0].length,Math.ceil((t+d)*this.rate))
    let a=0,b=0
    if(to-from>160){
      for(let i=from>>7;i<Math.ceil(to/128);i++){a=Math.min(a,this.low[i]);b=Math.max(b,this.high[i])}
    }else for(const ch of this.channels)for(let i=from;i<to;i++){a=Math.min(a,ch[i]);b=Math.max(b,ch[i])}
    return [a,b]
  }
}
type Sound={data:AudioBuffer;peaks:Peaks;tokens?:Codes}
export type Bank=Map<string,Sound>
export const context=new AudioContext({sampleRate:48000,latencyHint:'interactive'})
export async function decode(raw:Uint8Array){
  return context.decodeAudioData(new Uint8Array(raw).buffer)
}
export async function loadBank(p:Project,prev:Bank,progress:(s:string)=>void) {
  const map:Bank=new Map()
  for(const a of p.assets) {
    if(prev.has(a.id)){map.set(a.id,prev.get(a.id)!);continue}
    progress(tr("素材を展開中  ")+(map.size+1)+' / '+p.assets.length+'    '+a.wav)
    const data=await decode(await window.music.media(a.id,'wav'))
    const tokens:Codes|undefined=a.tokens?JSON.parse(new TextDecoder().decode(await window.music.media(a.id,'tokens'))):undefined
    map.set(a.id,{data,peaks:new Peaks(data),tokens})
  }
  return map
}
export function sources(p:Project,id:string){
  const clips=p.clips.filter(c=>c.track===id&&active(c))
  const hits=p.drums.filter(d=>d.track===id&&!d.guide&&!d.mute).map(d=>{
    const n=Math.min(asset(p,d.asset)?.duration||0,12)
    return {id:d.id,track:id,asset:d.asset,start:d.time,end:d.time+n,in:0,out:n,gain:20*Math.log10(Math.max(.00001,d.velocity??1))}
  })
  return clips.concat(hits)
}
export function estimate(p:Project,bank:Bank,t:number) {
  // Compare two 140 ms windows of real audio near the requested transition.
  if(t<.16)return null
  const clips=p.tracks.filter(e=>!muted(p,e.id)).flatMap(e=>sources(p,e.id)).filter(c=>!c.mute&&c.start<t+1&&c.end>t-1)
  const loud=(s:number)=>{
    let sum=0
    for(const c of clips){
      if(c.start>s||c.end<=s)continue
      const peak=bank.get(c.asset)?.peaks.get(sourceAt(c,s),.01*net(c))||[0,0]
      sum+=((peak[1]-peak[0])*envelope(c,s))**2
    }
    return sum**.5
  }
  const arr=Array.from({length:161},(_,i)=>loud(t-.8+i*.01))
  let best=.04,where=null
  for(let i=14;i<=146;i++){
    const mean=(a:number)=>arr.slice(a,a+14).reduce((s,v)=>s+v,0)/14
    const l=mean(i-14),r=mean(i)
    const diff=Math.abs(l-r)/(.3+l+r)*(1-Math.abs(i-80)/110)
    if(diff>best&&t-.8+i*.01>.05&&t-.8+i*.01<p.duration-.05){best=diff;where=t-.8+i*.01}
  }
  return where
}
type Cycle={stop:number;start:number;from:number;bus:GainNode;sources:AudioBufferSourceNode[]}
const ac=context
export class Player {
  private cycles:Cycle[]=[]
  private interval=0
  private last=0
  private loop?:Span
  private project?:Project
  private bank:Bank=new Map()
  private rendered?:AudioBuffer
  analyser=ac.createAnalyser()
  level=new Float32Array(512)
  output=ac.createGain()
  constructor(){this.analyser.fftSize=512;this.output.connect(this.analyser);this.analyser.connect(ac.destination)}
  volume(percent:number){this.output.gain.setTargetAtTime(percent/100,ac.currentTime,.01)}
  get playing(){return !!this.interval}
  get position(){
    const c=this.cycles.find(c=>ac.currentTime<c.stop)??this.cycles.at(-1)
    return c?c.from+clamp(ac.currentTime-c.start,0,c.stop-c.start):this.last
  }
  get peak(){
    if(!this.playing)return 0
    this.analyser.getFloatTimeDomainData(this.level)
    return this.level.reduce((a,n)=>Math.max(a,Math.abs(n)),0)
  }
  stop(){
    this.last=this.position
    window.clearInterval(this.interval);this.interval=0
    for(const c of this.cycles){c.bus.disconnect();for(const s of c.sources)s.stop()}
    this.cycles=[]
    return this.last
  }
  play(p:Project,bank:Bank,position:number,loop?:Span,rendered?:AudioBuffer){
    this.stop()
    void ac.resume()
    this.project=p; this.bank=bank;this.loop=loop&&len(loop)>.025?loop:undefined;this.rendered=rendered
    const t=this.loop&&(position<this.loop.start||position>=this.loop.end)?this.loop.start:position>=p.duration-.002?0:position
    this.schedule(t,ac.currentTime+.035)
    this.interval=window.setInterval(()=>{
      const now=ac.currentTime,last=this.cycles.at(-1)!
      if(this.loop&&last.stop-now<.2)this.schedule(this.loop.start,Math.max(now,last.stop))
      else if(!this.loop&&last.stop<=now){this.stop();this.last=p.duration;return}
      while(this.cycles.length>1&&this.cycles[0].stop<now)this.cycles.shift()!.bus.disconnect()
    },15)
  }
  private schedule(from:number,start:number) {
    const p=this.project!,to=this.loop?.end??p.duration,stop=start+to-from
    const bus=ac.createGain();bus.connect(this.output)
    bus.gain.setValueAtTime(1,start);bus.gain.setValueAtTime(0,stop)
    const job:Cycle={from,start,stop,bus,sources:[]};this.cycles.push(job)
    const at=(t:number)=>start+t-from
    if(this.rendered){
      const s=ac.createBufferSource();s.buffer=this.rendered;s.connect(bus);s.start(start,from,to-from);job.sources.push(s)
      return
    }
    for(const tr of p.tracks){
      if(muted(p,tr.id))continue
      const input=ac.createGain(),out=ac.createGain()
      out.gain.value=amp(tr.gain);out.connect(bus)
      const automate=(param:Param,a:AudioParam,fn:(v:number)=>number=(v=>v))=>{
        const pts=curve(p,tr.id,param)
        if(!pts.length)return
        a.setValueAtTime(fn(valueAt(pts,from,0)),start)
        for(const pt of pts)if(pt.time>from&&pt.time<to)a.linearRampToValueAtTime(fn(pt.value),at(pt.time))
        a.linearRampToValueAtTime(fn(valueAt(pts,to,0)),stop)
      }
      automate('gain',input.gain,amp)
      let chain:AudioNode=input
      if(curve(p,tr.id,'lowpass').length)for(let n=0;n<2;n++){
        const low=ac.createBiquadFilter();low.type='lowpass';low.Q.value=-3
        automate('lowpass',low.frequency);chain.connect(low);chain=low
      }
      for(const k of ['delay','reverb'] as const)if(curve(p,tr.id,k).length){
        const wet=ac.createGain(),sum=ac.createGain()
        automate(k,wet.gain)
        const taps=k==='delay'?Array.from({length:5},(_,i)=>.75*60/p.bpm*(i+1)):[.013,.019,.027,.033,.049,.059,.073,.091,.126,.181,.233,.286,.392,.471]
        taps.forEach((t,i)=>{
          const d=ac.createDelay(10),g=ac.createGain()
          d.delayTime.value=Math.min(10,t);g.gain.value=k==='delay'?.54**(i+1):.31*Math.exp(-t*7)
          chain.connect(d);d.connect(g);g.connect(wet)
        })
        chain.connect(sum);wet.connect(sum);chain=sum
      }
      const duck=curve(p,tr.id,'duck')
      if(duck.length){
        const node=ac.createGain()
        for(const hit of p.drums)if(hit.kind==='kick'&&hit.time>=from&&hit.time<to){
          const t=at(hit.time);node.gain.setValueAtTime(1,t)
          node.gain.linearRampToValueAtTime(Math.max(.001,1-valueAt(duck,hit.time,0)),t+.004)
          node.gain.setTargetAtTime(1,t+.004,.038)
        }
        chain.connect(node);chain=node
      }
      chain.connect(out)
      for(const c of sources(p,tr.id)){
        if(c.mute||c.end<=from||c.start>=to)continue
        const buffer=this.bank.get(c.asset)?.data
        if(!buffer)continue
        const a=Math.max(from,c.start),b=Math.min(to,c.end),s=ac.createBufferSource()
        const gain=ac.createGain()
        s.buffer=buffer;s.playbackRate.value=net(c)
        s.connect(gain);gain.connect(input)
        if(c.fadeIn||c.fadeOut){
          const times=[a,b]
          for(let i=0;i<=24;i++){
            if(c.fadeIn)times.push(clamp(c.start+c.fadeIn*i/24,a,b))
            if(c.fadeOut)times.push(clamp(c.end-c.fadeOut*i/24,a,b))
          }
          gain.gain.setValueAtTime(envelope(c,a),at(a))
          for(const t of times.sort((a,b)=>a-b))gain.gain.linearRampToValueAtTime(envelope(c,t),at(t))
        }else gain.gain.value=amp(c.gain)
        s.start(at(a),sourceAt(c,a));s.stop(at(b))
        job.sources.push(s)
      }
    }
  }
}
