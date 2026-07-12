/**
 * Liveness probe — returns 200 if the API is up.
 */
import { Controller, Get } from '@nestjs/common';

@Controller()
export class HealthController {
  @Get('/healthz')
  health() {
    return { ok: true, service: 'api', version: '0.1.0' };
  }
}
