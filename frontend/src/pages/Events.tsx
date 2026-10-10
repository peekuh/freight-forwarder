import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { usePreview } from '../PreviewProvider';
import { formatMoney, formatTime, scenarioOptions } from '../domain';
import type { ActionResult, Booking, Container, Estimate, ScenarioId } from '../domain';
import './Events.css';

type EventMode = 'cancel' | 'estimate' | 'schedule' | 'time';
type Report = (result: ActionResult, title: string) => void;
type Feedback = ActionResult & { title: string };

const modes: { id: EventMode; title: string; description: string }[] = [
  { id: 'cancel', title: 'Cancel booking', description: 'Release a confirmed commitment' },
  { id: 'estimate', title: 'Fulfilment estimate', description: 'Change collection evidence and costs' },
  { id: 'schedule', title: 'Container schedule', description: 'Update cutoff, departure and arrival' },
  { id: 'time', title: 'Advance time', description: 'Move the manual clock forward' },
];

function utcInput(iso: string) {
  return new Date(iso).toISOString().slice(0, 16);
}

function parseUtc(value: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return null;
  const parsed = new Date(`${value}:00.000Z`);
  if (!Number.isFinite(parsed.getTime())) return null;
  const iso = parsed.toISOString();
  return iso.slice(0, 16) === value ? iso : null;
}

function parseUsd(value: string): number | null {
  const amount = value.trim();
  if (!/^\d+(?:\.\d{1,2})?$/.test(amount)) return null;
  const [dollars, fraction = ''] = amount.split('.');
  const cents = Number(dollars) * 100 + Number(fraction.padEnd(2, '0'));
  return Number.isSafeInteger(cents) && cents >= 0 ? cents : null;
}

function Facts({ items }: { items: [string, string][] }) {
  return (
    <dl className="events-facts">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function CancelBooking({ booking, report }: { booking: Booking; report: Report }) {
  const { state, actions } = usePreview();
  const container = state.containers.find((item) => item.id === booking.containerId);
  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    report(actions.cancelBooking(booking.id), `Booking cancellation · ${booking.shipper}`);
  };
  return (
    <form className="events-form" onSubmit={handleSubmit}>
      <h3>Current commitment</h3>
      <Facts items={[
        ['Shipper', booking.shipper],
        ['Container', `${booking.containerId} · ${container?.route ?? 'Route unavailable'}`],
        ['Status', 'Confirmed booking'],
        ['Booked volume', `${booking.volume} m³`],
        ['Agreed price', formatMoney(booking.priceMinor)],
      ]} />
      <div className="events-impact">
        <h3>After cancellation</h3>
        <p>This booking will be marked cancelled and its {booking.volume} m³ will become available in the local preview.</p>
        <p>No new offer will be generated. Agent re-evaluation is not connected.</p>
      </div>
      <div className="events-submit">
        <button className="events-danger" type="submit">Cancel confirmed booking</button>
      </div>
    </form>
  );
}

function EstimateForm({ estimate, report }: { estimate: Estimate; report: Report }) {
  const { state, actions } = usePreview();
  const [status, setStatus] = useState<Estimate['status']>(estimate.status);
  const [arrival, setArrival] = useState(utcInput(estimate.warehouseArrivalAt));
  const [confirmBy, setConfirmBy] = useState(utcInput(estimate.confirmByAt));
  const [collection, setCollection] = useState((estimate.collectionMinor / 100).toFixed(2));
  const [handling, setHandling] = useState((estimate.handlingMinor / 100).toFixed(2));
  const [other, setOther] = useState((estimate.otherMinor / 100).toFixed(2));
  const [error, setError] = useState('');
  const container = state.containers.find((item) => item.id === estimate.containerId);
  const warehouseArrivalAt = parseUtc(arrival);
  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const confirmByAt = parseUtc(confirmBy);
    if (!warehouseArrivalAt || !confirmByAt) {
      setError('Enter a valid warehouse arrival and confirmation deadline. Both times are UTC.');
      return;
    }
    const collectionMinor = parseUsd(collection);
    const handlingMinor = parseUsd(handling);
    const otherMinor = parseUsd(other);
    if (collectionMinor === null || handlingMinor === null || otherMinor === null) {
      setError('Enter non-negative USD amounts with no more than two decimal places. Use digits only, without currency symbols or commas.');
      return;
    }
    setError('');
    report(actions.updateEstimate(estimate.id, { status, warehouseArrivalAt, confirmByAt, collectionMinor, handlingMinor, otherMinor }), 'Fulfilment estimate updated');
  };
  return (
    <form className="events-form" onSubmit={handleSubmit} noValidate>
      <h3>Current evidence</h3>
      <Facts items={[
        ['Status', estimate.status],
        ['Warehouse arrival', formatTime(estimate.warehouseArrivalAt)],
        ['Confirm by', formatTime(estimate.confirmByAt)],
        ['Collection / handling / other', `${formatMoney(estimate.collectionMinor)} / ${formatMoney(estimate.handlingMinor)} / ${formatMoney(estimate.otherMinor)}`],
        ...(container ? [['Container cutoff', formatTime(container.cutoffAt)] as [string, string]] : []),
      ]} />
      <fieldset className="events-fields">
        <legend>New estimate facts</legend>
        <label className="events-field">
          <span>Estimate status</span>
          <select value={status} onChange={(event) => setStatus(event.target.value as Estimate['status'])}>
            <option value="provisional">Provisional</option>
            <option value="confirmed">Confirmed</option>
            <option value="unavailable">Unavailable</option>
          </select>
        </label>
        <div className="events-field-pair">
          <label className="events-field">
            <span>Warehouse arrival (UTC)</span>
            <input type="datetime-local" step="60" required value={arrival} onChange={(event) => setArrival(event.target.value)} />
          </label>
          <label className="events-field">
            <span>Confirm by (UTC)</span>
            <input type="datetime-local" step="60" required value={confirmBy} onChange={(event) => setConfirmBy(event.target.value)} />
          </label>
        </div>
        <p className="events-help">Enter UTC times, not your device’s local timezone.</p>
        {warehouseArrivalAt && container && warehouseArrivalAt > container.cutoffAt && (
          <p className="events-warning">The proposed warehouse arrival is after this container’s cutoff. This records changed evidence only; no container switch or agent decision follows.</p>
        )}
        <div className="events-money-fields">
          <label className="events-field"><span>Collection (USD)</span><input type="text" inputMode="decimal" required value={collection} onChange={(event) => setCollection(event.target.value)} /></label>
          <label className="events-field"><span>Handling (USD)</span><input type="text" inputMode="decimal" required value={handling} onChange={(event) => setHandling(event.target.value)} /></label>
          <label className="events-field"><span>Other costs (USD)</span><input type="text" inputMode="decimal" required value={other} onChange={(event) => setOther(event.target.value)} /></label>
        </div>
      </fieldset>
      {error && <p className="events-error" role="alert">{error}</p>}
      <div className="events-submit"><button className="events-primary" type="submit">Apply estimate update</button></div>
    </form>
  );
}

