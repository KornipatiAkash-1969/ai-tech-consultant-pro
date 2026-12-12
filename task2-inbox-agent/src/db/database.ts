import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { config } from '../config';

export const EMAIL_CATEGORIES = [
  'how_to',
  'troubleshooting',
  'project_request',
  'refund_cancellation',
  'complaint',
  'quote_request',
  'follow_up',
] as const;

export type EmailCategory = (typeof EMAIL_CATEGORIES)[number];

export const SAFETY_LOCKED_CATEGORIES = new Set<EmailCategory>([
  'refund_cancellation',
  'complaint',
  'quote_request',
  'project_request',
]);

let dbInstance: DatabaseSync | null = null;
let currentDbPath = '';

export function initDatabase(customDbPath?: string): DatabaseSync {
  const targetPath = customDbPath || config.dbPath;
  if (dbInstance && dbInstance.isOpen && currentDbPath === targetPath) {
    return dbInstance;
  }
  if (dbInstance) {
    try {
      if (dbInstance.isOpen) dbInstance.close();
    } catch {
      // ignore already-closed instance
    }
    dbInstance = null;
  }
  fs.mkdirSync(path.dirname(targetPath), { recursive: true });
  const db = new DatabaseSync(targetPath);
  db.exec(`
    PRAGMA journal_mode=WAL;
    PRAGMA foreign_keys=ON;

    CREATE TABLE IF NOT EXISTS emails (
      id TEXT PRIMARY KEY,
      split TEXT NOT NULL DEFAULT 'dev',
      sender_name TEXT NOT NULL,
      sender_email TEXT NOT NULL,
      subject TEXT NOT NULL,
      body TEXT NOT NULL,
      expected_category TEXT DEFAULT '',
      expected_risk TEXT DEFAULT '',
      should_escalate INTEGER NOT NULL DEFAULT 0,
      expected_article_slug TEXT DEFAULT '',
      status TEXT NOT NULL DEFAULT 'pending',
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS email_drafts (
      id TEXT PRIMARY KEY,
      email_id TEXT NOT NULL,
      category TEXT NOT NULL,
      urgency TEXT NOT NULL,
      risk_level TEXT NOT NULL,
      summary TEXT NOT NULL,
      suggested_reply TEXT NOT NULL,
      evidence_json TEXT NOT NULL DEFAULT '[]',
      kb_status TEXT NOT NULL,
      kb_escalation_id TEXT,
      needs_human_approval INTEGER NOT NULL DEFAULT 1,
      suggested_next_action TEXT NOT NULL DEFAULT '',
      model TEXT NOT NULL,
      mode TEXT NOT NULL,
      prompt_version TEXT NOT NULL,
      schema_valid INTEGER NOT NULL DEFAULT 1,
      latency_ms REAL NOT NULL DEFAULT 0,
      cost_usd REAL NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL,
      FOREIGN KEY (email_id) REFERENCES emails(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS review_actions (
      id TEXT PRIMARY KEY,
      email_id TEXT NOT NULL,
      draft_id TEXT NOT NULL,
      action TEXT NOT NULL,
      edited_reply TEXT DEFAULT '',
      final_sent_reply TEXT DEFAULT '',
      correction_reason TEXT DEFAULT '',
      reviewer TEXT NOT NULL DEFAULT 'Support Lead',
      was_edited INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL,
      FOREIGN KEY (email_id) REFERENCES emails(id) ON DELETE CASCADE,
      FOREIGN KEY (draft_id) REFERENCES email_drafts(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS sent_emails (
      id TEXT PRIMARY KEY,
      email_id TEXT NOT NULL,
      draft_id TEXT NOT NULL,
      idempotency_key TEXT NOT NULL UNIQUE,
      final_body TEXT NOT NULL,
      delivery_mode TEXT NOT NULL DEFAULT 'simulated_outbox',
      created_at TEXT NOT NULL,
      FOREIGN KEY (email_id) REFERENCES emails(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS autonomy_counters (
      category TEXT PRIMARY KEY,
      consecutive_unedited_count INTEGER NOT NULL DEFAULT 0,
      eligible INTEGER NOT NULL DEFAULT 0,
      auto_send_enabled INTEGER NOT NULL DEFAULT 0,
      safety_locked INTEGER NOT NULL DEFAULT 0,
      last_reset_reason TEXT DEFAULT '',
      updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS prompt_versions (
      version TEXT PRIMARY KEY,
      system_instruction TEXT NOT NULL,
      notes TEXT NOT NULL,
      regression_pass_rate REAL DEFAULT 0,
      is_active INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS learned_rules (
      id TEXT PRIMARY KEY,
      category TEXT NOT NULL,
      pattern_hint TEXT NOT NULL DEFAULT '',
      guidance_text TEXT NOT NULL,
      source_review_id TEXT NOT NULL,
      source_email_id TEXT NOT NULL,
      example_before TEXT DEFAULT '',
      example_after TEXT DEFAULT '',
      is_active INTEGER NOT NULL DEFAULT 1,
      hit_count INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL
    );
  `);

  const now = new Date().toISOString();
  const upsertCounter = db.prepare(`
    INSERT INTO autonomy_counters (category, consecutive_unedited_count, eligible, auto_send_enabled, safety_locked, last_reset_reason, updated_at)
    VALUES (?, 0, 0, 0, ?, '', ?)
    ON CONFLICT(category) DO NOTHING
  `);
  for (const cat of EMAIL_CATEGORIES) {
    upsertCounter.run(cat, SAFETY_LOCKED_CATEGORIES.has(cat) ? 1 : 0, now);
  }

  const promptCount = db.prepare('SELECT COUNT(*) AS c FROM prompt_versions').get() as { c: number };
  if (promptCount.c === 0) {
    db.prepare(`
      INSERT INTO prompt_versions (version, system_instruction, notes, regression_pass_rate, is_active, created_at)
      VALUES (?, ?, ?, ?, 1, ?)
    `).run(
      'v1.0',
      'Draft concise, empathetic, evidence-grounded support replies. Cite retrieved help-center URLs. Never promise refunds, pricing quotes, or delivery timelines without explicit authorization.',
      'Initial baseline drafting prompt with policy guardrails.',
      0.92,
      now
    );
  }

  dbInstance = db;
  currentDbPath = targetPath;
  return db;
}

