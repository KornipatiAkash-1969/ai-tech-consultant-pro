import app from './app';
import { config } from './config';

export default app;

if (require.main === module && (process.env.RUN_HTTP_SERVER === '1' || !process.env.VERCEL)) {
  app.listen(config.port, config.host, () => {
    console.log(`Task 2 Inbox Agent listening on http://${config.host}:${config.port}`);
  });
}
