const aiService = require('../services/aiService');
const { getKioskEmbeddingsFromDB } = require('../services/dataService');

const recognizeFace = async (req, res) => {
  try {
    const { image } = req.body;
    if (!image) {
      return res.status(400).json({ success: false, message: 'Image base64 data required' });
    }

    // Kiosk CLI runs DetectFace/Recognizer (buffalo_l) and logs directly to DB + Kiosk/data/attendance.csv
    const result = await aiService.recognizeFace(image);
    res.json(result);
  } catch (err) {
    res.status(500).json({
      success: false,
      message: 'Kiosk AI recognition failed',
      error: err.message
    });
  }
};

const startLive = (req, res, next) => {
  try {
    const { mode, enrollStudentId, camera, autoCloseOnEnroll } = req.body || {};
    const result = aiService.startLiveAi({ mode, enrollStudentId, camera, autoCloseOnEnroll });
    res.json(result);
  } catch (err) {
    next(err);
  }
};

const stopLive = (req, res, next) => {
  try {
    const result = aiService.stopLiveAi();
    res.json(result);
  } catch (err) {
    next(err);
  }
};

const getStatus = async (req, res, next) => {
  try {
    const processStatus = aiService.getAiStatus();
    let kioskSummary = { enrolled: {}, total_enrolled: 0, db_connected: false, model: 'buffalo_l' };

    try {
      const dbEnrolled = await getKioskEmbeddingsFromDB();
      if (dbEnrolled) {
        kioskSummary = {
          enrolled: dbEnrolled,
          total_enrolled: Object.keys(dbEnrolled).length,
          db_connected: true,
          model: process.env.FACE_MODEL_NAME || 'buffalo_l'
        };
      } else {
        kioskSummary = await aiService.getKioskCliStatus();
      }
    } catch (e) {}

    res.json({
      success: true,
      ...processStatus,
      enrolled: kioskSummary.enrolled || {},
      totalEnrolled: kioskSummary.total_enrolled || 0,
      kioskDbConnected: Boolean(kioskSummary.db_connected),
      model: kioskSummary.model || 'buffalo_l'
    });
  } catch (err) {
    next(err);
  }
};

module.exports = {
  recognizeFace,
  startLive,
  stopLive,
  getStatus
};
