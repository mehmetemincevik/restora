import { Initial1795905903410 } from './1795905903410-Initial';
import { ProjectMembers1795933572431 } from './1795933572431-ProjectMembers';

/** TypeORM göçleri (yalnız Postgres). Yeni göç: `npm run migration:generate -- src/migrations/<Ad>`, sonra buraya ekle. */
// eslint-disable-next-line @typescript-eslint/ban-types
export const MIGRATIONS: Function[] = [Initial1795905903410, ProjectMembers1795933572431];
