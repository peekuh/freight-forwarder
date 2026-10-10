import { usePreview } from '../PreviewProvider';
import { capacityFor, formatTime, type Inquiry, type InquiryStatus } from '../domain';
import './Dashboard.css';

const statusLabels: Record<InquiryStatus, string> = {
  open: 'Open enquiry',
  waitlisted: 'Waitlisted',
  offered: 'Offer outstanding',
  booked: 'Booking confirmed',
  closed: 'Closed',
};
const volume = (value: number) => `${value.toLocaleString('en-US', { maximumFractionDigits: 2 })} m³`;

export default function Dashboard() {
  const { state, actions } = usePreview();
  const selected = state.inquiries.find((inquiry) => inquiry.id === state.selectedInquiryId) ?? state.inquiries[0];
  const now = new Date(state.now).getTime();
  const selectedContainer = state.containers.find((container) => container.id === selected?.containerId);
  const activeOffers = state.offers.filter((offer) => offer.status === 'active' && new Date(offer.expiresAt).getTime() > now);
  const selectedOffers = activeOffers.filter((offer) => offer.inquiryId === selected?.id);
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
  const hasLocalChange = activities.some((activity) => activity.source === 'local');
  const lastOffer = selected ? state.offers.filter((offer) => offer.inquiryId === selected.id).at(-1) : undefined;
  let conclusion = selected?.summary ?? '';
  if (selected && confirmedBookings.length > 0) {
    conclusion = `${volume(confirmedBookings.reduce((total, booking) => total + booking.volume, 0))} confirmed. This capacity remains booked when an offer deadline passes.`;
  } else if (selectedOffers.length > 0) {
    conclusion = `${volume(selectedOffers.reduce((total, offer) => total + offer.volume, 0))} reserved until the outstanding offer expires. It is not a confirmed booking.`;
  } else if (selected && selectedBookings.some((booking) => booking.status === 'cancelled')) {
    conclusion = 'The booking has been cancelled locally. Its volume no longer counts as booked capacity.';
  } else if (lastOffer?.status === 'expired' || (lastOffer?.status === 'active' && new Date(lastOffer.expiresAt).getTime() <= now)) {
    conclusion = 'The offer deadline has passed. Its reservation has been released; no new offer has been generated.';
  } else if (selected?.volume === null) {
    conclusion = 'Request saved locally. Volume is unknown: the agent is not connected to read or assess the message.';
  } else if (selected?.status === 'waitlisted' && selectedContainer && selected.volume !== null) {
    const available = capacityFor(state, selectedContainer.id).available;
    conclusion = available >= selected.volume
      ? `${selectedContainer.id} now has ${volume(available)} available, enough for this ${volume(selected.volume)} enquiry. The existing waitlist remains unchanged: agent re-evaluation is not connected, and no new offer has been generated.`
      : `${selectedContainer.id} has ${volume(available)} available, less than the requested ${volume(selected.volume)}. The enquiry remains waitlisted with no active reservation.`;
  } else if (selectedEstimates.length > 0) {
    const estimateFacts = selectedEstimates.map((estimate) => {
      const status = estimate.status === 'provisional'
        ? 'provisional, awaiting confirmation'
        : estimate.status === 'confirmed' ? 'confirmed' : 'unavailable';
      return `${estimate.containerId} fulfilment estimate: ${status}`;
    }).join('; ');
    conclusion = `${estimateFacts}. These are current preview facts. Agent re-evaluation is not connected; no route recommendation or new offer is generated.`;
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
          <span>Synthetic starting data · local changes</span>
        </div>
        <div className="dashboard-containers">
          {state.containers.map((container) => {
            const capacity = capacityFor(state, container.id);
            const reservations = activeOffers.filter((offer) => offer.containerId === container.id);
            const width = (value: number) => `${capacity.total > 0 ? (value / capacity.total) * 100 : 0}%`;
            return (
              <article className="dashboard-container" key={container.id} aria-labelledby={`dashboard-container-${container.id}`}>
                <div className="dashboard-container-heading">
                  <div><h3 id={`dashboard-container-${container.id}`}>{container.id} <span>{container.route}</span></h3></div>
                  <span className="dashboard-container-status">{container.status === 'open' ? 'Open for loading' : container.status === 'closed' ? 'Loading closed' : 'Departed'}</span>
                </div>
                <dl className="dashboard-schedule">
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
                  {reservations.length ? reservations.map((offer) => (
                    <p key={offer.id}><strong>{offer.shipper}</strong> holds {volume(offer.volume)} · expires <time dateTime={offer.expiresAt}>{formatTime(offer.expiresAt)}</time></p>
                  )) : <p>No active reservations.</p>}
                </div>
              </article>
            );
          })}
          {!state.containers.length && <p className="dashboard-empty">No containers in this preview.</p>}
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
                  <tr key={inquiry.id} className={selected?.id === inquiry.id ? 'dashboard-row-selected' : ''} onClick={() => actions.selectInquiry(inquiry.id)}>
                    <th scope="row"><button type="button" className="dashboard-shipper-select" aria-pressed={selected?.id === inquiry.id} aria-controls="dashboard-activity" onClick={(event) => { event.stopPropagation(); actions.selectInquiry(inquiry.id); }}>{inquiry.shipper}</button></th>
                    <td data-label="Volume">{inquiry.volume === null ? <span className="dashboard-unknown">Unknown</span> : volume(inquiry.volume)}</td>
                    <td data-label="State"><span className={`dashboard-inquiry-status dashboard-status-${inquiry.status}`}>{statusLabels[inquiry.status]}</span></td>
                    <td data-label="Container">{inquiry.containerId ?? 'Unassigned'}</td>
                    <td data-label="Latest update" className="dashboard-latest">{latest ? <><time dateTime={latest.at}>{formatTime(latest.at)}</time><span>{latest.source === 'local' ? 'Local preview' : 'Sample history'}</span></> : latestMessage ? <><time dateTime={latestMessage.at}>{formatTime(latestMessage.at)}</time><span>{latestMessage.sample ? 'Sample message' : 'Local message'}</span></> : 'No activity yet'}</td>
                  </tr>
                );
              })}</tbody>
            </table>
          ) : <div className="dashboard-empty"><h3>No enquiries yet</h3><p>Create a chat and send a request to see it here. Its volume stays unknown until an agent is connected.</p><button type="button" onClick={() => actions.navigate('chats')}>Go to chats</button></div>}
        </section>

        <section className="dashboard-activity" id="dashboard-activity" aria-labelledby="dashboard-activity-title">
          <div className="dashboard-section-heading"><h2 id="dashboard-activity-title">Evidence & activity</h2></div>
          {selected ? (
            <>
              <div className="dashboard-selected-heading"><h3>{selected.shipper}</h3><button type="button" onClick={() => { actions.selectChat(selected.chatId); actions.navigate('chats'); }}>Open chat <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><path d="M4 10h12m-5-5 5 5-5 5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg></button></div>
              <div className="dashboard-conclusion"><span>Current facts</span><p>{conclusion}</p>{selectedContainer && <p className="dashboard-current-capacity">{selectedContainer.id}: {volume(capacityFor(state, selectedContainer.id).available)} available now.</p>}</div>
              {selectedOffers.map((offer) => <p className="dashboard-offer-fact" key={offer.id}>Reservation expires <time dateTime={offer.expiresAt}>{formatTime(offer.expiresAt)}</time>.</p>)}
              {selectedEstimates.length > 0 && <div className="dashboard-estimates"><h4>Fulfilment evidence</h4>{selectedEstimates.map((estimate) => {
                const container = state.containers.find((item) => item.id === estimate.containerId);
                const pastCutoff = container && new Date(estimate.warehouseArrivalAt).getTime() > new Date(container.cutoffAt).getTime();
                return <div className="dashboard-estimate" key={estimate.id}><strong>{estimate.containerId} · {estimate.status}</strong><p>Warehouse arrival: {formatTime(estimate.warehouseArrivalAt)}</p><p>Confirmation due: {formatTime(estimate.confirmByAt)}</p>{pastCutoff && <p className="dashboard-evidence-warning">Arrival is after the current warehouse cutoff.</p>}</div>;
              })}</div>}
              {hasLocalChange && <p className="dashboard-local-notice">Local facts changed. Agent re-evaluation is not connected; no new decision or offer is generated.</p>}
              {activities.length > 0 ? <ol className="dashboard-timeline">{activities.map((activity) => <li key={activity.id}><div className="dashboard-activity-meta"><span className={activity.source === 'local' ? 'dashboard-source-local' : 'dashboard-source-sample'}>{activity.source === 'local' ? 'Local preview' : 'Sample history'}</span><span>{activity.kind}</span></div><h4>{activity.title}</h4><p>{activity.detail}</p><time dateTime={activity.at}>{formatTime(activity.at)}</time>{activity.inquiryId !== selected.id && <span className="dashboard-global-event">{activity.containerId ? `${activity.containerId} shared-container event` : 'Container / preview event'}</span>}</li>)}</ol> : <div className="dashboard-empty dashboard-empty-activity"><h4>No recorded activity</h4><p>No evidence or decisions have been recorded for this enquiry. Locally sent text does not trigger an agent response.</p></div>}
            </>
          ) : <div className="dashboard-empty"><p>Select an enquiry to inspect its current facts and recorded activity.</p></div>}
        </section>
      </div>
    </div>
  );
}
