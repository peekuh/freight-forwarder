import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useDesk, useFreight } from '../FreightProvider';
import { agentLabel, formatMoney, formatTime, laneLabel, type InquiryStatus, type ObserverSignal, type ObserverSnapshot } from '../domain';
import { baselinePlayback, createPlayback, nextSignal, pendingSignals, receiveSignals } from './observerPlayback';
import './Orchestration.css';

const LOG_LIMIT = 40;
const TRAVEL_MS = 900;
const volume = (value: number) => `${value.toLocaleString('en-US', { maximumFractionDigits: 3 })} m³`;
const inquiryStatus: Record<InquiryStatus, string> = {
  open: 'Open', waitlisted: 'Waitlisted', quoted: 'Quoted · no hold', reserved: 'Reserved', booked: 'Booked', closed: 'Closed',
};
const orchestratorStatus: Record<ObserverSnapshot['status'], string> = {
  idle: 'Idle', working: 'Working', waiting: 'Waiting', error: 'Error', cancelled: 'Cancelled', not_started: 'Not started',
};

function Envelope() {
  return <svg viewBox="0 0 24 18" width="24" height="18" fill="none" aria-hidden="true"><rect x="1" y="1" width="22" height="16" rx="2" /><path d="m2 3 10 7 10-7M2 16l7-6m13 6-7-6" /></svg>;
}

function HubIcon() {
  return <svg viewBox="0 0 32 32" width="32" height="32" fill="none" aria-hidden="true"><rect x="11" y="11" width="10" height="10" rx="2" /><path d="M16 4v7m0 10v7M4 16h7m10 0h7" /><circle cx="16" cy="3" r="2" /><circle cx="16" cy="29" r="2" /><circle cx="3" cy="16" r="2" /><circle cx="29" cy="16" r="2" /></svg>;
}

function signalDescription(signal: ObserverSignal, targetName: (id: string) => string): string {
  switch (signal.kind) {
    case 'event_received':
      return `${signal.eventKind}${signal.inquiryId ? ` · ${targetName(signal.inquiryId)}` : ''} received in the orchestrator inbox. This is not proof the model has read it.`;
    case 'notice_sent':
      return `Addressed notice sent to ${targetName(signal.inquiryId)}. ${signal.instruction}`;
    case 'policy_published': {
      const restrictions = signal.changes.filter(change => change.action !== 'cleared');
      const clears = signal.changes.filter(change => change.action === 'cleared');
      if (!signal.changes.length) return 'Policy published with no restriction change. No notice or capacity commitment is implied.';
      return [
        ...restrictions.map(change => `${change.action === 'wait' ? 'Wait restriction' : 'Evidence restriction'} added or changed for ${targetName(change.inquiryId)}${change.containerId ? ` · ${change.containerId}` : ' · all departures'}.`),
        ...clears.map(change => `Restriction cleared for ${targetName(change.inquiryId)}${change.containerId ? ` · ${change.containerId}` : ' · all departures'}. Local discretion restored, no space reserved.`),
      ].join(' ');
    }
    default: {
      const exhaustive: never = signal;
      return exhaustive;
    }
  }
}

function signalHeading(signal: ObserverSignal): string {
  switch (signal.kind) {
    case 'event_received': return signal.eventKind;
    case 'notice_sent': return 'Addressed notice';
    case 'policy_published': return signal.changes.some(change => change.action !== 'cleared') ? 'Restriction changed' : signal.changes.length ? 'Restriction cleared' : 'Policy published';
    default: {
      const exhaustive: never = signal;
      return exhaustive;
    }
  }
}

