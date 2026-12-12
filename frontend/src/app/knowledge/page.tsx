'use client';

import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Database,
  ExternalLink,
  Image as ImageIcon,
  RefreshCw,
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
import { FormattedText } from '@/components/design-system/FormattedText';
import { useToast } from '@/components/design-system/Toast';
import { apiFetch, TASK1_URL } from '@/lib/api';

function resolveScreenshotUrl(rawUrl: string): string {
  const idx = rawUrl.indexOf('/assets/screenshots/');
  if (idx !== -1) {
    return `${TASK1_URL}${rawUrl.slice(idx)}`;
  }
  return rawUrl.startsWith('/') ? `${TASK1_URL}${rawUrl}` : rawUrl;
}

interface SourceRef {
  title: string;
  url: string;
  section: string;
  relevance: number;
  source_kind: string;
}

interface ImageRef {
  image_url: string;
  alt_text: string;
  vision_description: string;
  confidence: number;
  article_title: string;
}

interface QueryResponse {
  request_id: string;
  answer: string;
  status: 'answered' | 'insufficient_evidence';
  sources: SourceRef[];
  image_references: ImageRef[];
  confidence: number;
  needs_human: boolean;
  escalation_id: string | null;
  mode: string;
  model: string;
  latency_ms: number;
}

interface EscalationItem {
  id: string;
  question: string;
  reason: string;
  status: string;
  created_at: string;
  expert_answers: Array<{
    id: string;
    answer: string;
    approved_by: string;
    version: number;
    scope_note: string;
  }>;
}

interface ArticleSummary {
  id: string;
  title: string;
  category: string;
  url: string;
  image_count: number;
  chunk_count: number;
  updated_at: string;
}

const SAMPLE_QUESTIONS = [
  'What exact pixel dimensions are recommended for the website logo?',
  'How do I connect Stripe and what webhook endpoint is used?',
  'Does Brilliant Directories support natural-language AI semantic search out of the box?',
  'Does Brilliant Directories integrate with Quantum Ledger X9000 ERP?',
];

