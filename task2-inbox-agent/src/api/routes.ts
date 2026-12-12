import crypto from 'node:crypto';
import express, { Request, Response } from 'express';
import { config } from '../config';
import { EMAIL_CATEGORIES, EmailCategory, getDb, SAFETY_LOCKED_CATEGORIES } from '../db/database';
import { generateEmailDraft } from '../drafting/generator';
import { redactPiiForLogs } from '../email/classifier';
import { recordReviewForAutonomy } from '../feedback/autonomy';
import {
  extractLearnedRuleFromEdit,
  getActiveLearnedRules,
  incrementLearnedRuleHits,
  listAllLearnedRules,
  revokeAutonomyOnQualityDrop,
  toggleLearnedRule,
} from '../feedback/learning';
import { KnowledgeClient } from '../knowledge-client/client';
import { validateCreateEmail, validatePromptPayload, validateReviewPayload } from '../validation/schema';

export function createInboxRouter(knowledgeClient = new KnowledgeClient()): express.Router {
  const router = express.Router();

  router.get('/health', async (_req: Request, res: Response) => {
    const db = getDb();
    const kb = await knowledgeClient.checkHealth();
    const totalEmails = (db.prepare('SELECT COUNT(*) AS c FROM emails').get() as { c: number }).c;
    const draftedCount = (db.prepare('SELECT COUNT(*) AS c FROM email_drafts').get() as { c: number }).c;
    const sentCount = (db.prepare('SELECT COUNT(*) AS c FROM sent_emails').get() as { c: number }).c;
    res.json({
      status: 'ok',
      service: 'task2-inbox-agent',
      mode: config.hasAnthropicKey ? 'anthropic' : 'local_fallback',
      knowledge_brain_reachable: kb.reachable,
      knowledge_brain_error: kb.error || null,
      total_emails: totalEmails,
      drafts_generated: draftedCount,
      emails_sent_simulated: sentCount,
    });
  });

  router.get('/emails', (req: Request, res: Response) => {
    const db = getDb();
    const status = typeof req.query.status === 'string' ? req.query.status : '';
    const category = typeof req.query.category === 'string' ? req.query.category : '';
    const split = typeof req.query.split === 'string' ? req.query.split : '';

    const clauses: string[] = [];
    const args: string[] = [];
    if (status) {
      clauses.push('e.status = ?');
      args.push(status);
    }
    if (split) {
      clauses.push('e.split = ?');
      args.push(split);
    }
    const whereSql = clauses.length ? `WHERE ${clauses.join(' AND ')}` : '';

    const rows = db
      .prepare(
        `
      SELECT e.*,
        (SELECT d.id FROM email_drafts d WHERE d.email_id = e.id ORDER BY d.created_at DESC LIMIT 1) AS latest_draft_id,
        (SELECT d.category FROM email_drafts d WHERE d.email_id = e.id ORDER BY d.created_at DESC LIMIT 1) AS predicted_category,
        (SELECT d.risk_level FROM email_drafts d WHERE d.email_id = e.id ORDER BY d.created_at DESC LIMIT 1) AS predicted_risk,
        (SELECT d.kb_status FROM email_drafts d WHERE d.email_id = e.id ORDER BY d.created_at DESC LIMIT 1) AS kb_status
      FROM emails e
      ${whereSql}
      ORDER BY e.id ASC
    `
      )
      .all(...args) as Array<Record<string, unknown>>;

    const filtered = category
      ? rows.filter((r) => (r.predicted_category || r.expected_category) === category)
      : rows;
    res.json({ emails: filtered, total: filtered.length });
  });

  router.post('/emails', (req: Request, res: Response) => {
    const parsed = validateCreateEmail(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: parsed.error });
      return;
    }
    const db = getDb();
    const id = `EM-${crypto.randomUUID().slice(0, 8).toUpperCase()}`;
    const now = new Date().toISOString();
    db.prepare(`
      INSERT INTO emails (id, split, sender_name, sender_email, subject, body, status, created_at)
      VALUES (?, 'live', ?, ?, ?, ?, 'pending', ?)
    `).run(id, parsed.data.sender_name, parsed.data.sender_email, parsed.data.subject, parsed.data.body, now);
    const created = db.prepare('SELECT * FROM emails WHERE id = ?').get(id);
    res.status(201).json({ email: created });
  });

  router.get('/emails/:id', (req: Request, res: Response) => {
    const db = getDb();
    const email = db.prepare('SELECT * FROM emails WHERE id = ?').get(req.params.id) as
      | Record<string, unknown>
      | undefined;
    if (!email) {
      res.status(404).json({ error: 'Email not found' });
      return;
    }
    const drafts = db
      .prepare('SELECT * FROM email_drafts WHERE email_id = ? ORDER BY created_at DESC')
      .all(req.params.id) as Array<Record<string, unknown>>;
    const formattedDrafts = drafts.map((d) => ({
      ...d,
      evidence: JSON.parse(String(d.evidence_json || '[]')),
      needs_human_approval: Boolean(d.needs_human_approval),
    }));
    const reviews = db
      .prepare('SELECT * FROM review_actions WHERE email_id = ? ORDER BY created_at DESC')
      .all(req.params.id);
    const sent = db
      .prepare('SELECT * FROM sent_emails WHERE email_id = ? ORDER BY created_at DESC')
      .all(req.params.id);
    res.json({ email, drafts: formattedDrafts, reviews, sent });
  });

  router.post('/emails/:id/draft', async (req: Request, res: Response) => {
    const db = getDb();
    const email = db.prepare('SELECT * FROM emails WHERE id = ?').get(req.params.id) as
      | { id: string; sender_name: string; sender_email: string; subject: string; body: string }
      | undefined;
    if (!email) {
      res.status(404).json({ error: 'Email not found' });
      return;
    }

    const activePrompt = db
      .prepare('SELECT version, system_instruction FROM prompt_versions WHERE is_active = 1 ORDER BY created_at DESC LIMIT 1')
      .get() as { version: string; system_instruction: string } | undefined;

    const activeRules = getActiveLearnedRules(db);
    const enabledCategories = new Set(
      (
        db
          .prepare('SELECT category FROM autonomy_counters WHERE auto_send_enabled = 1 AND safety_locked = 0')
          .all() as Array<{ category: EmailCategory }>
      ).map((r) => r.category)
    );

    const modelOverride = typeof req.body?.model === 'string' ? req.body.model : 'auto';
    const result = await generateEmailDraft({
      senderName: email.sender_name,
      subject: email.subject,
      body: email.body,
      promptInstruction:
        activePrompt?.system_instruction ||
        'Draft concise, grounded support responses using Knowledge Brain evidence.',
      knowledgeClient,
      modelOverride,
      learnedRules: activeRules,
      categoryAutoSendAllowed: true,
    });
    if (result.applied_rule_ids.length > 0) {
      incrementLearnedRuleHits(db, result.applied_rule_ids);
    }

    const draftId = `DRF-${crypto.randomUUID().slice(0, 10)}`;
    const now = new Date().toISOString();
    const d = result.draft;
    const canAutoSend =
      enabledCategories.has(d.category) &&
      !SAFETY_LOCKED_CATEGORIES.has(d.category) &&
      d.kb_status === 'answered' &&
      d.risk_level === 'low';
    if (canAutoSend) {
      d.needs_human_approval = false;
    } else {
      d.needs_human_approval = true;
    }

    db.prepare(`
      INSERT INTO email_drafts (
        id, email_id, category, urgency, risk_level, summary, suggested_reply,
        evidence_json, kb_status, kb_escalation_id, needs_human_approval,
        suggested_next_action, model, mode, prompt_version, schema_valid,
        latency_ms, cost_usd, created_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(
      draftId,
      email.id,
      d.category,
      d.urgency,
      d.risk_level,
      d.summary,
      d.suggested_reply,
      JSON.stringify(d.evidence),
      d.kb_status,
      d.kb_escalation_id,
      d.needs_human_approval ? 1 : 0,
      d.suggested_next_action,
      result.model,
      result.mode,
      activePrompt?.version || 'v1.0',
      result.schema_valid ? 1 : 0,
      result.latency_ms,
      result.cost_usd,
      now
    );

    let autoSentRecord: Record<string, unknown> | null = null;
    if (canAutoSend) {
      const sentId = `SND-${crypto.randomUUID().slice(0, 10)}`;
      const autoKey = `auto:${email.id}:${draftId}`;
      db.prepare(`
        INSERT INTO sent_emails (id, email_id, draft_id, idempotency_key, final_body, delivery_mode, created_at)
        VALUES (?, ?, ?, ?, ?, 'autonomous_outbox', ?)
      `).run(sentId, email.id, draftId, autoKey, d.suggested_reply, now);
      autoSentRecord = db.prepare('SELECT * FROM sent_emails WHERE id = ?').get(sentId) as Record<string, unknown>;
      db.prepare("UPDATE emails SET status = 'auto_sent' WHERE id = ?").run(email.id);
    } else {
      const nextStatus = d.kb_status === 'insufficient_evidence' ? 'escalated' : 'drafted';
      db.prepare('UPDATE emails SET status = ? WHERE id = ?').run(nextStatus, email.id);
    }

    res.json({
      draft_id: draftId,
      email_id: email.id,
      draft: d,
      model: result.model,
      routing_reason: result.routing_reason,
      applied_rule_ids: result.applied_rule_ids,
      mode: result.mode,
      prompt_version: activePrompt?.version || 'v1.0',
      latency_ms: result.latency_ms,
      cost_usd: result.cost_usd,
      estimated_claude_cost_usd: result.estimated_claude_cost_usd,
      kb_error: result.kb_error || null,
      eligible_for_auto_send: canAutoSend,
      auto_sent: Boolean(autoSentRecord),
      sent_record: autoSentRecord,
      pii_safe_log: redactPiiForLogs(d.summary),
    });
  });

  router.post('/emails/:id/review', (req: Request, res: Response) => {
    const parsed = validateReviewPayload(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: parsed.error });
      return;
    }
    const db = getDb();
    const email = db.prepare('SELECT * FROM emails WHERE id = ?').get(req.params.id) as
      | { id: string }
      | undefined;
    if (!email) {
      res.status(404).json({ error: 'Email not found' });
      return;
    }
    const latestDraft = db
      .prepare('SELECT * FROM email_drafts WHERE email_id = ? ORDER BY created_at DESC LIMIT 1')
      .get(req.params.id) as
      | { id: string; category: EmailCategory; suggested_reply: string }
      | undefined;
    if (!latestDraft) {
      res.status(400).json({ error: 'Generate a draft before reviewing' });
      return;
    }

    const { action, final_reply, correction_reason, reviewer, idempotency_key } = parsed.data;
    const idemKey = idempotency_key || `${req.params.id}:${latestDraft.id}:${action}`;

    if (action === 'approve_send' || action === 'edit_send') {
      const existingSend = db
        .prepare('SELECT * FROM sent_emails WHERE idempotency_key = ?')
        .get(idemKey) as Record<string, unknown> | undefined;
      if (existingSend) {
        res.json({
          duplicate_prevented: true,
          sent_record: existingSend,
          message: 'Duplicate send prevented by idempotency key.',
        });
        return;
      }
    }

    const finalBody =
      action === 'approve_send'
        ? final_reply.trim() || latestDraft.suggested_reply
        : final_reply.trim();

    if (action === 'edit_send' && !finalBody) {
      res.status(400).json({ error: 'Edited reply cannot be empty when using edit_send.' });
      return;
    }

    const now = new Date().toISOString();
    const { wasEdited, state } = recordReviewForAutonomy({
      db,
      category: latestDraft.category,
      action,
      suggestedReply: latestDraft.suggested_reply,
      finalSentReply: finalBody,
    });

    const reviewId = `REV-${crypto.randomUUID().slice(0, 10)}`;
    db.prepare(`
      INSERT INTO review_actions (id, email_id, draft_id, action, edited_reply, final_sent_reply, correction_reason, reviewer, was_edited, created_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(
      reviewId,
      email.id,
      latestDraft.id,
      action,
      action === 'edit_send' ? finalBody : '',
      action === 'approve_send' || action === 'edit_send' ? finalBody : '',
      correction_reason,
      reviewer,
      wasEdited ? 1 : 0,
      now
    );

    let sentRecord: Record<string, unknown> | null = null;
    if (action === 'approve_send' || action === 'edit_send') {
      const sentId = `SND-${crypto.randomUUID().slice(0, 10)}`;
      db.prepare(`
        INSERT INTO sent_emails (id, email_id, draft_id, idempotency_key, final_body, delivery_mode, created_at)
        VALUES (?, ?, ?, ?, ?, 'simulated_outbox', ?)
      `).run(sentId, email.id, latestDraft.id, idemKey, finalBody, now);
      sentRecord = db.prepare('SELECT * FROM sent_emails WHERE id = ?').get(sentId) as Record<string, unknown>;
      db.prepare("UPDATE emails SET status = 'sent' WHERE id = ?").run(email.id);
    } else if (action === 'reject') {
      db.prepare("UPDATE emails SET status = 'rejected' WHERE id = ?").run(email.id);
    } else if (action === 'escalate') {
      db.prepare("UPDATE emails SET status = 'escalated' WHERE id = ?").run(email.id);
    }

    let learnedRule = null;
    if (wasEdited && (action === 'edit_send' || action === 'reject' || action === 'approve_send')) {
      learnedRule = extractLearnedRuleFromEdit({
        db,
        category: latestDraft.category,
        reviewId,
        emailId: email.id,
        suggestedReply: latestDraft.suggested_reply,
        finalSentReply: finalBody,
        correctionReason: correction_reason,
      });
    }

    res.json({
      review_id: reviewId,
      action,
      was_edited: wasEdited,
      autonomy_state: state,
      learned_rule: learnedRule,
      sent_record: sentRecord,
      duplicate_prevented: false,
    });
  });

  router.post('/emails/:id/flag-quality-drop', (req: Request, res: Response) => {
    const db = getDb();
    const email = db.prepare('SELECT * FROM emails WHERE id = ?').get(req.params.id) as { id: string } | undefined;
    if (!email) {
      res.status(404).json({ error: 'Email not found' });
      return;
    }
    const latestDraft = db
      .prepare('SELECT category FROM email_drafts WHERE email_id = ? ORDER BY created_at DESC LIMIT 1')
      .get(req.params.id) as { category: EmailCategory } | undefined;
    if (!latestDraft) {
      res.status(400).json({ error: 'No draft found for email' });
      return;
    }
    const reason =
      typeof req.body?.reason === 'string' && req.body.reason.trim()
        ? req.body.reason.trim()
        : 'Human QA flagged quality regression on sent response';
    revokeAutonomyOnQualityDrop({ db, category: latestDraft.category, reason });
    db.prepare("UPDATE emails SET status = 'flagged' WHERE id = ?").run(email.id);
    const updatedCounter = db
      .prepare('SELECT * FROM autonomy_counters WHERE category = ?')
      .get(latestDraft.category);
    res.json({ email_id: email.id, category: latestDraft.category, autonomy_revoked: true, autonomy_state: updatedCounter });
  });

  router.get('/learning/rules', (_req: Request, res: Response) => {
    const db = getDb();
    res.json({ rules: listAllLearnedRules(db) });
  });

  router.post('/learning/rules/:id/toggle', (req: Request, res: Response) => {
    const db = getDb();
    const active = Boolean(req.body?.is_active);
    const updated = toggleLearnedRule(db, req.params.id, active);
    if (!updated) {
      res.status(404).json({ error: 'Learned rule not found' });
      return;
    }
    res.json({ rule: updated });
  });

  router.get('/autonomy', (_req: Request, res: Response) => {
    const db = getDb();
    const rows = db.prepare('SELECT * FROM autonomy_counters ORDER BY category ASC').all() as Array<
      Record<string, unknown>
    >;
    res.json({
      threshold: config.autonomyThreshold,
      categories: rows.map((r) => ({
        ...r,
        eligible: Boolean(r.eligible),
        auto_send_enabled: Boolean(r.auto_send_enabled),
        safety_locked: Boolean(r.safety_locked),
      })),
    });
  });

  router.post('/autonomy/:category/toggle', (req: Request, res: Response) => {
    const category = req.params.category as EmailCategory;
    if (!EMAIL_CATEGORIES.includes(category)) {
      res.status(400).json({ error: 'Unknown email category' });
      return;
    }
    if (SAFETY_LOCKED_CATEGORIES.has(category)) {
      res.status(403).json({
        error: `Category '${category}' is safety-locked and always requires human review.`,
      });
      return;
    }
    const db = getDb();
    const row = db
      .prepare('SELECT * FROM autonomy_counters WHERE category = ?')
      .get(category) as { eligible: number; auto_send_enabled: number } | undefined;
    if (!row || !row.eligible) {
      res.status(400).json({
        error: `Category '${category}' has not reached ${config.autonomyThreshold} consecutive unedited approvals yet.`,
      });
      return;
    }
    const enable = Boolean(req.body?.enabled);
    db.prepare('UPDATE autonomy_counters SET auto_send_enabled = ?, updated_at = ? WHERE category = ?').run(
      enable ? 1 : 0,
      new Date().toISOString(),
      category
    );
    res.json({ category, auto_send_enabled: enable });
  });

  router.get('/feedback/analytics', (_req: Request, res: Response) => {
    const db = getDb();
    const reviews = db
      .prepare(`
      SELECT r.*, d.category, d.prompt_version, d.model
      FROM review_actions r
      JOIN email_drafts d ON d.id = r.draft_id
      ORDER BY r.created_at DESC
      LIMIT 100
    `)
      .all() as Array<Record<string, unknown>>;

    const total = reviews.length;
    const edited = reviews.filter((r) => Boolean(r.was_edited)).length;
    const approvedUnedited = reviews.filter(
      (r) => r.action === 'approve_send' && !r.was_edited
    ).length;

    res.json({
      total_reviews: total,
      approved_unedited: approvedUnedited,
      edited_or_intervened: edited,
      human_edit_rate_pct: total ? Number(((edited / total) * 100).toFixed(2)) : 0,
      recent_reviews: reviews.slice(0, 25),
    });
  });

  router.get('/prompts', (_req: Request, res: Response) => {
    const db = getDb();
    const prompts = db.prepare('SELECT * FROM prompt_versions ORDER BY created_at DESC').all();
    res.json({ prompts });
  });

  router.post('/prompts', (req: Request, res: Response) => {
    const parsed = validatePromptPayload(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: parsed.error });
      return;
    }
    const db = getDb();
    const now = new Date().toISOString();
    if (parsed.data.activate) {
      db.prepare('UPDATE prompt_versions SET is_active = 0').run();
    }
    db.prepare(`
      INSERT INTO prompt_versions (version, system_instruction, notes, regression_pass_rate, is_active, created_at)
      VALUES (?, ?, ?, 0, ?, ?)
      ON CONFLICT(version) DO UPDATE SET
        system_instruction = excluded.system_instruction,
        notes = excluded.notes,
        is_active = excluded.is_active
    `).run(
      parsed.data.version,
      parsed.data.system_instruction,
      parsed.data.notes,
      parsed.data.activate ? 1 : 0,
      now
    );
    res.status(201).json({ version: parsed.data.version, active: parsed.data.activate });
  });

  router.post('/prompts/:version/activate', (req: Request, res: Response) => {
    const db = getDb();
    const existing = db.prepare('SELECT * FROM prompt_versions WHERE version = ?').get(req.params.version);
    if (!existing) {
      res.status(404).json({ error: 'Prompt version not found' });
      return;
    }
    db.prepare('UPDATE prompt_versions SET is_active = 0').run();
    db.prepare('UPDATE prompt_versions SET is_active = 1 WHERE version = ?').run(req.params.version);
    res.json({ version: req.params.version, active: true });
  });

  return router;
}
