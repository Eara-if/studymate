export interface Circle {
  id:string; name:string; intro:string; tags:string[]; notice:string; question:string
  members:number; posts:number; joined:boolean; owner:boolean; blocked:boolean; matched:string[]
}
export const categories=['问题求助','笔记分享','题库分享','教材分享','PPT分享','经验交流']
export function tags(text:string) {
  return [...new Set(text.split(/[\s,#，]+/).filter(Boolean))]
}
