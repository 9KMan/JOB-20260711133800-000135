/**
 * Conversation service — turn-level metadata in Postgres.
 *
 * We don't store the full agent transcript here (LangGraph's checkpointer
 * owns that). We store the minimum needed for our own dashboards:
 *   thread_id, session_id, started_at, last_turn_at, turn_count,
 *   last_agent_event_kind, last_agent_event_ts.
 */
import { Injectable, Logger, OnModuleDestroy, OnModuleInit } from '@nestjs/common';
import { Pool } from 'pg';

@Injectable()
export class ConversationService implements OnModuleInit, OnModuleDestroy {
  private readonly log = new Logger(ConversationService.name);
  private pool!: Pool;

  async onModuleInit() {
    this.pool = new Pool({
      host: process.env.PG_HOST ?? 'localhost',
      port: Number(process.env.PG_PORT ?? 5432),
      user: process.env.PG_USER ?? 'juliet',
      password: process.env.PG_PASSWORD ?? 'juliet',
      database: process.env.PG_DB ?? 'juliet',
    });
    await this.bootstrap();
  }

  async onModuleDestroy() {
    await this.pool?.end();
  }

  private async bootstrap() {
    await this.pool.query(`
      CREATE TABLE IF NOT EXISTS conversations (
        thread_id      TEXT PRIMARY KEY,
        session_id     TEXT NOT NULL,
        started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
        last_turn_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
        turn_count     INT NOT NULL DEFAULT 1,
        last_event_kind TEXT,
        last_event_ts  TIMESTAMPTZ
      );
      CREATE INDEX IF NOT EXISTS conv_session ON conversations(session_id);
      CREATE INDEX IF NOT EXISTS conv_last_turn ON conversations(last_turn_at DESC);
    `);
    this.log.log('conversation schema ready');
  }

  async upsertTurn(threadId: string, sessionId: string, eventKind: string, eventTs: Date) {
    await this.pool.query(
      `INSERT INTO conversations(thread_id, session_id, last_event_kind, last_event_ts)
       VALUES ($1, $2, $3, $4)
       ON CONFLICT (thread_id) DO UPDATE
         SET turn_count     = conversations.turn_count + 1,
             last_turn_at   = EXCLUDED.last_event_ts,
             last_event_kind = EXCLUDED.last_event_kind,
             last_event_ts  = EXCLUDED.last_event_ts`,
      [threadId, sessionId, eventKind, eventTs],
    );
  }

  async listForSession(sessionId: string, limit = 25) {
    const r = await this.pool.query(
      `SELECT thread_id, turn_count, last_turn_at, last_event_kind
         FROM conversations WHERE session_id = $1
         ORDER BY last_turn_at DESC LIMIT $2`,
      [sessionId, limit],
    );
    return r.rows;
  }
}
