export const types = {
  single: '单选题',
  multiple: '多选题',
  judge: '判断题',
  blank: '填空题',
  essay: '简答题',
}
export function choices(question) {
  const options = question.options
  if (Array.isArray(options)) {
    return Object.fromEntries(options.map((v, i) => [String.fromCharCode(65 + i), v]))
  }
  return options || (question.qtype === 'judge' ? { A: '正确', B: '错误' } : {})
}
