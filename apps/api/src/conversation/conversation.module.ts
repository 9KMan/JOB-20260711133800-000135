/**
 * Conversation module — persists conversation turns in Postgres.
 *
 * Real Juliet uses LangGraph's Postgres checkpointer as the source of truth.
 * On the NestJS side, we mirror the conversation metadata (thread_id, last
 * message, turn count) into our own Postgres for fast dashboard queries.
 */
import { Module } from '@nestjs/common';
import { ConversationService } from './conversation.service';

@Module({
  providers: [ConversationService],
  exports: [ConversationService],
})
export class ConversationModule {}