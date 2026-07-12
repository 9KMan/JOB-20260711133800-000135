/**
 * NestJS entrypoint — boots the app on :3000.
 */
import { NestFactory } from '@nestjs/core';
import { AppModule } from './app.module';

async function bootstrap() {
  const app = await NestFactory.create(AppModule, { cors: true });
  app.enableShutdownHooks();
  await app.listen(3000, '0.0.0.0');
  console.log('Juliet API listening on :3000');
}

bootstrap().catch((e) => {
  console.error('bootstrap failed:', e);
  process.exit(1);
});
