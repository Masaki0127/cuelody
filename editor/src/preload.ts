import {contextBridge,ipcRenderer} from 'electron'
import type {MMAPI} from './model.ts'
const api:MMAPI={
  pickStyle:()=>ipcRenderer.invoke('music:pickStyle'),
  language:choice=>ipcRenderer.invoke('music:language',choice),
  propose:(options,rethink,manual)=>ipcRenderer.invoke('music:propose',options,rethink,manual),
  proposeTrack:(model,instrument,rethink,manual)=>ipcRenderer.invoke('music:propose',undefined,rethink,manual,{model,instrument}),
  proposeTake:(model,take)=>ipcRenderer.invoke('music:propose',undefined,false,false,{model,take}),
  run:r=>ipcRenderer.invoke('music:run',r),
  media:(id,k)=>ipcRenderer.invoke('music:media',id,k),
  preview:m=>ipcRenderer.invoke('music:preview',m),
  library:()=>ipcRenderer.invoke('music:library'),
  autosave:(model,focus)=>ipcRenderer.invoke('music:autosave',model,focus),
  cancel:()=>ipcRenderer.invoke('music:cancel'),
  confirm:()=>ipcRenderer.invoke('music:confirm'),
  close:()=>ipcRenderer.invoke('music:close'),
  credit:()=>ipcRenderer.invoke('music:credit'),
  events:fn=>{
    const handler=(_:unknown,event:string,text?:string)=>fn(event,text)
    ipcRenderer.on('music:event',handler)
    return ()=>{ipcRenderer.removeListener('music:event',handler)}
  }
}
contextBridge.exposeInMainWorld('music',api)
