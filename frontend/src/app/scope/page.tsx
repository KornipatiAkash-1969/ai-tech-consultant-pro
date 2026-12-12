'use client';

import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  FileSpreadsheet,
  GitCompare,
  Lock,
  Play,
  Plus,
  Send,
  ShieldAlert,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  Modal,
  Select,
  Textarea,
} from '@/components/design-system/ui';
import { useToast } from '@/components/design-system/Toast';
import { apiFetch, TASK3_URL } from '@/lib/api';

interface ProjectSummary {
  id: string;
  name: string;
  client_name: string;
  status: string;
  approved_baseline_version: number;
  hourly_rate: number;
  currency: string;
  transcript_count: number;
  version_count: number;
}

interface TranscriptItem {
  id: string;
  meeting_label: string;
  meeting_date: string;
  is_followup: number;
  raw_text: string;
  chunks_count: number;
}

interface ProjectVersion {
  id: string;
  version_number: number;
  transcript_id: string;
  approval_status: string;
  approved_by: string | null;
  approved_at: string | null;
  sent_to_client_at: string | null;
  requirements: Array<{
    req_id: string;
    canonical_key: string;
    description: string;
    source_passage: string;
    status: string;
    priority: string;
    explicit_or_inferred: string;
    acceptance_criteria: string;
  }>;
  feasibility: Array<{
    req_id: string;
    classification: string;
    existing_solution: string;
    sources: Array<{ title: string; url: string; relevance: number }>;
    kb_error: string | null;
  }>;
  sow: Record<string, unknown>;
  estimates: {
    tasks: Array<{
      task_id: string;
      req_id: string;
      deliverable: string;
      task_name: string;
      feasibility_class: string;
      low_hours: number;
      likely_hours: number;
      high_hours: number;
      uncertainty: string;
    }>;
    summary: {
      total_low_hours: number;
      total_likely_hours: number;
      total_high_hours: number;
      task_count: number;
    };
  };
  proposal: {
    title: string;
    executive_summary: string;
    pricing: {
      hourly_rate: number;
      currency: string;
      low_estimate_total: number;
      likely_estimate_total: number;
      high_estimate_total: number;
      pricing_disclaimer: string;
    };
    milestones: Array<{ milestone: string; effort_share: string; exit_criteria: string }>;
  };
  scope_diff: {
    compared_against_baseline_version: number;
    added: Array<{ req_id: string; description: string }>;
    modified: Array<{ previous_req_id: string; new_req_id: string; previous_description: string; new_description: string; reason: string }>;
    removed: Array<{ req_id: string; description: string }>;
    out_of_scope_flagged: Array<{ req_id: string; description: string; flag_reason: string }>;
    hours_delta_likely: number;
    baseline_likely_hours: number;
    revised_likely_hours: number;
  } | null;
}

