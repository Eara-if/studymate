import { readFileSync } from 'node:fs'
import { stripTypeScriptTypes } from 'node:module'
const [file,mode] = process.argv.slice(2)
const {pools}=JSON.parse(readFileSync(file,'utf8'))
const dir='../frontend/src/features/practice/'
const result={}
if(mode==='baseline'){
  // Execute the pinned Vue quota loop with a fixed eligible pool, after filters.
  const source=readFileSync(dir+'PracticeSetup.vue','utf8')
  const body=source.slice(source.indexOf('  const quota ='),source.indexOf('\n})',source.indexOf('  const quota =')))
  const quota=Function('pool','count',stripTypeScriptTypes('function pick(){'+body+'}').slice(16,-1))
  result.quota=pools.map(value=>quota({value},{value:15}))
}else{
  const {recommend}=await import('../'+dir+'recommend.ts')
  for(const s of ['weak','adaptive']) result[s]=pools.map(p=>recommend(p,15,s))
}
console.log(JSON.stringify(result))

