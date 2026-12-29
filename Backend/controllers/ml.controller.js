const pythonGateway = require('../services/pythonGateway.service');
const farmService = require('../services/farm.service');
const urgencyService = require('../services/urgency.service');

const trainSpoilage = async (req, res, next) => {
  try {
    const result = await pythonGateway.request('/api/ml/spoilage/train', {
      method: 'POST',
      body: req.body || {},
      timeoutMs: 60000,
    });
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const predictSpoilage = async (req, res, next) => {
  try {
    const result = await pythonGateway.request('/api/ml/spoilage/predict', {
      method: 'POST',
      body: req.body,
    });
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

/**
 * Enrich active farms with ML spoilage risk as an additional decision-support signal
 * without modifying or overriding the existing UrgencyService or Priority Queue.
 */
const predictActiveFarmsSpoilage = async (req, res, next) => {
  try {
    const farms = await farmService.getAllFarms();
    if (!farms || farms.length === 0) {
      return res.status(200).json({ success: true, data: [] });
    }

    const payload = {
      farms: farms.map((farm) => {
        const urgency = urgencyService.calculateUrgency(farm);
        const elapsedHours = Math.max(0, (Number(farm.shelfLife) || 24) - urgency.remainingShelfLife);
        return {
          farmId: farm._id ? farm._id.toString() : farm.id,
          productName: farm.productName,
          productType: farm.productType,
          quantity: Number(farm.quantity) || 1,
          shelfLifeHours: Number(farm.shelfLife) || 24,
          elapsedHours,
        };
      }),
    };

    const result = await pythonGateway.request('/api/ml/spoilage/predict-farms', {
      method: 'POST',
      body: payload,
    });
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const trainDemandForecast = async (req, res, next) => {
  try {
    const result = await pythonGateway.request('/api/ml/demand-forecast/train', {
      method: 'POST',
      body: req.body || {},
      timeoutMs: 60000,
    });
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const predictDemandForecast = async (req, res, next) => {
  try {
    const result = await pythonGateway.request('/api/ml/demand-forecast/predict', {
      method: 'POST',
      body: req.body,
    });
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const runClustering = async (req, res, next) => {
  try {
    const result = await pythonGateway.request('/api/ml/delivery-risk/cluster', {
      method: 'POST',
      body: req.body || {},
      timeoutMs: 60000,
    });
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const getModels = async (req, res, next) => {
  try {
    const result = await pythonGateway.request('/api/ml/models');
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const getHistory = async (req, res, next) => {
  try {
    const limit = Number(req.query.limit) || 25;
    const result = await pythonGateway.request(`/api/ml/history?limit=${limit}`);
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

module.exports = {
  trainSpoilage,
  predictSpoilage,
  predictActiveFarmsSpoilage,
  trainDemandForecast,
  predictDemandForecast,
  runClustering,
  getModels,
  getHistory,
};
