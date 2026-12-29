import api, { API_BASE_URL } from './api';

export const etlService = {
  uploadCsv: async (file) => {
    const formData = new FormData();
    formData.append('file', file);
    const res = await api.post('/api/etl/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 60000,
    });
    return res.data;
  },

  getHistory: async (limit = 25) => {
    const res = await api.get(`/api/etl/history?limit=${limit}`);
    return res.data || [];
  },

  getDatasetRecords: async (datasetId, limit = 100) => {
    const res = await api.get(`/api/etl/datasets/${encodeURIComponent(datasetId)}/records?limit=${limit}`);
    return res.data;
  },

  runSparkSummary: async (datasetId) => {
    const res = await api.post(`/api/etl/datasets/${encodeURIComponent(datasetId)}/spark-summary`, {}, {
      timeout: 60000,
    });
    return res.data;
  },

  getTemplateUrl: () => `${API_BASE_URL}/api/etl/template`,
};

export default etlService;
