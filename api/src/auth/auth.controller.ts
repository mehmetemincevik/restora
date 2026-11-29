import { BadRequestException, Body, ConflictException, Controller, Get, HttpCode, NotFoundException, Param, ParseUUIDPipe, Patch, Injectable, Logger, HttpException, OnApplicationBootstrap, Post, UnauthorizedException } from '@nestjs/common';
import { JwtService } from '@nestjs/jwt';
import { InjectRepository } from '@nestjs/typeorm';
import { IsBoolean, IsEmail, IsIn, IsOptional, IsString, MinLength } from 'class-validator';
import { Repository } from 'typeorm';
import { config } from '../config';
import { Role, User } from '../entities';
import { AuthUser, CurrentUser, Public, Roles } from './auth.decorators';
import { hashPassword, verifyPassword } from './password';

export class LoginDto {
  @IsEmail() email: string;
  @IsString() @MinLength(1) password: string;
}

export class CreateUserDto {
  @IsEmail() email: string;
  @IsString() @MinLength(2) name: string;
  @IsString() @MinLength(10) password: string;
  @IsIn(['admin', 'mimar', 'izleyici']) role: Role;
}

export class UpdateUserDto {
  @IsOptional() @IsIn(['admin', 'mimar', 'izleyici']) role?: Role;
  @IsOptional() @IsBoolean() active?: boolean;
  @IsOptional() @IsString() @MinLength(10) password?: string;
}

const view = (u: User) => ({ id: u.id, email: u.email, name: u.name, role: u.role, active: u.active });

/** Basit kaba kuvvet freni: e-posta başına 5 hatalı denemede 5 dakika kilit (bellek içi). */
const fails = new Map<string, { n: number; until: number }>();

@Controller('auth')
export class AuthController {
  constructor(@InjectRepository(User) private readonly users: Repository<User>, private readonly jwt: JwtService) {}

  @Public()
  @Post('login')
  @HttpCode(200)
  async login(@Body() dto: LoginDto) {
    const key = dto.email.toLowerCase();
    const f = fails.get(key);
    if (f && f.until > Date.now()) throw new HttpException('Çok fazla hatalı deneme; birkaç dakika sonra tekrar deneyin', 429);
    const u = await this.users.findOneBy({ email: key });
    if (!u || !u.active || !(await verifyPassword(dto.password, u.passwordHash))) {
      const n = (f?.n ?? 0) + 1;
      fails.set(key, { n, until: n >= 5 ? Date.now() + 5 * 60_000 : 0 });
      throw new UnauthorizedException('E-posta veya parola hatalı');
    }
    fails.delete(key);
    const token = await this.jwt.signAsync({ sub: u.id, email: u.email, name: u.name, role: u.role });
    return { token, user: view(u) };
  }

  @Get('me')
  me(@CurrentUser() user: AuthUser) {
    return user;
  }

  @Roles('admin')
  @Get('users')
  async list() {
    return (await this.users.find({ order: { createdAt: 'ASC' } })).map(view);
  }

  @Roles('admin')
  @Post('users')
  async create(@Body() dto: CreateUserDto) {
    const email = dto.email.toLowerCase();
    if (await this.users.findOneBy({ email })) throw new ConflictException('Bu e-posta zaten kayıtlı');
    const u = await this.users.save(this.users.create({ email, name: dto.name, role: dto.role, passwordHash: await hashPassword(dto.password) }));
    return view(u);
  }

  /** Rol değiştir, hesabı kapat/aç, parola sıfırla. Yönetici kendini kapatamaz ve kendi rolünü düşüremez (kilitlenmeyi önler). */
  @Roles('admin')
  @Patch('users/:id')
  async update(@Param('id', ParseUUIDPipe) id: string, @Body() dto: UpdateUserDto, @CurrentUser() me: AuthUser) {
    const u = await this.users.findOneBy({ id });
    if (!u) throw new NotFoundException('Kullanıcı bulunamadı');
    if (u.id === me.id && (dto.active === false || (dto.role && dto.role !== 'admin'))) {
      throw new BadRequestException('Kendi hesabınızı kapatamaz veya yönetici rolünüzü kaldıramazsınız');
    }
    if (dto.role) u.role = dto.role;
    if (dto.active !== undefined) u.active = dto.active;
    if (dto.password) u.passwordHash = await hashPassword(dto.password);
    return view(await this.users.save(u));
  }
}

/** İlk açılışta hiç kullanıcı yoksa ADMIN_EMAIL / ADMIN_PASSWORD ile yönetici oluşturur. */
@Injectable()
export class AuthBootstrap implements OnApplicationBootstrap {
  private readonly log = new Logger('Auth');
  constructor(@InjectRepository(User) private readonly users: Repository<User>) {}

  async onApplicationBootstrap() {
    if (config.authMode === 'off') {
      this.log.warn('AUTH_MODE=off — kimlik doğrulama KAPALI. Yalnız yerel geliştirme için.');
      return;
    }
    if ((await this.users.count()) > 0) return;
    if (!config.adminEmail || config.adminPassword.length < 10) {
      this.log.warn('Hiç kullanıcı yok. ADMIN_EMAIL ve en az 10 karakterlik ADMIN_PASSWORD verip yeniden başlatın.');
      return;
    }
    await this.users.save(this.users.create({ email: config.adminEmail.toLowerCase(), name: config.adminName, role: 'admin', passwordHash: await hashPassword(config.adminPassword) }));
    this.log.log(`İlk yönetici oluşturuldu: ${config.adminEmail}`);
  }
}
