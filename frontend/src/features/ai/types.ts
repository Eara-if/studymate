export interface Material {
  courseId:string
  materialVersionId:string
  materialId:string
  name:string
  revision:number
  processingStatus:string
  allowAI?:boolean
}
export interface Card {
  id:string
  jobId:string
  question?:string
  stem?:string
  type?:string
  text?:string
  options?:string[]
  answerOrPoints?:boolean|string|string[]
  demo:boolean
  saved:boolean
  feedback:string|null
  sourceRefs:{fragmentId:string;materialVersionId:string;location:string}[]
}
