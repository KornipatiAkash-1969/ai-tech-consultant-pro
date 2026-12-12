'use client';

import React, { useEffect, useState } from 'react';
import { Activity, CheckCircle2, RefreshCw, XCircle } from 'lucide-react';
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, EmptyState } from '@/components/design-system/ui';

interface TaskEvalBundle {
  summary: { models?: Record<string, Record<string, unknown>> } | null;
  rows: Array<Record<string, string>>;
}

interface EvalPayload {
  task1: TaskEvalBundle;
  task2: TaskEvalBundle;
  task3: TaskEvalBundle;
}

export default function EvalsPage() {
  const [data, setData] = useState<EvalPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedTask, setSelectedTask] = useState<'task1' | 'task2' | 'task3'>('task1');

  const load = async () => {
    setLoading(true);
    try {
      const res = await fetch('/api/evals');
      setData(await res.json());
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const current = data?.[selectedTask];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant={selectedTask === 'task1' ? 'primary' : 'secondary'} onClick={() => setSelectedTask('task1')}>
            Task 1 · Knowledge Brain
          </Button>
          <Button size="sm" variant={selectedTask === 'task2' ? 'primary' : 'secondary'} onClick={() => setSelectedTask('task2')}>
            Task 2 · Inbox Agent
          </Button>
          <Button size="sm" variant={selectedTask === 'task3' ? 'primary' : 'secondary'} onClick={() => setSelectedTask('task3')}>
            Task 3 · Meeting to Scope
          </Button>
        </div>
        <Button size="sm" variant="secondary" loading={loading} onClick={load}>
          <RefreshCw className="h-3.5 w-3.5" />
          Reload Results
        </Button>
      </div>

      {current?.summary?.models ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {Object.entries(current.summary.models).map(([modelName, metrics]) => (
            <Card key={modelName}>
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle>{modelName}</CardTitle>
                  <CardDescription>Mode: {String(metrics.mode || 'local_fallback')}</CardDescription>
                </div>
                <Badge tone="indigo">{String(metrics.quality_pct ?? 0)}% Pass</Badge>
              </CardHeader>
              <CardContent className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <div className="text-slate-500">Cases Passed</div>
                  <div className="font-semibold text-slate-900">
                    {String(metrics.passed)} / {String(metrics.total_cases)}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Median / P95 Latency</div>
                  <div className="font-semibold text-slate-900">
                    {String(metrics.median_latency_ms)} ms / {String(metrics.p95_latency_ms)} ms
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Actual / Est. Claude Cost</div>
                  <div className="font-semibold text-slate-900">
                    ${String(metrics.total_cost_usd)} / ${String(metrics.projected_claude_cost_usd ?? metrics.total_cost_usd)}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Domain Accuracy</div>
                  <div className="font-semibold text-slate-900">
                    {metrics.citation_accuracy_pct !== undefined
                      ? `Citations ${metrics.citation_accuracy_pct}%`
                      : metrics.classification_accuracy_pct !== undefined
                      ? `Classification ${metrics.classification_accuracy_pct}%`
                      : `Quality ${metrics.quality_pct}%`}
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <EmptyState
          icon={<Activity className="h-8 w-8" />}
          title="No evaluation summary found for this task yet"
          description="Run the task evaluation script to generate real CSV & JSON benchmarks."
        />
      )}

      {current && current.rows.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Case-Level Evaluation Log ({current.rows.length} rows)</CardTitle>
            <CardDescription>Every failed and passed test case preserved honestly from actual runs</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px] text-left text-xs">
                <thead className="border-b border-slate-100 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-4 py-3 font-medium">Case ID</th>
                    <th className="px-4 py-3 font-medium">Model</th>
                    <th className="px-4 py-3 font-medium">Result</th>
                    <th className="px-4 py-3 font-medium">Latency</th>
                    <th className="px-4 py-3 font-medium">Failure Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {current.rows.map((r, i) => {
                    const passed = String(r.passed).toLowerCase() === 'true';
                    return (
                      <tr key={i}>
                        <td className="px-4 py-2.5 font-mono">{r.case_id}</td>
                        <td className="px-4 py-2.5 text-slate-600">{r.model}</td>
                        <td className="px-4 py-2.5">
                          <Badge tone={passed ? 'emerald' : 'rose'}>
                            {passed ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
                            {passed ? 'PASS' : 'FAIL'}
                          </Badge>
                        </td>
                        <td className="px-4 py-2.5 text-slate-600">{r.latency_ms} ms</td>
                        <td className="px-4 py-2.5 text-rose-700">{r.failure_reason || '—'}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
