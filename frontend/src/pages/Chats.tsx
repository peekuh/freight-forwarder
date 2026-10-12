import { useEffect, useRef, useState } from 'react';
import { useFreight } from '../FreightProvider';
import { agentLabel, formatMoney, formatTime, laneLabel, sourceLabel, type Chat, type FreightState, type Quote, type Reservation } from '../domain';
import './Chats.css';

function chatState(chat: Chat, state: FreightState) {
  const inquiry = state.inquiries.find(item => item.id === chat.inquiryId);
  if (!inquiry) return 'New chat · no enquiry yet';
  if (inquiry.status === 'booked') return 'Booking confirmed';
  if (inquiry.status === 'reserved') return 'Capacity reserved · awaiting acceptance';
  if (inquiry.status === 'quoted') return 'Quoted · no space held';
  if (inquiry.status === 'waitlisted') return 'Waitlisted · no space held';
  if (inquiry.status === 'closed') return 'Enquiry closed';
  return 'Open enquiry · no space held';
}

function QuoteMessage({ quote }: { quote: Quote }) {
  return (
    <section className="chats-offer chats-offer--inactive" aria-label={`Quote ${quote.id}`}>
      <div className="chats-offer-heading"><h3>Quote {quote.id}</h3><span className="chats-state chats-state--inactive">{quote.status === 'sent' ? 'Price quote · no hold' : quote.status}</span></div>
      <dl className="chats-offer-facts">
        <div><dt>Total price</dt><dd>{formatMoney(quote.priceMinor)}</dd></div>
        <div><dt>Shipment volume</dt><dd>{quote.volume} m³ · {quote.containerId}</dd></div>
        <div><dt>Lane</dt><dd>{laneLabel(quote)}</dd></div>
        <div><dt>Departure</dt><dd>{formatTime(quote.departureAt)}</dd></div>
        <div><dt>Destination warehouse arrival</dt><dd>{formatTime(quote.arrivalAt)}</dd></div>
        <div className="chats-offer-expiry"><dt>Price valid until</dt><dd>{formatTime(quote.validUntil)}</dd></div>
      </dl>
      <p className="chats-offer-state-note">A quote alone does not hold space or confirm a booking. Space remains subject to availability.</p>
      <p><strong>Service:</strong> collection and consolidation at {quote.origin.trim() || 'an unknown origin'}, with transport to {quote.destination.trim() || 'an unknown destination'} warehouse. Arrival is estimated warehouse delivery, not port arrival.</p>
      <p><strong>Not included:</strong> customs, duties, insurance or last-mile delivery.</p>
    </section>
  );
}

function ReservationMessage({ reservation, state }: { reservation: Reservation; state: FreightState }) {
  const booking = state.bookings.find(item => item.reservationId === reservation.id);
  const active = reservation.status === 'active';
  const label = booking?.status === 'confirmed' ? 'Booking confirmed' : booking?.status === 'cancelled' ? 'Booking cancelled' : active ? 'Capacity reserved' : `Reservation ${reservation.status}`;
  return <section className={`chats-offer chats-offer--${active ? 'reserved' : booking?.status === 'confirmed' ? 'booked' : 'inactive'}`} aria-label={`Reservation ${reservation.id}`}>
    <div className="chats-offer-heading"><h3>Reservation {reservation.id}</h3><span className={`chats-state chats-state--${active ? 'reserved' : 'inactive'}`}>{label}</span></div>
    <p>{reservation.volume} m³ on {reservation.containerId} · quote {reservation.quoteId}</p>
    <p>Hold deadline: <time dateTime={reservation.expiresAt}>{formatTime(reservation.expiresAt)}</time></p>
    <p className="chats-offer-instruction">{active ? `Reply “Accept ${reservation.id}” before the deadline to accept the quoted terms. Only a server booking confirmation establishes a booking.` : 'Historical hold. It does not currently reserve additional capacity.'}</p>
    {booking && <p>Booking {booking.id} · {booking.status}</p>}
  </section>;
}

