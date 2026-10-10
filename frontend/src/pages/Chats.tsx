import { useEffect, useRef, useState } from 'react';
import { usePreview } from '../PreviewProvider';
import { formatMoney, formatTime, type Chat, type Offer, type PreviewState } from '../domain';
import './Chats.css';

function offerState(offer: Offer, state: PreviewState) {
  const booking = state.bookings.find((item) => item.offerId === offer.id);
  if (booking?.status === 'confirmed') {
    return { label: 'Booked', tone: 'booked', detail: `Sample booking ${booking.id} is confirmed. This is booked capacity, not a temporary reservation.` };
  }
  if (booking?.status === 'cancelled') {
    return { label: 'Booking cancelled', tone: 'inactive', detail: `Booking ${booking.id} was cancelled in this preview. The original offer terms below are historical.` };
  }
  if (offer.status === 'accepted') {
    return { label: 'Accepted sample offer', tone: 'booked', detail: 'This offer was accepted in the supplied sample history. Its reservation deadline no longer applies.' };
  }
  if (offer.status === 'declined') {
    return { label: 'Offer declined', tone: 'inactive', detail: 'This historical offer holds no capacity.' };
  }
  if (offer.status === 'expired' || Date.parse(offer.expiresAt) <= Date.parse(state.now)) {
    return { label: 'Offer expired', tone: 'inactive', detail: 'The reservation deadline has passed on the preview clock. This historical offer holds no capacity.' };
  }
  return { label: 'Capacity reserved', tone: 'reserved', detail: 'An illustrative temporary hold, not a booking. The preview clock controls its expiry.' };
}

function chatState(chat: Chat, state: PreviewState) {
  const inquiry = state.inquiries.find((item) => item.id === chat.inquiryId);
  const booking = state.bookings.find((item) => item.inquiryId === chat.inquiryId && chat.inquiryId !== null);
  if (booking?.status === 'confirmed') return 'Booked · sample';
  if (booking?.status === 'cancelled') return 'Booking cancelled';
  const offer = state.offers.filter((item) => item.chatId === chat.id).at(-1);
  if (offer) return offerState(offer, state).label;
  if (chat.messages.some((message) => !message.sample)) return 'Saved locally · agent not connected';
  if (inquiry?.status === 'waitlisted') return 'Waitlisted · no space held';
  if (inquiry?.status === 'closed') return 'Enquiry closed';
  if (inquiry?.status === 'booked') return 'Booked · sample';
  if (chat.messages.length === 0) return 'New chat · no enquiry yet';
  return 'Open enquiry · no space held';
}

function OfferMessage({ offer, state }: { offer: Offer; state: PreviewState }) {
  const status = offerState(offer, state);
  return (
    <section className={`chats-offer chats-offer--${status.tone}`} aria-label={`Sample offer ${offer.id}`}>
      <div className="chats-offer-heading">
        <h3>Offer {offer.id}</h3>
        <span className={`chats-state chats-state--${status.tone}`}>{status.label}</span>
      </div>
      <dl className="chats-offer-facts">
        <div><dt>Total price</dt><dd>{formatMoney(offer.priceMinor)}</dd></div>
        <div><dt>Shipment volume</dt><dd>{offer.volume} m³</dd></div>
        <div><dt>Departure</dt><dd>{formatTime(offer.departureAt)}</dd></div>
        <div><dt>Destination warehouse arrival</dt><dd>{formatTime(offer.arrivalAt)}</dd></div>
        <div className="chats-offer-expiry"><dt>Original acceptance deadline</dt><dd>{formatTime(offer.expiresAt)}</dd></div>
      </dl>
      <p className="chats-offer-state-note">{status.detail}</p>
      <p><strong>Service:</strong> collection, consolidation and transport to the destination warehouse. Arrival is estimated warehouse delivery, not port arrival.</p>
      <p><strong>Not included:</strong> customs, duties, insurance or last-mile delivery.</p>
      <p className="chats-offer-instruction">Sample instruction: reply “Accept {offer.id}” before the deadline. Typing acceptance here only saves a local message; it does not confirm a booking.</p>
    </section>
  );
}

