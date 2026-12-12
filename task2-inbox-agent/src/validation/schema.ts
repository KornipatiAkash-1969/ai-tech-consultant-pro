import { EMAIL_CATEGORIES, EmailCategory } from '../db/database';

export interface ValidationSuccess<T> {
  success: true;
  data: T;
}

export interface ValidationFailure {
  success: false;
  error: string;
}

export type ValidationResult<T> = ValidationSuccess<T> | ValidationFailure;

export interface KnowledgeSource {
  title: string;
  url: string;
  section: string;
  relevance: number;
  source_kind: string;
}

export interface KnowledgeQueryResponse {
  request_id: string;
  answer: string;
  status: 'answered' | 'insufficient_evidence';
  sources: KnowledgeSource[];
  image_references: Array<Record<string, unknown>>;
  confidence: number;
  needs_human: boolean;
  escalation_id: string | null;
  mode?: string;
  model?: string;
}

export interface DraftOutput {
  category: EmailCategory;
  urgency: 'low' | 'medium' | 'high';
  risk_level: 'low' | 'medium' | 'high';
  summary: string;
  suggested_reply: string;
  evidence: Array<{ title: string; url: string; relevance: number }>;
  kb_status: 'answered' | 'insufficient_evidence' | 'unavailable';
  kb_escalation_id: string | null;
  needs_human_approval: boolean;
  suggested_next_action: string;
}

export function validateKnowledgeResponse(raw: unknown): ValidationResult<KnowledgeQueryResponse> {
  if (!raw || typeof raw !== 'object') {
    return { success: false, error: 'Response must be an object' };
  }
  const obj = raw as Record<string, unknown>;
  if (typeof obj.request_id !== 'string' || typeof obj.answer !== 'string') {
    return { success: false, error: 'Missing request_id or answer' };
  }
  if (obj.status !== 'answered' && obj.status !== 'insufficient_evidence') {
    return { success: false, error: 'Invalid status' };
  }
  if (!Array.isArray(obj.sources) || typeof obj.confidence !== 'number' || typeof obj.needs_human !== 'boolean') {
    return { success: false, error: 'Invalid sources, confidence, or needs_human' };
  }
  const sources: KnowledgeSource[] = obj.sources.map((s) => {
    const item = (s || {}) as Record<string, unknown>;
    return {
      title: String(item.title ?? ''),
      url: String(item.url ?? ''),
      section: String(item.section ?? ''),
      relevance: Number(item.relevance ?? 0),
      source_kind: String(item.source_kind ?? 'article'),
    };
  });
  return {
    success: true,
    data: {
      request_id: obj.request_id,
      answer: obj.answer,
      status: obj.status,
      sources,
      image_references: Array.isArray(obj.image_references)
        ? (obj.image_references as Array<Record<string, unknown>>)
        : [],
      confidence: obj.confidence,
      needs_human: obj.needs_human,
      escalation_id: typeof obj.escalation_id === 'string' ? obj.escalation_id : null,
      mode: typeof obj.mode === 'string' ? obj.mode : undefined,
      model: typeof obj.model === 'string' ? obj.model : undefined,
    },
  };
}

