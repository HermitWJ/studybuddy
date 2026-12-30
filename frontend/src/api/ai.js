import { api } from './request'

// AI 相关错误（未配置 50302、上游 50201、限额 42902、超时 50401、表单 40001）由面板/向导内联展示，不重复弹全局 Toast
const AI_QUIET = { silentCodes: [40001, 50302, 50201, 42902, 50401] }

export const getAiConfig = () => api.get('/ai/config', undefined, AI_QUIET)
export const saveAiConfig = (data) => api.put('/ai/config', data, AI_QUIET)
export const toggleAiConfig = (isEnabled) => api.patch('/ai/config', { is_enabled: isEnabled }, AI_QUIET)
export const deleteAiConfig = () => api.delete('/ai/config', AI_QUIET)
export const testAiConfig = () => api.post('/ai/config/test', {}, AI_QUIET)

// 主观题评阅最长约 30s + 重试 1 次，单独放宽超时
export const gradeEssay = (paperId, questionId) =>
  api.post('/ai/essay-grade', { paper_id: paperId, question_id: questionId }, { ...AI_QUIET, timeout: 65000 })

export const createKnowledgeMap = data =>
  api.post('/ai/knowledge-map', data, { ...AI_QUIET, timeout: 120000 })
