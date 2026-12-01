import assert from 'node:assert/strict';
import { afterEach, describe, it } from 'node:test';
import Fastify from 'fastify';
import { doseRoutes } from '../src/modules/doses/routes.js';

const validMedicationId = '11111111-1111-4111-8111-111111111111';
const unknownMedicationId = '22222222-2222-4222-8222-222222222222';

type QueryCall = {
  sql: string;
  params: unknown[];
};

async function makeTestApp(options?: {
  medicationExists?: boolean;
}) {
  const calls: QueryCall[] = [];
  const medicationExists = options?.medicationExists ?? true;

  const app = Fastify();

  app.decorate('db', {
    query: async (sql: string, params: unknown[] = []) => {
      calls.push({ sql, params });

      if (sql.includes('FROM medication')) {
        return {
          rows: medicationExists ? [{ id: validMedicationId }] : [],
          rowCount: medicationExists ? 1 : 0
        };
      }

      if (sql.includes('INSERT INTO dose_event')) {
        return {
          rows: [
            {
              id: '33333333-3333-4333-8333-333333333333',
              medication_id: validMedicationId,
              scheduled_for: '2026-11-30T09:00:00.000Z',
              status: 'taken',
              recorded_at: '2026-11-30T09:05:00.000Z',
              note: null
            }
          ],
          rowCount: 1
        };
      }

      if (sql.includes('FROM dose_event')) {
        return {
          rows: [],
          rowCount: 0
        };
      }

      throw new Error(`Unexpected SQL in test: ${sql}`);
    }
  });

  await app.register(doseRoutes);

  return { app, calls };
}

const apps: Array<ReturnType<typeof Fastify>> = [];

afterEach(async () => {
  await Promise.all(apps.splice(0).map((app) => app.close()));
});

async function createApp(options?: {
  medicationExists?: boolean;
}) {
  const result = await makeTestApp(options);
  apps.push(result.app);
  return result;
}

describe('dose-event API routes', () => {
  it('records a valid user-entered dose event', async () => {
    const { app, calls } = await createApp();

    const response = await app.inject({
      method: 'POST',
      url: '/api/v1/dose-events',
      payload: {
        medicationId: validMedicationId,
        scheduledFor: '2026-11-30T09:00:00.000Z',
        status: 'taken',
        note: 'Recorded by the user'
      }
    });

    assert.equal(response.statusCode, 201);
    assert.equal(response.json().doseEvent.status, 'taken');
    assert.equal(
      calls.some((call) => call.sql.includes('INSERT INTO dose_event')),
      true
    );
  });

  it('rejects an invalid dose status without inserting an event', async () => {
    const { app, calls } = await createApp();

    const response = await app.inject({
      method: 'POST',
      url: '/api/v1/dose-events',
      payload: {
        medicationId: validMedicationId,
        scheduledFor: '2026-11-30T09:00:00.000Z',
        status: 'double_dose'
      }
    });

    assert.equal(response.statusCode, 400);
    assert.equal(
      calls.some((call) => call.sql.includes('INSERT INTO dose_event')),
      false
    );
  });

  it('returns 404 and does not insert an event for an unowned medication', async () => {
    const { app, calls } = await createApp({
      medicationExists: false
    });

    const response = await app.inject({
      method: 'POST',
      url: '/api/v1/dose-events',
      payload: {
        medicationId: unknownMedicationId,
        scheduledFor: '2026-11-30T09:00:00.000Z',
        status: 'taken'
      }
    });

    assert.equal(response.statusCode, 404);
    assert.equal(
      calls.some((call) => call.sql.includes('INSERT INTO dose_event')),
      false
    );
  });

  it('returns an empty history for an owned medication with no events', async () => {
    const { app } = await createApp();

    const response = await app.inject({
      method: 'GET',
      url: `/api/v1/medications/${validMedicationId}/history`
    });

    assert.equal(response.statusCode, 200);
    assert.deepEqual(response.json(), { events: [] });
  });

  it('returns 400 for a malformed medication ID in the history URL', async () => {
    const { app } = await createApp();

    const response = await app.inject({
      method: 'GET',
      url: '/api/v1/medications/not-a-uuid/history'
    });

    assert.equal(response.statusCode, 400);
    assert.deepEqual(response.json(), {
      error: 'Invalid medication ID'
    });
  });
});
