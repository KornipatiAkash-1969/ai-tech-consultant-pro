'use client';

import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Inbox,
  Lock,
  Plus,
  Send,
  ShieldAlert,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { FormattedText } from '@/components/design-system/FormattedText';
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
import { apiFetch, TASK2_URL } from '@/lib/api';

interface EmailRow {
  id: string;
  split: string;
  sender_name: string;
  sender_email: string;
  subject: string;
  body: string;
  expected_category: string;
  status: string;
  predicted_category?: string;
  predicted_risk?: string;
  kb_status?: string;
}

interface DraftRecord {
  id: string;
  category: string;
  urgency: string;
  risk_level: string;
  summary: string;
  suggested_reply: string;
  evidence: Array<{ title: string; url: string; relevance: number }>;
  kb_status: string;
  kb_escalation_id: string | null;
  needs_human_approval: boolean;
  suggested_next_action: string;
  model: string;
  mode: string;
  prompt_version: string;
}

interface AutonomyCategory {
  category: string;
  consecutive_unedited_count: number;
  eligible: boolean;
  auto_send_enabled: boolean;
  safety_locked: boolean;
  last_reset_reason: string;
}

interface LearnedRule {
  id: string;
  category: string;
  pattern_hint: string;
  guidance_text: string;
  source_review_id: string;
  is_active: boolean;
  hit_count: number;
  created_at: string;
}

