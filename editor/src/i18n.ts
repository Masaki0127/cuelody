import english from './locales/en.json' with {type:'json'}
import simplified from './locales/zh-CN.json' with {type:'json'}
import traditional from './locales/zh-TW.json' with {type:'json'}

export const languages={en:'English',ja:'日本語','zh-CN':'简体中文','zh-TW':'繁體中文'} as const
export type Language=keyof typeof languages
export type Choice=Language|'auto'
export type LanguageState={choice:Choice,language:Language}
export const isChoice=(v:unknown):v is Choice=>v==='auto'||typeof v==='string'&&Object.hasOwn(languages,v)

export function systemLanguage(preferences:readonly string[]):Language{
  for(const tag of preferences){
    const [base,...parts]=tag.toLowerCase().replaceAll('_','-').split('-')
    if(base==='ja'||base==='en')return base
    if(base==='zh'){
      if(parts.includes('hans'))return 'zh-CN'
      return parts.some(x=>['hant','tw','hk','mo'].includes(x))?'zh-TW':'zh-CN'
    }
  }
  return 'en'
}

// Only literal interface messages are keys. Never pass project text to this function.
const catalogs={en:english,'zh-CN':simplified,'zh-TW':traditional}
export let locale:Language='en'
export function setLocale(language:Language){
  locale=language
  if(typeof document!=='undefined')document.documentElement.lang=language
}
export function tr(key:keyof typeof english):string{
  return locale==='ja'?key:catalogs[locale][key]??english[key]
}
