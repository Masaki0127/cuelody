// Original vector artwork for Windows Explorer. At the smallest sizes the wave
// takes the place of the lettering, and the marker gets a wider silhouette.
const range=(x,a,b)=>Math.min(b,Math.max(a,x))
function shade(c1,c2,t){
  const k=range(t,0,1)
  const ch=(a,b)=>Math.round(a*(1-k)+b*k)
  return ch(c1>>16,c2>>16)<<16 | ch(c1>>8&255,c2>>8&255)<<8 | ch(c1&255,c2&255)
}
const norm=Math.hypot(39,47)
const bars=[5,12,8,20,10,4,7],mini=[5,15,24,9,17]
// A, I and M drawn on a 52 by 20 grid, always independent of system fonts.
function mark(x,y){
  if(y<0||y>20)return false
  if(x<20){
    const edge=Math.abs(x-9.5)
    return edge<=3.1+.32*y&&(edge>=.32*y-1.8||y>=11.8&&y<15.8)
  }
  if(x>=22&&x<=26.7)return true
  const w=Math.abs(x-41)
  return w<=10&&(w>=5.6||Math.abs(w-(7.7-.59*y))<=2.5&&y<14)
}
function art(x,y,small){
  // Local coordinates parallel and perpendicular to the pencil.
  const p=x-(small?64:79),q=y-(small?111:102)
  const u=(39*p-47*q)/norm,v=(47*p+39*q)/norm
  const length=small?74:59,r=small?11.5:8.3
  const side=Math.abs(v)
  const rectEnd=Math.hypot(Math.max(0,u-length+4),Math.max(0,side-r+4))-4
  const edge=Math.max((side-.55*u)*.876,side-r,rectEnd)
  if(edge<=(small?3.4:2.1)){
    if(edge>0)return 0x0b202a
    if(u<r*.75)return 0x192730
    if(u<r/.55)return v<1?0xfff0c9:0xf3bc84
    if(u>length-8)return v<2?0xff8267:0xee5451
    if(u>length-12)return v<2?0xf7fffc:0xafc9d8
    if(v<-r*.54)return 0xffed9d
    if(v>r*.43)return 0xf49428
    return shade(0xffd454,0xffb136,u/length)
  }
  const sheet=Math.max(Math.hypot(Math.max(0,Math.abs(x-59)-37),Math.max(0,Math.abs(y-64)-49))-11,(x-y-74)*.707)
  if(sheet>0)return -1
  if(sheet>-1.75)return 0x0b2634
  if(!small&&sheet>-3.1)return 0x539497
  if(x>77&&y<35){
    if(Math.hypot(Math.max(0,84-x),Math.max(0,y-28))<7)
      return shade(0xaaffef,0x43d7b7,(y-6)/30)
  }
  if(x>77&&y>=35&&y<35+(x-77)*.4)return 0x102835
  if(!small&&mark(x-22,y-86))return 0xf2fffa
  const cx=small?53:57,cy=small?60:51
  const step=small?14:10.5,heights=small?mini:bars
  const k=Math.round((x-cx)/step)
  const h=heights[k+(heights.length-1)/2]
  if(h!==undefined&&Math.hypot(x-cx-k*step,Math.max(0,Math.abs(y-cy)-h))<(small?4.8:3.35))
    return shade(0xabffeb,0x32e5b6,(y-22)/51)
  return shade(0x205465,0x0d1e30,(x*.26+y)/128)
}
export function projectPixels(n){
  const raw=Buffer.alloc((4*n+1)*n)
  const samples=n<=48?10:4
  for(let row=0;row<n;row++)for(let col=0;col<n;col++){
    let r=0,g=0,b=0,a=0
    for(let j=0;j<samples;j++)for(let i=0;i<samples;i++){
      const color=art((col+(i+.5)/samples)*128/n,(row+(j+.5)/samples)*128/n,n<32)
      if(color<0)continue
      a++;r+=color>>16;g+=color>>8&255;b+=color&255
    }
    if(a){
      const idx=row*(4*n+1)+1+col*4
      raw[idx]=Math.round(r/a);raw[idx+1]=Math.round(g/a);raw[idx+2]=Math.round(b/a)
      raw[idx+3]=Math.round(a*255/(samples*samples))
    }
  }
  return raw
}