export default function Chats() {
  const { state, actions } = usePreview();
  const selected = state.chats.find((chat) => chat.id === state.selectedChatId) ?? null;
  const transcriptRef = useRef<HTMLDivElement>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const [showConversations, setShowConversations] = useState(false);
  const [savedNotice, setSavedNotice] = useState<{ chatId: string; message: string } | null>(null);
  const messageCount = selected?.messages.length ?? 0;

  useEffect(() => {
    const transcript = transcriptRef.current;
    if (transcript) transcript.scrollTop = transcript.scrollHeight;
  }, [selected?.id, messageCount]);

  const send = () => {
    if (!selected || !selected.draft.trim()) return;
    actions.sendMessage(selected.id);
    setSavedNotice({ chatId: selected.id, message: 'Message saved locally. No agent response or booking was created.' });
    composerRef.current?.focus();
  };

  const select = (id: string) => {
    actions.selectChat(id);
    setShowConversations(false);
    setSavedNotice(null);
  };

  const create = () => {
    actions.createChat();
    setShowConversations(false);
    setSavedNotice(null);
  };

  return (
    <section className="chats-page" aria-labelledby="chats-page-title">
      <header className="chats-page-header">
        <div>
          <h1 id="chats-page-title">Shipper chats</h1>
          <p>Independent conversations. Offers reserve space; bookings confirm it.</p>
        </div>
        <button type="button" className="chats-primary" onClick={create}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
          New chat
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
          <p className="chats-sidebar-note">Sample history is synthetic. New messages stay in this local preview.</p>
        </aside>

        {selected ? (
          <section className="chats-conversation" aria-labelledby="chats-selected-title">
            <header className="chats-conversation-header">
              <div>
                <h2 id="chats-selected-title">{selected.shipper}</h2>
                <p>{chatState(selected, state)}</p>
              </div>
              <span className="chats-disconnected">Agent not connected</span>
            </header>
            <div ref={transcriptRef} className="chats-transcript" role="log" aria-label={`Messages with ${selected.shipper}`} aria-live="off" tabIndex={0}>
              {selected.messages.length === 0 ? (
                <div className="chats-empty-thread">
                  <h3>A new conversation</h3>
                  <p>Paste this shipper’s request below, including any shipment details or deadlines. You can open other chats while this one stays available.</p>
                  <p>Messages are saved locally. The agent is not connected, so requests are not interpreted and no offers are generated.</p>
                </div>
              ) : (
                <ol className="chats-messages">
                  {selected.messages.map((message) => {
                    const offer = message.offerId ? state.offers.find((item) => item.id === message.offerId && item.chatId === selected.id) : undefined;
                    return (
                      <li key={message.id} className={`chats-message chats-message--${message.sender}`}>
                        <div className="chats-message-meta">
                          <strong>{message.sender === 'shipper' ? selected.shipper : 'Forwarder'}</strong>
                          <span>{message.sample ? 'Sample content' : 'Saved locally'}</span>
                          <time dateTime={message.at}>{formatTime(message.at)}</time>
                        </div>
                        <div className="chats-message-body">
                          <p className="chats-message-text">{message.text}</p>
                          {offer && <OfferMessage offer={offer} state={state} />}
                        </div>
                      </li>
                    );
                  })}
                </ol>
              )}
            </div>
            <form className="chats-composer" onSubmit={(event) => { event.preventDefault(); send(); }}>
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
                    send();
                  }
                }}
                rows={3}
                placeholder="Paste a shipment request, amendment or reply…"
                aria-describedby="chats-composer-help"
              />
              <div className="chats-composer-footer">
                <p id="chats-composer-help">Enter adds a line. Ctrl / ⌘ + Enter sends locally.</p>
                <button type="submit" className="chats-primary" disabled={!selected.draft.trim()}>Send locally
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m5 12 14 0M13 6l6 6-6 6" /></svg>
                </button>
              </div>
              <p className="chats-save-notice" role="status">{savedNotice?.chatId === selected.id ? savedNotice.message : 'UI preview · synthetic data · agent not connected. Sending does not reserve or book capacity.'}</p>
            </form>
          </section>
        ) : (
          <div className="chats-no-selection">
            <h2>Choose a conversation</h2>
            <p>Select a shipper from the list, or start a new chat and paste their request.</p>
            <button type="button" className="chats-primary" onClick={create}>New chat</button>
          </div>
        )}
      </div>
    </section>
  );
}