export function validateDraftOutput(raw: unknown): ValidationResult<DraftOutput> {
  if (!raw || typeof raw !== 'object') {
    return { success: false, error: 'Draft must be an object' };
  }
  const obj = raw as Record<string, unknown>;
  if (!EMAIL_CATEGORIES.includes(obj.category as EmailCategory)) {
    return { success: false, error: 'Invalid category' };
  }
  if (obj.urgency !== 'low' && obj.urgency !== 'medium' && obj.urgency !== 'high') {
    return { success: false, error: 'Invalid urgency' };
  }
  if (obj.risk_level !== 'low' && obj.risk_level !== 'medium' && obj.risk_level !== 'high') {
    return { success: false, error: 'Invalid risk_level' };
  }
  if (typeof obj.summary !== 'string' || obj.summary.trim().length < 5) {
    return { success: false, error: 'Summary must be at least 5 characters' };
  }
  if (typeof obj.suggested_reply !== 'string' || obj.suggested_reply.trim().length < 10) {
    return { success: false, error: 'suggested_reply must be at least 10 characters' };
  }
  if (
    obj.kb_status !== 'answered' &&
    obj.kb_status !== 'insufficient_evidence' &&
    obj.kb_status !== 'unavailable'
  ) {
    return { success: false, error: 'Invalid kb_status' };
  }
  if (typeof obj.needs_human_approval !== 'boolean' || !Array.isArray(obj.evidence)) {
    return { success: false, error: 'Invalid needs_human_approval or evidence' };
  }
  return {
    success: true,
    data: {
      category: obj.category as EmailCategory,
      urgency: obj.urgency,
      risk_level: obj.risk_level,
      summary: obj.summary.trim(),
      suggested_reply: obj.suggested_reply.trim(),
      evidence: obj.evidence.map((e) => {
        const x = (e || {}) as Record<string, unknown>;
        return {
          title: String(x.title ?? ''),
          url: String(x.url ?? ''),
          relevance: Number(x.relevance ?? 0),
        };
      }),
      kb_status: obj.kb_status,
      kb_escalation_id: typeof obj.kb_escalation_id === 'string' ? obj.kb_escalation_id : null,
      needs_human_approval: obj.needs_human_approval,
      suggested_next_action: String(obj.suggested_next_action ?? ''),
    },
  };
}

export function validateCreateEmail(raw: unknown): ValidationResult<{
  sender_name: string;
  sender_email: string;
  subject: string;
  body: string;
}> {
  if (!raw || typeof raw !== 'object') return { success: false, error: 'Body must be JSON object' };
  const obj = raw as Record<string, unknown>;
  const sender_name = String(obj.sender_name ?? '').trim();
  const sender_email = String(obj.sender_email ?? '').trim();
  const subject = String(obj.subject ?? '').trim();
  const body = String(obj.body ?? '').trim();
  if (sender_name.length < 2) return { success: false, error: 'sender_name is required (min 2 chars)' };
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(sender_email)) {
    return { success: false, error: 'Valid sender_email is required' };
  }
  if (subject.length < 3) return { success: false, error: 'subject is required (min 3 chars)' };
  if (body.length < 5) return { success: false, error: 'body is required (min 5 chars)' };
  return { success: true, data: { sender_name, sender_email, subject, body } };
}

export function validateReviewPayload(raw: unknown): ValidationResult<{
  action: 'approve_send' | 'edit_send' | 'reject' | 'escalate';
  final_reply: string;
  correction_reason: string;
  reviewer: string;
  idempotency_key?: string;
}> {
  if (!raw || typeof raw !== 'object') return { success: false, error: 'Body must be JSON object' };
  const obj = raw as Record<string, unknown>;
  const action = obj.action;
  if (action !== 'approve_send' && action !== 'edit_send' && action !== 'reject' && action !== 'escalate') {
    return { success: false, error: 'action must be approve_send, edit_send, reject, or escalate' };
  }
  return {
    success: true,
    data: {
      action,
      final_reply: String(obj.final_reply ?? ''),
      correction_reason: String(obj.correction_reason ?? ''),
      reviewer: String(obj.reviewer ?? 'Support Lead').trim() || 'Support Lead',
      idempotency_key: typeof obj.idempotency_key === 'string' ? obj.idempotency_key : undefined,
    },
  };
}

export function validatePromptPayload(raw: unknown): ValidationResult<{
  version: string;
  system_instruction: string;
  notes: string;
  activate: boolean;
}> {
  if (!raw || typeof raw !== 'object') return { success: false, error: 'Body must be JSON object' };
  const obj = raw as Record<string, unknown>;
  const version = String(obj.version ?? '').trim();
  const system_instruction = String(obj.system_instruction ?? '').trim();
  const notes = String(obj.notes ?? '').trim();
  if (version.length < 2 || system_instruction.length < 10 || notes.length < 3) {
    return { success: false, error: 'version, system_instruction (>=10 chars), and notes (>=3 chars) are required' };
  }
  return {
    success: true,
    data: {
      version,
      system_instruction,
      notes,
      activate: obj.activate === undefined ? true : Boolean(obj.activate),
    },
  };
}
