const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const {
  PYTHON_PATH,
  KIOSK_DIR,
  KIOSK_DATA_DIR,
  KIOSK_MAIN_SCRIPT,
  KIOSK_CLI_SCRIPT
} = require('../config/paths');

let liveAiProcess = null;
let liveAiMeta = null;

function runKioskCli(args) {
  return new Promise((resolve, reject) => {
    const pythonProc = spawn(PYTHON_PATH, [KIOSK_CLI_SCRIPT, ...args], {
      cwd: KIOSK_DIR
    });

    let stdoutData = '';
    let stderrData = '';

    pythonProc.stdout.on('data', (data) => {
      stdoutData += data.toString();
    });

    pythonProc.stderr.on('data', (data) => {
      stderrData += data.toString();
    });

    pythonProc.on('close', (code) => {
      if (code !== 0) {
        return reject(new Error(stderrData || `Kiosk CLI exited with code ${code}`));
      }

      try {
        const lines = stdoutData.trim().split(/\r?\n/);
        const lastLine = lines[lines.length - 1];
        resolve(JSON.parse(lastLine));
      } catch (parseErr) {
        reject(new Error(`Failed to parse Kiosk CLI output: ${stdoutData}`));
      }
    });

    pythonProc.on('error', (err) => {
      reject(err);
    });
  });
}

function recognizeFace(base64Image) {
  return new Promise((resolve, reject) => {
    const tempFileName = `temp_${Date.now()}_${Math.random().toString(36).substr(2, 6)}.jpg`;
    const tempFilePath = path.join(KIOSK_DATA_DIR, tempFileName);

    try {
      const base64Data = base64Image.replace(/^data:image\/\w+;base64,/, '');
      fs.writeFileSync(tempFilePath, base64Data, 'base64');

      runKioskCli(['recognize', tempFilePath])
        .then((res) => {
          if (fs.existsSync(tempFilePath)) {
            try { fs.unlinkSync(tempFilePath); } catch (e) {}
          }
          resolve(res);
        })
        .catch((err) => {
          if (fs.existsSync(tempFilePath)) {
            try { fs.unlinkSync(tempFilePath); } catch (e) {}
          }
          reject(err);
        });
    } catch (err) {
      if (fs.existsSync(tempFilePath)) {
        try { fs.unlinkSync(tempFilePath); } catch (e) {}
      }
      reject(err);
    }
  });
}

async function enrollImage(studentId, imagePath) {
  return runKioskCli(['enroll-image', String(studentId), imagePath]);
}

async function removeFace(studentId) {
  return runKioskCli(['remove', String(studentId)]);
}

async function getKioskCliStatus() {
  if (fs.existsSync(KIOSK_CLI_SCRIPT)) {
    return runKioskCli(['status']);
  }

  return new Promise((resolve) => {
    const py = [
      'import json, os, numpy as np',
      'p = os.path.join("data", "embeddings.npz")',
      'enrolled = {}',
      'if os.path.exists(p):',
      ' d = np.load(p, allow_pickle=False)',
      ' for sid in d["ids"]: enrolled[str(sid)] = enrolled.get(str(sid), 0) + 1',
      'print(json.dumps({"success": True, "model": "buffalo_l", "db_connected": False, "enrolled": enrolled, "total_enrolled": len(enrolled)}))'
    ].join('\n');
    const proc = spawn(PYTHON_PATH, ['-c', py], { cwd: KIOSK_DIR });
    let out = '';
    proc.stdout.on('data', (d) => { out += d.toString(); });
    proc.on('close', () => {
      try {
        resolve(JSON.parse(out.trim()));
      } catch {
        resolve({ success: true, model: 'buffalo_l', db_connected: false, enrolled: {}, total_enrolled: 0 });
      }
    });
  });
}

function startLiveAi(options = {}) {
  const mode = options.mode === 'detect' ? 'detect' : 'recognize';
  const enrollStudentId = options.enrollStudentId ? String(options.enrollStudentId).trim() : null;
  const camera = options.camera !== undefined && options.camera !== null && options.camera !== ''
    ? String(options.camera)
    : null;
  const autoCloseOnEnroll = Boolean(options.autoCloseOnEnroll);

  // Stop existing kiosk if switching mode or starting enrollment
  if (liveAiProcess && !liveAiProcess.killed) {
    if (!enrollStudentId && liveAiMeta && liveAiMeta.mode === mode && !liveAiMeta.enrollStudentId) {
      return {
        success: true,
        message: `Kiosk is already running in ${mode} mode`,
        pid: liveAiProcess.pid,
        ...liveAiMeta
      };
    }
    stopLiveAi();
  }

  const args = [KIOSK_MAIN_SCRIPT, '--mode', mode];
  if (enrollStudentId) {
    args.push('--enroll', enrollStudentId);
    if (autoCloseOnEnroll) {
      args.push('--auto-close-on-enroll');
    }
  }
  if (camera !== null) {
    args.push('--camera', camera);
  }

  const proc = spawn(PYTHON_PATH, args, {
    cwd: KIOSK_DIR,
    stdio: 'ignore',
    detached: true
  });

  liveAiProcess = proc;
  liveAiMeta = {
    mode,
    enrollStudentId,
    startedAt: new Date().toISOString()
  };

  proc.on('exit', () => {
    if (liveAiProcess === proc) {
      liveAiProcess = null;
      liveAiMeta = null;
    }
  });

  proc.unref();

  return {
    success: true,
    message: enrollStudentId
      ? `Kiosk launched in enrollment mode for ${enrollStudentId}`
      : `Kiosk launched in ${mode} mode`,
    pid: proc.pid,
    ...liveAiMeta
  };
}

function stopLiveAi() {
  if (!liveAiProcess || liveAiProcess.killed) {
    liveAiProcess = null;
    liveAiMeta = null;
    return { success: true, message: 'Kiosk is not running' };
  }

  const pid = liveAiProcess.pid;
  try {
    process.kill(pid);
  } catch (err) {
    // Ignore if already exited
  } finally {
    liveAiProcess = null;
    liveAiMeta = null;
  }

  return { success: true, message: 'Kiosk stopped successfully', pid };
}

function getAiStatus() {
  const isRunning = Boolean(liveAiProcess && !liveAiProcess.killed);
  return {
    isRunning,
    pid: isRunning ? liveAiProcess.pid : null,
    mode: isRunning && liveAiMeta ? liveAiMeta.mode : null,
    enrollStudentId: isRunning && liveAiMeta ? liveAiMeta.enrollStudentId : null,
    startedAt: isRunning && liveAiMeta ? liveAiMeta.startedAt : null,
    engine: 'Kiosk (buffalo_l)'
  };
}

module.exports = {
  recognizeFace,
  enrollImage,
  removeFace,
  getKioskCliStatus,
  startLiveAi,
  stopLiveAi,
  getAiStatus
};
