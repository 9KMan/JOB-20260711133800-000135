/**
 * Agent HTTP client — talks to the FastAPI LangGraph server on :8000.
 *
 * The NestJS side re-emits each SSE chunk back to the browser. We keep this
 * layer thin so swapping the backend (LangGraph → CrewAI → AutoGen) is local.
 */
import { Injectable, Logger } from '@nestjs/common';
import { Observable } from 'rxjs';

export interface AgentRunOpts {
  goal: string;
  threadId?: string;
}

@Injectable()
export class AgentService {
  private readonly log = new Logger(AgentService.name);
  private readonly upstreamUrl = process.env.AGENT_URL ?? 'http://localhost:8000';

  /** Stream SSE chunks from the FastAPI agent. */
  stream(opts: AgentRunOpts): Observable<string> {
    this.log.log(`stream goal=${opts.goal.slice(0, 60)} thread=${opts.threadId ?? '<new>'}`);
    return new Observable<string>((subscriber) => {
      const abort = new AbortController();
      fetch(`${this.upstreamUrl}/agent/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ goal: opts.goal, thread_id: opts.threadId }),
        signal: abort.signal,
      })
        .then(async (res) => {
          if (!res.ok || !res.body) {
            subscriber.error(new Error(`agent upstream ${res.status}`));
            return;
          }
          const reader = res.body.getReader();
          const decoder = new TextDecoder();
          let buf = '';
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            // SSE messages are separated by \n\n
            let idx;
            while ((idx = buf.indexOf('\n\n')) >= 0) {
              const raw = buf.slice(0, idx);
              buf = buf.slice(idx + 2);
              subscriber.next(raw);
            }
          }
          if (buf) subscriber.next(buf);
          subscriber.complete();
        })
        .catch((e) => subscriber.error(e));

      return () => abort.abort();
    });
  }
}
