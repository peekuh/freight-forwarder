import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { useFreight } from '../FreightProvider';
import { formatMoney, formatTime, laneLabel, scenarioOptions } from '../domain';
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

function utcInput(iso: string | null) {
  return iso === null ? '' : new Date(iso).toISOString().slice(0, 16);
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
  const { state, actions, pending } = useFreight();
  const container = state.containers.find((item) => item.id === booking.containerId);
  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    report(await actions.cancelBooking(booking.id), `Booking cancellation · ${booking.shipper}`);
  };
  return (
    <form className="events-form" onSubmit={handleSubmit}>
      <h3>Current commitment</h3>
      <Facts items={[
        ['Shipper', booking.shipper],
        ['Container', `${booking.containerId} · ${laneLabel(container)}`],
        ['Status', 'Confirmed booking'],
        ['Booked volume', `${booking.volume} m³`],
        ['Agreed price', formatMoney(booking.priceMinor)],
      ]} />
      <div className="events-impact">
        <h3>After cancellation</h3>
        <p>This booking will be marked cancelled on the server and its {booking.volume} m³ released atomically.</p>
        <p>The new capacity evidence triggers agent re-evaluation. A quote does not itself reserve the released space.</p>
      </div>
      <div className="events-submit">
        <button className="events-danger" type="submit" disabled={pending[`booking:${booking.id}`]}>{pending[`booking:${booking.id}`] ? 'Cancelling…' : 'Cancel confirmed booking'}</button>
      </div>
    </form>
  );
}

function EstimateForm({ estimate, report }: { estimate: Estimate; report: Report }) {
  const { state, actions, pending } = useFreight();
  const [status, setStatus] = useState<Estimate['status']>(estimate.status);
  const [arrival, setArrival] = useState(utcInput(estimate.warehouseArrivalAt));
  const [confirmBy, setConfirmBy] = useState(utcInput(estimate.confirmByAt));
  const [collection, setCollection] = useState(estimate.collectionMinor === null ? '' : (estimate.collectionMinor / 100).toFixed(2));
  const [handling, setHandling] = useState(estimate.handlingMinor === null ? '' : (estimate.handlingMinor / 100).toFixed(2));
  const [other, setOther] = useState(estimate.otherMinor === null ? '' : (estimate.otherMinor / 100).toFixed(2));
  const [error, setError] = useState('');
  const container = state.containers.find((item) => item.id === estimate.containerId);
  const warehouseArrivalAt = parseUtc(arrival);
  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const confirmByAt = parseUtc(confirmBy);
    if ((!warehouseArrivalAt && (arrival !== '' || estimate.warehouseArrivalAt !== null)) || (!confirmByAt && (confirmBy !== '' || estimate.confirmByAt !== null))) {
      setError('Enter valid UTC dates. An unknown time may remain blank; a known time cannot be cleared.');
      return;
    }
    const collectionMinor = parseUsd(collection);
    const handlingMinor = parseUsd(handling);
    const otherMinor = parseUsd(other);
    if ((collectionMinor === null && (collection.trim() !== '' || estimate.collectionMinor !== null)) || (handlingMinor === null && (handling.trim() !== '' || estimate.handlingMinor !== null)) || (otherMinor === null && (other.trim() !== '' || estimate.otherMinor !== null))) {
      setError('Enter non-negative USD amounts with no more than two decimal places. Unknown costs may remain blank, but known costs cannot be cleared.');
      return;
    }
    setError('');
    report(await actions.updateEstimate(estimate.id, {
      status,
      ...(warehouseArrivalAt !== null ? { warehouseArrivalAt } : {}),
      ...(confirmByAt !== null ? { confirmByAt } : {}),
      ...(collectionMinor !== null ? { collectionMinor } : {}),
      ...(handlingMinor !== null ? { handlingMinor } : {}),
      ...(otherMinor !== null ? { otherMinor } : {}),
    }), 'Fulfilment estimate updated');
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
            <input type="datetime-local" step="60" required={estimate.warehouseArrivalAt !== null} value={arrival} onChange={(event) => setArrival(event.target.value)} />
          </label>
          <label className="events-field">
            <span>Confirm by (UTC)</span>
            <input type="datetime-local" step="60" required={estimate.confirmByAt !== null} value={confirmBy} onChange={(event) => setConfirmBy(event.target.value)} />
          </label>
        </div>
        <p className="events-help">Enter UTC times, not your device’s local timezone. Blank unknown fields stay unknown; they are not treated as midnight or zero cost.</p>
        {warehouseArrivalAt && container && warehouseArrivalAt > container.cutoffAt && (
          <p className="events-warning">The proposed warehouse arrival is after this container’s cutoff. The server records the new evidence; the agent must re-evaluate feasibility without silently changing existing commitments.</p>
        )}
        <div className="events-money-fields">
          <label className="events-field"><span>Collection (USD)</span><input type="text" inputMode="decimal" required={estimate.collectionMinor !== null} placeholder={estimate.collectionMinor === null ? 'Unknown' : undefined} value={collection} onChange={(event) => setCollection(event.target.value)} /></label>
          <label className="events-field"><span>Handling (USD)</span><input type="text" inputMode="decimal" required={estimate.handlingMinor !== null} placeholder={estimate.handlingMinor === null ? 'Unknown' : undefined} value={handling} onChange={(event) => setHandling(event.target.value)} /></label>
          <label className="events-field"><span>Other costs (USD)</span><input type="text" inputMode="decimal" required={estimate.otherMinor !== null} placeholder={estimate.otherMinor === null ? 'Unknown' : undefined} value={other} onChange={(event) => setOther(event.target.value)} /></label>
        </div>
      </fieldset>
      {error && <p className="events-error" role="alert">{error}</p>}
      <div className="events-submit"><button className="events-primary" type="submit" disabled={pending[`estimate:${estimate.id}`]}>{pending[`estimate:${estimate.id}`] ? 'Updating…' : 'Apply estimate update'}</button></div>
    </form>
  );
}

