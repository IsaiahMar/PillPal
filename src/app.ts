import Fastify from 'fastify';
import { registerDatabase } from './plugins/database.js';
import { medicationRoutes } from './modules/medications/routes.js';
import { doseRoutes } from './modules/doses/routes.js';

export async function buildApp() {
  const app = Fastify({ logger: true });

  await registerDatabase(app);

  app.get('/health', async () => ({ status: 'ok' }));

  await app.register(medicationRoutes);
  await app.register(doseRoutes);

  app.get('/', async () => ({
  name: 'PillPal API',
  status: 'running',
  healthCheck: '/health'
}));


  return app;
}
