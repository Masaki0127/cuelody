import {tr} from './i18n.ts'
import {useEffect,useState,type ReactNode,type ButtonHTMLAttributes} from 'react'
import {clamp,round} from './model.ts'

export function Btn({tip,children,on,className='',...rest}:ButtonHTMLAttributes<HTMLButtonElement>&{tip:string;children?:ReactNode;on?:boolean}){
  return <button type="button" title={tip} aria-label={tip} aria-pressed={on} className={className+(on?' on':'')} {...rest}>{children}</button>
}
export function Num({value,onChange,label,min=-1e6,max=1e6,step=.01,unit='',disabled=false,digits=3}:
  {value:number;onChange:(n:number)=>void;label:string;min?:number;max?:number;step?:number;unit?:string;disabled?:boolean;digits?:number}){
  const fmt=String(+Number(value??0).toFixed(digits))
  const [draft,set]=useState(fmt)
  useEffect(()=>set(fmt),[fmt])
  return <span className="num" title={label}><input type="number" step={step} min={min} max={max} value={draft} aria-label={label} disabled={disabled}
    onChange={e=>set(e.target.value)} onKeyDown={e=>{
      if(e.key==='Enter')e.currentTarget.blur()
      if(e.key==='Escape'){e.stopPropagation();set(fmt)}
    }}
    onBlur={()=>{
      const n=round(clamp(Number(draft),min,max));set(fmt)
      if(draft!==''&&Number.isFinite(n)&&draft!==fmt&&n!==value)onChange(n)
    }}/>{unit&&<small>{unit}</small>}</span>
}
export function Field({label,children}:{label:string;children:ReactNode}){
  return <label className="field"><span>{label}</span>{children}</label>
}
const colors=['#7bbaff','#4cdbc2','#b497ff','#52d6bc','#eaaa6d','#ed94ba','#a4cf75']
export const sectionColor=(i:number)=>colors[Math.max(i,0)%colors.length]
export const kindLabel=()=>({hat:tr("ハット"),snare:tr("スネア"),kick:tr("キック"),fill:tr("フィル")})
export function Logo({big=false}:{big?:boolean}){
  return <svg viewBox="0 0 36 36" width={big?46:26} height={big?46:26} className="logo" aria-hidden>
    <rect x="1" y="1" width="34" height="34" rx="9" fill="#5ae2c3"/>
    <path d="M8 21v-6m5 12V9m5 14V13m5 14V9m5 12v-6" stroke="#102c2a" strokeWidth="3.1" strokeLinecap="round"/>
  </svg>
}
