const pythonGateway = require('../services/pythonGateway.service');
const farmService = require('../services/farm.service');
const truckService = require('../services/truck.service');
const warehouseService = require('../services/warehouse.service');
const roadService = require('../services/road.service');
const urgencyService = require('../services/urgency.service');
const transportPlanService = require('../services/transportPlan.service');
const ApiError = require('../utils/ApiError');

/**
 * Gather controlled read-only context from existing Node.js services.
 * Prevents the Python/LLM layer from ever executing arbitrary database queries.
 */
async function gatherLiveLogisticsContext(planId = null) {
  const [farms, trucks, warehouses, roads, plans] = await Promise.all([
    farmService.getAllFarms().catch(() => []),
    truckService.getAllTrucks().catch(() => []),
    warehouseService.getAllWarehouses().catch(() => []),
    roadService.getAllRoads().catch(() => []),
    transportPlanService.getAllTransportPlans().catch(() => []),
  ]);

  const urgency = (farms || []).map((f) => {
    try {
      return urgencyService.calculateUrgency(f);
    } catch {
      return null;
    }
  }).filter(Boolean);

  const context = {
    farms,
    trucks,
    warehouses,
    roads,
    urgency,
    transportPlans: plans,
  };

  if (planId) {
    context.transportPlan = await transportPlanService.getTransportPlanById(planId).catch(() => null);
  }

  return context;
}

const chat = async (req, res, next) => {
  try {
    const { question, history, requestedTools } = req.body || {};
    if (!question || typeof question !== 'string' || question.trim().length < 2) {
      throw new ApiError(400, 'Question must be at least 2 characters long');
    }

    const context = await gatherLiveLogisticsContext();
    const result = await pythonGateway.request('/api/ai/chat', {
      method: 'POST',
      body: {
        question: question.trim(),
        history: Array.isArray(history) ? history : [],
        requestedTools: Array.isArray(requestedTools) ? requestedTools : undefined,
        context,
      },
      timeoutMs: 70000,
    });

    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const explain = async (req, res, next) => {
  try {
    const { question, planId } = req.body || {};
    if (!question || typeof question !== 'string' || question.trim().length < 2) {
      throw new ApiError(400, 'Explanation question is required');
    }

    const context = await gatherLiveLogisticsContext(planId || null);
    const result = await pythonGateway.request('/api/ai/explain', {
      method: 'POST',
      body: {
        question: question.trim(),
        planId: planId || undefined,
        context,
      },
      timeoutMs: 70000,
    });

    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const generateReport = async (req, res, next) => {
  try {
    const { reportType = 'daily_logistics' } = req.body || {};
    const context = await gatherLiveLogisticsContext();
    const result = await pythonGateway.request('/api/ai/reports', {
      method: 'POST',
      body: {
        reportType,
        context,
      },
      timeoutMs: 70000,
    });

    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const getHistory = async (req, res, next) => {
  try {
    const limit = Number(req.query.limit) || 20;
    const result = await pythonGateway.request(`/api/ai/history?limit=${limit}`);
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

module.exports = {
  chat,
  explain,
  generateReport,
  getHistory,
};
