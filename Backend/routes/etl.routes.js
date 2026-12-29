const express = require('express');
const multer = require('multer');
const etlController = require('../controllers/etl.controller');

const router = express.Router();
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: 10 * 1024 * 1024 },
});

router.post('/upload', upload.single('file'), etlController.uploadDataset);
router.get('/history', etlController.getHistory);
router.get('/datasets/:datasetId/records', etlController.getDatasetRecords);
router.post('/datasets/:datasetId/spark-summary', etlController.getSparkSummary);
router.get('/template', etlController.downloadTemplate);

module.exports = router;
