const express = require('express');
const aiController = require('../controllers/ai.controller');

const router = express.Router();

router.post('/chat', aiController.chat);
router.post('/explain', aiController.explain);
router.post('/reports', aiController.generateReport);
router.get('/history', aiController.getHistory);

module.exports = router;