export default function Chats() {
  const { state, actions, pending, connection, error } = useFreight();
  const selected = state.chats.find((chat) => chat.id === state.selectedChatId) ?? null;
  const transcriptRef = useRef<HTMLDivElement>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const messageHistoryRef = useRef<{ scope: string; ids: Set<string> } | null>(null);
  const [showConversations, setShowConversations] = useState(false);
  const [savedNotice, setSavedNotice] = useState<{ chatId: string; message: string } | null>(null);
  const messageCount = selected?.messages.length ?? 0;
  const inquiry = state.inquiries.find(item => item.id === selected?.inquiryId);
  const sending = !!pending[`message:${selected?.id}`];
  const agentWorking = inquiry?.agentState === 'working'
    && state.agentStatus.configured && state.agentStatus.workerOnline
    && connection === 'connected' && !error;
  const activityLabel = sending ? 'Sending your message…' : agentWorking ? 'Forwarder is working on your enquiry' : null;
  const activityVisible = !!activityLabel;
  useEffect(() => { setSavedNotice(null); }, [state.runId]);

  useEffect(() => {
    const transcript = transcriptRef.current;
    if (transcript) transcript.scrollTop = transcript.scrollHeight;
  }, [selected?.id, messageCount, activityVisible]);

  useEffect(() => {
    const transcript = transcriptRef.current;
    const scope = `${state.runId}:${selected?.id ?? ''}`;
    const messages = selected?.messages ?? [];
    const previous = messageHistoryRef.current;
    if (transcript && previous?.scope === scope && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      const easing = getComputedStyle(transcript).getPropertyValue('--ease-out').trim();
      for (const message of messages) {
        if (message.source !== 'seed' && !previous.ids.has(message.id)) {
          transcript.querySelector(`[data-message-id="${CSS.escape(message.id)}"]`)?.animate(
            [{ opacity: 0, transform: 'translateY(6px)' }, { opacity: 1, transform: 'translateY(0)' }],
            { duration: 180, easing },
          );
        }
      }
    }
    // Reopening a chat or resetting the world must not replay its message history.
    messageHistoryRef.current = { scope, ids: new Set(messages.map(message => message.id)) };
  }, [state.runId, selected?.id, selected?.messages]);

  const send = async () => {
    if (!selected || !selected.draft.trim() || sending) return;
    const chatId = selected.id;
    const result = await actions.sendMessage(chatId);
    setSavedNotice({ chatId, message: result.message });
  };

  const select = (id: string) => {
    actions.selectChat(id);
    setShowConversations(false);
    setSavedNotice(null);
  };

  const create = async () => {
    const result = await actions.createChat();
    setShowConversations(false);
    setSavedNotice(result.ok ? null : { chatId: selected?.id ?? '', message: result.message });
  };

  return (
    <section className="chats-page" aria-labelledby="chats-page-title">
      <header className="chats-page-header">
        <div>
          <h1 id="chats-page-title">Shipper chats</h1>
          <p>Independent conversations. Quotes price the service; reservations hold space; bookings confirm it.</p>
        </div>
        <button type="button" className="chats-primary" onClick={() => { void create(); }} disabled={pending['create-chat']}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
          {pending['create-chat'] ? 'Creating…' : 'New chat'}
        </button>
      </header>

      <div className="chats-workspace">
        <aside className={`chats-sidebar${showConversations ? ' chats-sidebar--expanded' : ''}`} aria-label="Shipper conversations">
          <div className="chats-sidebar-heading">
            <h2>Conversations <span>{state.chats.length}</span></h2>
            <button type="button" className="chats-list-toggle" aria-expanded={showConversations} aria-controls="chats-conversation-list" onClick={() => setShowConversations(!showConversations)}>
              {showConversations ? 'Hide list' : 'Choose chat'}
            </button>
          </div>
          <ul id="chats-conversation-list" className="chats-conversation-list">
            {state.chats.map((chat) => {
              const latest = chat.messages.at(-1);
              const isSelected = chat.id === selected?.id;
              return (
                <li key={chat.id}>
                  <button type="button" className={`chats-thread${isSelected ? ' chats-thread--selected' : ''}`} aria-current={isSelected ? 'true' : undefined} onClick={() => select(chat.id)}>
                    <span className="chats-thread-top"><strong>{chat.shipper}</strong>{chat.draft.trim() && <span className="chats-draft-marker">Draft</span>}</span>
                    <span className="chats-thread-preview">{latest?.text ?? 'Paste a shipment request to begin.'}</span>
                    <span className="chats-thread-status">{chatState(chat, state)}</span>
                  </button>
                </li>
              );
            })}
          </ul>
          <p className="chats-sidebar-note">Each shipper has a separate conversation. Only marked seeded history predates this run.</p>
        </aside>

        {selected ? (
          <section className="chats-conversation" aria-labelledby="chats-selected-title">
            <header className="chats-conversation-header">
              <div>
                <h2 id="chats-selected-title">{selected.shipper}</h2>
                <p>{chatState(selected, state)}</p>
              </div>
              <span className="chats-disconnected" role="status">{!state.agentStatus.configured || !state.agentStatus.workerOnline ? agentLabel(state.agentStatus) : inquiry?.agentState === 'working' ? 'Agent working' : inquiry?.agentState === 'error' ? 'Enquiry agent error' : inquiry?.agentState === 'waiting' ? 'Agent waiting' : inquiry ? 'Enquiry agent idle' : agentLabel(state.agentStatus)}</span>
            </header>
            <div ref={transcriptRef} className="chats-transcript" role="log" aria-label={`Messages with ${selected.shipper}`} aria-live="off" tabIndex={0}>
              {selected.messages.length === 0 ? (
                <div className="chats-empty-thread">
                  <h3>A new conversation</h3>
                  <p>Paste this shipper’s request below, including any shipment details or deadlines. You can open other chats while this one stays available.</p>
                  <p>Messages are recorded by the server before the agent evaluates them. You can work in other chats while a response is being prepared.</p>
                </div>
              ) : (
                <ol className="chats-messages">
                  {selected.messages.map((message) => {
                    const quote = message.quoteId ? state.quotes.find(item => item.id === message.quoteId && item.chatId === selected.id) : undefined;
                    const reservation = message.reservationId ? state.reservations.find(item => item.id === message.reservationId && item.chatId === selected.id) : undefined;
                    return (
                      <li key={message.id} data-message-id={message.id} className={`chats-message chats-message--${message.sender}`}>
                        <div className="chats-message-meta">
                          <strong>{message.sender === 'shipper' ? selected.shipper : 'Forwarder'}</strong>
                          <span>{sourceLabel(message.source)}</span>
                          <time dateTime={message.at}>{formatTime(message.at)}</time>
                        </div>
                        <div className="chats-message-body">
                          <p className="chats-message-text">{message.text}</p>
                          {quote && <QuoteMessage quote={quote} />}
                          {reservation && <ReservationMessage reservation={reservation} state={state} />}
                        </div>
                      </li>
                    );
                  })}
                </ol>
              )}
              {activityLabel && (
                <div className="chats-agent-activity" role="status" aria-live="polite" aria-atomic="true">
                  <span className="chats-activity-dots" aria-hidden="true"><span /><span /><span /></span>
                  <span>{activityLabel}</span>
                </div>
              )}
            </div>
            <form className="chats-composer" onSubmit={(event) => { event.preventDefault(); void send(); }}>
              {inquiry?.agentState === 'waiting' && inquiry.waitingReason && (
                <details key={selected.id} className="chats-waiting">
                  <summary>
                    <span className="chats-waiting-label"><span className="chats-waiting-dot" aria-hidden="true" />Waiting for an update</span>
                    <span className="chats-waiting-toggle">Details
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg>
                    </span>
                  </summary>
                  <p>{inquiry.waitingReason}</p>
                </details>
              )}
              <div className="chats-composer-heading">
                <label htmlFor="chats-message-input">Message as {selected.shipper}</label>
                <span>Free text · no intake form</span>
              </div>
              <textarea
                ref={composerRef}
                id="chats-message-input"
                value={selected.draft}
                onChange={(event) => actions.setDraft(selected.id, event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    void send();
                  }
                }}
                rows={3}
                placeholder="Paste a shipment request, amendment or reply…"
                aria-describedby="chats-composer-help"
              />
              <div className="chats-composer-footer">
                <p id="chats-composer-help">Enter adds a line. Ctrl / ⌘ + Enter sends.</p>
                <button type="submit" className="chats-primary" disabled={!selected.draft.trim() || sending}>{sending ? 'Sending…' : 'Send message'}
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m5 12 14 0M13 6l6 6-6 6" /></svg>
                </button>
              </div>
              <p className="chats-save-notice" role="status">{savedNotice?.chatId === selected.id ? savedNotice.message : 'Sending records a customer message, not a reservation or booking. Watch for the agent’s response.'}</p>
            </form>
          </section>
        ) : (
          <div className="chats-no-selection">
            <h2>Choose a conversation</h2>
            <p>Select a shipper from the list, or start a new chat and paste their request.</p>
            <button type="button" className="chats-primary" disabled={pending['create-chat']} onClick={() => { void create(); }}>{pending['create-chat'] ? 'Creating…' : 'New chat'}</button>
          </div>
        )}
      </div>
    </section>
  );
}