export default function KnowledgePage() {
  const { pushToast } = useToast();
  const [tab, setTab] = useState<'chat' | 'ingestion' | 'escalations'>('chat');
  const [question, setQuestion] = useState('');
  const [model, setModel] = useState('auto');
  const [querying, setQuerying] = useState(false);
  const [result, setResult] = useState<QueryResponse | null>(null);
  const [serviceError, setServiceError] = useState<string | null>(null);

  const [articles, setArticles] = useState<ArticleSummary[]>([]);
  const [ingestionStatus, setIngestionStatus] = useState<Record<string, unknown> | null>(null);
  const [ingesting, setIngesting] = useState(false);
  const [customDocOpen, setCustomDocOpen] = useState(false);
  const [customTitle, setCustomTitle] = useState('');
  const [customCategory, setCustomCategory] = useState('Agency Policy');
  const [customBody, setCustomBody] = useState('');
  const [savingCustom, setSavingCustom] = useState(false);

  const [escalations, setEscalations] = useState<EscalationItem[]>([]);
  const [resolveTarget, setResolveTarget] = useState<EscalationItem | null>(null);
  const [expertAnswer, setExpertAnswer] = useState('');
  const [approvedBy, setApprovedBy] = useState('Senior Solutions Architect');
  const [supportingUrl, setSupportingUrl] = useState('');
  const [resolving, setResolving] = useState(false);

  const loadMetadata = async () => {
    try {
      const [artRes, ingRes, escRes] = await Promise.all([
        apiFetch<{ articles: ArticleSummary[] }>(`${TASK1_URL}/articles`),
        apiFetch<Record<string, unknown>>(`${TASK1_URL}/ingestion/status`),
        apiFetch<{ escalations: EscalationItem[] }>(`${TASK1_URL}/escalations`),
      ]);
      setArticles(artRes.articles);
      setIngestionStatus(ingRes);
      setEscalations(escRes.escalations);
      setServiceError(null);
    } catch (err) {
      setServiceError(err instanceof Error ? err.message : 'Knowledge Brain service unavailable');
    }
  };

  useEffect(() => {
    loadMetadata();
  }, []);

  const handleAsk = async (e?: React.FormEvent, customQ?: string) => {
    e?.preventDefault();
    const q = (customQ ?? question).trim();
    if (q.length < 3) {
      pushToast('error', 'Validation Error', 'Please enter a question of at least 3 characters.');
      return;
    }
    setQuestion(q);
    setQuerying(true);
    setServiceError(null);
    try {
      const res = await apiFetch<QueryResponse>(`${TASK1_URL}/query`, {
        method: 'POST',
        body: JSON.stringify({ question: q, top_k: 5, model, auto_escalate: true }),
      });
      setResult(res);
      if (res.needs_human) {
        pushToast('info', 'Escalated to Human Expert', `Escalation ${res.escalation_id} created.`);
        loadMetadata();
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Knowledge service unavailable';
      setServiceError(msg);
      pushToast('error', 'Knowledge Brain Unavailable', msg);
    } finally {
      setQuerying(false);
    }
  };

  const triggerIngestion = async (mode: 'seed_corpus' | 'live_sitemap' | 'daily_sync') => {
    setIngesting(true);
    try {
      const res = await apiFetch<{ status: string; added: number; updated: number; unchanged: number; failed: number }>(
        `${TASK1_URL}/ingestion/run`,
        {
          method: 'POST',
          body: JSON.stringify({ mode, max_pages: 15 }),
        }
      );
      pushToast(
        'success',
        `Ingestion (${mode}) ${res.status}`,
        `Added ${res.added}, Updated ${res.updated}, Unchanged ${res.unchanged}, Failed ${res.failed}`
      );
      await loadMetadata();
    } catch (err) {
      pushToast('error', 'Ingestion Failed', err instanceof Error ? err.message : 'Error');
    } finally {
      setIngesting(false);
    }
  };

  const submitResolve = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resolveTarget || expertAnswer.trim().length < 5) {
      pushToast('error', 'Validation Error', 'Expert answer must be at least 5 characters.');
      return;
    }
    setResolving(true);
    try {
      await apiFetch(`${TASK1_URL}/escalations/${resolveTarget.id}/resolve`, {
        method: 'POST',
        body: JSON.stringify({
          answer: expertAnswer.trim(),
          approved_by: approvedBy.trim() || 'Senior Architect',
          supporting_urls: supportingUrl.trim() ? [supportingUrl.trim()] : [],
        }),
      });
      pushToast('success', 'Escalation Resolved', 'Versioned expert answer added to retrieval store.');
      setResolveTarget(null);
      setExpertAnswer('');
      setSupportingUrl('');
      await loadMetadata();
    } catch (err) {
      pushToast('error', 'Resolution Failed', err instanceof Error ? err.message : 'Error');
    } finally {
      setResolving(false);
    }
  };

  const submitCustomDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (customTitle.trim().length < 3 || customBody.trim().length < 20) {
      pushToast('error', 'Validation Error', 'Title (>=3 chars) and Markdown body (>=20 chars) are required.');
      return;
    }
    setSavingCustom(true);
    try {
      await apiFetch(`${TASK1_URL}/articles/custom`, {
        method: 'POST',
        body: JSON.stringify({
          title: customTitle.trim(),
          category: customCategory.trim() || 'Custom Knowledge',
          body_markdown: customBody.trim(),
        }),
      });
      pushToast('success', 'Custom Knowledge Added', 'Indexed immediately into Knowledge Brain.');
      setCustomDocOpen(false);
      setCustomTitle('');
      setCustomBody('');
      await loadMetadata();
    } catch (err) {
      pushToast('error', 'Failed to Save Document', err instanceof Error ? err.message : 'Error');
    } finally {
      setSavingCustom(false);
    }
  };

  const openEscCount = escalations.filter((e) => e.status === 'open').length;

  return (
    <div className="space-y-5">
      {serviceError && (
        <div className="flex flex-col gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 shrink-0 text-rose-600" />
            <span>
              <strong>Knowledge service unavailable:</strong> {serviceError} (Expected on {TASK1_URL})
            </span>
          </div>
          <Button size="sm" variant="secondary" onClick={loadMetadata}>
            Retry Connection
          </Button>
        </div>
      )}

      {/* Sub-navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        <Button variant={tab === 'chat' ? 'primary' : 'secondary'} size="sm" onClick={() => setTab('chat')}>
          <BookOpen className="h-3.5 w-3.5" />
          Knowledge Chat
        </Button>
        <Button
          variant={tab === 'ingestion' ? 'primary' : 'secondary'}
          size="sm"
          onClick={() => setTab('ingestion')}
        >
          <Database className="h-3.5 w-3.5" />
          Ingestion &amp; Corpus ({articles.length})
        </Button>
        <Button
          variant={tab === 'escalations' ? 'primary' : 'secondary'}
          size="sm"
          onClick={() => setTab('escalations')}
        >
          <AlertTriangle className="h-3.5 w-3.5" />
          Human Escalations ({openEscCount} open)
        </Button>
      </div>

      {tab === 'chat' && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <div className="min-w-0 space-y-4 lg:col-span-8">
            <Card>
              <CardHeader>
                <CardTitle>Ask the Knowledge Brain</CardTitle>
                <CardDescription>
                  Hybrid vector + FTS5 + screenshot-aware retrieval with automatic abstention &amp; escalation
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <form onSubmit={(e) => handleAsk(e)} className="space-y-3">
                  <div className="flex flex-col gap-3 sm:flex-row">
                    <Input
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      placeholder="Ask about Brilliant Directories setup, screenshots, limits, or integrations..."
                      aria-label="Knowledge question"
                    />
                    <Select
                      value={model}
                      onChange={(e) => setModel(e.target.value)}
                      aria-label="Claude model"
                      className="sm:w-56"
                    >
                      <option value="auto">Auto-Routed (Haiku / Sonnet)</option>
                      <option value="claude-sonnet-4-20250514">Claude Sonnet 4</option>
                      <option value="claude-3-5-haiku-20241022">Claude 3.5 Haiku</option>
                    </Select>
                    <Button type="submit" loading={querying} className="shrink-0">
                      <Send className="h-4 w-4" />
                      Ask
                    </Button>
                  </div>
                </form>

                <div className="flex flex-wrap gap-2">
                  {SAMPLE_QUESTIONS.map((sq) => (
                    <button
                      key={sq}
                      type="button"
                      onClick={() => handleAsk(undefined, sq)}
                      className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left text-xs text-slate-600 hover:border-indigo-300 hover:bg-indigo-50/60 hover:text-indigo-700 cursor-pointer"
                    >
                      {sq}
                    </button>
                  ))}
                </div>
              </CardContent>
            </Card>

            {result ? (
              <Card>
                <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={result.status === 'answered' ? 'emerald' : 'amber'}>
                      {result.status === 'answered' ? (
                        <CheckCircle2 className="h-3 w-3" />
                      ) : (
                        <AlertTriangle className="h-3 w-3" />
                      )}
                      {result.status === 'answered' ? 'Grounded Answer' : 'Insufficient Evidence — Escalated'}
                    </Badge>
                    <Badge tone="slate">Confidence {(result.confidence * 100).toFixed(0)}%</Badge>
                    <Badge tone="indigo">{result.latency_ms} ms</Badge>
                  </div>
                  <span className="text-[11px] text-slate-400">
                    {result.mode} · {result.model}
                  </span>
                </CardHeader>
                <CardContent className="space-y-5">
                  <div className="answer-surface">
                    <FormattedText text={result.answer} />
                  </div>

                  {result.needs_human && result.escalation_id && (
                    <div className="flex flex-col gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900 sm:flex-row sm:items-center sm:justify-between">
                      <span>
                        Escalation <strong>{result.escalation_id}</strong> created for human specialist review.
                      </span>
                      <Button size="sm" variant="secondary" onClick={() => setTab('escalations')}>
                        View Escalations
                      </Button>
                    </div>
                  )}

                  {result.image_references.length > 0 && (
                    <div className="space-y-2.5">
                      <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                        <ImageIcon className="h-3.5 w-3.5 text-indigo-600" />
                        Multimodal Screenshot Evidence
                      </h4>
                      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                        {result.image_references.map((img, i) => {
                          const resolvedSrc = resolveScreenshotUrl(img.image_url);
                          return (
                            <div key={i} className="screenshot-card">
                              <a
                                href={resolvedSrc}
                                target="_blank"
                                rel="noreferrer"
                                className="block screenshot-frame"
                                title="Open full screenshot"
                              >
                                <img
                                  src={resolvedSrc}
                                  alt={img.alt_text || 'Screenshot evidence'}
                                  className="screenshot-img"
                                />
                              </a>
                              <div className="p-3.5 space-y-1.5">
                                <div className="flex items-center justify-between gap-2">
                                  <p className="text-xs font-semibold text-slate-900">{img.article_title}</p>
                                  <Badge tone="indigo">{Math.round((img.confidence || 0) * 100)}%</Badge>
                                </div>
                                <p className="text-[11px] leading-relaxed text-slate-600">{img.vision_description}</p>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </CardContent>
              </Card>
            ) : (
              <EmptyState
                icon={<BookOpen className="h-8 w-8" />}
                title="Ready to search Brilliant Directories knowledge"
                description="Try one of the sample questions above—including screenshot-specific questions or an out-of-knowledge question to trigger escalation."
              />
            )}
          </div>

          <div className="min-w-0 space-y-4 lg:col-span-4">
            <Card>
              <CardHeader>
                <CardTitle>Cited Sources ({result?.sources.length || 0})</CardTitle>
                <CardDescription>Articles and expert answers supporting the response</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {!result || result.sources.length === 0 ? (
                  <p className="text-xs text-slate-500">Citations will appear here after running a query.</p>
                ) : (
                  result.sources.map((src, idx) => (
                    <div key={idx} className="rounded-xl border border-slate-200 p-3 space-y-1.5">
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-900">{src.title}</span>
                        <Badge tone={src.source_kind === 'expert_answer' ? 'emerald' : 'indigo'}>
                          {(src.relevance * 100).toFixed(0)}%
                        </Badge>
                      </div>
                      <p className="text-[11px] text-slate-500">Section: {src.section}</p>
                      <a
                        href={src.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-indigo-600 hover:underline break-all"
                      >
                        Source URL
                        <ExternalLink className="h-3 w-3 shrink-0" />
                      </a>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {tab === 'ingestion' && (
        <div className="space-y-4">
          <Card>
            <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle>Ingestion &amp; Daily Incremental Sync</CardTitle>
                <CardDescription>
                  Target Sitemap: {String(ingestionStatus?.sitemap_url || 'https://support.brilliantdirectories.com/support/sitemap.xml')}
                </CardDescription>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" onClick={() => setCustomDocOpen(true)}>
                  Add Custom Doc
                </Button>
                <Button size="sm" variant="secondary" loading={ingesting} onClick={() => triggerIngestion('seed_corpus')}>
                  <RefreshCw className="h-3.5 w-3.5" />
                  Sync Seed Corpus
                </Button>
                <Button size="sm" variant="secondary" loading={ingesting} onClick={() => triggerIngestion('daily_sync')}>
                  Run Daily Diff
                </Button>
                <Button size="sm" loading={ingesting} onClick={() => triggerIngestion('live_sitemap')}>
                  Crawl Live Sitemap
                </Button>
              </div>
            </CardHeader>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-left text-xs">
                  <thead className="border-b border-slate-100 bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-4 py-3 font-medium">Article Title</th>
                      <th className="px-4 py-3 font-medium">Category</th>
                      <th className="px-4 py-3 font-medium">Chunks</th>
                      <th className="px-4 py-3 font-medium">Screenshots</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {articles.map((art) => (
                      <tr key={art.id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3 font-medium text-slate-900">{art.title}</td>
                        <td className="px-4 py-3">
                          <Badge tone="slate">{art.category}</Badge>
                        </td>
                        <td className="px-4 py-3 text-slate-600">{art.chunk_count}</td>
                        <td className="px-4 py-3 text-slate-600">{art.image_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {tab === 'escalations' && (
        <div className="space-y-3">
          {escalations.length === 0 ? (
            <EmptyState
              icon={<CheckCircle2 className="h-8 w-8 text-emerald-500" />}
              title="No escalations yet"
              description="Ask an unsupported question in Knowledge Chat to trigger an automatic human escalation."
            />
          ) : (
            escalations.map((esc) => (
              <Card key={esc.id}>
                <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={esc.status === 'open' ? 'amber' : 'emerald'}>{esc.status}</Badge>
                      <span className="text-xs font-mono text-slate-400">{esc.id}</span>
                    </div>
                    <h4 className="text-sm font-semibold text-slate-900">{esc.question}</h4>
                    <p className="text-xs text-slate-500">Reason: {esc.reason}</p>
                    {esc.expert_answers.map((ans) => (
                      <div key={ans.id} className="mt-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
                        <div className="font-semibold">
                          Expert Answer v{ans.version} (by {ans.approved_by})
                        </div>
                        <p className="mt-1">{ans.answer}</p>
                      </div>
                    ))}
                  </div>
                  {esc.status === 'open' && (
                    <Button size="sm" onClick={() => setResolveTarget(esc)} className="shrink-0">
                      Resolve &amp; Index
                    </Button>
                  )}
                </CardContent>
              </Card>
            ))
          )}
        </div>
      )}

      <Modal
        open={Boolean(resolveTarget)}
        onClose={() => setResolveTarget(null)}
        title="Resolve Escalation with Expert Knowledge"
        subtitle={resolveTarget?.question}
      >
        <form onSubmit={submitResolve} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Approved Answer <span className="text-rose-500">*</span>
            </label>
            <Textarea
              rows={4}
              value={expertAnswer}
              onChange={(e) => setExpertAnswer(e.target.value)}
              placeholder="Provide the verified solution or official limitation..."
              required
            />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Approved By</label>
              <Input value={approvedBy} onChange={(e) => setApprovedBy(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Supporting URL (optional)</label>
              <Input
                value={supportingUrl}
                onChange={(e) => setSupportingUrl(e.target.value)}
                placeholder="https://support.brilliantdirectories.com/..."
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setResolveTarget(null)}>
              Cancel
            </Button>
            <Button type="submit" loading={resolving}>
              Save Versioned Answer
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={customDocOpen}
        onClose={() => setCustomDocOpen(false)}
        title="Add Custom Knowledge Base Document"
        subtitle="Plug in company policies, SLAs, or internal product docs"
      >
        <form onSubmit={submitCustomDoc} className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Title *</label>
              <Input
                value={customTitle}
                onChange={(e) => setCustomTitle(e.target.value)}
                placeholder="Agency SLA & Hotfix Policy"
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Category</label>
              <Input
                value={customCategory}
                onChange={(e) => setCustomCategory(e.target.value)}
                placeholder="Agency Policy"
              />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Markdown Content *</label>
            <Textarea
              rows={5}
              value={customBody}
              onChange={(e) => setCustomBody(e.target.value)}
              placeholder="## SLA Policy&#10;Production outages receive a 15-minute response SLA..."
              required
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setCustomDocOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={savingCustom}>
              Index Document
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
