import assert from 'node:assert/strict';
import { afterEach, describe, it } from 'node:test';
import Fastify from 'fastify';
import { medicationRoutes } from '../src/modules/medications/routes.js';

const apps: Array<ReturnType<typeof Fastify>> = [];

afterEach(async () => {
  await Promise.all(apps.splice(0).map((app) => app.close()));
});

async function createTestApp() {
  const calls: string[] = [];
  const app = Fastify();

  app.decorate('db', {
    query: async (sql: string) => {
      calls.push(sql);

      if (sql.includes('INSERT INTO medication')) {
        return {
          rows: [
            {
              id: '11111111-1111-4111-8111-111111111111',
              name: 'Demo medication',
              strength: '10 mg',
              form: 'tablet',
              instructions: 'User-entered instructions',
              status: 'active',
              created_at: '2026-11-30T09:00:00.000Z'
            }
          ],
          rowCount: 1
        };
      }

      if (sql.includes('FROM medication')) {
        return {
          rows: [],
          rowCount: 0
        };
      }

      throw new Error(`Unexpected SQL in test: ${sql}`);
    }
  });

  await app.register(medicationRoutes);
  apps.push(app);

  return { app, calls };
}

describe('medication API routes', () => {
  it('returns a medication list', async () => {
    const { app, calls } = await createTestApp();

    const response = await app.inject({
      method: 'GET',
      url: '/api/v1/medications'
    });

    assert.equal(response.statusCode, 200);
    assert.deepEqual(response.json(), { medications: [] });
    assert.equal(calls.some((sql) => sql.includes('FROM medication')), true);
  });

  it('creates a medication with valid user-entered fields', async () => {
    const { app, calls } = await createTestApp();

    const response = await app.inject({
      method: 'POST',
      url: '/api/v1/medications',
      payload: {
        name: 'Demo medication',
        strength: '10 mg',
        form: 'tablet',
        instructions: 'User-entered instructions'
      }
    });

    assert.equal(response.statusCode, 201);
    assert.equal(response.json().medication.name, 'Demo medication');
    assert.equal(
      calls.some((sql) => sql.includes('INSERT INTO medication')),
      true
    );
  });

  it('rejects a medication with a blank name', async () => {
    const { app, calls } = await createTestApp();

    const response = await app.inject({
      method: 'POST',
      url: '/api/v1/medications',
      payload: {
        name: '   '
      }
    });

    assert.equal(response.statusCode, 400);
    assert.equal(
      calls.some((sql) => sql.includes('INSERT INTO medication')),
      false
    );
  });

  it('rejects a medication name longer than the allowed limit', async () => {
    const { app, calls } = await createTestApp();

    const response = await app.inject({
      method: 'POST',
      url: '/api/v1/medications',
      payload: {
        name: 'M'.repeat(201)
      }
    });

    assert.equal(response.statusCode, 400);
    assert.equal(
      calls.some((sql) => sql.includes('INSERT INTO medication')),
      false
    );
  });
});