function ScheduleForm({ container, report }: { container: Container; report: Report }) {
  const { actions, pending } = useFreight();
  const [cutoff, setCutoff] = useState(utcInput(container.cutoffAt));
  const [departure, setDeparture] = useState(utcInput(container.departureAt));
  const [arrival, setArrival] = useState(utcInput(container.arrivalAt));
  const [error, setError] = useState('');
  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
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
    report(await actions.updateContainer(container.id, { cutoffAt, departureAt, arrivalAt }), `Schedule updated · ${container.id}`);
  };
  return (
    <form className="events-form" onSubmit={handleSubmit} noValidate>
      <h3>Current schedule</h3>
      <Facts items={[
        ['Route', `${laneLabel(container)} · ${container.route}`],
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
        <p className="events-help">Enter UTC times. Issued quote terms remain a record of what was originally promised.</p>
      </fieldset>
      {error && <p className="events-error" role="alert">{error}</p>}
      <div className="events-submit"><button className="events-primary" type="submit" disabled={pending[`container:${container.id}`]}>{pending[`container:${container.id}`] ? 'Updating…' : 'Apply schedule update'}</button></div>
    </form>
  );
}

function AdvanceTime({ report }: { report: Report }) {
  const { state, actions, pending } = useFreight();
  const [minutes, setMinutes] = useState('5');
  const [error, setError] = useState('');
  const activeReservations = state.reservations.filter(reservation => reservation.status === 'active');
  const numericMinutes = Number(minutes);
  const nextTime = new Date(new Date(state.now).getTime() + numericMinutes * 60_000);
  const valid = /^\d+$/.test(minutes.trim()) && Number.isSafeInteger(numericMinutes) && numericMinutes > 0 && Number.isFinite(nextTime.getTime());
  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!valid) {
      setError('Enter a positive whole number of minutes that keeps the clock within a valid date range.');
      return;
    }
    setError('');
    report(await actions.advanceTime(numericMinutes), `Manual clock advanced · ${numericMinutes} minutes`);
  };
  return (
    <form className="events-form" onSubmit={handleSubmit} noValidate>
      <h3>Current simulation time</h3>
      <p className="events-clock-reading">{formatTime(state.now)}</p>
      <div className="events-reservations">
        <h3>Outstanding reservations</h3>
        {activeReservations.length ? <ul>{activeReservations.map(reservation => <li key={reservation.id}><strong>{reservation.shipper} · {reservation.volume} m³</strong><span>{reservation.id} · expires {formatTime(reservation.expiresAt)}</span></li>)}</ul> : <p>No active reservations in the server ledger.</p>}
      </div>
      <fieldset className="events-fields">
        <legend>Move the clock forward</legend>
        <label className="events-field events-minutes"><span>Advance by (minutes)</span><input type="text" inputMode="numeric" required value={minutes} onChange={(event) => setMinutes(event.target.value)} /></label>
        <p className="events-next-time">New time: <strong>{valid ? formatTime(nextTime.toISOString()) : 'Enter valid minutes'}</strong></p>
        <p className="events-help">Only this action changes business time. Default holds last five simulation minutes (or less when confirmation evidence requires it). The server processes expiry; confirmed bookings remain booked. Earlier customer receipts are resolved before releasing their hold.</p>
      </fieldset>
      {error && <p className="events-error" role="alert">{error}</p>}
      <div className="events-submit"><button className="events-primary" type="submit" disabled={pending.clock}>{pending.clock ? 'Advancing…' : 'Advance manual time'}</button></div>
    </form>
  );
}

