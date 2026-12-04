// 前端型別檢查用的最小 D1 宣告：讓 src/ 可以 import functions 的 AppType（hc RPC），
// 又不必載入會和 DOM lib 衝突的 @cloudflare/workers-types。只在 tsconfig.app.json 使用。
interface D1Result<T = unknown> { results: T[] }
interface D1PreparedStatement {
  bind(...values: unknown[]): D1PreparedStatement
  first<T = unknown>(): Promise<T | null>
  all<T = unknown>(): Promise<D1Result<T>>
}
interface D1Database {
  prepare(query: string): D1PreparedStatement
  batch<T = unknown>(statements: D1PreparedStatement[]): Promise<D1Result<T>[]>
}
