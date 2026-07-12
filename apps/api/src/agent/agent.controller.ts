/**
 * Agent controller — exposes `POST /api/agent/stream` (SSE) and
 * `POST /api/agent/run` (synchronous JSON).
 *
 * The SSE version is the canonical API. The sync version is a fallback for
 * browsers / clients that don't support streaming responses well.
 */
import { Body, Controller, Header, Post, Sse, MessageEvent } from '@nestjs/common';
import { Observable, map } from 'rxjs';
import { AgentService } from './agent.service';

interface RunBody {
  goal: string;
  thread_id?: string;
}

@Controller('api/agent')
export class AgentController {
  constructor(private readonly svc: AgentService) {}

  @Post('stream')
  @Sse()
  @Header('Content-Type', 'text/event-stream')
  @Header('Cache-Control', 'no-cache')
  stream(@Body() body: RunBody): Observable<MessageEvent> {
    return this.svc.stream({ goal: body.goal, threadId: body.thread_id }).pipe(
      map((raw) => {
        // Wrap raw SSE bytes into a NestJS MessageEvent for transport.
        return { data: raw } as MessageEvent;
      }),
    );
  }
}
