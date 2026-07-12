/**
 * App module — wires the SSE bridge, quota, and conversation history.
 */
import { Module } from '@nestjs/common';
import { AgentModule } from './agent/agent.module';
import { QuotaModule } from './quota/quota.module';
import { ConversationModule } from './conversation/conversation.module';
import { HealthController } from './health.controller';

@Module({
  imports: [AgentModule, QuotaModule, ConversationModule],
  controllers: [HealthController],
})
export class AppModule {}
