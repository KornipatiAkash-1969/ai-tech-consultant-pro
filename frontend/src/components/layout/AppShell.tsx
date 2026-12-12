'use client';

import React, { useEffect, useState } from 'react';
import {
  Activity,
  BookOpen,
  FileSpreadsheet,
  Inbox,
  LayoutDashboard,
  Menu,
  RefreshCw,
  Sparkles,
  X,
} from 'lucide-react';
import { fetchAllServiceHealth, ServiceHealth } from '@/lib/api';
import { Badge, cn } from '@/components/design-system/ui';

export type RouteKey = '/' | '/knowledge' | '/inbox' | '/scope' | '/evals';

export const NAV_ITEMS: Array<{
  href: RouteKey;
  label: string;
  icon: typeof LayoutDashboard;
  subtitle: string;
}> = [
  { href: '/', label: 'Overview', icon: LayoutDashboard, subtitle: 'Unified Command Center' },
  { href: '/knowledge', label: 'Knowledge Brain', icon: BookOpen, subtitle: 'Task 1 · Multimodal RAG' },
  { href: '/inbox', label: 'Inbox Agent', icon: Inbox, subtitle: 'Task 2 · TypeScript Queue' },
  { href: '/scope', label: 'Meeting to Scope', icon: FileSpreadsheet, subtitle: 'Task 3 · SOW & Diff' },
  { href: '/evals', label: 'Evaluations', icon: Activity, subtitle: 'Quality, Cost & Latency' },
];

export function AppShell({
  route,
  onNavigate,
  children,
}: {
  route: RouteKey;
  onNavigate: (next: RouteKey) => void;
  children: React.ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [health, setHealth] = useState<ServiceHealth | null>(null);
  const [checking, setChecking] = useState(false);

  const refreshHealth = async () => {
    setChecking(true);
    const res = await fetchAllServiceHealth();
    setHealth(res);
    setChecking(false);
  };

  useEffect(() => {
    refreshHealth();
    const timer = setInterval(refreshHealth, 30000);
    return () => clearInterval(timer);
  }, []);

  const currentNav = NAV_ITEMS.find((n) => n.href === route) || NAV_ITEMS[0];
  const task1Mode = health?.task1.data?.mode;
  const modeLabel =
    task1Mode === 'anthropic'
      ? 'Claude Live API'
      : task1Mode === 'gemini_fallback'
      ? 'Gemini Live Fallback'
      : 'Local Fallback Mode';

  const handleNav = (href: RouteKey) => {
    onNavigate(href);
    setMobileOpen(false);
  };

  const SidebarContent = (
    <div className="flex h-full flex-col justify-between bg-white border-r border-slate-200 px-4 py-5">
      <div>
        <div className="flex items-center justify-between px-2 pb-6">
          <button
            type="button"
            className="flex items-center gap-2.5 text-left cursor-pointer"
            onClick={() => handleNav('/')}
          >
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
              <Sparkles className="h-4.5 w-4.5" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-900">AI Tech Consultant</div>
              <div className="text-[11px] font-medium text-slate-500">Business Labs Capstone</div>
            </div>
          </button>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 lg:hidden cursor-pointer"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = route === item.href;
            return (
              <button
                key={item.href}
                type="button"
                onClick={() => handleNav(item.href)}
                className={cn(
                  'w-full flex items-center gap-3 rounded-xl border px-3 py-2.5 text-left transition-colors cursor-pointer bg-white',
                  active
                    ? 'border-indigo-200 text-indigo-700 shadow-xs'
                    : 'border-transparent text-slate-600 hover:border-slate-200 hover:text-slate-900'
                )}
              >
                <Icon className={cn('h-4.5 w-4.5 shrink-0', active ? 'text-indigo-600' : 'text-slate-400')} />
                <div className="min-w-0">
                  <div className="text-sm font-medium leading-tight">{item.label}</div>
                  <div className="truncate text-[11px] text-slate-400">{item.subtitle}</div>
                </div>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-3.5">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Service Mesh
          </span>
          <button
            type="button"
            onClick={refreshHealth}
            className="rounded p-1 text-slate-400 hover:bg-white hover:text-slate-700 cursor-pointer"
            title="Refresh service status"
          >
            <RefreshCw className={cn('h-3.5 w-3.5', checking && 'animate-spin')} />
          </button>
        </div>
        <div className="space-y-1.5 text-xs">
          {[
            { label: 'Task 1 · Knowledge (8001)', ok: health?.task1.ok },
            { label: 'Task 2 · Inbox TS (8002)', ok: health?.task2.ok },
            { label: 'Task 3 · Scope (8003)', ok: health?.task3.ok },
          ].map((svc) => (
            <div key={svc.label} className="flex items-center justify-between">
              <span className="truncate text-slate-600">{svc.label}</span>
              <span
                className={cn(
                  'h-2 w-2 rounded-full shrink-0',
                  svc.ok === undefined ? 'bg-slate-300' : svc.ok ? 'bg-emerald-500' : 'bg-rose-500'
                )}
              />
            </div>
          ))}
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen w-full bg-white text-slate-900">
      <aside className="hidden lg:block lg:w-64 lg:shrink-0 sticky top-0 h-screen">
        {SidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/40" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 w-72 max-w-[85vw] h-full">{SidebarContent}</div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur-sm sm:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 lg:hidden cursor-pointer"
              aria-label="Open navigation menu"
            >
              <Menu className="h-4.5 w-4.5" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-base font-semibold text-slate-900 sm:text-lg">
                {currentNav.label}
              </h1>
              <p className="hidden truncate text-xs text-slate-500 sm:block">
                {currentNav.subtitle}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2 shrink-0">
            <Badge tone={task1Mode === 'anthropic' || task1Mode === 'gemini_fallback' ? 'indigo' : 'amber'}>
              {modeLabel}
            </Badge>
            <Badge tone={health?.task1.ok && health?.task2.ok && health?.task3.ok ? 'emerald' : 'rose'}>
              {health?.task1.ok && health?.task2.ok && health?.task3.ok ? 'All 3 APIs Online' : 'Check Services'}
            </Badge>
          </div>
        </header>

        <main className="flex-1 px-4 py-5 sm:px-6 lg:px-8 max-w-[1480px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