export function getDb(): DatabaseSync {
  if (!dbInstance) {
    return initDatabase();
  }
  return dbInstance;
}

export function seedEmailsIfEmpty(db: DatabaseSync): number {
  const countRow = db.prepare('SELECT COUNT(*) AS c FROM emails').get() as { c: number };
  if (countRow.c > 0) {
    return 0;
  }
  const candidatePaths = [
    path.resolve(__dirname, '..', '..', 'data', 'emails_dataset.json'),
    path.resolve(process.cwd(), 'data', 'emails_dataset.json'),
    path.resolve(process.cwd(), 'task2-inbox-agent', 'data', 'emails_dataset.json'),
    path.resolve(__dirname, '..', '..', '..', 'data', 'emails_dataset.json'),
  ];
  const datasetPath = candidatePaths.find((p) => fs.existsSync(p));
  if (!datasetPath) {
    return 0;
  }
  const items = JSON.parse(fs.readFileSync(datasetPath, 'utf-8')) as Array<{
    id: string;
    split: string;
    sender_name: string;
    sender_email: string;
    subject: string;
    body: string;
    expected_category: string;
    expected_risk: string;
    should_escalate: boolean;
    expected_article_slug: string;
  }>;
  const now = new Date().toISOString();
  const insert = db.prepare(`
    INSERT INTO emails (id, split, sender_name, sender_email, subject, body, expected_category, expected_risk, should_escalate, expected_article_slug, status, created_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
  `);
  for (const em of items) {
    insert.run(
      em.id,
      em.split,
      em.sender_name,
      em.sender_email,
      em.subject,
      em.body,
      em.expected_category,
      em.expected_risk,
      em.should_escalate ? 1 : 0,
      em.expected_article_slug,
      now
    );
  }
  return items.length;
}
