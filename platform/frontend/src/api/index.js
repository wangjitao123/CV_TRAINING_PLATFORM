import axios from 'axios'
import { ElMessage } from 'element-plus'

const http = axios.create({
  baseURL: '/api',
  timeout: 60000,
})

http.interceptors.response.use(
  (resp) => {
    const data = resp.data
    if (data && typeof data === 'object' && 'code' in data && data.code !== 200) {
      ElMessage.error(data.msg || '请求失败')
      return Promise.reject(new Error(data.msg))
    }
    return data
  },
  (err) => {
    const msg = err.response?.data?.detail || err.response?.data?.msg || err.message
    ElMessage.error(msg)
    return Promise.reject(err)
  }
)

export default http

// ========= 各业务封装 =========
export const ProjectApi = {
  list: () => http.get('/projects'),
  create: (body) => http.post('/projects', body),
  get: (id) => http.get(`/projects/${id}`),
  remove: (id) => http.delete(`/projects/${id}`),
  lsUrl: (id) => http.get(`/projects/${id}/labelstudio_url`),
}

export const DatasetApi = {
  list: (project_id) => http.get('/datasets', { params: { project_id } }),
  create: (body) => http.post('/datasets', body),
  get: (id) => http.get(`/datasets/${id}`),
  remove: (id) => http.delete(`/datasets/${id}`),
  extractFrames: (id, params) => http.post(`/datasets/${id}/extract_frames`, null, { params }),
  extractFramesUpload: (id, file, frame_stride, max_save) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('frame_stride', frame_stride)
    fd.append('max_save', max_save)
    // 视频上传较慢，单独放宽超时到 5 分钟
    return http.post(`/datasets/${id}/extract_frames_upload`, fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 300000,
    })
  },
  augment: (id, params) => http.post(`/datasets/${id}/augment`, null, { params }),
  prelabel: (id, params) => http.post(`/datasets/${id}/prelabel`, null, { params }),
  usedClasses: (id) => http.get(`/datasets/${id}/used_classes`),
  pushToLS: (id) => http.post(`/datasets/${id}/push_to_labelstudio`),
}

export const ImageApi = {
  list: (dataset_id, limit = 50, offset = 0, extra = {}) =>
    http.get('/images', { params: { dataset_id, limit, offset, ...extra } }),
  upload: (dataset_id, file) => {
    const fd = new FormData()
    fd.append('file', file)
    return http.post('/images/upload', fd, {
      params: { dataset_id },
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  remove: (id) => http.delete(`/images/${id}`),
}

export const AnnotationApi = {
  list: (image_id) => http.get('/annotations', { params: { image_id } }),
  syncFromLS: (project_id) => http.post(`/annotations/sync_from_ls/${project_id}`),
}

export const TrainApi = {
  list: (project_id) => http.get('/training', { params: { project_id } }),
  create: (body) => http.post('/training', body),
  get: (jid) => http.get(`/training/${jid}`),
}

export const ModelApi = {
  list: (project_id) => http.get('/models', { params: { project_id } }),
  downloadUrl: (mid) => http.get(`/models/${mid}/download_url`),
  classes: (mid) => http.get(`/models/${mid}/classes`),
  importModel: (params, file) => {
    const fd = new FormData()
    fd.append('file', file)
    return http.post('/models/import', fd, {
      params,
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  predict: (mid, file, conf = 0.4) => {
    const fd = new FormData()
    fd.append('file', file)
    return http.post(`/models/${mid}/predict`, fd, {
      params: { conf },
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
}

export const SystemApi = {
  stats: () => http.get('/system/stats'),
  events: (limit = 50) => http.get('/system/events', { params: { limit } }),
  task: (tid) => http.get(`/system/task/${tid}`),
}

export const PluginApi = {
  list: () => http.get('/plugins'),
  get: (name) => http.get(`/plugins/${name}`),
}

export const CameraApi = {
  list: (project_id) => http.get('/cameras', { params: { project_id } }),
  create: (body) => http.post('/cameras', body),
  update: (id, body) => http.put(`/cameras/${id}`, body),
  remove: (id) => http.delete(`/cameras/${id}`),
  start: (id) => http.post(`/cameras/${id}/start`),
  stop: (id) => http.post(`/cameras/${id}/stop`),
  mjpegUrl: (id) => `/api/cameras/${id}/mjpeg`,
  snapshotUrl: (id) => `/api/cameras/${id}/snapshot?t=${Date.now()}`,
}

export const DistributionApi = {
  listTargets: () => http.get('/distribution/targets'),
  createTarget: (body) => http.post('/distribution/targets', body),
  updateTarget: (id, body) => http.put(`/distribution/targets/${id}`, body),
  removeTarget: (id) => http.delete(`/distribution/targets/${id}`),
  testTarget: (id) => http.post(`/distribution/targets/${id}/test`),
  push: (model_id, target_id) => http.post('/distribution/push', null, { params: { model_id, target_id } }),
  history: (params) => http.get('/distribution/history', { params }),
}

export const VideoApi = {
  upload: (dataset_id, file) => {
    const fd = new FormData()
    fd.append('file', file)
    return http.post('/videos/upload', fd, {
      params: { dataset_id },
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  listClips: (dataset_id) => http.get('/videos/clips', { params: { dataset_id } }),
  removeClip: (id) => http.delete(`/videos/clips/${id}`),
}
