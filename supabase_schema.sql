-- Supabase Schema for Academic Command Center Dashboard

-- Create Batches Table
CREATE TABLE IF NOT EXISTS public.dashboard_batches (
    id SERIAL PRIMARY KEY,
    teacher_id INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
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
    USING (teacher_id = NULLIF(current_setting('app.current_user_id', true), '')::integer);

-- Create Syllabus_Topics Table
CREATE TABLE IF NOT EXISTS public.syllabus_topics (
    id SERIAL PRIMARY KEY,
    batch_id INTEGER NOT NULL REFERENCES public.dashboard_batches(id) ON DELETE CASCADE,
    topic_name VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'pending',
    planned_hours FLOAT NOT NULL DEFAULT 0,
    taught_hours FLOAT NOT NULL DEFAULT 0,
    order_index INTEGER NOT NULL DEFAULT 0
);
ALTER TABLE public.syllabus_topics ADD COLUMN IF NOT EXISTS order_index INTEGER NOT NULL DEFAULT 0;

-- Enable RLS for Syllabus_Topics
ALTER TABLE public.syllabus_topics ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Teachers can view topics for their batches"
    ON public.syllabus_topics FOR ALL
    USING (EXISTS (
        SELECT 1 FROM public.dashboard_batches b
        WHERE b.id = syllabus_topics.batch_id AND b.teacher_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
    ));

-- Create Test_Scores Table
CREATE TABLE IF NOT EXISTS public.test_scores (
    id SERIAL PRIMARY KEY,
    batch_id INTEGER NOT NULL REFERENCES public.dashboard_batches(id) ON DELETE CASCADE,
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
        WHERE b.id = test_scores.batch_id AND b.teacher_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
    ));
