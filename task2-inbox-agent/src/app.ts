import express from 'express';
import { createInboxRouter } from './api/routes';
import { initDatabase, seedEmailsIfEmpty } from './db/database';

export function createApp() {
  const db = initDatabase();
  seedEmailsIfEmpty(db);

  const app = express();
  app.use((req, res, next) => {
    res.setHeader('Access-Control-Allow-Origin', '*');
    res.setHeader('Access-Control-Allow-Methods', 'GET,POST,PUT,PATCH,DELETE,OPTIONS');
    res.setHeader('Access-Control-Allow-Headers', 'Content-Type,Authorization');
    if (req.method === 'OPTIONS') {
      res.status(204).end();
      return;
    }
    next();
  });
  app.use(express.json({ limit: '1mb' }));

  const router = createInboxRouter();
  app.use(['/api/inbox', '/'], router);
  return app;
}

const app = createApp();
export default app;
