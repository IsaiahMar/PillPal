import type { FastifyInstance } from 'fastify';
import { z } from 'zod';

const DEMO_USER_ID = '00000000-0000-4000-8000-000000000001';

const createDoseEventSchema = z.object({
  medicationId: z.string().uuid(),
  scheduledFor: z.string().datetime(),
  status: z.enum(['taken', 'skipped', 'not_recorded']),
  note: z.string().trim().max(1000).optional()
});

const medicationParamsSchema = z.object({
  medicationId: z.string().uuid()
});

export async function doseRoutes(app: FastifyInstance) {
  app.post('/api/v1/dose-events', async (request, reply) => {
    const parsed = createDoseEventSchema.safeParse(request.body);

    if (!parsed.success) {
      return reply.code(400).send({
        error: 'Invalid dose-event data',
        details: parsed.error.flatten()
      });
    }

    const { medicationId, scheduledFor, status, note } = parsed.data;

    const ownership = await app.db.query(
      `SELECT id
       FROM medication
       WHERE id = $1 AND user_id = $2`,
      [medicationId, DEMO_USER_ID]
    );

    if (ownership.rowCount === 0) {
      return reply.code(404).send({ error: 'Medication not found' });
    }

    const result = await app.db.query(
      `INSERT INTO dose_event (
         medication_id,
         scheduled_for,
         status,
         note
       )
       VALUES ($1, $2, $3, $4)
       RETURNING
         id,
         medication_id,
         scheduled_for,
         status,
         recorded_at,
         note`,
      [medicationId, scheduledFor, status, note ?? null]
    );

    return reply.code(201).send({ doseEvent: result.rows[0] });
  });

  app.get(
    '/api/v1/medications/:medicationId/history',
    async (request, reply) => {
      const parsed = medicationParamsSchema.safeParse(request.params);

      if (!parsed.success) {
        return reply.code(400).send({ error: 'Invalid medication ID' });
      }

      const { medicationId } = parsed.data;

      const ownership = await app.db.query(
        `SELECT id
         FROM medication
         WHERE id = $1 AND user_id = $2`,
        [medicationId, DEMO_USER_ID]
      );

      if (ownership.rowCount === 0) {
        return reply.code(404).send({ error: 'Medication not found' });
      }

      const result = await app.db.query(
        `SELECT
           de.id,
           de.scheduled_for,
           de.status,
           de.recorded_at,
           de.note
         FROM dose_event de
         WHERE de.medication_id = $1
         ORDER BY de.scheduled_for DESC
         LIMIT 100`,
        [medicationId]
      );

      return { events: result.rows };
    }
  );
}
