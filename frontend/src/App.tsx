import Chats from './pages/Chats';
import Dashboard from './pages/Dashboard';
import Events from './pages/Events';
import { formatTime, scenarioOptions, type Page } from './domain';
import { usePreview } from './PreviewProvider';

const navigation: { page: Page; label: string; path: string }[] = [
  { page: 'dashboard', label: 'Dashboard', path: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z' },
  { page: 'chats', label: 'Chats', path: 'M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l-2 2V11.5A8.5 8.5 0 0 1 10.5 3H13a8 8 0 0 1 8 8.5Z M7 9h9 M7 13h6' },
  { page: 'events', label: 'Events', path: 'M4 7h16 M4 17h16 M8 4v6 M16 14v6' },
];
export default function App() {
  const { state, actions } = usePreview();
  return <div className="app-shell">
    <a className="skip-link" href="#main-content" onClick={event => { event.preventDefault(); document.getElementById('main-content')?.focus(); }}>Skip to workspace</a>
    <aside className="nav-rail">
      <div className="rail-brand"><span className="brand-mark" aria-hidden="true">J</span><div><strong>Jev</strong><span>Forwarding desk</span></div></div>
      <nav aria-label="Main navigation">
        {navigation.map(item => <a key={item.page} href={`#/${item.page}`} aria-current={state.page === item.page ? 'page' : undefined} onClick={event => { event.preventDefault(); actions.navigate(item.page); }}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={item.path} /></svg>
          {item.label}
        </a>)}
      </nav>
      <div className="rail-footer"><span className="rail-status">Agent disconnected</span><p>Local UI preview.<br />No live freight operations.</p></div>
    </aside>
    <div className="workspace">
      <header className="preview-bar">
        <div className="preview-disclosure"><span className="preview-dot" aria-hidden="true" /><strong>UI preview</strong><span>· Synthetic data · Agent not connected</span></div>
        <div className="preview-clock"><span>Manual clock</span><time dateTime={state.now}>{formatTime(state.now)}</time></div>
      </header>
      <main id="main-content" tabIndex={-1} className={`main-content main-content--${state.page}`}>
        {state.page === 'dashboard' ? <Dashboard /> : state.page === 'chats' ? <Chats /> : <Events />}
      </main>
      <footer className="workspace-footer"><span>Starting scenario: {scenarioOptions.find(s => s.id === state.scenarioId)?.label}</span><span>Changes stay in this browser · reset in Events</span></footer>
    </div>
  </div>;
}
