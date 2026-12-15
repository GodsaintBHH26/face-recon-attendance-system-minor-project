const fs = require('fs');
const path = require('path');
const { DATASET_DIR } = require('../config/paths');
const { getUsers, saveUser, updateUserRecord, deleteUserRecord } = require('../services/dataService');
const cloudinaryService = require('../services/cloudinaryService');
const aiService = require('../services/aiService');

const getAllUsers = async (req, res, next) => {
  try {
    const users = await getUsers();
    res.json({ success: true, users });
  } catch (err) {
    next(err);
  }
};

const createUser = async (req, res, next) => {
  try {
    const { name, email, department, rollNo, studentPhoto } = req.body;
    if (!name || !email) {
      return res.status(400).json({ success: false, message: 'Name and email are required' });
    }

    let photoUrl = '';
    let embedding = null;
    const studentKey = (rollNo && rollNo.trim()) ? rollNo.trim() : name.trim();

    if (studentPhoto) {
      // 1. Upload to Cloudinary & cache locally in dataset/
      const uploadRes = await cloudinaryService.uploadStudentPhoto(studentPhoto, name);
      photoUrl = uploadRes.photoUrl;

      // 2. Enroll embedding into Kiosk FaceDB (PostgreSQL kiosk_embeddings + embeddings.npz)
      const localFilePath = path.join(DATASET_DIR, uploadRes.localFile);
      if (fs.existsSync(localFilePath)) {
        try {
          const enrollRes = await aiService.enrollImage(studentKey, localFilePath);
          if (enrollRes && enrollRes.success && enrollRes.embedding) {
            embedding = enrollRes.embedding;
          }
        } catch (err) {
          console.error('Kiosk embedding enrollment warning:', err.message);
        }
      }
    }

    const userData = {
      id: Date.now().toString(),
      name: name.trim(),
      email: email.trim(),
      department: department || 'General',
      rollNo: rollNo ? rollNo.trim() : '',
      photoUrl,
      embedding
    };

    const savedUser = await saveUser(userData);

    res.json({
      success: true,
      message: embedding
        ? 'Student registered and enrolled in Kiosk FaceDB'
        : 'Student profile saved (enroll face via Kiosk for multi-angle recognition)',
      user: savedUser
    });
  } catch (err) {
    next(err);
  }
};

const updateUser = async (req, res, next) => {
  try {
    const { id } = req.params;
    const { name, email, department, rollNo, studentPhoto, photoUrl: directPhotoUrl } = req.body;

    const users = await getUsers();
    const existing = users.find(u => String(u.id) === String(id));
    if (!existing) {
      return res.status(404).json({ success: false, message: 'User not found' });
    }

    let photoUrl = directPhotoUrl;
    let embedding = undefined;

    if (studentPhoto) {
      const targetName = (name && name.trim()) ? name.trim() : existing.name;
      const targetRoll = (rollNo !== undefined && String(rollNo).trim())
        ? String(rollNo).trim()
        : (existing.rollNo || targetName);

      const uploadRes = await cloudinaryService.uploadStudentPhoto(studentPhoto, targetName);
      photoUrl = uploadRes.photoUrl;

      const localFilePath = path.join(DATASET_DIR, uploadRes.localFile);
      if (fs.existsSync(localFilePath)) {
        try {
          const enrollRes = await aiService.enrollImage(targetRoll, localFilePath);
          if (enrollRes && enrollRes.success && enrollRes.embedding) {
            embedding = enrollRes.embedding;
          }
        } catch (err) {
          console.error('Kiosk re-enrollment warning:', err.message);
        }
      }
    }

    const updated = await updateUserRecord(id, { name, email, department, rollNo, photoUrl, embedding });
    if (!updated) {
      return res.status(404).json({ success: false, message: 'User not found' });
    }

    res.json({ success: true, message: 'User updated successfully', user: updated });
  } catch (err) {
    next(err);
  }
};

const deleteUser = async (req, res, next) => {
  try {
    const { id } = req.params;
    const users = await getUsers();
    const target = users.find(u => String(u.id) === String(id));

    await deleteUserRecord(id);

    if (target) {
      if (target.rollNo) {
        await aiService.removeFace(target.rollNo).catch(() => {});
      }
      if (target.name) {
        await aiService.removeFace(target.name).catch(() => {});
      }
    }

    res.json({ success: true, message: 'User deleted successfully' });
  } catch (err) {
    next(err);
  }
};

module.exports = {
  getAllUsers,
  createUser,
  updateUser,
  deleteUser
};
