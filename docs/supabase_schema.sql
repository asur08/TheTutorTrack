-- Supabase Schema for Academic Command Center Dashboard
-- After running this file, run supabase_lockdown.sql. Without it, the other
-- tables stay open to anyone who has the public key.

-- Create Batches Table
CREATE TABLE IF NOT EXISTS public.dashboard_batches (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    teacher_id BIGINT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    batch_name VARCHAR(255) NOT NULL,
    subject VARCHAR(255) NOT NULL
);

-- Enable RLS for Batches
ALTER TABLE public.dashboard_batches ENABLE ROW LEVEL SECURITY;

-- Note: Depending on whether you use Supabase Auth or a custom JWT, 
-- the RLS policy USING clause might need to be adjusted to match how 
-- your Flask app passes the user ID to PostgreSQL.
CREATE POLICY "Teachers can view their own batches"
    ON public.dashboard_batches FOR ALL
    USING (teacher_id = (SELECT NULLIF(current_setting('app.current_user_id', true), '')::integer));

-- Create Syllabus_Topics Table
CREATE TABLE IF NOT EXISTS public.syllabus_topics (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id BIGINT NOT NULL REFERENCES public.dashboard_batches(id) ON DELETE CASCADE,
    topic_name VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'pending',
    planned_hours FLOAT NOT NULL DEFAULT 0,
    taught_hours FLOAT NOT NULL DEFAULT 0,
    order_index INTEGER NOT NULL DEFAULT 0
);

-- Enable RLS for Syllabus_Topics
ALTER TABLE public.syllabus_topics ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Teachers can view topics for their batches"
    ON public.syllabus_topics FOR ALL
    USING (EXISTS (
        SELECT 1 FROM public.dashboard_batches b
        WHERE b.id = syllabus_topics.batch_id AND b.teacher_id = (SELECT NULLIF(current_setting('app.current_user_id', true), '')::integer)
    ));

-- Create Test_Scores Table
CREATE TABLE IF NOT EXISTS public.test_scores (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id BIGINT NOT NULL REFERENCES public.dashboard_batches(id) ON DELETE CASCADE,
    student_name VARCHAR(255) NOT NULL,
    score FLOAT NOT NULL,
    test_date DATE NOT NULL
);

-- Enable RLS for Test_Scores
ALTER TABLE public.test_scores ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Teachers can view test scores for their batches"
    ON public.test_scores FOR ALL
    USING (EXISTS (
        SELECT 1 FROM public.dashboard_batches b
        WHERE b.id = test_scores.batch_id AND b.teacher_id = (SELECT NULLIF(current_setting('app.current_user_id', true), '')::integer)
    ));

-- Create teacher_codes Table
CREATE TABLE IF NOT EXISTS public.teacher_codes (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    teacher_id BIGINT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    code VARCHAR(6) UNIQUE NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
ALTER TABLE public.teacher_codes ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Teachers can view their own codes"
    ON public.teacher_codes FOR ALL
    USING (teacher_id = (SELECT NULLIF(current_setting('app.current_user_id', true), '')::integer));

-- Create curriculum_master Table
CREATE TABLE IF NOT EXISTS public.curriculum_master (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    subject VARCHAR(255) NOT NULL,
    class_level INTEGER NOT NULL,
    chapter_name VARCHAR(255) NOT NULL
);
ALTER TABLE public.curriculum_master ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Anyone can view curriculum"
    ON public.curriculum_master FOR SELECT
    USING (true);

-- Create class_schedule Table
CREATE TABLE IF NOT EXISTS public.class_schedule (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id BIGINT NOT NULL REFERENCES public.dashboard_batches(id) ON DELETE CASCADE,
    teacher_id BIGINT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ NOT NULL,
    is_recurring BOOLEAN DEFAULT FALSE,
    recurrence_pattern JSONB
);
ALTER TABLE public.class_schedule ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Teachers can view their class schedule"
    ON public.class_schedule FOR ALL
    USING (teacher_id = (SELECT NULLIF(current_setting('app.current_user_id', true), '')::integer));


-- Email Fallback Policies for Reconciliation
CREATE POLICY "Allow select by email fallback" ON public.dashboard_batches
    FOR SELECT
    USING (
        teacher_id = (SELECT id FROM public.users WHERE username = (SELECT auth.jwt() ->> 'email')
              AND is_suspended IS NOT TRUE
              AND COALESCE(account_status, 'active') NOT IN ('deleted', 'suspended'))
    );

CREATE POLICY "Allow select syllabus by email fallback" ON public.syllabus_topics
    FOR ALL
    USING (
        EXISTS (
            SELECT 1 FROM public.dashboard_batches b
            JOIN public.users u ON b.teacher_id = u.id
            WHERE b.id = syllabus_topics.batch_id AND u.username = (SELECT auth.jwt() ->> 'email')
              AND u.is_suspended IS NOT TRUE
              AND COALESCE(u.account_status, 'active') NOT IN ('deleted', 'suspended')
        )
    );

-- Foreign Key Indexes for High Performance Joins and Cascade Deletions
CREATE INDEX IF NOT EXISTS dashboard_batches_teacher_id_idx ON public.dashboard_batches(teacher_id);
CREATE INDEX IF NOT EXISTS syllabus_topics_batch_id_idx ON public.syllabus_topics(batch_id);
CREATE INDEX IF NOT EXISTS test_scores_batch_id_idx ON public.test_scores(batch_id);
CREATE INDEX IF NOT EXISTS teacher_codes_teacher_id_idx ON public.teacher_codes(teacher_id);
CREATE INDEX IF NOT EXISTS class_schedule_batch_id_idx ON public.class_schedule(batch_id);
CREATE INDEX IF NOT EXISTS class_schedule_teacher_id_idx ON public.class_schedule(teacher_id);
