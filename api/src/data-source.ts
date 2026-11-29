import 'reflect-metadata';
import { DataSource } from 'typeorm';
import { config } from './config';
import { ENTITIES } from './entities';
import { MIGRATIONS } from './migrations';

/** TypeORM CLI için (migration:generate / run / revert). Yalnız Postgres. */
export default new DataSource({ type: 'postgres', url: config.databaseUrl, entities: ENTITIES, migrations: MIGRATIONS, synchronize: false });
