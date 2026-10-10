export type Page = 'dashboard' | 'chats' | 'events';
export type ScenarioId = 'competition' | 'recovery' | 'booked' | 'collection-delay';
export type InquiryStatus = 'open' | 'waitlisted' | 'offered' | 'booked' | 'closed';
export interface Message { id: string; sender: 'shipper' | 'forwarder'; text: string; at: string; sample?: boolean; offerId?: string }
export interface Chat { id: string; shipper: string; inquiryId: string | null; draft: string; messages: Message[] }
export interface Inquiry { id: string; chatId: string; shipper: string; volume: number | null; status: InquiryStatus; containerId: string | null; summary: string; responseDueAt?: string }
export interface Container { id: string; route: string; capacity: number; cutoffAt: string; departureAt: string; arrivalAt: string; status: 'open' | 'closed' | 'departed' }
export interface Offer { id: string; inquiryId: string; chatId: string; shipper: string; containerId: string; volume: number; priceMinor: number; issuedAt: string; expiresAt: string; departureAt: string; arrivalAt: string; status: 'active' | 'accepted' | 'declined' | 'expired' }
export interface Booking { id: string; inquiryId: string | null; shipper: string; containerId: string; volume: number; priceMinor: number; status: 'confirmed' | 'cancelled'; offerId?: string }
export interface Estimate { id: string; inquiryId: string; containerId: string; status: 'provisional' | 'confirmed' | 'unavailable'; warehouseArrivalAt: string; confirmByAt: string; collectionMinor: number; handlingMinor: number; otherMinor: number }
export interface Activity { id: string; inquiryId: string | null; containerId?: string; at: string; kind: 'evidence' | 'decision' | 'action'; title: string; detail: string; source: 'sample' | 'local' }
export interface PreviewState { scenarioId: ScenarioId; now: string; page: Page; chats: Chat[]; inquiries: Inquiry[]; containers: Container[]; offers: Offer[]; bookings: Booking[]; estimates: Estimate[]; activities: Activity[]; selectedChatId: string | null; selectedInquiryId: string | null }
export interface ActionResult { ok: boolean; message: string }
export const DEFAULT_HOLD_MINUTES = 5;
export const scenarioOptions: { id: ScenarioId; label: string; description: string }[] = [
  { id: 'competition', label: 'Competing enquiries', description: '24 m³ booked, 5 m³ reserved until 09:11 UTC, 1 m³ available.' },
  { id: 'recovery', label: 'Capacity recovery', description: 'Cancel a 3 m³ booking to make 5 m³ available. No automatic re-offer.' },
  { id: 'booked', label: 'Booking confirmed', description: '29 m³ booked. The accepted sample offer no longer reserves extra capacity.' },
  { id: 'collection-delay', label: 'Collection delay', description: 'Two container options and fulfilment evidence; changes do not trigger agent decisions.' },
];
export function capacityFor(state: PreviewState, containerId: string) {
  const total = state.containers.find(c => c.id === containerId)?.capacity ?? 0;
  const booked = state.bookings.filter(b => b.containerId === containerId && b.status === 'confirmed').reduce((n, b) => n + b.volume, 0);
  const reserved = state.offers.filter(o => o.containerId === containerId && o.status === 'active' && Date.parse(o.expiresAt) > Date.parse(state.now)).reduce((n, o) => n + o.volume, 0);
  return { booked, reserved, available: Math.max(0, total - booked - reserved), total };
}
const dateFormatter = new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'UTC', hourCycle: 'h23' });
export function formatTime(iso: string) { return `${dateFormatter.format(new Date(iso))} UTC`; }
const moneyFormatter = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
export function formatMoney(minor: number) { return `${moneyFormatter.format(minor / 100)} USD`; }