function useObserverPlayback(runId: string, signals: ObserverSignal[], available: boolean, refresh: () => Promise<void>) {
  const playback = useRef(createPlayback());
  const activeRef = useRef<ObserverSignal | null>(null);
  const enabled = useRef(false);
  const awaitingSnapshot = useRef<ObserverSignal[] | null>(null);
  const [visible, setVisible] = useState(() => !document.hidden);
  const [active, setActive] = useState<ObserverSignal | null>(null);
  const [log, setLog] = useState<ObserverSignal[]>([]);
  const [pending, setPending] = useState(0);
  const [ready, setReady] = useState(false);

  const advance = useCallback(() => {
    if (!enabled.current || document.hidden) return;
    const next = nextSignal(playback.current);
    activeRef.current = next;
    setActive(next);
    setPending(pendingSignals(playback.current));
    if (next) setLog(previous => [next, ...previous].slice(0, LOG_LIMIT));
  }, []);

  useEffect(() => {
    const onVisibility = () => setVisible(!document.hidden);
    document.addEventListener('visibilitychange', onVisibility);
    return () => document.removeEventListener('visibilitychange', onVisibility);
  }, []);

  useEffect(() => {
    const canObserve = available && visible;
    const memory = playback.current;
    if (memory.runId !== runId) {
      baselinePlayback(memory, runId, signals);
      activeRef.current = null;
      setActive(null);
      setLog([]);
      setPending(0);
      enabled.current = canObserve;
      awaitingSnapshot.current = canObserve ? null : signals;
      setReady(canObserve);
      return;
    }
    if (!canObserve) {
      baselinePlayback(memory, runId, signals);
      enabled.current = false;
      awaitingSnapshot.current = signals;
      activeRef.current = null;
      setActive(null);
      setPending(0);
      setReady(false);
      return;
    }
    if (!enabled.current) {
      baselinePlayback(memory, runId, signals);
      if (awaitingSnapshot.current === signals) {
        void refresh();
        return;
      }
      awaitingSnapshot.current = null;
      enabled.current = true;
      setReady(true);
      return;
    }
    receiveSignals(memory, signals);
    setPending(pendingSignals(memory));
    if (!activeRef.current) advance();
  }, [runId, signals, available, visible, refresh, advance]);

  const finish = useCallback((id: string) => {
    if (activeRef.current?.id !== id) return;
    activeRef.current = null;
    setActive(null);
    advance();
  }, [advance]);

  return { active, log, pending, ready, visible, finish };
}

interface Geometry { width: number; height: number; inbound: string; outbound: string | null }

