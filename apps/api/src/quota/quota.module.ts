/**
 * Quota module — rate-limits agent runs per (session, hour).
 *
 * Uses Redis as the backing store with INCR + EXPIRE for an atomic sliding window.
 * Real Juliet would charge credits; we just cap to 30 runs per hour for the demo.
 */
import { Module } from '@nestjs/common';
import { QuotaService } from './quota.service';

@Module({
  providers: [QuotaService],
  exports: [QuotaService],
})
export class QuotaModule {}
