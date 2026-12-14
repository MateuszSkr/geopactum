import test from 'node:test';
import assert from 'node:assert/strict';
import { soundManager } from '../src/utils/soundManager.js';

test('volumeToGain maps 0-100 smoothly using quadratic perceptual curve', () => {
  assert.equal(soundManager.volumeToGain(-10), 0);
  assert.equal(soundManager.volumeToGain(0), 0);
  assert.ok(Math.abs(soundManager.volumeToGain(3) - 0.0009) < 1e-9);
  assert.ok(Math.abs(soundManager.volumeToGain(50) - 0.25) < 1e-9);
  assert.equal(soundManager.volumeToGain(100), 1);
  assert.equal(soundManager.volumeToGain(150), 1);
});

test('setMusicVolume clamps values and notifies subscribers', () => {
  const events = [];
  const unsubscribe = soundManager.subscribe((payload) => events.push(payload));
  const initial = soundManager.getMusicVolume();

  try {
    soundManager.setMusicVolume(3);
    assert.equal(soundManager.getMusicVolume(), 3);
    assert.equal(events.at(-1).musicVolume, 3);

    soundManager.setMusicVolume(200);
    assert.equal(soundManager.getMusicVolume(), 100);

    soundManager.setMusicVolume(-5);
    assert.equal(soundManager.getMusicVolume(), 0);
  } finally {
    unsubscribe();
    soundManager.setMusicVolume(initial);
  }
});

