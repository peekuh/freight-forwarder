import { useRef } from 'react';
import { useFreight } from '../FreightProvider';
import { capacityFor, formatMoney, formatTime, laneLabel, sourceLabel, type Inquiry, type InquiryStatus } from '../domain';
import './Dashboard.css';

const statusLabels: Record<InquiryStatus, string> = {
  open: 'Open enquiry',
  waitlisted: 'Waitlisted',
  quoted: 'Quoted · no hold',
  reserved: 'Capacity reserved',
  booked: 'Booking confirmed',
  closed: 'Closed',
};
const volume = (value: number) => `${value.toLocaleString('en-US', { maximumFractionDigits: 3 })} m³`;

export default function Dashboard() {
  const { state, actions } = useFreight();
  const activityDisclosure = useRef<HTMLDetailsElement>(null);
  const selectInquiry = (id: string) => {
    actions.selectInquiry(id);
    if (activityDisclosure.current) activityDisclosure.current.open = true;
  };
  const selected = state.inquiries.find((inquiry) => inquiry.id === state.selectedInquiryId) ?? state.inquiries[0];
  const selectedContainer = state.containers.find((container) => container.id === selected?.containerId);
  const activeReservations = state.reservations.filter(reservation => reservation.status === 'active');
  const selectedReservations = activeReservations.filter(reservation => reservation.inquiryId === selected?.id);
  const selectedReservationHistory = state.reservations.filter(reservation => reservation.inquiryId === selected?.id);
  const selectedQuotes = state.quotes.filter(quote => quote.inquiryId === selected?.id);
  const selectedBookings = state.bookings.filter((booking) => booking.inquiryId === selected?.id);
  const confirmedBookings = selectedBookings.filter((booking) => booking.status === 'confirmed');
  const selectedEstimates = state.estimates.filter((estimate) => estimate.inquiryId === selected?.id);
  const inquiryActivities = (inquiry: Inquiry) => {
    const containers = new Set(state.estimates.filter((estimate) => estimate.inquiryId === inquiry.id).map((estimate) => estimate.containerId));
    if (inquiry.containerId) containers.add(inquiry.containerId);
    return state.activities.filter((activity) =>
      activity.inquiryId === inquiry.id ||
      (activity.containerId ? containers.has(activity.containerId) : activity.inquiryId === null)
    ).reverse().sort((a, b) => new Date(b.at).getTime() - new Date(a.at).getTime());
  };
  const activities = selected ? inquiryActivities(selected) : [];
  const agentStatus = selected
    ? selected.agentState === 'working' ? 'Agent working on this enquiry.'
      : selected.agentState === 'error' ? 'Enquiry agent error. See the recorded activity and model status.'
      : selected.agentState === 'waiting' ? `Agent waiting: ${selected.waitingReason ?? 'new evidence needed.'}`
      : 'Enquiry agent idle.'
    : 'Select an enquiry to inspect its current facts and recorded activity.';
  const reviewStatus = state.reviewRequired ? 'Shared allocation review is pending; existing commitments remain valid.' : '';
  let conclusion = selected?.summary ?? '';
  if (confirmedBookings.length > 0) {
    conclusion = `${volume(confirmedBookings.reduce((total, booking) => total + booking.volume, 0))} confirmed. This capacity remains booked after the original hold deadline.`;
  } else if (selectedReservations.length > 0) {
    conclusion = `${volume(selectedReservations.reduce((total, reservation) => total + reservation.volume, 0))} held under a separate reservation. Customer acceptance is still required for booking.`;
  } else if (selected && selectedBookings.some(booking => booking.status === 'cancelled')) {
    conclusion = 'The server has cancelled this booking. Its volume no longer counts as booked capacity.';
  }

  return (
    <div className="dashboard-page">
      <header className="dashboard-heading">
        <h1>Forwarding desk</h1>
        <p>See what is booked, what is held, and which evidence supports each enquiry.</p>
      </header>

      <section className="dashboard-capacity-section" aria-labelledby="dashboard-capacity-title">
        <div className="dashboard-section-heading">
          <h2 id="dashboard-capacity-title">Container capacity</h2>
          <span>Server ledger · quotes consume no space</span>
        </div>
        <div className="dashboard-containers">
          {state.containers.map((container) => {
            const capacity = capacityFor(state, container.id);
            const reservations = activeReservations.filter(reservation => reservation.containerId === container.id);
            const width = (value: number) => `${capacity.total > 0 ? (value / capacity.total) * 100 : 0}%`;
            return (
              <article className="dashboard-container" key={container.id} aria-labelledby={`dashboard-container-${container.id}`}>
                <div className="dashboard-container-heading">
                  <div><h3 id={`dashboard-container-${container.id}`}>{container.id} <span>{container.route}</span></h3></div>
                  <span className="dashboard-container-status">{container.status === 'open' ? 'Open for loading' : container.status === 'closed' ? 'Loading closed' : 'Departed'}</span>
                </div>
                <dl className="dashboard-schedule">
                  <div><dt>Lane · {container.route}</dt><dd>{laneLabel(container)}</dd></div>
                  <div><dt>Warehouse cutoff</dt><dd>{formatTime(container.cutoffAt)}</dd></div>
                  <div><dt>Departure</dt><dd>{formatTime(container.departureAt)}</dd></div>
                  <div><dt>Arrival</dt><dd>{formatTime(container.arrivalAt)}</dd></div>
                </dl>
                <div className="dashboard-capacity-total"><span>Volume allocation</span><strong>{volume(capacity.total)} total</strong></div>
                <div className="dashboard-volume-strip" role="img" aria-label={`${container.id}: ${volume(capacity.booked)} booked, ${volume(capacity.reserved)} reserved, ${volume(capacity.available)} available, out of ${volume(capacity.total)} total`}>
                  <span className="dashboard-volume-booked" style={{ width: width(capacity.booked) }} />
                  <span className="dashboard-volume-reserved" style={{ width: width(capacity.reserved) }} />
                  <span className="dashboard-volume-available" style={{ width: width(capacity.available) }} />
                </div>
                <dl className="dashboard-capacity-legend">
                  <div><dt><i className="dashboard-swatch dashboard-volume-booked" />Booked</dt><dd>{volume(capacity.booked)}</dd></div>
                  <div><dt><i className="dashboard-swatch dashboard-volume-reserved" />Reserved</dt><dd>{volume(capacity.reserved)}</dd></div>
                  <div><dt><i className="dashboard-swatch dashboard-volume-available" />Available</dt><dd>{volume(capacity.available)}</dd></div>
                </dl>
                <div className="dashboard-reservations">
                  {reservations.length ? reservations.map(reservation => (
                    <p key={reservation.id}><strong>{reservation.shipper}</strong> holds {volume(reservation.volume)} · {reservation.id} · expires <time dateTime={reservation.expiresAt}>{formatTime(reservation.expiresAt)}</time></p>
                  )) : <p>No active reservations.</p>}
                </div>
              </article>
            );
          })}
          {!state.containers.length && <p className="dashboard-empty">No containers in the server ledger.</p>}
        </div>
      </section>

      <div className="dashboard-workspace">
        <section className="dashboard-enquiries" aria-labelledby="dashboard-enquiries-title">
          <div className="dashboard-section-heading"><h2 id="dashboard-enquiries-title">Enquiries</h2><span>{state.inquiries.length} {state.inquiries.length === 1 ? 'enquiry' : 'enquiries'}</span></div>
          {state.inquiries.length ? (
            <table className="dashboard-table">
              <caption>Select a shipper to inspect evidence and activity.</caption>
              <thead><tr><th scope="col">Shipper</th><th scope="col">Volume</th><th scope="col">State</th><th scope="col">Container</th><th scope="col">Latest update</th></tr></thead>
              <tbody>{state.inquiries.map((inquiry) => {
                const latest = inquiryActivities(inquiry)[0];
                const latestMessage = state.chats.find((chat) => chat.id === inquiry.chatId)?.messages.at(-1);
                return (
                  <tr key={inquiry.id} className={selected?.id === inquiry.id ? 'dashboard-row-selected' : ''} onClick={() => selectInquiry(inquiry.id)}>
                    <th scope="row"><button type="button" className="dashboard-shipper-select" aria-pressed={selected?.id === inquiry.id} aria-controls="dashboard-activity" onClick={(event) => { event.stopPropagation(); selectInquiry(inquiry.id); }}>{inquiry.shipper}</button></th>
                    <td data-label="Volume">{inquiry.volume === null ? <span className="dashboard-unknown">Unknown</span> : volume(inquiry.volume)}</td>
                    <td data-label="State"><span className={`dashboard-inquiry-status dashboard-status-${inquiry.status}`}>{statusLabels[inquiry.status]}</span></td>
                    <td data-label="Container">{inquiry.containerId ?? 'Unassigned'}</td>
                    <td data-label="Latest update" className="dashboard-latest">{latest ? <><time dateTime={latest.at}>{formatTime(latest.at)}</time><span>{sourceLabel(latest.source)}</span></> : latestMessage ? <><time dateTime={latestMessage.at}>{formatTime(latestMessage.at)}</time><span>{sourceLabel(latestMessage.source)}</span></> : 'No activity yet'}</td>
                  </tr>
                );
              })}</tbody>
            </table>
          ) : <div className="dashboard-empty"><h3>No enquiries yet</h3><p>Create a chat and send a request. The agent will interpret the shipment details and ask about missing evidence.</p><button type="button" onClick={() => actions.navigate('chats')}>Go to chats</button></div>}
        </section>

        <details className="dashboard-activity" id="dashboard-activity" key={state.runId} ref={activityDisclosure}>
          <summary className="dashboard-activity-summary">
            <h2 className="dashboard-activity-title" id="dashboard-activity-title">Evidence & activity<svg className="dashboard-disclosure-chevron" viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><path d="m6 8 4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg></h2>
            {selected && <>
              <span className="dashboard-summary-shipper">{selected.shipper} · {statusLabels[selected.status]}</span>
              <span className="dashboard-summary-counts">{selectedQuotes.length} {selectedQuotes.length === 1 ? 'quote' : 'quotes'} · {selectedReservationHistory.length} {selectedReservationHistory.length === 1 ? 'reservation' : 'reservations'} · {selectedEstimates.length} {selectedEstimates.length === 1 ? 'estimate' : 'estimates'} · {activities.length} {activities.length === 1 ? 'activity entry' : 'activity entries'}</span>
            </>}
            <span className={`dashboard-summary-status${selected?.agentState === 'error' ? ' dashboard-summary-error' : ''}`} role="status">{agentStatus}</span>
            {reviewStatus && <span className="dashboard-summary-review">{reviewStatus}</span>}
          </summary>
          <div className="dashboard-activity-body" role="region" aria-labelledby="dashboard-activity-title" tabIndex={0} key={selected?.id}>
          {selected ? (
            <>
              <div className="dashboard-selected-heading"><h3>{selected.shipper}</h3><button type="button" onClick={() => { actions.selectChat(selected.chatId); actions.navigate('chats'); }}>Open chat <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><path d="M4 10h12m-5-5 5 5-5 5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg></button></div>
              <div className="dashboard-conclusion"><span>Current facts</span><p>{laneLabel(selected)}</p><p>{conclusion}</p>{selectedContainer && <p className="dashboard-current-capacity">{selectedContainer.id}: {volume(capacityFor(state, selectedContainer.id).available)} available now.</p>}</div>
              {selectedQuotes.map(quote => <p className="dashboard-offer-fact" key={quote.id}>Quote {quote.id} · {laneLabel(quote)} · {formatMoney(quote.priceMinor)} · {quote.status} · price valid until <time dateTime={quote.validUntil}>{formatTime(quote.validUntil)}</time>. Quote alone holds no capacity.</p>)}
              {selectedReservationHistory.map(reservation => <p className="dashboard-offer-fact" key={reservation.id}>Reservation {reservation.id} · quote {reservation.quoteId} · {reservation.status} · {reservation.status === 'active' ? 'expires' : 'original hold deadline'} <time dateTime={reservation.expiresAt}>{formatTime(reservation.expiresAt)}</time>.{reservation.status !== 'active' ? ' No additional space is held.' : ''}</p>)}
              {selectedEstimates.length > 0 && <div className="dashboard-estimates"><h4>Fulfilment evidence</h4>{selectedEstimates.map((estimate) => {
                const container = state.containers.find((item) => item.id === estimate.containerId);
                const pastCutoff = container && estimate.warehouseArrivalAt !== null && new Date(estimate.warehouseArrivalAt).getTime() > new Date(container.cutoffAt).getTime();
                return <div className="dashboard-estimate" key={estimate.id}><strong>{estimate.containerId} · {estimate.status}</strong><p>Warehouse arrival: {formatTime(estimate.warehouseArrivalAt)}</p><p>Confirmation due: {formatTime(estimate.confirmByAt)}</p>{pastCutoff && <p className="dashboard-evidence-warning">Arrival is after the current warehouse cutoff.</p>}</div>;
              })}</div>}
              <p className="dashboard-local-notice">{agentStatus}{reviewStatus ? ` ${reviewStatus}` : ''}</p>
              {activities.length > 0 ? <ol className="dashboard-timeline">{activities.map(activity => <li key={activity.id}><div className="dashboard-activity-meta"><span className={activity.source === 'seed' ? 'dashboard-source-seed' : 'dashboard-source-live'}>{sourceLabel(activity.source)}</span><span>{activity.kind}</span></div><h4>{activity.title}</h4><p>{activity.detail}</p><time dateTime={activity.at}>{formatTime(activity.at)}</time>{activity.inquiryId !== selected.id && <span className="dashboard-global-event">{activity.containerId ? `${activity.containerId} shared-container event` : 'Shared world event'}</span>}</li>)}</ol> : <div className="dashboard-empty dashboard-empty-activity"><h4>No recorded activity</h4><p>Agent progress and changed evidence will appear here when recorded by the server.</p></div>}
            </>
          ) : <div className="dashboard-empty"><p>Select an enquiry to inspect its current facts and recorded activity.</p></div>}
          </div>
        </details>
      </div>
    </div>
  );
}
