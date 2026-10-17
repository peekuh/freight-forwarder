export type Page = 'dashboard' | 'chats' | 'events' | 'orchestration';
export type ScenarioId = 'competition' | 'recovery' | 'booked' | 'collection-delay';
export type InquiryStatus = 'open' | 'waitlisted' | 'quoted' | 'reserved' | 'booked' | 'closed';
export type Source = 'customer' | 'agent' | 'system' | 'seed';
export interface Message { id: string; sender: 'shipper' | 'forwarder'; text: string; at: string; source: Source; quoteId?: string; reservationId?: string; bookingId?: string }
export interface Chat { id: string; shipper: string; inquiryId: string | null; messages: Message[] }
export interface Inquiry { id: string; chatId: string; shipper: string; origin: string | null; destination: string | null; volume: number | null; status: InquiryStatus; containerId: string | null; summary: string; responseDueAt?: string; agentState: 'idle' | 'working' | 'waiting' | 'error'; waitingReason?: string }
export interface Container { id: string; route: string; origin: string; destination: string; capacity: number; booked: number; reserved: number; available: number; cutoffAt: string; departureAt: string; arrivalAt: string; status: 'open' | 'closed' | 'departed' }
export interface Quote { id: string; inquiryId: string; chatId: string; shipper: string; containerId: string; origin: string; destination: string; volume: number; priceMinor: number; issuedAt: string; validUntil: string; departureAt: string; arrivalAt: string; status: 'sent' | 'superseded' | 'withdrawn' }
export interface Reservation { id: string; quoteId: string; inquiryId: string; chatId: string; shipper: string; containerId: string; volume: number; createdAt: string; expiresAt: string; status: 'active' | 'converted' | 'released' | 'expired' }
export interface Booking { id: string; inquiryId: string | null; shipper: string; containerId: string; volume: number; priceMinor: number; status: 'confirmed' | 'cancelled'; quoteId?: string; reservationId?: string }
export interface Estimate { id: string; inquiryId: string; containerId: string; status: 'provisional' | 'confirmed' | 'unavailable'; warehouseArrivalAt: string | null; confirmByAt: string | null; collectionMinor: number | null; handlingMinor: number | null; otherMinor: number | null; revision: number }
export interface Activity { id: string; inquiryId: string | null; containerId?: string; at: string; kind: 'evidence' | 'decision' | 'action'; title: string; detail: string; source: 'seed' | 'system' | 'agent' | 'operator' }
export type ObserverSignal = {
  id: string;
  at: string | null;
  observedAt: string;
} & (
  | { kind: 'event_received'; eventKind: string; inquiryId: string | null; status: 'queued' | 'running' | 'done' | 'error' }
  | { kind: 'policy_published'; changes: { inquiryId: string; containerId: string | null; action: 'wait' | 'needs_evidence' | 'cleared' }[] }
  | { kind: 'notice_sent'; inquiryId: string; instruction: string; status: 'queued' | 'running' | 'done' | 'error' }
);
export interface ObserverSnapshot {
  status: 'idle' | 'working' | 'waiting' | 'error' | 'cancelled' | 'not_started';
  waitingReason: string | null;
  restrictions: { inquiryId: string; containerId: string | null; action: 'wait' | 'needs_evidence'; reason: string }[];
  signals: ObserverSignal[];
}
export interface WorldSnapshot { runId: string; revision: number; allocationRevision: number; scenarioId: ScenarioId; now: string; agentStatus: { configured: boolean; workerOnline: boolean; model: string; lastError: string | null }; orchestration: ObserverSnapshot; chats: Chat[]; inquiries: Inquiry[]; containers: Container[]; quotes: Quote[]; reservations: Reservation[]; bookings: Booking[]; estimates: Estimate[]; activities: Activity[] }
export interface FreightState extends Omit<WorldSnapshot, 'chats'> { page: Page; chats: (Chat & { draft: string })[]; selectedChatId: string | null; selectedInquiryId: string | null }
export interface ActionResult { ok: boolean; message: string; entityId?: string; runId?: string; revision?: number; code?: string }
export const DEFAULT_HOLD_MINUTES = 5;
export const scenarioOptions: { id: ScenarioId; label: string; description: string }[] = [
  { id: 'competition', label: 'Competing enquiries', description: '24 m³ booked; 6 m³ available. Complete supported enquiries receive confirmed evidence. Timing and commercial assessment determine which can reserve.' },
  { id: 'recovery', label: 'Capacity recovery', description: '25 + 3 m³ booked. Cancel the 3 m³ commitment to trigger real re-evaluation of waiting enquiries.' },
  { id: 'booked', label: 'Booking confirmed', description: '29 m³ booked with historical quote and converted hold. Advancing time does not subtract the hold twice.' },
  { id: 'collection-delay', label: 'Collection delay', description: 'C1 has 25 m³ booked; C2 is empty. Update collection evidence to test feasible departures and delivery deadlines.' },
];
export function capacityFor(state: WorldSnapshot, containerId: string) {
  const container = state.containers.find(c => c.id === containerId);
  return { booked: container?.booked ?? 0, reserved: container?.reserved ?? 0, available: container?.available ?? 0, total: container?.capacity ?? 0 };
}
export function laneLabel(lane?: { origin: string | null; destination: string | null }) {
  return `${lane?.origin?.trim() || 'Origin unknown'} → ${lane?.destination?.trim() || 'Destination unknown'}`;
}
const dateFormatter = new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'UTC', hourCycle: 'h23' });
export function formatTime(iso: string | null) { return iso === null ? 'Unknown' : `${dateFormatter.format(new Date(iso))} UTC`; }
const moneyFormatter = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
export function formatMoney(minor: number | null) { return minor === null ? 'Unknown' : `${moneyFormatter.format(minor / 100)} USD`; }
export function sourceLabel(source: Source | Activity['source']) { return source === 'seed' ? 'Seeded history' : source === 'agent' ? 'Agent' : source === 'customer' ? 'Customer' : source === 'operator' ? 'Operator' : 'System'; }
export function agentLabel(status: WorldSnapshot['agentStatus']) { return !status.configured ? 'Model not configured' : !status.workerOnline ? 'Agent worker offline' : status.lastError ? 'Agent error' : 'Agent worker online'; }