export default function ScopePage() {
  const { pushToast } = useToast();
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [selectedPid, setSelectedPid] = useState('');
  const [detail, setDetail] = useState<{
    project: ProjectSummary;
    transcripts: TranscriptItem[];
    versions: ProjectVersion[];
  } | null>(null);
  const [selectedTrId, setSelectedTrId] = useState('');
  const [activeTab, setActiveTab] = useState<'requirements' | 'feasibility' | 'sow' | 'estimates' | 'proposal' | 'diff'>('requirements');
  const [generating, setGenerating] = useState(false);
  const [approving, setApproving] = useState(false);
  const [sending, setSending] = useState(false);
  const [serviceError, setServiceError] = useState<string | null>(null);

  const [trModalOpen, setTrModalOpen] = useState(false);
  const [trLabel, setTrLabel] = useState('');
  const [trDate, setTrDate] = useState('2026-12-01');
  const [trFollowup, setTrFollowup] = useState(true);
  const [trText, setTrText] = useState('');

  const loadProjects = async () => {
    try {
      const res = await apiFetch<{ projects: ProjectSummary[] }>(`${TASK3_URL}/projects`);
      setProjects(res.projects);
      setServiceError(null);
      if (!selectedPid && res.projects.length > 0) {
        selectProject(res.projects[0].id);
      }
    } catch (err) {
      setServiceError(err instanceof Error ? err.message : 'Meeting-to-Scope service offline');
    }
  };

  const selectProject = async (pid: string) => {
    setSelectedPid(pid);
    try {
      const d = await apiFetch<{
        project: ProjectSummary;
        transcripts: TranscriptItem[];
        versions: ProjectVersion[];
      }>(`${TASK3_URL}/projects/${pid}`);
      setDetail(d);
      if (d.transcripts.length > 0) {
        setSelectedTrId(d.transcripts[0].id);
      }
    } catch (err) {
      pushToast('error', 'Failed to load project', err instanceof Error ? err.message : 'Error');
    }
  };

  useEffect(() => {
    loadProjects();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleGenerate = async (tid?: string) => {
    if (!selectedPid) return;
    setGenerating(true);
    try {
      const res = await apiFetch<{ version_number: number; scope_diff: unknown }>(
        `${TASK3_URL}/projects/${selectedPid}/generate`,
        {
          method: 'POST',
          body: JSON.stringify({ transcript_id: tid || selectedTrId }),
        }
      );
      pushToast(
        'success',
        `Generated Version v${res.version_number}`,
        res.scope_diff ? 'Compared against approved baseline with change report.' : 'Scope, feasibility, estimates & proposal ready.'
      );
      await Promise.all([selectProject(selectedPid), loadProjects()]);
      if (res.scope_diff) setActiveTab('diff');
    } catch (err) {
      pushToast('error', 'Generation Failed', err instanceof Error ? err.message : 'Error');
    } finally {
      setGenerating(false);
    }
  };

  const handleApprove = async (versionId: string) => {
    setApproving(true);
    try {
      const res = await apiFetch<{ approved_baseline_version: number }>(`${TASK3_URL}/projects/${selectedPid}/approve`, {
        method: 'POST',
        body: JSON.stringify({
          version_id: versionId,
          reviewer: 'Principal Solutions Architect',
          notes: 'Approved baseline for client delivery & follow-up tracking.',
        }),
      });
      pushToast('success', 'Baseline Approved', `Version v${res.approved_baseline_version} locked as baseline.`);
      await Promise.all([selectProject(selectedPid), loadProjects()]);
    } catch (err) {
      pushToast('error', 'Approval Failed', err instanceof Error ? err.message : 'Error');
    } finally {
      setApproving(false);
    }
  };

  const handleSendProposal = async (versionId: string) => {
    setSending(true);
    try {
      await apiFetch(`${TASK3_URL}/projects/${selectedPid}/send?version_id=${versionId}`, {
        method: 'POST',
      });
      pushToast('success', 'Proposal Sent (Simulated)', 'Passed human approval gate and recorded in audit log.');
      await selectProject(selectedPid);
    } catch (err) {
      pushToast('error', 'Blocked by Approval Gate', err instanceof Error ? err.message : 'Approval required');
    } finally {
      setSending(false);
    }
  };

  const handleUploadTranscript = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await apiFetch<{ transcript: TranscriptItem }>(`${TASK3_URL}/projects/${selectedPid}/transcripts`, {
        method: 'POST',
        body: JSON.stringify({
          meeting_label: trLabel,
          meeting_date: trDate,
          is_followup: trFollowup,
          raw_text: trText,
        }),
      });
      setTrModalOpen(false);
      setTrLabel('');
      setTrText('');
      pushToast('success', 'Transcript Saved', res.transcript.meeting_label);
      await selectProject(selectedPid);
      setSelectedTrId(res.transcript.id);
    } catch (err) {
      pushToast('error', 'Transcript Upload Failed', err instanceof Error ? err.message : 'Check fields');
    }
  };

  const latestVer = detail?.versions[0];

  return (
    <div className="space-y-5">
      {serviceError && (
        <div className="flex items-center justify-between rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-rose-600" />
            <span>Meeting-to-Scope service unreachable on {TASK3_URL}: {serviceError}</span>
          </div>
          <Button size="sm" variant="secondary" onClick={loadProjects}>Retry</Button>
        </div>
      )}

      {/* Project & Transcript Controls */}
      <Card>
        <CardContent className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="grid min-w-0 flex-1 grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="min-w-0">
              <label className="mb-1 block text-xs font-medium text-slate-700">Client Project</label>
              <Select value={selectedPid} onChange={(e) => selectProject(e.target.value)} className="w-full">
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.id} · {p.name} ({p.client_name})
                  </option>
                ))}
              </Select>
            </div>
            <div className="min-w-0">
              <label className="mb-1 block text-xs font-medium text-slate-700">Meeting Transcript</label>
              <Select value={selectedTrId} onChange={(e) => setSelectedTrId(e.target.value)} className="w-full">
                {(detail?.transcripts || []).map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.meeting_label} ({t.meeting_date}) {t.is_followup ? '· Follow-up' : ''}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" onClick={() => setTrModalOpen(true)}>
              <Plus className="h-3.5 w-3.5" />
              Add Transcript
            </Button>
            <Button size="sm" loading={generating} onClick={() => handleGenerate()}>
              <Play className="h-3.5 w-3.5" />
              Run Multi-Agent Scope Pipeline
            </Button>
          </div>
        </CardContent>
      </Card>

      {detail && latestVer ? (
        <>
          {/* Approval & Baseline Status Strip */}
          <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="indigo">Version v{latestVer.version_number}</Badge>
              <Badge tone={latestVer.approval_status === 'approved' ? 'emerald' : 'amber'}>
                {latestVer.approval_status === 'approved' ? (
                  <CheckCircle2 className="h-3 w-3" />
                ) : (
                  <Lock className="h-3 w-3" />
                )}
                {latestVer.approval_status}
              </Badge>
              {detail.project.approved_baseline_version > 0 && (
                <Badge tone="slate">Approved Baseline: v{detail.project.approved_baseline_version}</Badge>
              )}
              {latestVer.sent_to_client_at && (
                <Badge tone="emerald">Sent to Client</Badge>
              )}
            </div>

            <div className="flex flex-wrap gap-2">
              {latestVer.approval_status !== 'approved' && (
                <Button size="sm" variant="success" loading={approving} onClick={() => handleApprove(latestVer.id)}>
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Approve Baseline v{latestVer.version_number}
                </Button>
              )}
              <Button size="sm" variant="secondary" loading={sending} onClick={() => handleSendProposal(latestVer.id)}>
                <Send className="h-3.5 w-3.5" />
                Send Proposal
              </Button>
            </div>
          </div>

          {/* Deliverable Tabs */}
          <div className="flex flex-wrap gap-2">
            {[
              { id: 'requirements', label: `Requirements (${latestVer.requirements.length})` },
              { id: 'feasibility', label: 'Task 1 Feasibility' },
              { id: 'sow', label: '10-Section SOW' },
              { id: 'estimates', label: `Estimates (${latestVer.estimates.summary.total_likely_hours}h)` },
              { id: 'proposal', label: 'Client Proposal' },
              { id: 'diff', label: latestVer.scope_diff ? 'Follow-up Scope Diff ●' : 'Scope Diff' },
            ].map((t) => (
              <Button
                key={t.id}
                size="sm"
                variant={activeTab === t.id ? 'primary' : 'secondary'}
                onClick={() => setActiveTab(t.id as typeof activeTab)}
              >
                {t.label}
              </Button>
            ))}
          </div>

          {activeTab === 'requirements' && (
            <div className="grid grid-cols-1 gap-3">
              {latestVer.requirements.map((req) => (
                <Card key={req.req_id}>
                  <CardContent className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone="slate">{req.req_id}</Badge>
                      <Badge tone={req.status === 'confirmed' ? 'emerald' : 'amber'}>{req.status}</Badge>
                      <Badge tone="indigo">{req.priority}</Badge>
                      <Badge tone="slate">{req.explicit_or_inferred}</Badge>
                    </div>
                    <h4 className="text-sm font-semibold text-slate-900">{req.description}</h4>
                    <p className="text-xs text-slate-600">
                      <strong>Acceptance Criteria:</strong> {req.acceptance_criteria}
                    </p>
                    <p className="rounded-lg bg-slate-50 px-3 py-2 text-[11px] font-mono text-slate-500">
                      Source: {req.source_passage}
                    </p>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}

          {activeTab === 'feasibility' && (
            <div className="grid grid-cols-1 gap-3">
              {latestVer.feasibility.map((f) => (
                <Card key={f.req_id}>
                  <CardContent className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone="slate">{f.req_id}</Badge>
                      <Badge
                        tone={
                          f.classification === 'existing_configuration'
                            ? 'emerald'
                            : f.classification === 'existing_with_limitation'
                            ? 'amber'
                            : f.classification === 'potential_custom_dev'
                            ? 'indigo'
                            : 'rose'
                        }
                      >
                        {f.classification}
                      </Badge>
                    </div>
                    <p className="text-xs text-slate-700">{f.existing_solution}</p>
                    {f.sources.length > 0 && (
                      <div className="flex flex-wrap gap-2">
                        {f.sources.map((s, idx) => (
                          <a
                            key={idx}
                            href={s.url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-[11px] text-indigo-600 hover:underline"
                          >
                            {s.title}
                          </a>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>
              ))}
            </div>
          )}

          {activeTab === 'sow' && (
            <Card>
              <CardHeader>
                <CardTitle>Scope of Work (10-Section Contract)</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4 text-xs text-slate-700">
                <div><strong>1. Project Objective:</strong> {String(latestVer.sow.project_objective)}</div>
                <div><strong>2. Current Problem:</strong> {String(latestVer.sow.current_problem)}</div>
                <div><strong>4. Proposed Solution:</strong> {String(latestVer.sow.proposed_solution)}</div>
                <div>
                  <strong>6. Explicit Exclusions:</strong>
                  <ul className="mt-1 list-disc pl-5 space-y-1">
                    {((latestVer.sow.explicit_exclusions as string[]) || []).map((x, i) => <li key={i}>{x}</li>)}
                  </ul>
                </div>
                <div>
                  <strong>10. Open Questions &amp; Risks:</strong>
                  <ul className="mt-1 list-disc pl-5 space-y-1 text-amber-800">
                    {((latestVer.sow.open_questions_and_risks as string[]) || []).map((x, i) => <li key={i}>{x}</li>)}
                  </ul>
                </div>
              </CardContent>
            </Card>
          )}

          {activeTab === 'estimates' && (
            <Card>
              <CardHeader>
                <CardTitle>Task Breakdown &amp; Uncertainty Ranges</CardTitle>
                <CardDescription>
                  Total Low: {latestVer.estimates.summary.total_low_hours}h · Likely: {latestVer.estimates.summary.total_likely_hours}h · High: {latestVer.estimates.summary.total_high_hours}h
                </CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[680px] text-left text-xs">
                    <thead className="border-b border-slate-100 bg-slate-50 text-slate-500">
                      <tr>
                        <th className="px-4 py-3 font-medium">Task</th>
                        <th className="px-4 py-3 font-medium">Deliverable</th>
                        <th className="px-4 py-3 font-medium">Path</th>
                        <th className="px-4 py-3 font-medium">Low / Likely / High</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {latestVer.estimates.tasks.map((t) => (
                        <tr key={t.task_id}>
                          <td className="px-4 py-2.5 font-medium text-slate-900">{t.task_name}</td>
                          <td className="px-4 py-2.5 text-slate-600">{t.deliverable}</td>
                          <td className="px-4 py-2.5"><Badge tone="slate">{t.feasibility_class}</Badge></td>
                          <td className="px-4 py-2.5 font-mono">{t.low_hours}h / <strong>{t.likely_hours}h</strong> / {t.high_hours}h</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}

          {activeTab === 'proposal' && (
            <Card>
              <CardHeader>
                <CardTitle>{latestVer.proposal.title}</CardTitle>
                <CardDescription>{latestVer.proposal.pricing.pricing_disclaimer}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-xs text-slate-700">
                <p>{latestVer.proposal.executive_summary}</p>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="rounded-xl border border-slate-200 p-3">
                    <div className="text-slate-500">Low Estimate</div>
                    <div className="text-lg font-bold text-slate-900">
                      {latestVer.proposal.pricing.currency} {latestVer.proposal.pricing.low_estimate_total.toLocaleString()}
                    </div>
                  </div>
                  <div className="rounded-xl border border-indigo-200 bg-indigo-50/50 p-3">
                    <div className="text-indigo-700">Likely Estimate (@ ${latestVer.proposal.pricing.hourly_rate}/hr)</div>
                    <div className="text-lg font-bold text-indigo-900">
                      {latestVer.proposal.pricing.currency} {latestVer.proposal.pricing.likely_estimate_total.toLocaleString()}
                    </div>
                  </div>
                  <div className="rounded-xl border border-slate-200 p-3">
                    <div className="text-slate-500">High Estimate</div>
                    <div className="text-lg font-bold text-slate-900">
                      {latestVer.proposal.pricing.currency} {latestVer.proposal.pricing.high_estimate_total.toLocaleString()}
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}

          {activeTab === 'diff' && (
            <Card>
              <CardHeader>
                <div className="flex items-center gap-2">
                  <GitCompare className="h-4 w-4 text-indigo-600" />
                  <CardTitle>Scope Comparison vs Approved Baseline</CardTitle>
                </div>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                {!latestVer.scope_diff ? (
                  <EmptyState
                    title="No baseline diff yet"
                    description="First approve Meeting A (v1) as the baseline, then select Meeting C (Follow-up) and run the pipeline."
                  />
                ) : (
                  <>
                    <div className="flex flex-wrap gap-2">
                      <Badge tone="slate">Baseline v{latestVer.scope_diff.compared_against_baseline_version}: {latestVer.scope_diff.baseline_likely_hours}h</Badge>
                      <Badge tone="indigo">Revised: {latestVer.scope_diff.revised_likely_hours}h</Badge>
                      <Badge tone={latestVer.scope_diff.hours_delta_likely > 0 ? 'amber' : 'emerald'}>
                        Delta: {latestVer.scope_diff.hours_delta_likely > 0 ? '+' : ''}{latestVer.scope_diff.hours_delta_likely}h
                      </Badge>
                    </div>

                    {latestVer.scope_diff.out_of_scope_flagged.length > 0 && (
                      <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 space-y-2">
                        <div className="flex items-center gap-1.5 font-semibold text-rose-900">
                          <AlertTriangle className="h-4 w-4" />
                          Out-of-Scope / Change-Order Items Flagged
                        </div>
                        {latestVer.scope_diff.out_of_scope_flagged.map((o, i) => (
                          <div key={i} className="text-rose-800">
                            <strong>{o.req_id}:</strong> {o.description} — <em>{o.flag_reason}</em>
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                      <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3 space-y-1">
                        <div className="font-semibold text-emerald-900">Added ({latestVer.scope_diff.added.length})</div>
                        {latestVer.scope_diff.added.map((a) => <div key={a.req_id}>{a.req_id}: {a.description}</div>)}
                      </div>
                      <div className="rounded-xl border border-amber-200 bg-amber-50/50 p-3 space-y-1">
                        <div className="font-semibold text-amber-900">Modified ({latestVer.scope_diff.modified.length})</div>
                        {latestVer.scope_diff.modified.map((m, i) => <div key={i}>{m.new_description} ({m.reason})</div>)}
                      </div>
                      <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 space-y-1">
                        <div className="font-semibold text-slate-800">Removed ({latestVer.scope_diff.removed.length})</div>
                        {latestVer.scope_diff.removed.map((r) => <div key={r.req_id}>{r.req_id}: {r.description}</div>)}
                      </div>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          )}
        </>
      ) : (
        <EmptyState
          icon={<FileSpreadsheet className="h-8 w-8" />}
          title="Select a transcript and run the multi-agent pipeline"
          description="Meeting A & C are pre-loaded on PRJ-001 so you can generate Baseline v1, approve it, and immediately test follow-up scope diffing."
        />
      )}

      <Modal open={trModalOpen} onClose={() => setTrModalOpen(false)} title="Upload Client Meeting Transcript">
        <form onSubmit={handleUploadTranscript} className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Meeting Label *</label>
              <Input value={trLabel} onChange={(e) => setTrLabel(e.target.value)} placeholder="Meeting D — Scope Update" required />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Date *</label>
              <Input type="date" value={trDate} onChange={(e) => setTrDate(e.target.value)} required />
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-700">
            <input type="checkbox" checked={trFollowup} onChange={(e) => setTrFollowup(e.target.checked)} />
            This is a follow-up meeting (compare against approved baseline)
          </label>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Transcript Text *</label>
            <Textarea rows={6} value={trText} onChange={(e) => setTrText(e.target.value)} placeholder="[00:00] Client: ..." required />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setTrModalOpen(false)}>Cancel</Button>
            <Button type="submit">Save Transcript</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
