import crypto from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { EmailCategory } from '../db/database';

export interface LearnedRule {
  id: string;
  category: EmailCategory;
  pattern_hint: string;
  guidance_text: string;
  source_review_id: string;
  source_email_id: string;
  example_before: string;
  example_after: string;
  is_active: boolean;
  hit_count: number;
  created_at: string;
}

interface LearnedRuleRow {
  id: string;
  category: EmailCategory;
  pattern_hint: string;
  guidance_text: string;
  source_review_id: string;
  source_email_id: string;
  example_before: string;
  example_after: string;
  is_active: number;
  hit_count: number;
  created_at: string;
}

function mapRule(row: LearnedRuleRow): LearnedRule {
  return {
    ...row,
    is_active: Boolean(row.is_active),
  };
}

function deriveGuidance(params: {
  category: EmailCategory;
  suggestedReply: string;
  finalSentReply: string;
  correctionReason: string;
}): { patternHint: string; guidanceText: string } {
  const reason = params.correctionReason.trim();
  const afterLow = params.finalSentReply.toLowerCase();
  const beforeLow = params.suggestedReply.toLowerCase();

  const hints: string[] = [];
  if (reason) {
    hints.push(reason);
  }
  if (!beforeLow.includes('24 hours') && afterLow.includes('24 hours')) {
    hints.push('Include an explicit 24-hour SLA response expectation.');
  }
  if (!beforeLow.includes('staging') && afterLow.includes('staging')) {
    hints.push('Recommend testing changes in a staging environment before production.');
  }
  if (!beforeLow.includes('warm') && afterLow.includes('warm')) {
    hints.push('Use a warmer opening and closing sign-off.');
  }
  if (params.finalSentReply.length < params.suggestedReply.length * 0.75) {
    hints.push('Keep reply concise and remove redundant policy boilerplate.');
  }

  const guidanceText =
    hints.length > 0
      ? hints.join(' ')
      : `Match human-edited style and structure for ${params.category} inquiries.`;

  const patternHint = reason
    ? reason.slice(0, 80)
    : `Human edit delta (${params.category})`;

  return { patternHint, guidanceText };
}

export function extractLearnedRuleFromEdit(params: {
  db: DatabaseSync;
  category: EmailCategory;
  reviewId: string;
  emailId: string;
  suggestedReply: string;
  finalSentReply: string;
  correctionReason: string;
}): LearnedRule {
  const { patternHint, guidanceText } = deriveGuidance(params);
  const id = `LRN-${crypto.randomUUID().slice(0, 8)}`;
  const now = new Date().toISOString();

  params.db
    .prepare(
      `
      INSERT INTO learned_rules (
        id, category, pattern_hint, guidance_text, source_review_id,
        source_email_id, example_before, example_after, is_active, hit_count, created_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 0, ?)
    `
    )
    .run(
      id,
      params.category,
      patternHint,
      guidanceText,
      params.reviewId,
      params.emailId,
      params.suggestedReply.slice(0, 400),
      params.finalSentReply.slice(0, 400),
      now
    );

  const row = params.db.prepare('SELECT * FROM learned_rules WHERE id = ?').get(id) as unknown as LearnedRuleRow;
  return mapRule(row);
}

export function getActiveLearnedRules(db: DatabaseSync, category?: EmailCategory): LearnedRule[] {
  const rows = (
    category
      ? db
          .prepare('SELECT * FROM learned_rules WHERE is_active = 1 AND category = ? ORDER BY created_at DESC LIMIT 5')
          .all(category)
      : db.prepare('SELECT * FROM learned_rules WHERE is_active = 1 ORDER BY created_at DESC LIMIT 20').all()
  ) as unknown as LearnedRuleRow[];
  return rows.map(mapRule);
}

export function listAllLearnedRules(db: DatabaseSync): LearnedRule[] {
  const rows = db.prepare('SELECT * FROM learned_rules ORDER BY created_at DESC LIMIT 50').all() as unknown as LearnedRuleRow[];
  return rows.map(mapRule);
}

export function incrementLearnedRuleHits(db: DatabaseSync, ruleIds: string[]): void {
  const stmt = db.prepare('UPDATE learned_rules SET hit_count = hit_count + 1 WHERE id = ?');
  for (const id of ruleIds) {
    stmt.run(id);
  }
}

export function toggleLearnedRule(db: DatabaseSync, ruleId: string, active: boolean): LearnedRule | null {
  const existing = db.prepare('SELECT * FROM learned_rules WHERE id = ?').get(ruleId) as unknown as LearnedRuleRow | undefined;
  if (!existing) return null;
  db.prepare('UPDATE learned_rules SET is_active = ? WHERE id = ?').run(active ? 1 : 0, ruleId);
  const updated = db.prepare('SELECT * FROM learned_rules WHERE id = ?').get(ruleId) as unknown as LearnedRuleRow;
  return mapRule(updated);
}

export function revokeAutonomyOnQualityDrop(params: {
  db: DatabaseSync;
  category: EmailCategory;
  reason: string;
}): void {
  const now = new Date().toISOString();
  params.db
    .prepare(
      `
      UPDATE autonomy_counters
      SET consecutive_unedited_count = 0,
          eligible = 0,
          auto_send_enabled = 0,
          last_reset_reason = ?,
          updated_at = ?
      WHERE category = ?
    `
    )
    .run(`Quality drop revoked autonomy at ${now}: ${params.reason}`, now, params.category);
}
