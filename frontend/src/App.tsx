import Chats from './pages/Chats';
import Dashboard from './pages/Dashboard';
import Events from './pages/Events';
import Orchestration from './pages/Orchestration';
import { agentLabel, formatTime, scenarioOptions, type Page } from './domain';
import { useDesk } from './FreightProvider';

const navigation: { page: Page; label: string; path: string }[] = [
  { page: 'dashboard', label: 'Dashboard', path: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z' },
  { page: 'chats', label: 'Chats', path: 'M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l-2 2V11.5A8.5 8.5 0 0 1 10.5 3H13a8 8 0 0 1 8 8.5Z M7 9h9 M7 13h6' },
  { page: 'events', label: 'Events', path: 'M4 7h16 M4 17h16 M8 4v6 M16 14v6' },
  { page: 'orchestration', label: 'Live agents', path: 'M4 12h6 M14 6h6 M14 18h6 M10 12l4-6 M10 12l4 6 M2 9h4v6H2z M18 3h4v6h-4z M18 15h4v6h-4z' },
];
export default function App() {
  const { state, page, actions, connection, loading, error, actionError } = useDesk();
  const workerStatus = state ? agentLabel(state.agentStatus) : 'Agent status unavailable';
  return <div className="app-shell">
    <a className="skip-link" href="#main-content" onClick={event => { event.preventDefault(); document.getElementById('main-content')?.focus(); }}>Skip to workspace</a>
    <aside className="nav-rail">
      <div className="rail-brand"><span className="brand-mark" aria-hidden="true">F</span><div><strong>Forwarding</strong><span>Freight desk</span></div></div>
      <nav aria-label="Main navigation">
        {navigation.map(item => <a key={item.page} href={`#/${item.page}`} aria-current={page === item.page ? 'page' : undefined} onClick={event => { event.preventDefault(); actions.navigate(item.page); }}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={item.path} /></svg>
          {item.label}
        </a>)}
      </nav>
      <div className="rail-footer"><span className="rail-status">{workerStatus}</span><p>{state?.agentStatus.model ?? 'Loading model configuration'}<br />Manual-clock demo operations.</p></div>
    </aside>
    <div className="workspace">
      <header className="desk-bar">
        <div className="desk-disclosure"><span className="desk-dot" aria-hidden="true" /><strong>{loading ? 'Loading desk' : connection === 'connected' && !error ? 'Live desk' : connection === 'connecting' && !error ? 'Connecting live updates' : 'Connection interrupted'}</strong><span>· {workerStatus} · Seeded demo fixtures</span></div>
        <div className="desk-clock"><span>Manual server clock</span>{state ? <time dateTime={state.now}>{formatTime(state.now)}</time> : <span>Waiting for server</span>}</div>
      </header>
      <main id="main-content" tabIndex={-1} className={`main-content main-content--${page}`}>
        {(error || connection === 'disconnected') && <section className="connection-notice" role="alert"><p>{error ?? 'Live updates are disconnected. Updates reconnect automatically.'}{state ? ' Showing the last fetched server snapshot; it may be stale.' : ''}</p><button type="button" onClick={() => { void actions.refresh(); }}>Refresh server state</button></section>}
        {actionError && <p className="connection-notice" role="alert">Latest action: {actionError}</p>}
        {state?.agentStatus.lastError && <p className="connection-notice" role="alert">Agent error: {state.agentStatus.lastError}</p>}
        {state ? page === 'dashboard' ? <Dashboard /> : page === 'chats' ? <Chats /> : page === 'orchestration' ? <Orchestration /> : <Events /> : <section className="connection-notice" role="status"><h1>Forwarding desk</h1><p>{loading ? 'Loading the server ledger and agent status…' : 'Server state is unavailable. Start the backend and refresh to connect. No local freight data is substituted.'}</p>{!loading && <button type="button" onClick={() => { void actions.refresh(); }}>Retry connection</button>}</section>}
      </main>
      <footer className="workspace-footer"><span>Starting scenario: {state ? scenarioOptions.find(s => s.id === state.scenarioId)?.label : 'Waiting for server'}</span><span>Server ledger · reset in Events</span></footer>
    </div>
  </div>;
}
