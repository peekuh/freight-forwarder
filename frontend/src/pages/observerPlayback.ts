import type { ObserverSignal } from '../domain';

const QUEUE_LIMIT = 24;

export interface ObserverPlayback {
  runId: string | null;
  seen: Set<string>;
  queue: ObserverSignal[];
  source: readonly ObserverSignal[];
}

export function createPlayback(): ObserverPlayback {
  return { runId: null, seen: new Set(), queue: [], source: [] };
}

export function baselinePlayback(playback: ObserverPlayback, runId: string, signals: readonly ObserverSignal[]) {
  playback.runId = runId;
  playback.seen = new Set(signals.map(signal => signal.id));
  playback.queue = [];
  playback.source = signals;
}

function fillQueue(playback: ObserverPlayback) {
  for (const signal of playback.source) {
    if (playback.queue.length >= QUEUE_LIMIT) break;
    if (playback.seen.has(signal.id)) continue;
    playback.seen.add(signal.id);
    playback.queue.push(signal);
  }
}

export function receiveSignals(playback: ObserverPlayback, signals: readonly ObserverSignal[]) {
  playback.source = [...signals].sort((left, right) =>
    left.observedAt.localeCompare(right.observedAt) || left.id.localeCompare(right.id));
  fillQueue(playback);
}

export function nextSignal(playback: ObserverPlayback): ObserverSignal | null {
  const next = playback.queue.shift() ?? null;
  fillQueue(playback);
  return next;
}

export function pendingSignals(playback: ObserverPlayback): number {
  let pending = playback.queue.length;
  for (const signal of playback.source) {
    if (!playback.seen.has(signal.id)) pending += 1;
  }
  return pending;
}
