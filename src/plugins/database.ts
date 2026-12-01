import type { FastifyInstance } from 'fastify';
import { pool } from '../db/pool.js';

export async function registerDatabase(app: FastifyInstance) {
  app.decorate('db', pool);

  app.addHook('onClose', async () => {
    await pool.end();
  });
}

declare module 'fastify' {
  interface FastifyInstance {
    db: typeof pool;
  }
}
