const express = require('express');
const mlController = require('../controllers/ml.controller');

const router = express.Router();

router.post('/spoilage/train', mlController.trainSpoilage);
router.post('/spoilage/predict', mlController.predictSpoilage);
router.post('/spoilage/predict-farms', mlController.predictActiveFarmsSpoilage);

router.post('/demand-forecast/train', mlController.trainDemandForecast);
router.post('/demand-forecast/predict', mlController.predictDemandForecast);

router.post('/delivery-risk/cluster', mlController.runClustering);

router.get('/models', mlController.getModels);
router.get('/history', mlController.getHistory);

module.exports = router;
