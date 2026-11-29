import 'reflect-metadata';
import { ValidationPipe } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import * as fs from 'fs';
import { AppModule } from './app.module';
import { config } from './config';

export function configureApp(app: { useGlobalPipes: (p: ValidationPipe) => void; enableCors: () => void }) {
  app.useGlobalPipes(new ValidationPipe({ whitelist: true, transform: true }));
  app.enableCors(); // hackathon: mobil/Expo geliştirme için açık
}

async function bootstrap() {
  fs.mkdirSync(config.storageDir, { recursive: true });
  const app = await NestFactory.create(AppModule);
  configureApp(app);
  await app.listen(config.port, '0.0.0.0');
  console.log(`RESTORA API :${config.port} • agent ${config.agentUrl} • storage ${config.storageDir}`);
}

if (require.main === module) void bootstrap();