function ScheduleForm({ container, report }: { container: Container; report: Report }) {
  const { actions } = usePreview();
  const [cutoff, setCutoff] = useState(utcInput(container.cutoffAt));
  const [departure, setDeparture] = useState(utcInput(container.departureAt));
  const [arrival, setArrival] = useState(utcInput(container.arrivalAt));
  const [error, setError] = useState('');
  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cutoffAt = parseUtc(cutoff);
    const departureAt = parseUtc(departure);
    const arrivalAt = parseUtc(arrival);
    if (!cutoffAt || !departureAt || !arrivalAt) {
      setError('Enter valid cutoff, departure and arrival times. All three times are UTC.');
      return;
    }
    if (cutoffAt > departureAt || departureAt >= arrivalAt) {
      setError('Cutoff must be no later than departure, and arrival must be after departure.');
      return;
    }
    setError('');
    report(actions.updateContainer(container.id, { cutoffAt, departureAt, arrivalAt }), `Schedule updated · ${container.id}`);
  };
  return (
    <form className="events-form" onSubmit={handleSubmit} noValidate>
      <h3>Current schedule</h3>
      <Facts items={[
        ['Route', container.route],
        ['Cutoff', formatTime(container.cutoffAt)],
        ['Departure', formatTime(container.departureAt)],
        ['Arrival', formatTime(container.arrivalAt)],
      ]} />
      <fieldset className="events-fields">
        <legend>New schedule facts</legend>
        <label className="events-field"><span>Cutoff (UTC)</span><input type="datetime-local" step="60" required value={cutoff} onChange={(event) => setCutoff(event.target.value)} /></label>
        <div className="events-field-pair">
          <label className="events-field"><span>Departure (UTC)</span><input type="datetime-local" step="60" required value={departure} onChange={(event) => setDeparture(event.target.value)} /></label>
          <label className="events-field"><span>Arrival (UTC)</span><input type="datetime-local" step="60" required value={arrival} onChange={(event) => setArrival(event.target.value)} /></label>
        </div>
        <p className="events-help">Enter UTC times. Existing sample offer terms remain a record of what was originally offered.</p>
      </fieldset>
      {error && <p className="events-error" role="alert">{error}</p>}
      <div className="events-submit"><button className="events-primary" type="submit">Apply schedule update</button></div>
    </form>
  );
}

