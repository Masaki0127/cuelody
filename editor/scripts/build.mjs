import {build} from 'esbuild'
import {mkdir,copyFile,writeFile,readFile} from 'node:fs/promises'
const {name,productName,version}=JSON.parse(await readFile('package.json','utf8'))
await mkdir('build',{recursive:true})
const shared = {bundle:true, target:'es2023', legalComments:'inline', logLevel:'info'}
await Promise.all([
 build({...shared, entryPoints:['src/main.ts','src/preload.ts'], platform:'node', format:'cjs',
    external:['electron'], outdir:'build',outExtension:{'.js':'.cjs'}}),
 build({...shared, entryPoints:['src/index.tsx'], platform:'browser', format:'iife',
    define:{'process.env.NODE_ENV':'"production"'}, minify:true, outfile:'build/ui.js'}),
 copyFile('src/index.html','build/index.html'), copyFile('src/style.css','build/ui.css'),
 writeFile('build/package.json',JSON.stringify({name,productName,version,main:'main.cjs'}))
])