export default function InboxPage() {
  const { pushToast } = useToast();
  const [tab, setTab] = useState<'queue' | 'autonomy' | 'feedback'>('queue');
  const [emails, setEmails] = useState<EmailRow[]>([]);
  const [filterCat, setFilterCat] = useState('');
  const [filterSplit, setFilterSplit] = useState('');
  const [selectedId, setSelectedId] = useState<string>('');
  const [detail, setDetail] = useState<{
    email: EmailRow;
    drafts: DraftRecord[];
    sent: Array<{ id: string; final_body: string; created_at: string }>;
  } | null>(null);
  const [replyText, setReplyText] = useState('');
  const [replyMode, setReplyMode] = useState<'edit' | 'preview'>('edit');
  const [correctionReason, setCorrectionReason] = useState('');
  const [drafting, setDrafting] = useState(false);
  const [reviewing, setReviewing] = useState(false);

  const [autonomy, setAutonomy] = useState<{ threshold: number; categories: AutonomyCategory[] } | null>(null);
  const [analytics, setAnalytics] = useState<Record<string, unknown> | null>(null);
  const [learnedRules, setLearnedRules] = useState<LearnedRule[]>([]);
  const [serviceError, setServiceError] = useState<string | null>(null);

  const [newEmailOpen, setNewEmailOpen] = useState(false);
  const [newSender, setNewSender] = useState('');
  const [newSenderEmail, setNewSenderEmail] = useState('');
  const [newSubject, setNewSubject] = useState('');
  const [newBody, setNewBody] = useState('');

  const loadQueue = async () => {
    try {
      const qs = new URLSearchParams();
      if (filterCat) qs.set('category', filterCat);
      if (filterSplit) qs.set('split', filterSplit);
      const [emRes, autoRes, fbRes, rulesRes] = await Promise.all([
        apiFetch<{ emails: EmailRow[] }>(`${TASK2_URL}/emails?${qs.toString()}`),
        apiFetch<{ threshold: number; categories: AutonomyCategory[] }>(`${TASK2_URL}/autonomy`),
        apiFetch<Record<string, unknown>>(`${TASK2_URL}/feedback/analytics`),
        apiFetch<{ rules: LearnedRule[] }>(`${TASK2_URL}/learning/rules`),
      ]);
      setEmails(emRes.emails);
      setAutonomy(autoRes);
      setAnalytics(fbRes);
      setLearnedRules(rulesRes.rules);
      setServiceError(null);
      if (!selectedId && emRes.emails.length > 0) {
        selectEmail(emRes.emails[0].id);
      }
    } catch (err) {
      setServiceError(err instanceof Error ? err.message : 'Inbox Agent offline');
    }
  };

  const selectEmail = async (id: string) => {
    setSelectedId(id);
    try {
      const d = await apiFetch<{
        email: EmailRow;
        drafts: DraftRecord[];
        sent: Array<{ id: string; final_body: string; created_at: string }>;
      }>(`${TASK2_URL}/emails/${id}`);
      setDetail(d);
      setReplyText(d.drafts[0]?.suggested_reply || '');
      setCorrectionReason('');
    } catch (err) {
      pushToast('error', 'Failed to load email', err instanceof Error ? err.message : 'Error');
    }
  };

  useEffect(() => {
    loadQueue();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterCat, filterSplit]);

  const handleGenerateDraft = async () => {
    if (!selectedId) return;
    setDrafting(true);
    try {
      const res = await apiFetch<{ draft: DraftRecord; kb_error: string | null }>(
        `${TASK2_URL}/emails/${selectedId}/draft`,
        { method: 'POST', body: JSON.stringify({}) }
      );
      setReplyText(res.draft.suggested_reply);
      if (res.kb_error) {
        pushToast('info', 'Knowledge Brain Unavailable', 'Draft created safely without fabricated product facts.');
      } else {
        pushToast('success', 'Draft Generated', `Classified as ${res.draft.category} (${res.draft.risk_level} risk).`);
      }
      await Promise.all([selectEmail(selectedId), loadQueue()]);
    } catch (err) {
      pushToast('error', 'Draft Generation Failed', err instanceof Error ? err.message : 'Error');
    } finally {
      setDrafting(false);
    }
  };

  const handleReview = async (action: 'approve_send' | 'edit_send' | 'reject' | 'escalate') => {
    if (!selectedId || !detail?.drafts[0]) return;
    if (action === 'edit_send' && !replyText.trim()) {
      pushToast('error', 'Validation Error', 'Edited reply cannot be empty.');
      return;
    }
    setReviewing(true);
    try {
      const res = await apiFetch<{
        was_edited: boolean;
        autonomy_state: AutonomyCategory;
        duplicate_prevented: boolean;
      }>(`${TASK2_URL}/emails/${selectedId}/review`, {
        method: 'POST',
        body: JSON.stringify({
          action,
          final_reply: replyText,
          correction_reason: correctionReason,
          reviewer: 'Support Lead',
          idempotency_key: `${selectedId}:${detail.drafts[0].id}:${action}:${Date.now()}`,
        }),
      });
      pushToast(
        'success',
        `Action: ${action}`,
        `${res.autonomy_state.category} unedited streak: ${res.autonomy_state.consecutive_unedited_count}/${autonomy?.threshold || 20}`
      );
      await Promise.all([selectEmail(selectedId), loadQueue()]);
    } catch (err) {
      pushToast('error', 'Review Failed', err instanceof Error ? err.message : 'Error');
    } finally {
      setReviewing(false);
    }
  };

  const handleToggleAutonomy = async (category: string, enabled: boolean) => {
    try {
      await apiFetch(`${TASK2_URL}/autonomy/${category}/toggle`, {
        method: 'POST',
        body: JSON.stringify({ enabled }),
      });
      pushToast('success', 'Autonomy Updated', `${category} auto-send ${enabled ? 'enabled' : 'disabled'}.`);
      await loadQueue();
    } catch (err) {
      pushToast('error', 'Cannot Toggle Autonomy', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleToggleRule = async (ruleId: string, nextActive: boolean) => {
    try {
      await apiFetch(`${TASK2_URL}/learning/rules/${ruleId}/toggle`, {
        method: 'POST',
        body: JSON.stringify({ is_active: nextActive }),
      });
      pushToast('success', 'Learned Rule Updated', `Rule ${ruleId} ${nextActive ? 'activated' : 'undone / deactivated'}.`);
      await loadQueue();
    } catch (err) {
      pushToast('error', 'Failed to Toggle Rule', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleFlagQualityDrop = async () => {
    if (!selectedId) return;
    try {
      const res = await apiFetch<{ category: string }>(`${TASK2_URL}/emails/${selectedId}/flag-quality-drop`, {
        method: 'POST',
        body: JSON.stringify({ reason: 'Human reviewer flagged post-send quality drop' }),
      });
      pushToast('info', 'Autonomy Revoked', `Safety reset triggered for ${res.category}.`);
      await Promise.all([selectEmail(selectedId), loadQueue()]);
    } catch (err) {
      pushToast('error', 'Revocation Failed', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleCreateEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await apiFetch<{ email: EmailRow }>(`${TASK2_URL}/emails`, {
        method: 'POST',
        body: JSON.stringify({
          sender_name: newSender,
          sender_email: newSenderEmail,
          subject: newSubject,
          body: newBody,
        }),
      });
      setNewEmailOpen(false);
      setNewSender('');
      setNewSenderEmail('');
      setNewSubject('');
      setNewBody('');
      pushToast('success', 'Email Added', `Created ${res.email.id}`);
      await loadQueue();
      selectEmail(res.email.id);
    } catch (err) {
      pushToast('error', 'Invalid Email', err instanceof Error ? err.message : 'Check fields');
    }
  };

  const latestDraft = detail?.drafts[0];

  return (
    <div className="space-y-5">
      {serviceError && (
        <div className="flex items-center justify-between rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-rose-600" />
            <span>Inbox Agent unreachable on {TASK2_URL}: {serviceError}</span>
          </div>
          <Button size="sm" variant="secondary" onClick={loadQueue}>Retry</Button>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant={tab === 'queue' ? 'primary' : 'secondary'} onClick={() => setTab('queue')}>
            <Inbox className="h-3.5 w-3.5" />
            Email Queue ({emails.length})
          </Button>
          <Button size="sm" variant={tab === 'autonomy' ? 'primary' : 'secondary'} onClick={() => setTab('autonomy')}>
            <Lock className="h-3.5 w-3.5" />
            20-Approval Autonomy Rule
          </Button>
          <Button size="sm" variant={tab === 'feedback' ? 'primary' : 'secondary'} onClick={() => setTab('feedback')}>
            Feedback Analytics
          </Button>
        </div>
        <Button size="sm" onClick={() => setNewEmailOpen(true)}>
          <Plus className="h-3.5 w-3.5" />
          New Incoming Email
        </Button>
      </div>

      {tab === 'queue' && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Left email list */}
          <Card className="min-w-0 lg:col-span-5 flex flex-col max-h-[760px]">
            <CardHeader className="space-y-2.5">
              <div className="flex flex-col gap-2 sm:flex-row">
                <Select value={filterCat} onChange={(e) => setFilterCat(e.target.value)} className="w-full text-xs">
                  <option value="">All Categories</option>
                  <option value="how_to">How-to</option>
                  <option value="troubleshooting">Troubleshooting</option>
                  <option value="project_request">Project Request</option>
                  <option value="refund_cancellation">Refund / Cancellation</option>
                  <option value="complaint">Complaint</option>
                  <option value="quote_request">Quote Request</option>
                  <option value="follow_up">Follow-up</option>
                </Select>
                <Select value={filterSplit} onChange={(e) => setFilterSplit(e.target.value)} className="w-full text-xs">
                  <option value="">All Splits</option>
                  <option value="dev">Dev (35)</option>
                  <option value="test">Held-out Test (15)</option>
                  <option value="live">Live Added</option>
                </Select>
              </div>
            </CardHeader>
            <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
              {emails.map((em) => {
                const active = em.id === selectedId;
                return (
                  <button
                    key={em.id}
                    onClick={() => selectEmail(em.id)}
                    className={`w-full px-4 py-3 text-left transition-colors cursor-pointer bg-white ${
                      active ? 'border border-indigo-200' : 'hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className={`text-[11px] font-mono ${active ? 'font-semibold text-indigo-700' : 'text-slate-400'}`}>{em.id} · {em.split}</span>
                      <Badge tone={em.status === 'sent' ? 'emerald' : em.status === 'escalated' ? 'amber' : 'slate'}>
                        {em.status}
                      </Badge>
                    </div>
                    <div className="mt-1 truncate text-xs font-semibold text-slate-900">{em.subject}</div>
                    <div className="mt-0.5 flex items-center justify-between text-[11px] text-slate-500">
                      <span className="truncate">{em.sender_name}</span>
                      <span>{em.predicted_category || em.expected_category}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </Card>

          {/* Right review workspace */}
          <div className="min-w-0 space-y-4 lg:col-span-7">
            {!detail ? (
              <EmptyState title="Select an email" description="Choose an email from the queue to inspect or draft a reply." />
            ) : (
              <>
                <Card>
                  <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone="slate">{detail.email.id}</Badge>
                        <Badge tone="indigo">{latestDraft?.category || detail.email.expected_category || 'unclassified'}</Badge>
                        {latestDraft && (
                          <Badge tone={latestDraft.risk_level === 'high' ? 'rose' : latestDraft.risk_level === 'medium' ? 'amber' : 'emerald'}>
                            {latestDraft.risk_level} risk
                          </Badge>
                        )}
                      </div>
                      <CardTitle className="mt-2 text-base">{detail.email.subject}</CardTitle>
                      <CardDescription>
                        From {detail.email.sender_name} ({detail.email.sender_email})
                      </CardDescription>
                    </div>
                    <Button size="sm" loading={drafting} onClick={handleGenerateDraft} className="shrink-0">
                      <Sparkles className="h-3.5 w-3.5" />
                      {latestDraft ? 'Regenerate Draft' : 'Generate Draft'}
                    </Button>
                  </CardHeader>
                  <CardContent>
                    <p className="rounded-xl bg-slate-50 p-3.5 text-xs leading-relaxed text-slate-700 whitespace-pre-wrap">
                      {detail.email.body}
                    </p>
                  </CardContent>
                </Card>

                {latestDraft && (
                  <Card>
                    <CardHeader>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <CardTitle>Structured Draft &amp; Human Review</CardTitle>
                        <Badge tone={latestDraft.kb_status === 'answered' ? 'emerald' : latestDraft.kb_status === 'unavailable' ? 'rose' : 'amber'}>
                          KB: {latestDraft.kb_status}
                        </Badge>
                      </div>
                      <CardDescription>{latestDraft.suggested_next_action}</CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      {latestDraft.evidence.length > 0 && (
                        <div className="space-y-2">
                          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                            Task 1 Knowledge Evidence
                          </div>
                          <div className="flex flex-wrap gap-2">
                            {latestDraft.evidence.map((ev, i) => (
                              <a
                                key={i}
                                href={ev.url}
                                target="_blank"
                                rel="noreferrer"
                                className="evidence-chip"
                              >
                                <span className="truncate">{ev.title}</span>
                                <Badge tone="indigo" className="px-2 py-0 text-[11px]">
                                  {(ev.relevance * 100).toFixed(0)}%
                                </Badge>
                                <ExternalLink className="h-3 w-3 shrink-0 text-indigo-600" />
                              </a>
                            ))}
                          </div>
                        </div>
                      )}

                      <div className="space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <label className="block text-xs font-medium text-slate-700">
                            Draft Reply (edit before sending if corrections are needed)
                          </label>
                          <div className="flex items-center gap-1.5">
                            <Button
                              type="button"
                              size="sm"
                              variant={replyMode === 'edit' ? 'primary' : 'secondary'}
                              onClick={() => setReplyMode('edit')}
                            >
                              Edit
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant={replyMode === 'preview' ? 'primary' : 'secondary'}
                              onClick={() => setReplyMode('preview')}
                            >
                              Preview
                            </Button>
                          </div>
                        </div>
                        {replyMode === 'preview' ? (
                          <div className="answer-surface">
                            <FormattedText text={replyText} />
                          </div>
                        ) : (
                          <textarea
                            rows={9}
                            value={replyText}
                            onChange={(e) => setReplyText(e.target.value)}
                            className="draft-textarea"
                          />
                        )}
                      </div>

                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700">
                          Correction / Audit Reason (optional)
                        </label>
                        <Input
                          value={correctionReason}
                          onChange={(e) => setCorrectionReason(e.target.value)}
                          placeholder="e.g., Clarified Stripe webhook secret or shortened greeting"
                        />
                      </div>

                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <Button
                          size="sm"
                          variant="success"
                          loading={reviewing}
                          onClick={() => handleReview('approve_send')}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Approve &amp; Send
                        </Button>
                        <Button
                          size="sm"
                          loading={reviewing}
                          onClick={() => handleReview('edit_send')}
                        >
                          <Send className="h-3.5 w-3.5" />
                          Edit &amp; Send
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          loading={reviewing}
                          onClick={() => handleReview('escalate')}
                        >
                          <AlertTriangle className="h-3.5 w-3.5" />
                          Escalate
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          loading={reviewing}
                          onClick={() => handleReview('reject')}
                        >
                          <XCircle className="h-3.5 w-3.5" />
                          Reject
                        </Button>
                      </div>

                      {detail.sent.length > 0 && (
                        <div className="outbox-banner">
                          <div className="flex items-center gap-2 min-w-0">
                            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                            <span className="truncate">
                              <strong>Outbox Delivered:</strong> {detail.sent[0].id} · {detail.sent[0].created_at}
                            </span>
                          </div>
                          <button type="button" onClick={handleFlagQualityDrop} className="btn-outline-danger">
                            Flag Quality Drop
                          </button>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {tab === 'autonomy' && autonomy && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {autonomy.categories.map((cat) => {
            const pct = Math.min(100, Math.round((cat.consecutive_unedited_count / autonomy.threshold) * 100));
            return (
              <Card key={cat.category}>
                <CardContent className="space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-slate-900">{cat.category}</span>
                    {cat.safety_locked ? (
                      <Badge tone="rose">
                        <Lock className="h-3 w-3" />
                        Safety-Locked (Human Review Required)
                      </Badge>
                    ) : cat.eligible ? (
                      <Badge tone="emerald">Eligible for Autonomy</Badge>
                    ) : (
                      <Badge tone="slate">Learning ({cat.consecutive_unedited_count}/{autonomy.threshold})</Badge>
                    )}
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className={`h-full transition-all ${cat.safety_locked ? 'bg-rose-400' : 'bg-indigo-600'}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span>{cat.consecutive_unedited_count} consecutive unedited approvals</span>
                    {!cat.safety_locked && (
                      <Button
                        size="sm"
                        variant={cat.auto_send_enabled ? 'danger' : 'secondary'}
                        disabled={!cat.eligible}
                        onClick={() => handleToggleAutonomy(cat.category, !cat.auto_send_enabled)}
                      >
                        {cat.auto_send_enabled ? 'Disable Auto-Send' : 'Enable Auto-Send'}
                      </Button>
                    )}
                  </div>
                  {cat.last_reset_reason && (
                    <p className="text-[11px] text-amber-700">{cat.last_reset_reason}</p>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {tab === 'feedback' && analytics && (
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Closed-Loop Learned Rules ({learnedRules.length})</CardTitle>
              <CardDescription>
                Extracted automatically from human edits &amp; rejections. Applied to future drafts and reversible in one click.
              </CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              {learnedRules.length === 0 ? (
                <div className="p-4 text-xs text-slate-500">
                  No learned rules yet. Use &ldquo;Edit &amp; Send&rdquo; with a correction reason on any email to teach the agent.
                </div>
              ) : (
                <div className="divide-y divide-slate-100">
                  {learnedRules.map((rule) => (
                    <div key={rule.id} className="flex flex-col gap-2 px-4 py-3 text-xs sm:flex-row sm:items-center sm:justify-between">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge tone={rule.is_active ? 'emerald' : 'slate'}>
                            {rule.is_active ? 'Active' : 'Disabled (Undone)'}
                          </Badge>
                          <Badge tone="indigo">{rule.category}</Badge>
                          <span className="font-mono text-[11px] text-slate-400">
                            {rule.id} · {rule.hit_count} hits
                          </span>
                        </div>
                        <p className="text-slate-700">{rule.guidance_text}</p>
                      </div>
                      <Button
                        size="sm"
                        variant={rule.is_active ? 'secondary' : 'primary'}
                        onClick={() => handleToggleRule(rule.id, !rule.is_active)}
                      >
                        {rule.is_active ? 'Undo Rule' : 'Re-enable'}
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Human Feedback &amp; Regression Audit</CardTitle>
              <CardDescription>
                Total Reviews: {String(analytics.total_reviews ?? 0)} · Approved Unedited: {String(analytics.approved_unedited ?? 0)} · Human Edit Rate: {String(analytics.human_edit_rate_pct ?? 0)}%
              </CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[600px] text-left text-xs">
                  <thead className="border-b border-slate-100 bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-4 py-3 font-medium">Email</th>
                      <th className="px-4 py-3 font-medium">Category</th>
                      <th className="px-4 py-3 font-medium">Action</th>
                      <th className="px-4 py-3 font-medium">Was Edited</th>
                      <th className="px-4 py-3 font-medium">Prompt</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {((analytics.recent_reviews as Array<Record<string, unknown>>) || []).map((r) => (
                      <tr key={String(r.id)}>
                        <td className="px-4 py-2.5 font-mono">{String(r.email_id)}</td>
                        <td className="px-4 py-2.5">{String(r.category)}</td>
                        <td className="px-4 py-2.5"><Badge tone="slate">{String(r.action)}</Badge></td>
                        <td className="px-4 py-2.5">{r.was_edited ? 'Yes' : 'No'}</td>
                        <td className="px-4 py-2.5 text-slate-500">{String(r.prompt_version)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      <Modal open={newEmailOpen} onClose={() => setNewEmailOpen(false)} title="Simulate Incoming Customer Email">
        <form onSubmit={handleCreateEmail} className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Sender Name *</label>
              <Input value={newSender} onChange={(e) => setNewSender(e.target.value)} required />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Sender Email *</label>
              <Input type="email" value={newSenderEmail} onChange={(e) => setNewSenderEmail(e.target.value)} required />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Subject *</label>
            <Input value={newSubject} onChange={(e) => setNewSubject(e.target.value)} required />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Body *</label>
            <Textarea rows={5} value={newBody} onChange={(e) => setNewBody(e.target.value)} required />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setNewEmailOpen(false)}>Cancel</Button>
            <Button type="submit">Add to Queue</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
