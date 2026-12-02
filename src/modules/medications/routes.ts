import type { FastifyInstance } from 'fastify';
import { z } from 'zod';

const DEMO_USER_ID = '00000000-0000-4000-8000-000000000001';

const createMedicationSchema = z.object({
  name: z.string().trim().min(1).max(200),
  strength: z.string().trim().max(100).optional(),
  form: z.string().trim().max(100).optional(),
  instructions: z.string().trim().max(2000).optional()
});

export async function medicationRoutes(app: FastifyInstance) {
  app.get('/api/v1/medications', async () => {
    const result = await app.db.query(
      `SELECT id, name, strength, form, instructions, status, created_at
       FROM medication
       WHERE user_id = $1 AND status = 'active'
       ORDER BY created_at DESC`,
      [DEMO_USER_ID]
    );

    return { medications: result.rows };
  });

  app.post('/api/v1/medications', async (request, reply) => {
    const parsed = createMedicationSchema.safeParse(request.body);

    if (!parsed.success) {
      return reply.code(400).send({
        error: 'Invalid medication data',
        details: parsed.error.flatten()
      });
    }

    const { name, strength, form, instructions } = parsed.data;

    const result = await app.db.query(
      `INSERT INTO medication (user_id, name, strength, form, instructions)
       VALUES ($1, $2, $3, $4, $5)
       RETURNING id, name, strength, form, instructions, status, created_at`,
      [
        DEMO_USER_ID,
        name,
        strength ?? null,
        form ?? null,
        instructions ?? null
      ]
    );

    return reply.code(201).send({ medication: result.rows[0] });
  });
}
