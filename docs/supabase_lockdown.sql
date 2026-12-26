-- Close direct access to the app's tables through Supabase's public API.
--
-- Run this once in the Supabase SQL editor, as the postgres role, if any
-- Supabase project holds TutorTrack tables. It is safe to run again, and should
-- be run again after a migration adds tables.
--
-- The Flask app must connect as the role that OWNS the tables (the default):
-- owners are not limited by row level security. If the app uses another role,
-- it will stop seeing rows, so check that first:
--   SELECT tableowner, count(*) FROM pg_tables WHERE schemaname = 'public' GROUP BY 1;
--
-- "Confirm email" must be on under Authentication, because the policies below
-- trust the email address in the sign-in token.

BEGIN;

-- 1. Every table: row level security on, no access for the public API.
DO $$
DECLARE t record;
BEGIN
    FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
    END LOOP;
END $$;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated, PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated, PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;

-- 2. Which teacher is signed in. Policies can't read public.users any more, so
-- this looks it up for them. Suspended and deleted accounts match nobody.
CREATE SCHEMA IF NOT EXISTS private;
REVOKE ALL ON SCHEMA private FROM PUBLIC;
GRANT USAGE ON SCHEMA private TO authenticated;

CREATE OR REPLACE FUNCTION private.current_teacher_id() RETURNS bigint
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$
    SELECT u.id FROM public.users u
    WHERE lower(u.username) = lower(auth.jwt() ->> 'email')
      AND u.role IN ('teacher', 'admin')
      AND NOT coalesce(u.is_suspended, false)
      AND coalesce(u.account_status, 'active') NOT IN ('deleted', 'suspended')
$$;
REVOKE ALL ON FUNCTION private.current_teacher_id() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION private.current_teacher_id() TO authenticated;

-- 3. The two tables the dashboard reads for a signed-in teacher.
DROP POLICY IF EXISTS "Allow select by email fallback" ON public.dashboard_batches;
CREATE POLICY "Allow select by email fallback" ON public.dashboard_batches
    FOR SELECT TO authenticated
    USING (teacher_id = (SELECT private.current_teacher_id()));

DROP POLICY IF EXISTS "Allow select syllabus by email fallback" ON public.syllabus_topics;
CREATE POLICY "Allow select syllabus by email fallback" ON public.syllabus_topics
    FOR SELECT TO authenticated
    USING (EXISTS (
        SELECT 1 FROM public.dashboard_batches b
        WHERE b.id = syllabus_topics.batch_id
          AND b.teacher_id = (SELECT private.current_teacher_id())
    ));

GRANT SELECT ON public.dashboard_batches, public.syllabus_topics TO authenticated;

COMMIT;

-- Check: both queries should return no rows.
SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND NOT rowsecurity;
SELECT table_name, privilege_type FROM information_schema.role_table_grants
WHERE table_schema = 'public' AND grantee = 'anon';