export function createSeed(scenarioId: ScenarioId): PreviewState {
  const now = '2026-10-12T09:06:00.000Z';
  const c1: Container = { id: 'C1', route: 'Singapore → Rotterdam', capacity: 30, cutoffAt: '2026-10-12T16:00:00.000Z', departureAt: '2026-10-13T06:00:00.000Z', arrivalAt: '2026-10-18T12:00:00.000Z', status: 'open' };
  const c2: Container = { ...c1, id: 'C2', cutoffAt: '2026-10-13T16:00:00.000Z', departureAt: '2026-10-14T06:00:00.000Z', arrivalAt: '2026-10-19T12:00:00.000Z' };
  const state: PreviewState = { scenarioId, now, page: 'dashboard', chats: [], inquiries: [], containers: [c1], offers: [], bookings: [], estimates: [], activities: [], selectedChatId: 'chat-a', selectedInquiryId: 'inq-a' };
  const addActivity = (inquiryId: string | null, kind: Activity['kind'], title: string, detail: string, at = now, containerId?: string) => state.activities.push({ id: `sample-${state.activities.length}`, inquiryId, containerId, at, kind, title, detail, source: 'sample' });
  const a: Inquiry = { id: 'inq-a', chatId: 'chat-a', shipper: 'Aster Goods', volume: 4, status: 'waitlisted', containerId: 'C1', summary: 'Waiting for sufficient uncommitted capacity; no active reservation.' };
  state.inquiries.push(a);
  state.chats.push({ id: 'chat-a', shipper: a.shipper, inquiryId: a.id, draft: '', messages: [ { id: 'sample-a-request', sender: 'shipper', text: 'Hi, we have 4 m³ of boxed homewares from Singapore to Rotterdam. Please include collection and delivery by 20 October at 18:00 UTC. Can you share an option?', at: '2026-10-12T09:02:00.000Z', sample: true } ] });
  const baseVolume = scenarioId === 'competition' ? 24 : 25;
  state.bookings.push({ id: 'booking-base', inquiryId: null, shipper: 'Meridian Trading', containerId: 'C1', volume: baseVolume, priceMinor: 300000, status: 'confirmed' });
  addActivity(null, 'evidence', 'Existing commitment', `${baseVolume} m³ confirmed for Meridian Trading on C1. Synthetic opening ledger.`, '2026-10-12T08:55:00.000Z', 'C1');
  addActivity(a.id, 'evidence', 'Enquiry received', 'Aster requests 4 m³ with latest delivery 20 Oct 2026, 18:00 UTC.', '2026-10-12T09:02:00.000Z');
  if (scenarioId === 'competition') {
    const b: Inquiry = { id: 'inq-b', chatId: 'chat-b', shipper: 'Beacon Retail', volume: 5, status: 'offered', containerId: 'C1', summary: 'Sample offer reserves 5 m³ until 09:11 UTC; awaiting customer response.', responseDueAt: '2026-10-12T09:11:00.000Z' };
    state.inquiries.push(b);
    const offer: Offer = { id: 'offer-b', inquiryId: b.id, chatId: b.chatId, shipper: b.shipper, containerId: 'C1', volume: 5, priceMinor: 75000, issuedAt: now, expiresAt: b.responseDueAt!, departureAt: c1.departureAt, arrivalAt: c1.arrivalAt, status: 'active' };
    state.offers.push(offer);
    state.chats.push({ id: b.chatId, shipper: b.shipper, inquiryId: b.id, draft: '', messages: [ { id: 'sample-b-request', sender: 'shipper', text: 'Please quote 5 m³ of retail cartons Singapore to Rotterdam, including collection.', at: '2026-10-12T09:04:00.000Z', sample: true }, { id: 'sample-b-offer', sender: 'forwarder', text: 'Sample offer: 5 m³ on C1, Singapore → Rotterdam, $750 USD total. Includes origin collection, consolidation, warehouse handling and transport to Rotterdam Consolidation Warehouse. Customs clearance, duties, insurance and last-mile delivery excluded. Departure 13 Oct 2026 at 06:00 UTC; destination warehouse arrival 18 Oct at 12:00 UTC. Reserved until 12 Oct at 09:11 UTC (five minutes). Reply in chat to accept; this sample is not connected to an agent.', at: now, sample: true, offerId: offer.id } ] });
    addActivity(b.id, 'decision', 'Sample offer issued', '5 m³ reserved for five minutes. This is supplied history, not a decision by a connected agent.', now, 'C1');
    addActivity(a.id, 'decision', 'Sample capacity decision', 'Only 1 m³ remains uncommitted. Aster’s 4 m³ enquiry is waitlisted; existing commitments are preserved.', now, 'C1');
  } else if (scenarioId === 'recovery') {
    state.bookings.push({ id: 'booking-recover', inquiryId: 'inq-c', shipper: 'Cedar Supply', containerId: 'C1', volume: 3, priceMinor: 45000, status: 'confirmed' });
    state.inquiries.push({ id: 'inq-c', chatId: 'chat-c', shipper: 'Cedar Supply', volume: 3, status: 'booked', containerId: 'C1', summary: 'Confirmed sample booking for 3 m³.' });
    state.chats.push({ id: 'chat-c', shipper: 'Cedar Supply', inquiryId: 'inq-c', draft: '', messages: [{ id: 'sample-c', sender: 'forwarder', text: 'Sample booking confirmation: 3 m³ on C1, Singapore → Rotterdam, $450 USD. Departure 13 Oct 06:00 UTC; delivery 18 Oct 12:00 UTC.', at: '2026-10-12T09:00:00.000Z', sample: true }] });
    addActivity(a.id, 'decision', 'Sample waitlist decision', '28 m³ is booked. The remaining 2 m³ cannot accommodate this 4 m³ enquiry.', now, 'C1');
  } else if (scenarioId === 'booked') {
    a.status = 'booked'; a.summary = 'Confirmed sample booking for 4 m³. Accepted offers do not also reserve capacity.';
    const offer: Offer = { id: 'offer-a', inquiryId: a.id, chatId: a.chatId, shipper: a.shipper, containerId: 'C1', volume: 4, priceMinor: 50000, issuedAt: '2026-10-12T09:00:00.000Z', expiresAt: '2026-10-12T09:05:00.000Z', departureAt: c1.departureAt, arrivalAt: c1.arrivalAt, status: 'accepted' };
    state.offers.push(offer);
    state.bookings.push({ id: 'booking-a', inquiryId: a.id, shipper: a.shipper, containerId: 'C1', volume: 4, priceMinor: 50000, status: 'confirmed', offerId: offer.id });
    state.chats[0].messages = [ { id: 'sample-a-booked-offer', sender: 'forwarder', text: 'Sample offer: 4 m³ Singapore → Rotterdam on C1 for $500 USD. Includes collection, consolidation, warehouse handling and transport to Rotterdam Consolidation Warehouse; excludes customs clearance, duties, insurance and last-mile delivery. Departure 13 Oct 06:00 UTC; destination warehouse arrival 18 Oct 12:00 UTC. Five-minute hold until 12 Oct 09:05 UTC.', at: offer.issuedAt, sample: true, offerId: offer.id }, { id: 'sample-a-accepted', sender: 'shipper', text: 'Yes, please book the 4 m³ option for $500.', at: '2026-10-12T09:03:00.000Z', sample: true }, { id: 'sample-a-confirmed', sender: 'forwarder', text: 'Sample confirmation: 4 m³ is booked on C1. This historical confirmation is supplied synthetic content.', at: '2026-10-12T09:04:00.000Z', sample: true } ];
    addActivity(a.id, 'decision', 'Sample booking confirmed', 'Accepted before expiry: 4 m³ moved from reservation to confirmed booking. Total booked is 29 m³.', '2026-10-12T09:04:00.000Z', 'C1');
  } else {
    state.containers.push(c2); a.status = 'open'; a.summary = 'Collection evidence pending confirmation. Both route options are visible; no agent decision is connected.';
    state.estimates.push({ id: 'estimate-c1', inquiryId: a.id, containerId: 'C1', status: 'provisional', warehouseArrivalAt: '2026-10-12T14:00:00.000Z', confirmByAt: '2026-10-12T12:00:00.000Z', collectionMinor: 9000, handlingMinor: 3000, otherMinor: 1500 }, { id: 'estimate-c2', inquiryId: a.id, containerId: 'C2', status: 'confirmed', warehouseArrivalAt: '2026-10-13T13:00:00.000Z', confirmByAt: '2026-10-12T11:00:00.000Z', collectionMinor: 10000, handlingMinor: 3000, otherMinor: 1500 });
    addActivity(a.id, 'evidence', 'Collection estimates supplied', 'C1 warehouse arrival 12 Oct 14:00 UTC is provisional; C2 arrival 13 Oct 13:00 UTC is confirmed. Both currently precede their cutoffs.');
  }
  return state;
}
