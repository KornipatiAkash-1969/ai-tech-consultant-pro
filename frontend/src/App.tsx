import React, { useEffect, useState } from 'react';
import { ToastProvider } from '@/components/design-system/Toast';
import { AppShell, RouteKey } from '@/components/layout/AppShell';
import OverviewPage from '@/app/page';
import KnowledgePage from '@/app/knowledge/page';
import InboxPage from '@/app/inbox/page';
import ScopePage from '@/app/scope/page';
import EvalsPage from '@/app/evals/page';

function readRouteFromHash(): RouteKey {
  if (typeof window === 'undefined') return '/';
  const raw = window.location.hash.replace(/^#/, '') || '/';
  if (raw === '/knowledge' || raw === '/inbox' || raw === '/scope' || raw === '/evals') {
    return raw;
  }
  return '/';
}

export default function App() {
  const [route, setRoute] = useState<RouteKey>(readRouteFromHash);

  useEffect(() => {
    const onHash = () => setRoute(readRouteFromHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const navigate = (next: RouteKey) => {
    window.location.hash = next === '/' ? '' : next;
    setRoute(next);
  };

  return (
    <ToastProvider>
      <AppShell route={route} onNavigate={navigate}>
        {route === '/' && <OverviewPage onNavigate={navigate} />}
        {route === '/knowledge' && <KnowledgePage />}
        {route === '/inbox' && <InboxPage />}
        {route === '/scope' && <ScopePage />}
        {route === '/evals' && <EvalsPage />}
      </AppShell>
    </ToastProvider>
  );
}