function AdvanceTime({ report }: { report: Report }) {
  const { state, actions } = usePreview();
  const [minutes, setMinutes] = useState('5');
  const [error, setError] = useState('');
  const activeOffers = state.offers.filter((offer) => offer.status === 'active');
  const numericMinutes = Number(minutes);
  const nextTime = new Date(new Date(state.now).getTime() + numericMinutes * 60_000);
  const valid = /^\d+$/.test(minutes.trim()) && Number.isSafeInteger(numericMinutes) && numericMinutes > 0 && Number.isFinite(nextTime.getTime());
  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!valid) {
      setError('Enter a positive whole number of minutes that keeps the clock within a valid date range.');
      return;
    }
    setError('');
    report(actions.advanceTime(numericMinutes), `Manual clock advanced · ${numericMinutes} minutes`);
  };
  return (
    <form className="events-form" onSubmit={handleSubmit} noValidate>
      <h3>Current simulation time</h3>
      <p className="events-clock-reading">{formatTime(state.now)}</p>
      <div className="events-reservations">
        <h3>Outstanding reservations</h3>
        {activeOffers.length ? <ul>{activeOffers.map((offer) => <li key={offer.id}><strong>{offer.shipper} · {offer.volume} m³</strong><span>Expires {formatTime(offer.expiresAt)}</span></li>)}</ul> : <p>No active reservations in this starting scenario.</p>}
      </div>
      <fieldset className="events-fields">
        <legend>Move the clock forward</legend>
        <label className="events-field events-minutes"><span>Advance by (minutes)</span><input type="text" inputMode="numeric" required value={minutes} onChange={(event) => setMinutes(event.target.value)} /></label>
        <p className="events-next-time">New time: <strong>{valid ? formatTime(nextTime.toISOString()) : 'Enter valid minutes'}</strong></p>
        <p className="events-help">Reservations expire at their deadline. Confirmed bookings remain booked, including after an accepted offer’s old expiry. No agent responses are generated.</p>
      </fieldset>
      {error && <p className="events-error" role="alert">{error}</p>}
      <div className="events-submit"><button className="events-primary" type="submit">Advance manual time</button></div>
    </form>
  );
}

