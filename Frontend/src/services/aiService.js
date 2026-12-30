import api from './api';

export const aiService = {
  chat: async ({ question, history = [], requestedTools = undefined }) => {
    const res = await api.post(
      '/api/ai/chat',
      { question, history, requestedTools },
      { timeout: 75000 }
    );
    return res.data;
  },

  explainDecision: async ({ question, planId = undefined }) => {
    const res = await api.post(
      '/api/ai/explain',
      { question, planId },
      { timeout: 75000 }
    );
    return res.data;
  },

  generateReport: async (reportType = 'daily_logistics') => {
    const res = await api.post(
      '/api/ai/reports',
      { reportType },
      { timeout: 75000 }
    );
    return res.data;
  },

  getHistory: async (limit = 20) => {
    const res = await api.get(`/api/ai/history?limit=${limit}`);
    return res.data || [];
  },
};

export default aiService;
