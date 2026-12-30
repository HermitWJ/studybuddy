export const levels = ['大学', '高中', '初中']
export const kinds = ['公共词书', '公共题库', '公共课件']
export const statuses = ['草稿', '已上架', '已下架']
export const resourceLinks = ['/admin/vocab/wordbook/', '/admin/exams/question/', '/admin/courses/resource/']
export const isAdmin = user => user?.role === 'admin'

export const types = ['book', 'question', 'file']
export const codes = ['college', 'high', 'middle']
export function matching(rows, query, fields) {
  const q = query.trim().toLowerCase()
  return rows.filter(row => fields.some(k => String(row[k]).toLowerCase().includes(q)))
}

// 连接类型来自管理接口。端口只用于决定是否提供本机预览的快捷入口。
export function labConnection(database, { hostname, port }) {
  const sqlite = database === 'sqlite'
  const localPreview = ['127.0.0.1', 'localhost'].includes(hostname) && port === '5173'
  return {
    sqlite,
    label: sqlite ? '已连接 SQLite 预览库' : database === 'mysql' ? '已连接 MySQL' : '后端未提供数据库类型',
    link: sqlite && localPreview ? 'http://127.0.0.1:5174/manage?view=lab' : '',
  }
}
