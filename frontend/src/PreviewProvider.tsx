import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { createSeed, formatMoney, formatTime, scenarioOptions, type ActionResult, type Activity, type Container, type Estimate, type Page, type PreviewState, type ScenarioId } from './domain';

interface PreviewActions {
  navigate(page: Page): void;
  selectChat(id: string): void;
  createChat(): void;
  setDraft(chatId: string, text: string): void;
  sendMessage(chatId: string): void;
  selectInquiry(id: string): void;
  cancelBooking(id: string): ActionResult;
  updateEstimate(id: string, patch: Partial<Pick<Estimate, 'status' | 'warehouseArrivalAt' | 'confirmByAt' | 'collectionMinor' | 'handlingMinor' | 'otherMinor'>>): ActionResult;
  updateContainer(id: string, patch: Partial<Pick<Container, 'cutoffAt' | 'departureAt' | 'arrivalAt'>>): ActionResult;
  advanceTime(minutes: number): ActionResult;
  resetDemo(scenarioId: ScenarioId): void;
}
const PreviewContext = createContext<{ state: PreviewState; actions: PreviewActions } | null>(null);
const STORAGE_KEY = 'jev-ui-preview-v2';
const pages: Page[] = ['dashboard', 'chats', 'events'];
function routePage(): Page { const page = window.location.hash.replace(/^#\/?/, ''); return pages.includes(page as Page) ? page as Page : 'dashboard'; }
function initialState(): PreviewState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const saved = JSON.parse(raw) as PreviewState;
      if (scenarioOptions.some(s => s.id === saved.scenarioId) && Number.isFinite(Date.parse(saved.now)) && ['chats', 'inquiries', 'containers', 'offers', 'bookings', 'estimates', 'activities'].every(key => Array.isArray(saved[key as keyof PreviewState]))) {
        return { ...saved, page: routePage() };
      }
    }
  } catch { /* Storage may be disabled; the preview remains in memory. */ }
  return { ...createSeed('competition'), page: routePage() };
}
function newId(prefix: string) { return `${prefix}-${crypto.randomUUID()}`; }
function activity(state: PreviewState, inquiryId: string | null, title: string, detail: string, kind: Activity['kind'] = 'action', containerId?: string): Activity {
  return { id: newId('local'), inquiryId, containerId, at: state.now, kind, title, detail, source: 'local' };
}
function validDate(value: string) { return Number.isFinite(Date.parse(value)); }
function result(ok: boolean, message: string): ActionResult { return { ok, message }; }

