create table if not exists public.user_profiles (
  user_id uuid primary key references auth.users (id) on delete cascade,
  email text,
  first_name text,
  last_name text,
  phone text check (phone is null or phone ~ '^\+56 9 [0-9]{4} [0-9]{4}$'),
  bust numeric,
  waist numeric,
  hip numeric,
  remember_measurements boolean not null default false,
  remember_photo boolean not null default false,
  photo_path text,
  avatar_path text,
  color_palette jsonb not null default '[]'::jsonb
    check (jsonb_typeof(color_palette) = 'array'),
  updated_at timestamptz not null default now()
);

alter table public.user_profiles
  add column if not exists email text,
  add column if not exists first_name text,
  add column if not exists last_name text,
  add column if not exists phone text
    check (phone is null or phone ~ '^\+56 9 [0-9]{4} [0-9]{4}$'),
  add column if not exists remember_measurements boolean not null default false,
  add column if not exists remember_photo boolean not null default false,
  add column if not exists photo_path text,
  add column if not exists avatar_path text;

create or replace function public.set_user_profile_email()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  select users.email
    into new.email
  from auth.users as users
  where users.id = new.user_id;

  if not found then
    raise exception 'Profile must reference an authenticated user.';
  end if;

  return new;
end;
$$;

revoke all on function public.set_user_profile_email()
  from public, anon, authenticated;

drop trigger if exists set_user_profile_email
  on public.user_profiles;
create trigger set_user_profile_email
  before insert or update of user_id, email
  on public.user_profiles
  for each row
  execute function public.set_user_profile_email();

create or replace function public.sync_auth_user_profile()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.user_profiles (user_id, email, first_name, last_name)
  values (
    new.id,
    new.email,
    nullif(new.raw_user_meta_data ->> 'first_name', ''),
    nullif(new.raw_user_meta_data ->> 'last_name', '')
  )
  on conflict (user_id) do update
  set email = excluded.email,
      first_name = coalesce(
        public.user_profiles.first_name,
        excluded.first_name
      ),
      last_name = coalesce(
        public.user_profiles.last_name,
        excluded.last_name
      );
  return new;
end;
$$;

revoke all on function public.sync_auth_user_profile()
  from public, anon, authenticated;

drop trigger if exists sync_auth_user_profile
  on auth.users;
create trigger sync_auth_user_profile
  after insert or update of email, raw_user_meta_data
  on auth.users
  for each row
  execute function public.sync_auth_user_profile();

insert into public.user_profiles (user_id, email, first_name, last_name)
select
  users.id,
  users.email,
  nullif(users.raw_user_meta_data ->> 'first_name', ''),
  nullif(users.raw_user_meta_data ->> 'last_name', '')
from auth.users as users
on conflict (user_id) do update
set email = excluded.email,
    first_name = coalesce(public.user_profiles.first_name, excluded.first_name),
    last_name = coalesce(public.user_profiles.last_name, excluded.last_name);

update public.user_profiles
set remember_measurements = true
where bust is not null
   or waist is not null
   or hip is not null
   or color_palette <> '[]'::jsonb;

alter table public.user_profiles enable row level security;

revoke all on public.user_profiles from anon;
grant select, insert, update, delete on public.user_profiles to authenticated;

drop policy if exists "Users can read their own profile"
  on public.user_profiles;
create policy "Users can read their own profile"
  on public.user_profiles for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "Users can insert their own profile"
  on public.user_profiles;
create policy "Users can insert their own profile"
  on public.user_profiles for insert to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can update their own profile"
  on public.user_profiles;
create policy "Users can update their own profile"
  on public.user_profiles for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can delete their own profile"
  on public.user_profiles;
create policy "Users can delete their own profile"
  on public.user_profiles for delete to authenticated
  using ((select auth.uid()) = user_id);

create table if not exists public.user_addresses (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  address_name text not null
    check (char_length(btrim(address_name)) between 1 and 80),
  street text not null check (char_length(btrim(street)) between 1 and 120),
  street_number text not null
    check (char_length(btrim(street_number)) between 1 and 20),
  dwelling_type text not null
    check (dwelling_type in ('casa', 'departamento', 'condominio', 'oficina', 'otro')),
  dwelling_number text not null
    check (char_length(btrim(dwelling_number)) between 1 and 30),
  commune text not null check (char_length(btrim(commune)) between 1 and 80),
  region text not null check (char_length(btrim(region)) between 1 and 80),
  postal_code text not null
    check (char_length(btrim(postal_code)) between 1 and 12),
  created_at timestamptz not null default now()
);

