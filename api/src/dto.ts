import { Type } from 'class-transformer';
import { ArrayMaxSize, ArrayMinSize, IsArray, IsEmail, IsBoolean, IsIn, IsNumber, IsOptional, IsString, Max, Min, ValidateNested } from 'class-validator';

export class CreateProjectDto {
  @IsString() name: string;
  @IsNumber() @Min(-90) @Max(90) lat: number;
  @IsNumber() @Min(-180) @Max(180) lon: number;
  @IsOptional() @IsString() locationLabel?: string;
  @IsOptional() @IsBoolean() registered?: boolean;
  @IsOptional() @IsString() registrationGroup?: string;
  @IsOptional() @IsString() sit?: string;
  @IsOptional() @IsString() currentUse?: string;
  @IsOptional() @IsString() targetUse?: string;
  @IsOptional() @IsIn(['kagir_anitsal', 'ahsap_sivil']) typologyHint?: 'kagir_anitsal' | 'ahsap_sivil';
  @IsOptional() @IsBoolean() coastal?: boolean;
  @IsOptional() @IsNumber() @Min(1) @Max(1000000) floorAreaM2?: number;
}

export class DamageEditDto {
  @IsString() id: string;
  @IsIn(['accepted', 'rejected', 'edited']) status: 'accepted' | 'rejected' | 'edited';
  @IsOptional() @IsString() damage_type?: string;
  @IsOptional() @IsNumber() @Min(1) @Max(4) severity?: number;
  @IsOptional() @IsArray() bbox?: [number, number, number, number];
  @IsOptional() @IsString() note?: string;
}

export class NewDamageDto {
  @IsString() damage_type: string;
  @IsOptional() @IsString() file_id?: string;
  @IsOptional() @IsArray() bbox?: [number, number, number, number];
  @IsOptional() @IsNumber() @Min(1) @Max(4) severity?: number;
  @IsOptional() @IsString() location_text?: string;
  @IsOptional() @IsString() note?: string;
}

export class DamageReviewDto {
  /** Yok sayılır: onaylayan oturumdan alınır. Eski istemciler için kabul edilir. */
  @IsOptional() @IsString() reviewer?: string;
  @IsOptional() @IsArray() @ValidateNested({ each: true }) @Type(() => DamageEditDto) edits?: DamageEditDto[];
  @IsOptional() @IsArray() @ValidateNested({ each: true }) @Type(() => NewDamageDto) added?: NewDamageDto[];
}

export class ScenarioSelectionDto {
  @IsOptional() @IsString() reviewer?: string;
  @IsIn(['A', 'B', 'C']) scenario_id: 'A' | 'B' | 'C';
  @IsOptional() @IsString() note?: string;
}

/** Fotoğraftaki ve rölövedeki eş 4 nokta (sıra: sol-alt, sağ-alt, sağ-üst, sol-üst; 0..1 normalize). */
export class RoloveLinkDto {
  @IsString() photo_file_id: string;
  @IsString() drawing_file_id: string;
  @IsArray() @ArrayMinSize(4) @ArrayMaxSize(4) photo_pts: [number, number][];
  @IsArray() @ArrayMinSize(4) @ArrayMaxSize(4) drawing_pts: [number, number][];
}

export class RoloveDto {
  @IsArray() @ArrayMinSize(1) @ArrayMaxSize(20) @ValidateNested({ each: true }) @Type(() => RoloveLinkDto)
  links: RoloveLinkDto[];
}

/** Projeye üye ekleme (e-postayla). */
export class AddMemberDto {
  @IsEmail() email: string;
}
