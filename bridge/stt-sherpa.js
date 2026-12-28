// SPDX-License-Identifier: Apache-2.0
// Offline speech recognition using sherpa-onnx + SenseVoice (local, no internet).
// Usage: node stt-sherpa.js <audio.wav>
// Prints the recognized text to stdout.
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');

function firstExisting(candidates) {
  for (const candidate of candidates) {
    try {
      if (candidate && fs.existsSync(candidate)) return candidate;
    } catch (_) {
      /* ignore */
    }
  }
  return null;
}

function resolveSherpaDir() {
  const candidates = [];
  if (process.env.DSH_SHERPA_DIR) {
    candidates.push(path.join(process.env.DSH_SHERPA_DIR, 'sherpa-onnx-node'));
  }
  const profiles = path.join(os.homedir(), '.dsh', 'profiles');
  try {
    if (fs.existsSync(profiles)) {
      for (const name of fs.readdirSync(profiles)) {
        candidates.push(path.join(profiles, name, 'node_modules', 'sherpa-onnx-node'));
      }
    }
  } catch (_) {
    /* ignore */
  }
  candidates.push(path.join(__dirname, 'node_modules', 'sherpa-onnx-node'));
  const entry = firstExisting(candidates.map((dir) => path.join(dir, 'sherpa-onnx.js')));
  return entry ? path.dirname(entry) : null;
}

function resolveSenseVoice() {
  const dirs = [];
  if (process.env.DSH_STT_MODEL_DIR) dirs.push(process.env.DSH_STT_MODEL_DIR);
  dirs.push(path.join(os.homedir(), '.dsh', 'speech-to-text', 'sensevoice', 'models', 'sensevoice-onnx'));
  dirs.push(path.join(__dirname, 'models', 'sensevoice-onnx'));
  const model = firstExisting(dirs.map((dir) => path.join(dir, 'model.int8.onnx')));
  const tokens = firstExisting(dirs.map((dir) => path.join(dir, 'tokens.txt')));
  return model && tokens ? { model, tokens } : null;
}

const wavPath = process.argv[2];
if (!wavPath) {
  process.stderr.write('usage: node stt-sherpa.js <audio.wav>\n');
  process.exit(2);
}

const sherpaDir = resolveSherpaDir();
if (!sherpaDir) {
  process.stderr.write('sherpa-onnx-node was not found\n');
  process.exit(3);
}

let sherpa;
try {
  sherpa = require(path.join(sherpaDir, 'sherpa-onnx.js'));
} catch (error) {
  process.stderr.write('failed to load sherpa-onnx: ' + (error && error.message) + '\n');
  process.exit(3);
}

const sense = resolveSenseVoice();
if (!sense) {
  process.stderr.write('SenseVoice model/tokens were not found\n');
  process.exit(4);
}

const recognizer = new sherpa.OfflineRecognizer({
  modelConfig: {
    senseVoice: { model: sense.model, language: 'auto', useInverseTextNormalization: 1 },
    tokens: sense.tokens,
    numThreads: 2,
    debug: 0,
    provider: 'cpu',
  },
});

const wave = sherpa.readWave(wavPath);
const stream = recognizer.createStream();
stream.acceptWaveform({ samples: wave.samples, sampleRate: wave.sampleRate });
recognizer.decode(stream);
const result = recognizer.getResult(stream);
let text = (result && result.text) || '';
// SenseVoice prefixes tokens such as <|zh|><|NEUTRAL|><|Speech|><|withitn|>
text = text.replace(/<\|[^>]*\|>/g, '').trim();
process.stdout.write(text);
