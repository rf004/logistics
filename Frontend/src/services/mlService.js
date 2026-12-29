import api from './api';

export const mlService = {
  getModelsSummary: async () => {
    const res = await api.get('/api/ml/models');
    return res.data;
  },

  getHistory: async (limit = 25) => {
    const res = await api.get(`/api/ml/history?limit=${limit}`);
    return res.data;
  },

  predictActiveFarmsSpoilage: async () => {
    const res = await api.post('/api/ml/spoilage/predict-farms', {});
    return res.data || [];
  },

  predictSpoilage: async (payload) => {
    const res = await api.post('/api/ml/spoilage/predict', payload);
    return res.data;
  },

  trainSpoilage: async (datasetId = null) => {
    const res = await api.post('/api/ml/spoilage/train', datasetId ? { datasetId } : {});
    return res.data;
  },

  predictDemand: async (payload) => {
    const res = await api.post('/api/ml/demand-forecast/predict', payload);
    return res.data;
  },

  trainDemand: async (datasetId = null) => {
    const res = await api.post('/api/ml/demand-forecast/train', datasetId ? { datasetId } : {});
    return res.data;
  },

  runClustering: async (datasetId = null) => {
    const res = await api.post('/api/ml/delivery-risk/cluster', datasetId ? { datasetId } : {});
    return res.data;
  },
};

export default mlService;
