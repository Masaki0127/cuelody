import {deflateSync,crc32} from 'node:zlib'
import {writeFileSync} from 'node:fs'
import {projectPixels} from './project-icon.mjs'
function u32(v){const b=Buffer.alloc(4);b.writeUInt32BE(v);return b}
function chunk(tag,data){
  const contents=Buffer.concat([Buffer.from(tag),data])
  return Buffer.concat([u32(data.length),contents,u32(crc32(contents))])
}
function render(size){
  const out=Buffer.alloc((size*4+1)*size)
  for(let i=0;i<size;i++)for(let j=0;j<size;j++){
    let a=0,b=0
    for(let sy=0;sy<4;sy++)for(let sx=0;sx<4;sx++){
      const x=((j+(sx+.5)/4)/size-.5)*36,y=Math.abs(((i+(sy+.5)/4)/size-.5)*36)
      if(Math.hypot(Math.max(0,Math.abs(x)-8),Math.max(0,y-8))>9)continue
      a++
      if([3,9,5,9,3].some((h,k)=>Math.hypot(x-5*(k-2),Math.max(0,y-h))<1.57))b++
    }
    const k=i*(size*4+1)+1+j*4
    for(let n=0;n<3;n++)out[k+n]=Math.round(([90,226,195][n]*(a-b)+[16,44,42][n]*b)/(a||1))
    out[k+3]=Math.round(a*255/16)
  }
  return png(size,out)
}
function png(size,out){
  return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),
    chunk('IHDR',Buffer.concat([u32(size),u32(size),Buffer.from([8,6,0,0,0])])),
    chunk('IDAT',deflateSync(out)),chunk('IEND',Buffer.alloc(0))])
}
function writeIcon(file,sizes,renderer){
const data=sizes.map(renderer)
const header=Buffer.alloc(6+16*sizes.length)
header.writeUInt16LE(1,2);header.writeUInt16LE(sizes.length,4)
let offset=header.length
data.forEach((buf,i)=>{
  const p=i*16+6
  header[p]=header[p+1]=sizes[i]%256
  header.writeUInt16LE(1,p+4);header.writeUInt16LE(32,p+6)
  header.writeUInt32LE(buf.length,p+8);header.writeUInt32LE(offset,p+12);offset+=buf.length
})
writeFileSync(file,Buffer.concat([header,...data]))
}
writeIcon('scripts/Cuelody.ico',[16,24,32,48,64,128,256],render)
writeIcon('scripts/Project.ico',[16,20,24,32,40,48,64,96,128,256],n=>png(n,projectPixels(n)))
