import { DatabaseSync } from 'node:sqlite';
import { config } from '../config';
import { EmailCategory, SAFETY_LOCKED_CATEGORIES } from '../db/database';

export function normalizeReplyText(text: string): string {
  return text.replace(/\r\n/g, '\n').replace(/\s+/g, ' ').trim();
}

export interface AutonomyState {
  category: EmailCategory;
  consecutive_unedited_count: number;
  eligible: boolean;
  auto_send_enabled: boolean;
  safety_locked: boolean;
  last_reset_reason: string;
  updated_at: string;
}

export function recordReviewForAutonomy(params: {
  db: DatabaseSync;
  category: EmailCategory;
  action: 'approve_send' | 'edit_send' | 'reject' | 'escalate';
  suggestedReply: string;
  finalSentReply: string;
}): { wasEdited: boolean; state: AutonomyState } {
  const { db, category, action, suggestedReply, finalSentReply } = params;
  const now = new Date().toISOString();
  const isLocked = SAFETY_LOCKED_CATEGORIES.has(category);

  // Compare actual draft vs final sent content rather than trusting click alone
  const textDiffers =
    action !== 'approve_send' ||
    normalizeReplyText(suggestedReply) !== normalizeReplyText(finalSentReply);

  const current = db
    .prepare('SELECT * FROM autonomy_counters WHERE category = ?')
    .get(category) as
    | {
        category: EmailCategory;
        consecutive_unedited_count: number;
        eligible: number;
        auto_send_enabled: number;
        safety_locked: number;
        last_reset_reason: string;
        updated_at: string;
      }
    | undefined;

  let nextCount = current?.consecutive_unedited_count ?? 0;
  let eligible = Boolean(current?.eligible);
  let autoEnabled = Boolean(current?.auto_send_enabled);
  let resetReason = current?.last_reset_reason ?? '';

  if (textDiffers) {
    nextCount = 0;
    eligible = false;
    autoEnabled = false;
    resetReason = `Reset on ${action} at ${now} (${action === 'approve_send' ? 'text modified' : 'human intervention'})`;
  } else {
    nextCount += 1;
    if (!isLocked && nextCount >= config.autonomyThreshold) {
      eligible = true;
    }
  }

  db.prepare(`
    UPDATE autonomy_counters
    SET consecutive_unedited_count = ?, eligible = ?, auto_send_enabled = ?,
        safety_locked = ?, last_reset_reason = ?, updated_at = ?
    WHERE category = ?
  `).run(
    nextCount,
    eligible ? 1 : 0,
    autoEnabled ? 1 : 0,
    isLocked ? 1 : 0,
    resetReason,
    now,
    category
  );

  return {
    wasEdited: textDiffers,
    state: {
      category,
      consecutive_unedited_count: nextCount,
      eligible,
      auto_send_enabled: autoEnabled,
      safety_locked: isLocked,
      last_reset_reason: resetReason,
      updated_at: now,
    },
  };
}