create index if not exists user_addresses_user_id_created_at_idx
  on public.user_addresses (user_id, created_at desc);

alter table public.user_addresses enable row level security;

revoke all on public.user_addresses from anon;
grant select, insert, update, delete on public.user_addresses to authenticated;

drop policy if exists "Users can read their own shipping addresses"
  on public.user_addresses;
create policy "Users can read their own shipping addresses"
  on public.user_addresses for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "Users can insert their own shipping addresses"
  on public.user_addresses;
create policy "Users can insert their own shipping addresses"
  on public.user_addresses for insert to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can update their own shipping addresses"
  on public.user_addresses;
create policy "Users can update their own shipping addresses"
  on public.user_addresses for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can delete their own shipping addresses"
  on public.user_addresses;
create policy "Users can delete their own shipping addresses"
  on public.user_addresses for delete to authenticated
  using ((select auth.uid()) = user_id);

create table if not exists public.user_calce_photos (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  photo_name text not null
    check (char_length(btrim(photo_name)) between 1 and 80),
  photo_path text not null unique
    check (photo_path like user_id::text || '/calce-photos/%'),
  bust numeric check (bust is null or bust between 40 and 200),
  waist numeric check (waist is null or waist between 40 and 180),
  hip numeric check (hip is null or hip between 40 and 200),
  color_palette jsonb not null default '[]'::jsonb
    check (jsonb_typeof(color_palette) = 'array'),
  created_at timestamptz not null default now()
);

create index if not exists user_calce_photos_user_id_created_at_idx
  on public.user_calce_photos (user_id, created_at desc);

create unique index if not exists user_calce_photos_user_name_unique_idx
  on public.user_calce_photos (user_id, lower(btrim(photo_name)));

alter table public.user_calce_photos enable row level security;

revoke all on public.user_calce_photos from anon;
grant select, insert, update, delete on public.user_calce_photos to authenticated;

drop policy if exists "Users can read their own Calce photos"
  on public.user_calce_photos;
create policy "Users can read their own Calce photos"
  on public.user_calce_photos for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "Users can insert their own Calce photos"
  on public.user_calce_photos;
create policy "Users can insert their own Calce photos"
  on public.user_calce_photos for insert to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can update their own Calce photos"
  on public.user_calce_photos;
create policy "Users can update their own Calce photos"
  on public.user_calce_photos for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can delete their own Calce photos"
  on public.user_calce_photos;
create policy "Users can delete their own Calce photos"
  on public.user_calce_photos for delete to authenticated
  using ((select auth.uid()) = user_id);

create table if not exists public.user_saved_garments (
  user_id uuid not null references auth.users (id) on delete cascade,
  id text not null,
  name text not null
    check (char_length(btrim(name)) between 1 and 60),
  category text not null
    check (category in ('upper_body', 'lower_body', 'dresses')),
  image_path text not null unique
    check (image_path like user_id::text || '/saved-garments/%'),
  in_wardrobe boolean not null default true,
  saved_at timestamptz not null default now(),
  primary key (user_id, id)
);

create index if not exists user_saved_garments_user_name_idx
  on public.user_saved_garments (user_id, lower(btrim(name)));

alter table public.user_saved_garments enable row level security;

revoke all on public.user_saved_garments from anon;
grant select, insert, update, delete on public.user_saved_garments to authenticated;

drop policy if exists "Users can read their own saved garments"
  on public.user_saved_garments;
create policy "Users can read their own saved garments"
  on public.user_saved_garments for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "Users can insert their own saved garments"
  on public.user_saved_garments;
create policy "Users can insert their own saved garments"
  on public.user_saved_garments for insert to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can update their own saved garments"
  on public.user_saved_garments;
create policy "Users can update their own saved garments"
  on public.user_saved_garments for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can delete their own saved garments"
  on public.user_saved_garments;
create policy "Users can delete their own saved garments"
  on public.user_saved_garments for delete to authenticated
  using ((select auth.uid()) = user_id);

create table if not exists public.user_saved_outfit_folders (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  folder_name text not null
    check (char_length(btrim(folder_name)) between 1 and 40),
  created_at timestamptz not null default now()
);

create unique index if not exists user_saved_outfit_folders_user_name_idx
  on public.user_saved_outfit_folders (user_id, lower(btrim(folder_name)));

alter table public.user_saved_outfit_folders enable row level security;

