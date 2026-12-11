// SM-02 资料上传与解析状态：固定样例、文件限制与解析规则（IF02 / BR-01）。

export const fileLimits = {
  maxBytes: 20 * 1024 * 1024, // 20 MB
  maxPages: 200, // PDF 页数上限
  maxSlides: 200, // PPTX 张数上限
  kinds: ['pdf', 'pptx'] as const,
} as const

export type MaterialKind = (typeof fileLimits.kinds)[number]
export type ProcessingStatus = 'uploading' | 'processing' | 'completed' | 'failed'

export interface ParseInput {
  kind: MaterialKind
  sizeBytes: number
  pageCount: number
  textLocations: (number | string)[]
  encrypted?: boolean
  corrupt?: boolean
}

export interface ParseResult {
  status: ProcessingStatus
  warnings: string[]
  failedPages: (number | string)[]
  availableSources: (number | string)[]
  reason?: string
}

export interface MaterialRecord {
  materialId: string
  name: string
  kind: MaterialKind
  sizeBytes: number
  pageCount: number
  status: ProcessingStatus
  warnings: string[]
  failedPages: (number | string)[]
  availableSources: (number | string)[]
  reason?: string
  // 保留原始解析输入，供「重试」重新判定。
  input?: ParseInput
}

export function kindFromName(name: string): MaterialKind | '' {
  const match = /\.(pdf|pptx)$/i.exec(name)
  return match ? (match[1].toLowerCase() as MaterialKind) : ''
}

// 上传前的文件限制校验；返回错误原因或 null。
export function validateUpload(name: string, sizeBytes: number): string | null {
  if (!kindFromName(name)) return '不支持的格式，仅支持 PDF 与 PPTX。'
  if (sizeBytes > fileLimits.maxBytes) return '文件超过 20 MB 上限。'
  return null
}

function failed(reason: string): ParseResult {
  return { status: 'failed', warnings: [], failedPages: [], availableSources: [], reason }
}

// 与 backend/app/materials/parse.py 保持一致的解析规则。
export function classifyMaterial(input: ParseInput): ParseResult {
  if (input.sizeBytes > fileLimits.maxBytes) return failed('文件超过 20 MB 上限。')

  const limit = input.kind === 'pptx' ? fileLimits.maxSlides : fileLimits.maxPages
  const unit = input.kind === 'pptx' ? '张' : '页'
  if (input.pageCount > limit) return failed(`文件超过 ${limit} ${unit}上限。`)

  if (input.encrypted) return failed('文件已加密，无法提取文字。')
  if (input.corrupt) return failed('文件已损坏，无法解析。')
  if (input.textLocations.length === 0) return failed('没有提取到文字（可能是扫描件）。')

  const present = [...new Set(input.textLocations.map(String))].sort((a, b) => Number(a) - Number(b))
  const total = input.pageCount > 0 ? input.pageCount : Math.max(...present.map(Number))
  const presentSet = new Set(present)
  const failedPages: number[] = []
  for (let i = 1; i <= total; i += 1) {
    if (!presentSet.has(String(i))) failedPages.push(i)
  }

  return {
    status: 'completed',
    warnings: failedPages.length ? ['部分页面解析失败，已完成部分解析。'] : [],
    failedPages,
    availableSources: present,
  }
}

function makeFixture(
  materialId: string,
  name: string,
  kind: MaterialKind,
  sizeBytes: number,
  pageCount: number,
  textLocations: (number | string)[],
  extra: Partial<ParseInput> = {},
): MaterialRecord {
  const input: ParseInput = { kind, sizeBytes, pageCount, textLocations, ...extra }
  const result = classifyMaterial(input)
  return { materialId, name, kind, sizeBytes, pageCount, ...result, input }
}

const allPages = (count: number) => Array.from({ length: count }, (_, i) => i + 1)

export const sampleFixtures: MaterialRecord[] = [
  makeFixture('fx-partial-pdf', '高等数学-第一章讲义.pdf', 'pdf', 3 * 1024 * 1024, 12, allPages(12).filter((p) => p !== 9)),
  makeFixture('fx-clean-pptx', '大学物理-课件.pptx', 'pptx', 2 * 1024 * 1024, 14, allPages(14)),
  makeFixture('fx-scan', '扫描讲义.pdf', 'pdf', 4 * 1024 * 1024, 8, []),
  makeFixture('fx-encrypted', '加密课件.pptx', 'pptx', 5 * 1024 * 1024, 10, allPages(10), { encrypted: true }),
  makeFixture('fx-oversize', '超大教材.pdf', 'pdf', fileLimits.maxBytes + 1, 100, allPages(100)),
]

const storageKey = 'studymate.materials.v1'

function isMaterialRecord(value: unknown): value is MaterialRecord {
  if (!value || typeof value !== 'object') return false
  const record = value as Record<string, unknown>
  return (
    typeof record.materialId === 'string' &&
    typeof record.name === 'string' &&
    (record.kind === 'pdf' || record.kind === 'pptx') &&
    typeof record.sizeBytes === 'number' &&
    typeof record.pageCount === 'number' &&
    typeof record.status === 'string'
  )
}

export function readMaterials(): MaterialRecord[] {
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey) ?? 'null')
    if (!saved || !Array.isArray(saved)) return []
    return saved.filter(isMaterialRecord)
  } catch {
    return []
  }
}

export function saveMaterials(list: MaterialRecord[]) {
  try {
    sessionStorage.setItem(storageKey, JSON.stringify(list))
  } catch {
    // 存储被浏览器拦截时页面仍可继续工作。
  }
}