export default function Events() {
  const { state, actions, pending } = useFreight();
  const [mode, setMode] = useState<EventMode>('cancel');
  const [bookingId, setBookingId] = useState('');
  const [estimateId, setEstimateId] = useState('');
  const [containerId, setContainerId] = useState('');
  const [scenario, setScenario] = useState<ScenarioId>(state.scenarioId);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const resetDialog = useRef<HTMLDialogElement>(null);
  const cancelReset = useRef<HTMLButtonElement>(null);
  useEffect(() => { setScenario(state.scenarioId); }, [state.scenarioId]);
  useEffect(() => {
    setFeedback(null);
    setBookingId('');
    setEstimateId('');
    setContainerId('');
  }, [state.runId]);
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
  const confirmReset = async () => {
    const result = await actions.resetDemo(scenario);
    report(result, result.ok ? 'Starting scenario restored' : 'Reset not acknowledged');
    if (result.ok) {
      setBookingId('');
      setEstimateId('');
      setContainerId('');
      resetDialog.current?.close();
    }
  };
  return (
    <div className="events-page">
      <header className="events-header">
        <div><h1>External events</h1><p>Update the server ledger and evidence. The agent reacts to recorded changes; existing commitments remain protected.</p></div>
        <div className="events-manual-clock"><span>Manual simulation clock</span><strong>{formatTime(state.now)}</strong></div>
      </header>
      <div className="events-workbench">
        <nav className="events-modes" aria-label="External event type">
          {modes.map((item) => <button key={item.id} type="button" aria-pressed={mode === item.id} onClick={() => setMode(item.id)}><span>{item.title}</span><small>{item.description}</small></button>)}
        </nav>
        <section className="events-editor" aria-labelledby="events-editor-title">
          <header className="events-editor-header"><h2 id="events-editor-title">{selectedMode.title}</h2><span>Server action</span></header>
          <div className="events-editor-body" key={state.runId}>
            {mode === 'cancel' && (booking ? <>
              <label className="events-field events-target"><span>Confirmed booking</span><select value={booking.id} onChange={(event) => setBookingId(event.target.value)}>{bookings.map((item) => <option key={item.id} value={item.id}>{item.shipper} · {item.volume} m³ · {item.containerId}</option>)}</select></label>
              <CancelBooking booking={booking} report={report} />
            </> : <div className="events-empty"><h3>No confirmed bookings to cancel</h3><p>All bookings are cancelled, or this fixture has no confirmed booking. Select Capacity recovery below and reset to try a cancellation.</p></div>)}
            {mode === 'estimate' && (estimate ? <>
              <label className="events-field events-target"><span>Fulfilment estimate</span><select value={estimate.id} onChange={(event) => setEstimateId(event.target.value)}>{state.estimates.map((item) => <option key={item.id} value={item.id}>{state.inquiries.find((inquiry) => inquiry.id === item.inquiryId)?.shipper ?? item.inquiryId} · {item.containerId} · {item.status}</option>)}</select></label>
              <EstimateForm key={JSON.stringify(estimate)} estimate={estimate} report={report} />
            </> : <div className="events-empty"><h3>No fulfilment estimate available</h3><p>Send an enquiry in Chats. The agent fetches provider evidence; the resulting estimates become available here.</p></div>)}
            {mode === 'schedule' && (container ? <>
              <label className="events-field events-target"><span>Container</span><select value={container.id} onChange={(event) => setContainerId(event.target.value)}>{state.containers.map((item) => <option key={item.id} value={item.id}>{item.id} · {laneLabel(item)} · {item.route}</option>)}</select></label>
              <ScheduleForm key={JSON.stringify(container)} container={container} report={report} />
            </> : <div className="events-empty"><h3>No container schedule available</h3><p>Reset a starting scenario below to restore its containers.</p></div>)}
            {mode === 'time' && <AdvanceTime report={report} />}
          </div>
          <section className={`events-result${feedback ? feedback.ok ? ' events-result-success' : ' events-result-failure' : ''}`} aria-live="polite" aria-atomic="true" aria-labelledby="events-result-title">
            <h3 id="events-result-title">Latest server result</h3>
            {feedback ? <><strong>{feedback.ok ? 'Server acknowledged' : 'Not acknowledged'} · {feedback.title}</strong><p>{feedback.message}</p><p className="events-help">The dashboard reflects refreshed server state. Agent processing continues asynchronously.</p></> : <p>Apply an event to see the server acknowledgement here. Changes are evaluated asynchronously by the agent worker.</p>}
          </section>
        </section>
      </div>
      <section className="events-reset" aria-labelledby="events-reset-title">
        <div className="events-reset-description"><h2 id="events-reset-title">Starting scenario</h2><p>Reset restores the selected seed ledger and server clock. It replaces this run’s chats, drafts and changes, without scripting future agent decisions.</p></div>
        <div className="events-reset-controls"><label className="events-field"><span>Scenario to restore</span><select value={scenario} onChange={(event) => setScenario(event.target.value as ScenarioId)}>{scenarioOptions.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label><button type="button" disabled={pending.reset} onClick={showReset}>Reset demo</button><p className="events-help">{selectedScenario.description}</p></div>
      </section>
      <dialog className="events-reset-dialog" ref={resetDialog} aria-labelledby="events-dialog-title" aria-describedby="events-dialog-description">
        <h2 id="events-dialog-title">Reset to {selectedScenario.label}?</h2>
        <p id="events-dialog-description">This replaces the shared server run, including all chats, drafts, ledger changes and simulation time, with the selected seeded fixture. Other connected browsers will see the reset too.</p>
        <div className="events-dialog-actions"><button type="button" ref={cancelReset} disabled={pending.reset} onClick={() => resetDialog.current?.close()}>Keep current run</button><button className="events-danger" type="button" disabled={pending.reset} onClick={() => { void confirmReset(); }}>{pending.reset ? 'Resetting…' : 'Reset demo'}</button></div>
        {feedback && !feedback.ok && <p className="events-error" role="alert">{feedback.message}</p>}
      </dialog>
    </div>
  );
}
