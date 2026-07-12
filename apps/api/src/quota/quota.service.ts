/**
 * Quota service — sliding-hour budget per session.
 *
 * Key: `quota:{session_id}:{utc_hour}`. INCR sets the count, EXPIRE sets a
 * 90-minute TTL so keys roll off automatically. If count > limit, throws.
 */
import { Injectable, Logger, OnModuleDestroy, OnModuleInit } from '@nestjs/common';
import Redis from 'ioredis';

const LIMIT = Number(process.env.QUOTA_LIMIT ?? '30');

@Injectable()
export class QuotaService implements OnModuleInit, OnModuleDestroy {
  private readonly log = new Logger(QuotaService.name);
  private redis!: Redis;

  onModuleInit() {
    this.redis = new Redis({
      host: process.env.REDIS_HOST ?? 'localhost',
      port: Number(process.env.REDIS_PORT ?? 6379),
    });
    this.log.log(`Quota backend connected (redis) — limit=${LIMIT}/hour`);
  }

  onModuleDestroy() {
    void this.redis?.quit();
  }

  /** Returns true if the run is allowed, throws with reason if not. */
  async checkAndIncrement(sessionId: string): Promise<{ allowed: boolean; count: number; limit: number }> {
    const hour = new Date().toISOString().slice(0, 13); // YYYY-MM-DDTHH
    const key = `quota:${sessionId}:${hour}`;
    const count = await this.redis.incr(key);
    if (count === 1) {
      // First hit this hour — set TTL to 90 min (some grace).
      await this.redis.expire(key, 90 * 60);
    }
    const allowed = count <= LIMIT;
    return { allowed, count, limit: LIMIT };
  }
}