export function PreviewProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<PreviewState>(initialState);
  const current = useRef(state);
  function commit(next: PreviewState) { current.current = next; setState(next); }
  useEffect(() => {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); } catch { /* Local storage is optional, never server persistence. */ }
  }, [state]);
  useEffect(() => {
    if (!window.location.hash) window.history.replaceState(null, '', '#/dashboard');
    const onRoute = () => commit({ ...current.current, page: routePage() });
    window.addEventListener('hashchange', onRoute);
    return () => window.removeEventListener('hashchange', onRoute);
  }, []);
  function navigate(page: Page) {
    if (routePage() !== page) window.location.hash = `/${page}`;
    commit({ ...current.current, page });
  }
  const actions: PreviewActions = {
    navigate,
    selectChat(id) {
      const s = current.current; const chat = s.chats.find(c => c.id === id);
      if (chat) commit({ ...s, selectedChatId: id, selectedInquiryId: chat.inquiryId });
    },
    createChat() {
      const s = current.current; const id = newId('chat');
      commit({ ...s, selectedChatId: id, selectedInquiryId: null, chats: [...s.chats, { id, shipper: `New shipper ${s.chats.filter(c => c.shipper.startsWith('New shipper')).length + 1}`, inquiryId: null, draft: '', messages: [] }] });
      navigate('chats');
    },
    setDraft(chatId, text) { const s = current.current; commit({ ...s, chats: s.chats.map(c => c.id === chatId ? { ...c, draft: text } : c) }); },
    sendMessage(chatId) {
      const s = current.current; const chat = s.chats.find(c => c.id === chatId); const text = chat?.draft.trim();
      if (!chat || !text) return;
      const inquiryId = chat.inquiryId ?? newId('inquiry');
      const inquiries = chat.inquiryId ? s.inquiries : [...s.inquiries, { id: inquiryId, chatId, shipper: chat.shipper, volume: null, status: 'open' as const, containerId: null, summary: 'Local message saved. Volume and intent are not extracted; agent not connected.' }];
      commit({ ...s, inquiries, selectedInquiryId: inquiryId, chats: s.chats.map(c => c.id === chatId ? { ...c, inquiryId, draft: '', messages: [...c.messages, { id: newId('message'), sender: 'shipper', text, at: s.now }] } : c), activities: [...s.activities, activity(s, inquiryId, 'Message saved locally', 'Shipper text was saved in this browser only. No parsing, agent reply, quote or booking was performed.')] });
    },
    selectInquiry(id) { const s = current.current; if (s.inquiries.some(i => i.id === id)) commit({ ...s, selectedInquiryId: id }); },
    cancelBooking(id) {
      const s = current.current; const booking = s.bookings.find(b => b.id === id);
      if (!booking || booking.status !== 'confirmed') return result(false, 'Select a confirmed booking to cancel.');
      const stillBooked = s.bookings.some(b => b.id !== id && b.inquiryId === booking.inquiryId && b.status === 'confirmed');
      commit({ ...s, bookings: s.bookings.map(b => b.id === id ? { ...b, status: 'cancelled' } : b), inquiries: s.inquiries.map(i => i.id === booking.inquiryId && !stillBooked ? { ...i, status: 'closed', summary: 'Booking cancelled locally. Capacity released; no agent re-evaluation is connected.' } : i), activities: [...s.activities, activity(s, booking.inquiryId, 'Booking cancelled locally', `${booking.shipper}: ${booking.volume} m³ released on ${booking.containerId}. Other bookings are unchanged. No new offer was generated.`, 'action', booking.containerId)] });
      return result(true, `${booking.volume} m³ released on ${booking.containerId}. Local preview only; agent re-evaluation is not connected.`);
    },
    updateEstimate(id, patch) {
      const s = current.current; const estimate = s.estimates.find(e => e.id === id);
      if (!estimate) return result(false, 'Select an available fulfilment estimate.');
      const next = { ...estimate, ...patch };
      if (!validDate(next.warehouseArrivalAt) || !validDate(next.confirmByAt)) return result(false, 'Enter valid UTC dates for warehouse arrival and confirmation.');
      if (![next.collectionMinor, next.handlingMinor, next.otherMinor].every(n => Number.isSafeInteger(n) && n >= 0)) return result(false, 'Costs must be non-negative whole cents.');
      if (!['provisional', 'confirmed', 'unavailable'].includes(next.status)) return result(false, 'Select a valid estimate status.');
      next.warehouseArrivalAt = new Date(next.warehouseArrivalAt).toISOString(); next.confirmByAt = new Date(next.confirmByAt).toISOString();
      const container = s.containers.find(c => c.id === next.containerId);
      const missesCutoff = container && Date.parse(next.warehouseArrivalAt) > Date.parse(container.cutoffAt);
      const changes: string[] = [];
      if (estimate.status !== next.status) changes.push(`Status: ${estimate.status} → ${next.status}`);
      if (estimate.warehouseArrivalAt !== next.warehouseArrivalAt) changes.push(`Warehouse arrival: ${formatTime(estimate.warehouseArrivalAt)} → ${formatTime(next.warehouseArrivalAt)}`);
      if (estimate.confirmByAt !== next.confirmByAt) changes.push(`Confirm by: ${formatTime(estimate.confirmByAt)} → ${formatTime(next.confirmByAt)}`);
      if (estimate.collectionMinor !== next.collectionMinor) changes.push(`Collection: ${formatMoney(estimate.collectionMinor)} → ${formatMoney(next.collectionMinor)}`);
      if (estimate.handlingMinor !== next.handlingMinor) changes.push(`Handling: ${formatMoney(estimate.handlingMinor)} → ${formatMoney(next.handlingMinor)}`);
      if (estimate.otherMinor !== next.otherMinor) changes.push(`Other costs: ${formatMoney(estimate.otherMinor)} → ${formatMoney(next.otherMinor)}`);
      commit({ ...s, estimates: s.estimates.map(e => e.id === id ? next : e), activities: [...s.activities, activity(s, next.inquiryId, 'Fulfilment evidence updated locally', `${next.containerId}. ${changes.length ? changes.join('; ') : 'Values unchanged'}.${missesCutoff ? ' Warehouse arrival is after cutoff.' : ''} No agent decision or container switch was made.`, 'evidence', next.containerId)] });
      return result(true, `Estimate updated locally.${missesCutoff ? ' Warehouse arrival is after cutoff.' : ''} No agent decision or automatic rerouting was made.`);
    },
    updateContainer(id, patch) {
      const s = current.current; const container = s.containers.find(c => c.id === id);
      if (!container) return result(false, 'Select an available container.');
      const next = { ...container, ...patch };
      if (![next.cutoffAt, next.departureAt, next.arrivalAt].every(validDate)) return result(false, 'Enter valid UTC schedule dates.');
      if (Date.parse(next.cutoffAt) > Date.parse(next.departureAt) || Date.parse(next.departureAt) > Date.parse(next.arrivalAt)) return result(false, 'Cutoff must be at or before departure, and departure at or before arrival.');
      next.cutoffAt = new Date(next.cutoffAt).toISOString(); next.departureAt = new Date(next.departureAt).toISOString(); next.arrivalAt = new Date(next.arrivalAt).toISOString();
      const changes: string[] = [];
      if (container.cutoffAt !== next.cutoffAt) changes.push(`Cutoff: ${formatTime(container.cutoffAt)} → ${formatTime(next.cutoffAt)}`);
      if (container.departureAt !== next.departureAt) changes.push(`Departure: ${formatTime(container.departureAt)} → ${formatTime(next.departureAt)}`);
      if (container.arrivalAt !== next.arrivalAt) changes.push(`Warehouse arrival: ${formatTime(container.arrivalAt)} → ${formatTime(next.arrivalAt)}`);
      const entry = activity(s, null, 'Container schedule updated locally', `${id}. ${changes.length ? changes.join('; ') : 'Values unchanged'}. Issued offer promises and bookings are unchanged; no agent re-evaluation.`, 'evidence', id);
      commit({ ...s, containers: s.containers.map(c => c.id === id ? next : c), activities: [...s.activities, entry] });
      return result(true, `${id} schedule updated locally. Historical offer promises and bookings remain unchanged; agent not connected.`);
    },
    advanceTime(minutes) {
      const s = current.current;
      const time = Date.parse(s.now) + minutes * 60000;
      if (!Number.isSafeInteger(minutes) || minutes <= 0 || !Number.isFinite(time) || time > 8640000000000000) return result(false, 'Enter a positive whole number of minutes within the supported date range.');
      const now = new Date(time).toISOString();
      const expiring = s.offers.filter(o => o.status === 'active' && Date.parse(o.expiresAt) <= time);
      const next: PreviewState = { ...s, now, offers: s.offers.map(o => expiring.some(e => e.id === o.id) ? { ...o, status: 'expired' } : o), inquiries: s.inquiries.map(i => expiring.some(o => o.inquiryId === i.id) && i.status === 'offered' ? { ...i, status: 'open', responseDueAt: undefined, summary: 'Sample hold expired on the manual clock. Capacity released; agent re-evaluation is not connected.' } : i), activities: [...s.activities] };
      next.activities.push(activity(next, null, 'Manual clock advanced', `Advanced ${minutes} minutes. Confirmed bookings remain committed; no agent responses generated.`));
      for (const offer of expiring) next.activities.push(activity(next, offer.inquiryId, 'Reservation expired locally', `${offer.shipper}: ${offer.volume} m³ released on ${offer.containerId} at the five-minute deadline. No new offer was generated.`, 'action', offer.containerId));
      commit(next);
      return result(true, `Manual clock advanced ${minutes} minutes. ${expiring.length} reservation${expiring.length === 1 ? '' : 's'} expired. Confirmed bookings unchanged.`);
    },
    resetDemo(scenarioId) {
      if (!scenarioOptions.some(s => s.id === scenarioId)) return;
      const page = current.current.page; commit({ ...createSeed(scenarioId), page });
    },
  };
  return <PreviewContext.Provider value={{ state, actions }}>{children}</PreviewContext.Provider>;
}
export function usePreview() { const context = useContext(PreviewContext); if (!context) throw new Error('usePreview must be used inside PreviewProvider'); return context; }
