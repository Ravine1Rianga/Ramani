create table if not exists public.waitlist (
  id bigserial primary key,
  first_name text not null,
  email text not null unique,
  source text not null default 'website',
  created_at timestamptz not null default now()
);

create index if not exists idx_waitlist_created_at on public.waitlist (created_at desc);
