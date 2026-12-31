import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { byType, recommend } from '../../../frontend/src/features/practice/recommend.ts'

const [file,mode] = process.argv.slice(2)
const {pools}=JSON.parse(readFileSync(file,'utf8'))
const result={}
if(mode==='baseline'){
  result.quota=pools.map(pool=>byType(pool,15))
}else{
  for(const s of ['weak','adaptive']) result[s]=pools.map(p=>recommend(p,15,s))
  const [a,b]=pools[0]
  assert.deepEqual(recommend([a,a,{...b,paused:true}],15,'adaptive').map(q=>q.questionVersionId),
    [a.questionVersionId])
}
for (const rows of Object.values(result)) {
  for(const row of rows) assert.equal(new Set(row.map(q=>q.questionVersionId)).size,15)
}
console.log(JSON.stringify(result))
