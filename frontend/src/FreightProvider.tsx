import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import type { ActionResult, Container, Estimate, FreightState, Page, ScenarioId, WorldSnapshot } from './domain';

interface FreightActions {
  navigate(page: Page): void;
  selectChat(id: string): void;
  createChat(): Promise<ActionResult>;
  setDraft(chatId: string, text: string): void;
  sendMessage(chatId: string): Promise<ActionResult>;
  selectInquiry(id: string): void;
  cancelBooking(id: string): Promise<ActionResult>;
  updateEstimate(id: string, patch: Partial<Pick<Estimate, 'status' | 'warehouseArrivalAt' | 'confirmByAt' | 'collectionMinor' | 'handlingMinor' | 'otherMinor'>>): Promise<ActionResult>;
  updateContainer(id: string, patch: Partial<Pick<Container, 'cutoffAt' | 'departureAt' | 'arrivalAt'>>): Promise<ActionResult>;
  advanceTime(minutes: number): Promise<ActionResult>;
  resetDemo(scenarioId: ScenarioId): Promise<ActionResult>;
  refresh(): Promise<void>;
}
interface DeskContext {
  state: FreightState | null;
  page: Page;
  actions: FreightActions;
  connection: 'connecting' | 'connected' | 'disconnected';
  loading: boolean;
  error: string | null;
  actionError: string | null;
  pending: Record<string, boolean>;
}
const FreightContext = createContext<DeskContext | null>(null);
const pages: Page[] = ['dashboard', 'chats', 'events', 'orchestration'];
function routePage(): Page {
  const page = window.location.hash.replace(/^#\/?/, '');
  return pages.find(candidate => candidate === page) ?? 'dashboard';
}

export function FreightProvider({ children }: { children: ReactNode }) {
  const [snapshot, setSnapshot] = useState<WorldSnapshot | null>(null);
  const snapshotRef = useRef<WorldSnapshot | null>(null);
  const [page, setPage] = useState<Page>(routePage);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const draftsRef = useRef(drafts);
  const [selectedChatId, setSelectedChatId] = useState<string | null>(null);
  const [selectedInquiryId, setSelectedInquiryId] = useState<string | null>(null);
  const [connection, setConnection] = useState<DeskContext['connection']>('connecting');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [pending, setPending] = useState<Record<string, boolean>>({});
  const pendingRef = useRef(new Set<string>());
  const flight = useRef<Promise<void> | null>(null);
  const refreshAgain = useRef(false);
  const mounted = useRef(false);

  const refresh = useCallback((): Promise<void> => {
    if (flight.current) {
      refreshAgain.current = true;
      return flight.current;
    }
    const operation = async () => {
      do {
        refreshAgain.current = false;
        try {
          const response = await fetch('/api/state', { headers: { Accept: 'application/json' }, cache: 'no-store' });
          if (!response.ok) throw new Error(`Cannot load the forwarding desk (HTTP ${response.status}). Check the backend and retry.`);
          const next = await response.json() as WorldSnapshot;
          if (!mounted.current) return;
          const previous = snapshotRef.current;
          if (!previous || previous.runId !== next.runId || next.revision >= previous.revision) {
            if (previous && previous.runId !== next.runId) {
              draftsRef.current = {};
              setDrafts({});
              setSelectedInquiryId(null);
              setSelectedChatId(null);
              setActionError(null);
            }
            snapshotRef.current = next;
            setSnapshot(next);
          }
          setError(null);
        } catch (cause) {
          if (mounted.current) setError(cause instanceof Error ? cause.message : 'Cannot reach the backend. Check its connection and retry.');
        } finally {
          if (mounted.current) setLoading(false);
        }
      } while (refreshAgain.current && mounted.current);
    };
    flight.current = operation().finally(() => { flight.current = null; });
    return flight.current;
  }, []);

  useEffect(() => {
    mounted.current = true;
    if (!window.location.hash) window.history.replaceState(null, '', '#/dashboard');
    const onRoute = () => setPage(routePage());
    window.addEventListener('hashchange', onRoute);
    void refresh();
    const events = new EventSource('/api/events/stream');
    events.onopen = () => { setConnection('connected'); void refresh(); };
    events.addEventListener('state', () => { void refresh(); });
    events.addEventListener('heartbeat', () => { void refresh(); });
    events.onerror = () => setConnection('disconnected');
    return () => {
      mounted.current = false;
      events.close();
      window.removeEventListener('hashchange', onRoute);
    };
  }, [refresh]);

  async function mutate(key: string, path: string, method = 'POST', values: Record<string, unknown> = {}): Promise<ActionResult> {
    const runId = snapshotRef.current?.runId;
    if (!runId) return { ok: false, message: 'The server state has not loaded. Retry the connection first.' };
    if (pendingRef.current.has(key)) return { ok: false, message: 'This action is already being submitted.' };
    pendingRef.current.add(key);
    setPending(Object.fromEntries([...pendingRef.current].map(item => [item, true])));
    try {
      const response = await fetch(path, { method, headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify({ ...values, runId, commandId: crypto.randomUUID() }) });
      const result = await response.json() as ActionResult;
      if (!response.ok || !result.ok) {
        const message = result.message ?? `The server rejected this action (HTTP ${response.status}).`;
        if (mounted.current) setActionError(message);
        await refresh();
        return { ...result, ok: false, message };
      }
      if (mounted.current) setActionError(null);
      await refresh();
      return result;
    } catch {
      const message = 'No server acknowledgement received. The action may have reached the server; check the refreshed state before submitting again.';
      if (mounted.current) setActionError(message);
      await refresh();
      return { ok: false, message };
    } finally {
      pendingRef.current.delete(key);
      if (mounted.current) setPending(Object.fromEntries([...pendingRef.current].map(item => [item, true])));
    }
  }

  const actions: FreightActions = {
    navigate(next) { window.location.hash = `/${next}`; setPage(next); },
    selectChat(id) {
      const chat = snapshotRef.current?.chats.find(item => item.id === id);
      if (chat) { setSelectedChatId(id); setSelectedInquiryId(chat.inquiryId); }
    },
    async createChat() {
      const result = await mutate('create-chat', '/api/chats');
      if (result.ok && result.runId === snapshotRef.current?.runId && result.entityId) {
        setSelectedChatId(result.entityId);
        setSelectedInquiryId(null);
        actions.navigate('chats');
      }
      return result;
    },
    setDraft(id, text) {
      draftsRef.current = { ...draftsRef.current, [id]: text };
      setDrafts(draftsRef.current);
    },
    async sendMessage(id) {
      const text = draftsRef.current[id]?.trim();
      const submittedDraft = draftsRef.current[id];
      if (!text) return { ok: false, message: 'Enter a message to send.' };
      const result = await mutate(`message:${id}`, `/api/chats/${encodeURIComponent(id)}/messages`, 'POST', { text });
      if (result.ok && result.runId === snapshotRef.current?.runId && draftsRef.current[id] === submittedDraft) actions.setDraft(id, '');
      return result;
    },
    selectInquiry(id) { setSelectedInquiryId(id); },
    cancelBooking(id) { return mutate(`booking:${id}`, `/api/bookings/${encodeURIComponent(id)}/cancel`); },
    updateEstimate(id, patch) { return mutate(`estimate:${id}`, `/api/estimates/${encodeURIComponent(id)}`, 'PATCH', patch); },
    updateContainer(id, patch) { return mutate(`container:${id}`, `/api/containers/${encodeURIComponent(id)}`, 'PATCH', patch); },
    advanceTime(minutes) { return mutate('clock', '/api/clock/advance', 'POST', { minutes }); },
    resetDemo(scenarioId) { return mutate('reset', '/api/reset', 'POST', { scenarioId }); },
    refresh,
  };
  const selectedChat = snapshot?.chats.find(chat => chat.id === selectedChatId) ?? snapshot?.chats[0];
  const state: FreightState | null = snapshot ? {
    ...snapshot, page, chats: snapshot.chats.map(chat => ({ ...chat, draft: drafts[chat.id] ?? '' })),
    selectedChatId: selectedChat?.id ?? null,
    selectedInquiryId: selectedInquiryId && snapshot.inquiries.some(inquiry => inquiry.id === selectedInquiryId) ? selectedInquiryId : selectedChat?.inquiryId ?? null,
  } : null;
  return <FreightContext.Provider value={{ state, page, actions, connection, loading, error, actionError, pending }}>{children}</FreightContext.Provider>;
}
export function useDesk() {
  const context = useContext(FreightContext);
  if (!context) throw new Error('useDesk must be used inside FreightProvider');
  return context;
}
export function useFreight() {
  const context = useDesk();
  if (!context.state) throw new Error('Freight pages require a loaded server snapshot');
  return { ...context, state: context.state };
}
