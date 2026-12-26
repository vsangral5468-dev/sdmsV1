-- SmartDMS: additive support for Office/Post recipients in Outgoing Drafts.
-- Safe to run more than once. Existing recipient rows and relationships are preserved.
BEGIN;

ALTER TABLE public.draft_recipients
    ADD COLUMN IF NOT EXISTS post_id text;

CREATE INDEX IF NOT EXISTS ix_draft_recipients_post_id
    ON public.draft_recipients USING btree (post_id);

COMMENT ON COLUMN public.draft_recipients.post_id IS
    'References organization_posts.id as text; recipient_name/designation/address columns retain immutable display snapshots.';

COMMIT;