revoke all on public.user_saved_outfit_folders from anon;
grant select, insert, update, delete on public.user_saved_outfit_folders to authenticated;

drop policy if exists "Users can read their own saved outfit folders"
  on public.user_saved_outfit_folders;
create policy "Users can read their own saved outfit folders"
  on public.user_saved_outfit_folders for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "Users can insert their own saved outfit folders"
  on public.user_saved_outfit_folders;
create policy "Users can insert their own saved outfit folders"
  on public.user_saved_outfit_folders for insert to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can update their own saved outfit folders"
  on public.user_saved_outfit_folders;
create policy "Users can update their own saved outfit folders"
  on public.user_saved_outfit_folders for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can delete their own saved outfit folders"
  on public.user_saved_outfit_folders;
create policy "Users can delete their own saved outfit folders"
  on public.user_saved_outfit_folders for delete to authenticated
  using ((select auth.uid()) = user_id);

create table if not exists public.user_saved_outfits (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  profile_id uuid references public.user_calce_photos (id) on delete set null,
  source text not null check (source in ('store', 'closet')),
  name text not null
    check (char_length(btrim(name)) between 1 and 60),
  occasion text not null default 'general'
    check (occasion in ('general', 'trabajo', 'evento', 'casual')),
  weather text not null default 'general'
    check (weather in ('general', 'frio', 'templado', 'calido')),
  folder text not null default ''
    check (char_length(btrim(folder)) <= 40),
  products jsonb not null default '[]'::jsonb
    check (jsonb_typeof(products) = 'array'),
  garments jsonb not null default '[]'::jsonb
    check (jsonb_typeof(garments) = 'array'),
  saved_at timestamptz not null default now(),
  check (
    (source = 'store' and jsonb_array_length(products) > 0
      and jsonb_array_length(garments) = 0)
    or
    (source = 'closet' and jsonb_array_length(products) = 0
      and jsonb_array_length(garments) > 0)
  )
);

create index if not exists user_saved_outfits_user_profile_source_idx
  on public.user_saved_outfits (user_id, profile_id, source, saved_at desc);

alter table public.user_saved_outfits enable row level security;

revoke all on public.user_saved_outfits from anon;
grant select, insert, update, delete on public.user_saved_outfits to authenticated;

drop policy if exists "Users can read their own saved outfits"
  on public.user_saved_outfits;
create policy "Users can read their own saved outfits"
  on public.user_saved_outfits for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "Users can insert their own saved outfits"
  on public.user_saved_outfits;
create policy "Users can insert their own saved outfits"
  on public.user_saved_outfits for insert to authenticated
  with check (
    (select auth.uid()) = user_id
    and (
      profile_id is null
      or exists (
        select 1
        from public.user_calce_photos as profiles
        where profiles.id = profile_id
          and profiles.user_id = (select auth.uid())
      )
    )
  );

drop policy if exists "Users can update their own saved outfits"
  on public.user_saved_outfits;
create policy "Users can update their own saved outfits"
  on public.user_saved_outfits for update to authenticated
  using ((select auth.uid()) = user_id)
  with check (
    (select auth.uid()) = user_id
    and (
      profile_id is null
      or exists (
        select 1
        from public.user_calce_photos as profiles
        where profiles.id = profile_id
          and profiles.user_id = (select auth.uid())
      )
    )
  );

drop policy if exists "Users can delete their own saved outfits"
  on public.user_saved_outfits;
create policy "Users can delete their own saved outfits"
  on public.user_saved_outfits for delete to authenticated
  using ((select auth.uid()) = user_id);

insert into storage.buckets (
  id,
  name,
  public,
  file_size_limit,
  allowed_mime_types
)
values (
  'user-profile-photos',
  'user-profile-photos',
  false,
  10485760,
  array['image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/avif']
)
on conflict (id) do update
set name = excluded.name,
    public = excluded.public,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists "Users can read their own profile photos"
  on storage.objects;
create policy "Users can read their own profile photos"
  on storage.objects for select to authenticated
  using (
    bucket_id = 'user-profile-photos'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );

drop policy if exists "Users can upload their own profile photos"
  on storage.objects;

drop policy if exists "Users can update their own profile photos"
  on storage.objects;

drop policy if exists "Users can delete their own profile photos"
  on storage.objects;
create policy "Users can delete their own profile photos"
  on storage.objects for delete to authenticated
  using (
    bucket_id = 'user-profile-photos'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );

notify pgrst, 'reload schema';