export default function Events() {
  const { state, actions } = usePreview();
  const [mode, setMode] = useState<EventMode>('cancel');
  const [bookingId, setBookingId] = useState('');
  const [estimateId, setEstimateId] = useState('');
  const [containerId, setContainerId] = useState('');
  const [scenario, setScenario] = useState<ScenarioId>(state.scenarioId);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [resetVersion, setResetVersion] = useState(0);
  const resetDialog = useRef<HTMLDialogElement>(null);
  const cancelReset = useRef<HTMLButtonElement>(null);
  useEffect(() => { setScenario(state.scenarioId); }, [state.scenarioId]);
  const bookings = state.bookings.filter((booking) => booking.status === 'confirmed');
  const booking = bookings.find((item) => item.id === bookingId) ?? bookings[0];
  const estimate = state.estimates.find((item) => item.id === estimateId) ?? state.estimates[0];
  const container = state.containers.find((item) => item.id === containerId) ?? state.containers[0];
  const selectedMode = modes.find((item) => item.id === mode)!;
  const selectedScenario = scenarioOptions.find((item) => item.id === scenario)!;
  const report: Report = (result, title) => setFeedback({ ...result, title });
  const showReset = () => {
    resetDialog.current?.showModal();
    cancelReset.current?.focus();
  };
  const confirmReset = () => {
    actions.resetDemo(scenario);
    setBookingId('');
    setEstimateId('');
    setContainerId('');
    setResetVersion((value) => value + 1);
    setFeedback({ ok: true, title: 'Starting scenario restored', message: `${selectedScenario.label}: the synthetic seed and manual clock have been restored. Local chat changes and events were discarded.` });
    resetDialog.current?.close();
  };
  return (
    <div className="events-page">
      <header className="events-header">
        <div><h1>External events</h1><p>Change capacity commitments and evidence in the local UI preview. These controls do not reach a live agent.</p></div>
        <div className="events-manual-clock"><span>Manual simulation clock</span><strong>{formatTime(state.now)}</strong></div>
      </header>
      <div className="events-workbench">
        <nav className="events-modes" aria-label="External event type">
          {modes.map((item) => <button key={item.id} type="button" aria-pressed={mode === item.id} onClick={() => setMode(item.id)}><span>{item.title}</span><small>{item.description}</small></button>)}
        </nav>
        <section className="events-editor" aria-labelledby="events-editor-title">
          <header className="events-editor-header"><h2 id="events-editor-title">{selectedMode.title}</h2><span>Local preview only</span></header>
          <div className="events-editor-body" key={`${state.scenarioId}-${resetVersion}`}>
            {mode === 'cancel' && (booking ? <>
              <label className="events-field events-target"><span>Confirmed booking</span><select value={booking.id} onChange={(event) => setBookingId(event.target.value)}>{bookings.map((item) => <option key={item.id} value={item.id}>{item.shipper} · {item.volume} m³ · {item.containerId}</option>)}</select></label>
              <CancelBooking booking={booking} report={report} />
            </> : <div className="events-empty"><h3>No confirmed bookings to cancel</h3><p>All bookings in this preview are already cancelled, or this scenario has no confirmed booking. Choose Capacity recovery below and reset to try a cancellation.</p></div>)}
            {mode === 'estimate' && (estimate ? <>
              <label className="events-field events-target"><span>Fulfilment estimate</span><select value={estimate.id} onChange={(event) => setEstimateId(event.target.value)}>{state.estimates.map((item) => <option key={item.id} value={item.id}>{state.inquiries.find((inquiry) => inquiry.id === item.inquiryId)?.shipper ?? item.inquiryId} · {item.containerId} · {item.status}</option>)}</select></label>
              <EstimateForm key={JSON.stringify(estimate)} estimate={estimate} report={report} />
            </> : <div className="events-empty"><h3>No fulfilment estimate available</h3><p>Choose Collection delay below and reset to update warehouse arrival, confirmation status and fulfilment costs.</p></div>)}
            {mode === 'schedule' && (container ? <>
              <label className="events-field events-target"><span>Container</span><select value={container.id} onChange={(event) => setContainerId(event.target.value)}>{state.containers.map((item) => <option key={item.id} value={item.id}>{item.id} · {item.route}</option>)}</select></label>
              <ScheduleForm key={JSON.stringify(container)} container={container} report={report} />
            </> : <div className="events-empty"><h3>No container schedule available</h3><p>Reset a starting scenario below to restore its containers.</p></div>)}
            {mode === 'time' && <AdvanceTime report={report} />}
          </div>
          <section className={`events-result${feedback ? feedback.ok ? ' events-result-success' : ' events-result-failure' : ''}`} aria-live="polite" aria-atomic="true" aria-labelledby="events-result-title">
            <h3 id="events-result-title">Latest local result</h3>
            {feedback ? <><strong>{feedback.ok ? 'Applied locally' : 'Not applied'} · {feedback.title}</strong><p>{feedback.message}</p><p className="events-help">UI preview only. No event was sent to an agent or server.</p></> : <p>Apply an event to see its result here. No agent is connected; changing facts does not trigger new decisions or replies.</p>}
          </section>
        </section>
      </div>
      <section className="events-reset" aria-labelledby="events-reset-title">
        <div className="events-reset-description"><h2 id="events-reset-title">Starting scenario</h2><p>Reset restores synthetic data and the scenario’s manual clock. It replaces local chat changes and events.</p></div>
        <div className="events-reset-controls"><label className="events-field"><span>Scenario to restore</span><select value={scenario} onChange={(event) => setScenario(event.target.value as ScenarioId)}>{scenarioOptions.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label><button type="button" onClick={showReset}>Reset demo</button><p className="events-help">{selectedScenario.description}</p></div>
      </section>
      <dialog className="events-reset-dialog" ref={resetDialog} aria-labelledby="events-dialog-title" aria-describedby="events-dialog-description">
        <h2 id="events-dialog-title">Reset to {selectedScenario.label}?</h2>
        <p id="events-dialog-description">This will replace all local chats, drafts and event changes with the selected synthetic starting scenario, including its manual clock. It does not affect any live system.</p>
        <div className="events-dialog-actions"><button type="button" ref={cancelReset} onClick={() => resetDialog.current?.close()}>Keep current preview</button><button className="events-danger" type="button" onClick={confirmReset}>Reset demo</button></div>
      </dialog>
    </div>
  );
}
