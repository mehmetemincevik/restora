import { createParamDecorator, ExecutionContext, SetMetadata } from '@nestjs/common';
import type { Role } from '../entities';

export const IS_PUBLIC = 'isPublic';
export const ROLES = 'roles';
/** Giriş gerektirmeyen uç. */
export const Public = () => SetMetadata(IS_PUBLIC, true);
/** Yalnız bu rollerin çağırabileceği uç. */
export const Roles = (...roles: Role[]) => SetMetadata(ROLES, roles);

export type AuthUser = { id: string; email: string; name: string; role: Role };

/** İsteği yapan kullanıcı (AUTH_MODE=off iken x-user başlığından türetilir). */
export const CurrentUser = createParamDecorator((_: unknown, ctx: ExecutionContext): AuthUser => ctx.switchToHttp().getRequest().user);
