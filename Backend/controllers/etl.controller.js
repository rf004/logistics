const pythonGateway = require('../services/pythonGateway.service');
const ApiError = require('../utils/ApiError');

const uploadDataset = async (req, res, next) => {
  try {
    if (!req.file) {
      throw new ApiError(400, 'CSV file is required (field name: file)');
    }

    const formData = new FormData();
    const blob = new Blob([req.file.buffer], { type: req.file.mimetype || 'text/csv' });
    formData.append('file', blob, req.file.originalname);

    const result = await pythonGateway.request('/api/etl/upload', {
      method: 'POST',
      body: formData,
      timeoutMs: 60000,
    });

    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const getHistory = async (req, res, next) => {
  try {
    const limit = Number(req.query.limit) || 25;
    const result = await pythonGateway.request(`/api/etl/history?limit=${limit}`);
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const getDatasetRecords = async (req, res, next) => {
  try {
    const { datasetId } = req.params;
    const limit = Number(req.query.limit) || 100;
    const result = await pythonGateway.request(
      `/api/etl/datasets/${encodeURIComponent(datasetId)}/records?limit=${limit}`
    );
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const getSparkSummary = async (req, res, next) => {
  try {
    const { datasetId } = req.params;
    const result = await pythonGateway.request(
      `/api/etl/datasets/${encodeURIComponent(datasetId)}/spark-summary`,
      { method: 'POST', timeoutMs: 60000 }
    );
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

const downloadTemplate = async (req, res, next) => {
  try {
    const result = await pythonGateway.request('/api/etl/template');
    if (result.isCsv) {
      res.setHeader('Content-Type', 'text/csv');
      res.setHeader(
        'Content-Disposition',
        'attachment; filename="agriculture_logistics_template.csv"'
      );
      return res.status(200).send(result.text);
    }
    res.status(200).json(result);
  } catch (err) {
    next(err);
  }
};

module.exports = {
  uploadDataset,
  getHistory,
  getDatasetRecords,
  getSparkSummary,
  downloadTemplate,
};
