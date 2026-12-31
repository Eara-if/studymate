export class RequestError extends Error {
  constructor(readonly status: number, message: string) { super(message) }
}

export async function api<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  const binary = data instanceof File
  const form = data instanceof FormData
  const response = await fetch('/api' + path, {
    method, cache: 'no-store',
    headers: data === undefined || form ? {} : { 'Content-Type': binary ? 'application/octet-stream' : 'application/json' },
    body: binary || form ? data : JSON.stringify(data),
  })
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail
    const message = typeof detail === 'string' && /[\u4e00-\u9fff]/.test(detail) ? detail :
      ({ 401: '会话已失效，请重新登录。', 403: '没有操作权限。', 404: '记录不存在或已不可访问。',
         409: '内容已变化，请刷新后核对。', 422: '请检查输入内容。' } as Record<number, string>)[response.status]
    throw new RequestError(response.status, message || '请求失败，请稍后重试。')
  }
  return response.json()
}

export function explain(e: unknown) {
  return e instanceof RequestError ? e.message : '无法连接服务，请检查网络后重试。'
}
