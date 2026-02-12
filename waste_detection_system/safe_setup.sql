-- Safely add 'progress' column if it doesn't exist
do $$
begin
    alter table public.video_uploads add column progress integer default 0;
exception
    when duplicate_column then null;
end $$;

-- Safely add 'error_message' column if it doesn't exist
do $$
begin
    alter table public.video_uploads add column error_message text;
exception
    when duplicate_column then null;
end $$;

-- Optional: Reset any tasks that might be stuck in 'processing' state back to 'error' (so you can try again or ignore them)
update public.video_uploads set status = 'error', error_message = 'Reset by user' where status = 'processing';
