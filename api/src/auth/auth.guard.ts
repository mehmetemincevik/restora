import { CanActivate, ExecutionContext, ForbiddenException, Injectable, UnauthorizedException } from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import { JwtService } from '@nestjs/jwt';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { config } from '../config';
import { Role, User } from '../entities';
import { AuthUser, IS_PUBLIC, ROLES } from './auth.decorators';

/** Tüm uçlar varsayılan olarak giriş ister; @Public() hariç. Rol kontrolü @Roles() ile. */
@Injectable()
export class AuthGuard implements CanActivate {
  constructor(private readonly reflector: Reflector, private readonly jwt: JwtService, @InjectRepository(User) private readonly users: Repository<User>) {}

  async canActivate(ctx: ExecutionContext): Promise<boolean> {
    const targets = [ctx.getHandler(), ctx.getClass()];
    if (this.reflector.getAllAndOverride<boolean>(IS_PUBLIC, targets)) return true;
    const req = ctx.switchToHttp().getRequest();
    let user: AuthUser;
    if (config.authMode === 'off') {
      const name = req.headers['x-user'] ? decodeURIComponent(String(req.headers['x-user'])) : 'anonim';
      user = { id: 'dev', email: 'dev@local', name, role: 'admin' };
    } else {
      const h = String(req.headers.authorization ?? '');
      if (!h.startsWith('Bearer ')) throw new UnauthorizedException('Giriş gerekli');
      let sub: string;
      try {
        sub = (await this.jwt.verifyAsync<{ sub: string }>(h.slice(7))).sub;
      } catch {
        throw new UnauthorizedException('Oturum geçersiz veya süresi dolmuş');
      }
      // Kapatılan hesap veya değişen rol hemen geçerli olsun diye her istekte güncel kayıt okunur
      const u = await this.users.findOneBy({ id: sub });
      if (!u || !u.active) throw new UnauthorizedException('Hesap kapalı veya silinmiş');
      user = { id: u.id, email: u.email, name: u.name, role: u.role };
    }
    req.user = user;
    const roles = this.reflector.getAllAndOverride<Role[] | undefined>(ROLES, targets);
    if (roles && !roles.includes(user.role)) throw new ForbiddenException('Bu işlem için yetkiniz yok');
    return true;
  }
}