export default function Orchestration() {
  const { state, actions } = useFreight();
  const { connection, error } = useDesk();
  const available = connection === 'connected' && !error;
  const playback = useObserverPlayback(state.runId, state.orchestration.signals, available, actions.refresh);
  const network = useRef<HTMLDivElement>(null);
  const intake = useRef<HTMLDivElement>(null);
  const hub = useRef<HTMLElement>(null);
  const targets = useRef(new Map<string, HTMLElement>());
  const envelope = useRef<HTMLDivElement>(null);
  const [geometry, setGeometry] = useState<Geometry>({ width: 0, height: 0, inbound: '', outbound: null });
  const [reducedMotion, setReducedMotion] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const active = playback.active;
  const activeId = active?.id;
  const liveInquiries = state.inquiries.filter(inquiry => state.chats.some(chat => chat.id === inquiry.chatId && chat.messages.some(message => message.source !== 'seed')));
  const activeNoticeTarget = active?.kind === 'notice_sent' ? active.inquiryId : null;
  const missingTarget = activeNoticeTarget && !liveInquiries.some(inquiry => inquiry.id === activeNoticeTarget) ? activeNoticeTarget : null;
  const restrictionChanged = active?.kind === 'policy_published' && active.changes.some(change => change.action !== 'cleared');
  const restrictionCleared = active?.kind === 'policy_published' && active.changes.length > 0 && !restrictionChanged;
  const targetName = (id: string) => {
    const inquiry = state.inquiries.find(item => item.id === id);
    return inquiry ? `${inquiry.shipper} · ${id}` : `Enquiry ${id} · node unavailable`;
  };

  useEffect(() => {
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => {
      setReducedMotion(media.matches);
      if (active) playback.finish(active.id);
    };
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, [active, playback.finish]);

  const measure = useCallback((): Geometry => {
    const root = network.current;
    const hubNode = hub.current;
    const inputNode = intake.current;
    if (!root || !hubNode || !inputNode) return { width: 0, height: 0, inbound: '', outbound: null };
    const origin = root.getBoundingClientRect();
    const hubRect = hubNode.getBoundingClientRect();
    const inputRect = inputNode.getBoundingClientRect();
    const startX = inputRect.left + inputRect.width / 2 - origin.left;
    const startY = inputRect.bottom - origin.top;
    const endX = hubRect.left + hubRect.width / 2 - origin.left;
    const endY = hubRect.top - origin.top;
    const inbound = `M ${startX} ${startY} C ${startX} ${startY + 35}, ${endX} ${endY - 35}, ${endX} ${endY}`;
    let outbound: string | null = null;
    const target = activeNoticeTarget ? targets.current.get(activeNoticeTarget) : null;
    if (target) {
      const rect = target.getBoundingClientRect();
      const stacked = rect.top >= hubRect.bottom && rect.left < hubRect.right;
      const x1 = (stacked ? hubRect.left + hubRect.width / 2 : hubRect.right) - origin.left;
      const y1 = (stacked ? hubRect.bottom : hubRect.top + hubRect.height / 2) - origin.top;
      const x2 = rect.left - origin.left;
      const y2 = rect.top + Math.min(rect.height / 2, 70) - origin.top;
      const bend = Math.max(24, Math.abs(x2 - x1) / 2);
      outbound = stacked
        ? `M ${x1} ${y1} C ${x1} ${y1 + 24}, 14 ${y1 + 24}, 14 ${y1 + 44} L 14 ${y2 - 16} Q 14 ${y2}, ${x2} ${y2}`
        : `M ${x1} ${y1} C ${x1 + bend} ${y1}, ${x2 - bend} ${y2}, ${x2} ${y2}`;
    }
    return { width: root.clientWidth, height: root.offsetHeight, inbound, outbound };
  }, [activeNoticeTarget]);

  useLayoutEffect(() => {
    const root = network.current;
    if (!root) return;
    const resize = new ResizeObserver(() => setGeometry(measure()));
    resize.observe(root);
    if (hub.current) resize.observe(hub.current);
    for (const target of targets.current.values()) resize.observe(target);
    setGeometry(measure());
    return () => resize.disconnect();
  }, [measure, state.inquiries, state.orchestration.restrictions]);

  useEffect(() => {
    if (!active) return;
    const id = active.id;
    const measured = measure();
    const d = active.kind === 'event_received' ? measured.inbound : active.kind === 'notice_sent' ? measured.outbound : null;
    let animation: Animation | null = null;
    if (!reducedMotion && d && envelope.current) {
      const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      path.setAttribute('d', d);
      const length = path.getTotalLength();
      const frames: Keyframe[] = [];
      for (let step = 0; step <= 40; step += 1) {
        const point = path.getPointAtLength(length * step / 40);
        frames.push({
          transform: `translate(${point.x}px, ${point.y}px) translate(-50%, -50%)`,
          opacity: step === 0 || step === 40 ? 0 : 1,
          offset: step / 40,
        });
      }
      animation = envelope.current.animate(frames, { duration: TRAVEL_MS, easing: getComputedStyle(envelope.current).getPropertyValue('--ease-out').trim(), fill: 'both' });
    }
    const timeout = window.setTimeout(() => playback.finish(id), reducedMotion ? 1100 : TRAVEL_MS + 180);
    const settleOnResize = () => playback.finish(id);
    window.addEventListener('resize', settleOnResize);
    return () => {
      window.clearTimeout(timeout);
      window.removeEventListener('resize', settleOnResize);
      animation?.cancel();
    };
  }, [active, reducedMotion, playback.finish, measure]);

  const currentActive = active ? state.orchestration.signals.find(signal => signal.id === active.id) ?? active : null;
  const connectionText = !available ? 'Disconnected · last known state' : !playback.visible ? 'Hidden · motion paused' : !playback.ready ? 'Refreshing baseline' : 'Live · read only';
  const caption = currentActive ? signalDescription(currentActive, targetName)
    : !available ? 'Live delivery is paused. Displayed records may be outdated. Reconnection will start from a fresh baseline.'
      : !playback.ready ? 'Refreshing the current run. Events observed while away will not replay.'
        : 'Watching for new persisted events. Existing history is the baseline, not a replay.';

  return (
    <div className="observer-page">
      <header className="observer-heading">
        <div><h1>Live agents</h1><p>Real inbox arrivals, restriction changes and addressed notices. Enquiry handlers keep their own decisions.</p></div>
        <span className={`observer-connection ${available ? '' : 'observer-offline'}`}>{connectionText}</span>
      </header>

      <div className="observer-worker"><span>{agentLabel(state.agentStatus)}</span><span>{state.agentStatus.model || 'No model configured'}</span></div>
      {state.agentStatus.lastError && <p className="observer-error">{state.agentStatus.lastError}</p>}

      <section className="observer-diagram" aria-label="Live orchestrator and independent enquiry handlers" aria-describedby="observer-explanation">
        <div className="observer-stage" tabIndex={0} role="region" aria-label="Scrollable live agent diagram">
          <div className="observer-network" ref={network}>
            <svg className="observer-paths" width={geometry.width} height={geometry.height} aria-hidden="true">
              <path className={`observer-incoming-path ${active?.kind === 'event_received' ? 'observer-path-current' : ''}`} d={geometry.inbound} />
              {active?.kind === 'notice_sent' && geometry.outbound && <path className="observer-notice-path" d={geometry.outbound} />}
            </svg>
            <div className="observer-hub-column">
              <div className="observer-inbox" ref={intake}><Envelope /><div><strong>Event inbox</strong><span>Committed business events</span></div></div>
              <article className={`observer-hub ${restrictionChanged ? 'observer-hub-restricted' : ''} ${restrictionCleared ? 'observer-hub-cleared' : ''}`} ref={hub}>
                {restrictionChanged && <span key={activeId} className="observer-restriction-ring" />}
                <div className="observer-hub-symbol"><HubIcon /></div>
                <h2>Orchestrator</h2>
                <span className={`observer-status observer-status-${state.orchestration.status}`}>{orchestratorStatus[state.orchestration.status]}</span>
                <p>Observes shared facts. Restricts new capacity only when needed; sends instructions to named handlers.</p>
                <div className="observer-policy">
                  <strong>Current restrictions</strong>
                  {state.orchestration.restrictions.length ? <ul>{state.orchestration.restrictions.map((restriction, index) => <li key={`${restriction.inquiryId}:${restriction.containerId}:${restriction.action}:${index}`}><span className="observer-restriction-label">{restriction.action === 'wait' ? 'Wait' : 'Needs evidence'}</span><span>{state.inquiries.find(inquiry => inquiry.id === restriction.inquiryId)?.shipper ?? restriction.inquiryId} · {restriction.containerId ?? 'All departures'}</span></li>)}</ul> : <p>No current orchestration veto. Local feasibility and customer consent still apply.</p>}
                </div>
                {(state.orchestration.waitingReason || state.orchestration.restrictions.length > 0) && <details className="observer-details"><summary>Details</summary>{state.orchestration.waitingReason && <p className="observer-waiting">{state.orchestration.waitingReason}</p>}{state.orchestration.restrictions.map((restriction, index) => <p key={`${restriction.inquiryId}:${restriction.containerId}:${index}`}><strong>{restriction.inquiryId} · {restriction.containerId ?? 'All departures'}</strong><br />{restriction.reason}</p>)}</details>}
              </article>
              <p className="observer-hub-note">Arrivals stop here. A policy change is not an outgoing message.</p>
            </div>

            <div className="observer-handlers">
              <div className="observer-handlers-heading"><h2>Independent enquiry handlers</h2><p>Own customer input goes directly to each handler. Quotes need no orchestration approval.</p></div>
              {liveInquiries.map(inquiry => {
                const quotes = state.quotes.filter(quote => quote.inquiryId === inquiry.id && quote.status === 'sent');
                const holds = state.reservations.filter(hold => hold.inquiryId === inquiry.id && hold.status === 'active');
                const bookings = state.bookings.filter(booking => booking.inquiryId === inquiry.id && booking.status === 'confirmed');
                const restrictions = state.orchestration.restrictions.filter(restriction => restriction.inquiryId === inquiry.id);
                const addressed = activeNoticeTarget === inquiry.id;
                return <article key={inquiry.id} ref={element => { if (element) targets.current.set(inquiry.id, element); else targets.current.delete(inquiry.id); }} className={`observer-handler ${addressed ? 'observer-handler-addressed' : ''}`}>
                  <header><h3>{inquiry.shipper}</h3><span className={`observer-status observer-status-${inquiry.agentState}`}>{inquiry.agentState}</span></header>
                  <div className="observer-handler-facts"><strong>{inquiry.volume === null ? 'Volume unknown' : volume(inquiry.volume)}</strong><span>{inquiryStatus[inquiry.status]}</span></div>
                  {restrictions.length > 0 && <p className="observer-current-restriction">New capacity restricted · {restrictions.map(restriction => `${restriction.action === 'wait' ? 'wait' : 'needs evidence'} on ${restriction.containerId ?? 'all departures'}`).join('; ')}</p>}
                  <div className="observer-commitments">
                    {quotes.length ? quotes.map(quote => <p key={quote.id}>Quote <strong>{formatMoney(quote.priceMinor)}</strong> · price only</p>) : <p>No current sent quote.</p>}
                    {holds.map(hold => <p className="observer-protected" key={hold.id}><strong>{volume(hold.volume)} held · protected</strong></p>)}
                    {bookings.map(booking => <p className="observer-booked" key={booking.id}><strong>{volume(booking.volume)} booked · confirmed</strong></p>)}
                    {!holds.length && !bookings.length && <p>No held or booked capacity.</p>}
                  </div>
                  <details className="observer-details"><summary>Details</summary><span className="observer-node-id">Enquiry {inquiry.id}</span><p>{laneLabel(inquiry)}</p>{inquiry.waitingReason && <p className="observer-waiting">{inquiry.waitingReason}</p>}{quotes.map(quote => <p key={quote.id}>Quote {quote.id} · {quote.containerId}<br />Valid until {formatTime(quote.validUntil)} · simulation time</p>)}{holds.map(hold => <p key={hold.id}>Hold {hold.id} · {hold.containerId}<br />Expires {formatTime(hold.expiresAt)} · simulation time</p>)}{bookings.map(booking => <p key={booking.id}>Booking {booking.id} · {booking.containerId}</p>)}<p>Quotes need no orchestration approval. Existing valid holds remain protected and confirmable.</p></details>
                </article>;
              })}
              {missingTarget && <article className="observer-handler observer-handler-addressed observer-missing" ref={element => { if (element) targets.current.set(missingTarget, element); else targets.current.delete(missingTarget); }}><h3>{targetName(missingTarget)}</h3><p>Addressed notice recorded. This enquiry is not in the live-conversation nodes; no handler state is inferred here.</p></article>}
              {!liveInquiries.length && !missingTarget && <div className="observer-empty"><h3>No live enquiry handlers yet</h3><p>Send a customer message in Chats. Its enquiry works independently; only actual orchestrator deliveries appear here.</p></div>}
              <p className="observer-ledger-note">Historical seed-only commitments remain on Dashboard. Live conversations and their current bookings stay visible here.</p>
            </div>
            <div className="observer-envelope" ref={envelope} aria-hidden="true"><Envelope /></div>
          </div>
        </div>
        <div className="observer-caption" role="status" aria-live="polite" aria-atomic="true"><strong>{currentActive ? signalHeading(currentActive) : 'Observer'}</strong><p>{caption}</p>{currentActive && <small>Recorded <time dateTime={currentActive.observedAt}>{formatTime(currentActive.observedAt)}</time> · real time{currentActive.kind !== 'policy_published' ? ` · work ${currentActive.status}` : ''}</small>}</div>
        {playback.pending > 0 && <p className="observer-backlog">{playback.pending} more persisted signal{playback.pending === 1 ? '' : 's'} waiting to display in recorded order. This display queue does not delay agent work or discard addressed notices.</p>}
      </section>

      <p className="observer-explanation" id="observer-explanation"><strong>How to read this.</strong> An envelope into the orchestrator means an inbox item was persisted, not that a model has read it. A red ring marks an actual new or changed restriction. Only a recorded addressed notice travels out. Clearing a restriction creates no hold. Existing valid holds remain protected and confirmable; new holds require customer consent and local checks.</p>
      {reducedMotion && <p className="observer-motion-note">Reduced motion is on. New facts appear as static highlights and text, without moving envelopes or pulses.</p>}

      <section className="observer-history" aria-labelledby="observer-history-title">
        <div className="observer-history-heading"><h2 id="observer-history-title">Observed this visit</h2><span>Latest {LOG_LIMIT} displayed signals · current run only</span></div>
        {playback.log.length ? <ol tabIndex={0} aria-label="Recent recorded observer signals">{playback.log.map(recorded => {
          const signal = state.orchestration.signals.find(item => item.id === recorded.id) ?? recorded;
          return <li key={signal.id}><div className="observer-log-meta"><strong>{signalHeading(signal)}</strong><time dateTime={signal.observedAt}>{formatTime(signal.observedAt)} · real time</time></div><p>{signalDescription(signal, targetName)}</p><small>{signal.id}{signal.kind !== 'policy_published' ? ` · work ${signal.status}` : ''}{signal.at ? ` · event simulation time ${formatTime(signal.at)}` : ' · simulation timestamp unavailable'}</small></li>;
        })}</ol> : <p className="observer-history-empty">No new live signals displayed yet. Opening this page does not replay earlier history.</p>}
      </section>
    </div>
  );
}
