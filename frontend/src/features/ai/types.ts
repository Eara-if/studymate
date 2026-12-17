export const questionTypes = {short:'简答题',single:'单选题',multiple:'多选题',fill:'填空题',trueFalse:'判断题'}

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
  type?:keyof typeof questionTypes
  text?:string
  options?:string[]
  answerOrPoints?:boolean|string|string[]
  demo:boolean
  saved:boolean
  feedback:string|null
  sourceRefs:{fragmentId:string;materialVersionId:string;location:string}[]
}
