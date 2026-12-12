'use client';

import React, { useEffect, useState } from 'react';
import {
  Activity,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  FileSpreadsheet,
  Inbox,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Skeleton,
} from '@/components/design-system/ui';
import type { RouteKey } from '@/components/layout/AppShell';
import { apiFetch, fetchAllServiceHealth, ServiceHealth, TASK1_URL } from '@/lib/api';

interface AuditLog {
  id: string;
  request_id: string;
  question: string;
  status: string;
  mode: string;
  model: string;
  top_score: number;
  latency_ms: number;
  created_at: string;
}

export default function OverviewPage({ onNavigate }: { onNavigate?: (next: RouteKey) => void }) {
  const [health, setHealth] = useState<ServiceHealth | null>(null);
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [evalData, setEvalData] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);

  const loadAll = async () => {
    setLoading(true);
    const [h, ev] = await Promise.all([
      fetchAllServiceHealth(),
      fetch('/api/evals').then((r) => r.json()).catch(() => null),
    ]);
    setHealth(h);
    setEvalData(ev);
    if (h.task1.ok) {
      try {
        const res = await apiFetch<{ logs: AuditLog[] }>(`${TASK1_URL}/audit/logs?limit=8`);
        setLogs(res.logs);
      } catch {
        setLogs([]);
      }
    }
    setLoading(false);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const k1 = health?.task1.data;
  const k2 = health?.task2.data;
  const k3 = health?.task3.data;

  const t1Summary = (evalData as { task1?: { summary?: { models?: Record<string, { quality_pct?: number }> } } })?.task1?.summary?.models;
  const firstModelQuality = t1Summary ? Object.values(t1Summary)[0]?.quality_pct : undefined;

  return (
    <div className="space-y-6">
      {/* Top hero banner */}
      <div className="flex flex-col gap-4 rounded-2xl border border-slate-200 bg-white p-5 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="indigo">Shared Knowledge Architecture</Badge>
            <Badge tone="slate">Brilliant Directories Corpus</Badge>
          </div>
          <h2 className="text-lg font-bold text-slate-900 sm:text-xl">
            One Knowledge Brain API powering Support Inbox &amp; Project Scoping
          </h2>
          <p className="text-xs text-slate-500 sm:text-sm">
            Tasks 2 (TypeScript) and 3 (Python) query Task 1 over HTTP without duplicating RAG or ingestion logic.
          </p>
        </div>
        <Button variant="secondary" onClick={loadAll} loading={loading} className="shrink-0">
          <RefreshCw className="h-4 w-4" />
          Refresh Status
        </Button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardContent className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Knowledge Brain (Task 1)</span>
              <BookOpen className="h-4 w-4 text-indigo-600" />
            </div>
            {loading ? (
              <Skeleton className="h-7 w-24" />
            ) : (
              <div className="text-2xl font-bold text-slate-900">
                {String(k1?.active_articles ?? '—')} <span className="text-xs font-normal text-slate-500">articles</span>
              </div>
            )}
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>{String(k1?.indexed_images ?? 0)} screenshots indexed</span>
              <Badge tone={health?.task1.ok ? 'emerald' : 'rose'}>
                {health?.task1.ok ? 'Online' : 'Offline'}
              </Badge>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Inbox Agent (Task 2 · TS)</span>
              <Inbox className="h-4 w-4 text-indigo-600" />
            </div>
            {loading ? (
              <Skeleton className="h-7 w-24" />
            ) : (
              <div className="text-2xl font-bold text-slate-900">
                {String(k2?.total_emails ?? '—')} <span className="text-xs font-normal text-slate-500">emails</span>
              </div>
            )}
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>{String(k2?.emails_sent_simulated ?? 0)} sent · {String(k2?.drafts_generated ?? 0)} drafted</span>
              <Badge tone={health?.task2.ok ? 'emerald' : 'rose'}>
                {health?.task2.ok ? 'Online' : 'Offline'}
              </Badge>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Meeting to Scope (Task 3)</span>
              <FileSpreadsheet className="h-4 w-4 text-indigo-600" />
            </div>
            {loading ? (
              <Skeleton className="h-7 w-24" />
            ) : (
              <div className="text-2xl font-bold text-slate-900">
                {String(k3?.projects ?? '—')} <span className="text-xs font-normal text-slate-500">projects</span>
              </div>
            )}
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>{String(k3?.transcripts ?? 0)} transcripts · {String(k3?.generated_versions ?? 0)} versions</span>
              <Badge tone={health?.task3.ok ? 'emerald' : 'rose'}>
                {health?.task3.ok ? 'Online' : 'Offline'}
              </Badge>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Evaluation &amp; Safety</span>
              <Activity className="h-4 w-4 text-emerald-600" />
            </div>
            {loading ? (
              <Skeleton className="h-7 w-24" />
            ) : (
              <div className="text-2xl font-bold text-slate-900">
                {firstModelQuality !== undefined ? `${firstModelQuality}%` : 'Ready'}
              </div>
            )}
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>{String(k1?.open_escalations ?? 0)} open escalations</span>
              <Badge tone="indigo">60+ Eval Cases</Badge>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Quick Launch Workflows */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {[
          {
            href: '/knowledge',
            title: 'Screen 1 · Knowledge Brain',
            desc: 'Query articles & UI screenshots with source citations, trigger sitemap crawls, and resolve human escalations.',
            cta: 'Open Knowledge Chat',
            icon: BookOpen,
          },
          {
            href: '/inbox',
            title: 'Screen 2 · Inbox Agent',
            desc: 'Triage 50+ customer emails, inspect Task 1 evidence, edit/approve drafts, and audit the 20-approval autonomy rule.',
            cta: 'Open Inbox Review',
            icon: Inbox,
          },
          {
            href: '/scope',
            title: 'Screen 3 · Meeting to Scope',
            desc: 'Analyze transcripts, check product feasibility via Task 1, generate estimates & proposals, and diff follow-up scope.',
            cta: 'Open Scope Builder',
            icon: FileSpreadsheet,
          },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <Card key={card.href} className="flex flex-col justify-between transition-shadow hover:shadow-md">
              <CardHeader>
                <div className="flex items-center gap-2">
                  <Icon className="h-4 w-4 text-indigo-600" />
                  <CardTitle>{card.title}</CardTitle>
                </div>
                <CardDescription>{card.desc}</CardDescription>
              </CardHeader>
              <CardContent className="pt-3">
                <button
                  type="button"
                  onClick={() => onNavigate?.(card.href as RouteKey)}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600 hover:text-indigo-700 cursor-pointer"
                >
                  {card.cta}
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Recent Audit Logs */}
      <Card>
        <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle>Recent Knowledge Brain Audit Trail</CardTitle>
            <CardDescription>Live queries from Direct Chat, Task 2 Inbox Agent, and Task 3 Feasibility checks</CardDescription>
          </div>
          <Badge tone="slate">
            <ShieldCheck className="h-3 w-3" />
            Request-ID Tracked
          </Badge>
        </CardHeader>
        <CardContent className="p-0">
          {logs.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500">
              No query audit logs yet — ask a question in Knowledge Brain or draft an email in Inbox Agent.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-xs">
                <thead className="border-b border-slate-100 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-4 py-3 font-medium">Question</th>
                    <th className="px-4 py-3 font-medium">Status</th>
                    <th className="px-4 py-3 font-medium">Mode / Model</th>
                    <th className="px-4 py-3 font-medium">Confidence</th>
                    <th className="px-4 py-3 font-medium">Latency</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {logs.map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50/70">
                      <td className="max-w-md truncate px-4 py-3 font-medium text-slate-800">{log.question}</td>
                      <td className="px-4 py-3">
                        <Badge tone={log.status === 'answered' ? 'emerald' : 'amber'}>
                          {log.status === 'answered' && <CheckCircle2 className="h-3 w-3" />}
                          {log.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-slate-600">{log.mode} · {log.model}</td>
                      <td className="px-4 py-3 text-slate-700">{(log.top_score * 100).toFixed(0)}%</td>
                      <td className="px-4 py-3 text-slate-500">{log.latency_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
