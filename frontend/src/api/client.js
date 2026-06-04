import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 120000,
})

export const getWorkspaceStatus = () => api.get('/workspace/status')
export const getDashboardSummary = () => api.get('/dashboard/summary')
export const clearWorkspace = () => api.post('/workspace/clear')

export const uploadFile = (file, replace = true) => {
  const form = new FormData()
  form.append('file', file)
  return api.post(`/ingest/upload?replace=${replace}&run_stack_probe=false`, form)
}

export const uploadBatch = (fileList, replace = true) => {
  const form = new FormData()
  for (const f of fileList) form.append('files', f)
  return api.post(`/ingest/batch?replace=${replace}&run_stack_probe=false`, form)
}

export const getGraph = () => api.get('/graph')
export const getEntities = (type) => api.get('/entities', { params: type ? { type } : {} })
export const getVariables = () => api.get('/entities/variables')
export const getNeighbors = (name) => api.get(`/entities/${encodeURIComponent(name)}/neighbors`)

export const getSemantic = (field) => api.get(`/semantic/${field}`)
export const resolveSemantic = (body) => api.post('/semantic/resolve', body)
export const getContextPresets = (field) => api.get(`/context-presets/${field}`)
export const getImpact = (body) => api.post('/impact', body)
export const getReasoning = () => api.get('/reasoning')
export const downloadSemanticAnalysisReport = () => api.get('/reports/semantic-analysis', { responseType: 'blob' })
export const searchSemantic = (q) => api.get('/search', { params: { q } })

export default api
