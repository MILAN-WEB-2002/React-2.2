-- Add progress column to video_uploads
alter table public.video_uploads add column progress integer default 0;
