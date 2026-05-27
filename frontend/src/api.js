import axios from 'axios'

const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000/api'

const api = axios.create({ baseURL: BASE })

api.interceptors.request.use(cfg => {
  const token = localStorage.getItem('token')
  if (token) cfg.headers.Authorization = `Token ${token}`
  return cfg
})

api.interceptors.response.use(
  r => r,
  err => {
    if (err.response?.status === 401) {
      localStorage.removeItem('token')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  }
)

export default api

export const auth = {
  login: (u, p) => api.post('/auth/login/', { username: u, password: p }),
  me: () => api.get('/auth/me/'),
}

export const records = {
  list: (params) => api.get('/emissions/records/', { params }),
  update: (id, data) => api.patch(`/emissions/records/${id}/`, data),
  review: (id, data) => api.post(`/emissions/records/${id}/review/`, data),
  bulkReview: (data) => api.post('/emissions/records/bulk_review/', data),
  stats: (params) => api.get('/emissions/records/dashboard_stats/', { params }),
}

export const batches = {
  list: () => api.get('/emissions/batches/'),
  upload: (formData) => api.post('/upload/', formData),
  errors: (id) => api.get(`/batches/${id}/errors/`),
}
