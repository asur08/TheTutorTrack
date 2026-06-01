--
-- PostgreSQL database dump
--

\restrict fAJX5A6xRr08UkN7sZE6HtrgRiG0MQYdKdBwQhNcxvkIRXMUVFcV5MR5297xSC5

-- Dumped from database version 18.3 (Debian 18.3-1.pgdg12+1)
-- Dumped by pg_dump version 18.4 (Homebrew)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: public; Type: SCHEMA; Schema: -; Owner: tutor_track_ai_user
--

-- *not* creating schema, since initdb creates it


ALTER SCHEMA public OWNER TO tutor_track_ai_user;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: attendance; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.attendance (
    id integer NOT NULL,
    session_id integer NOT NULL,
    student_id integer NOT NULL,
    is_present boolean NOT NULL
);


ALTER TABLE public.attendance OWNER TO tutor_track_ai_user;

--
-- Name: attendance_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.attendance_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.attendance_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: attendance_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.attendance_id_seq OWNED BY public.attendance.id;


--
-- Name: batches; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.batches (
    id integer NOT NULL,
    name character varying(100) NOT NULL,
    course_class_id integer NOT NULL
);


ALTER TABLE public.batches OWNER TO tutor_track_ai_user;

--
-- Name: batches_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.batches_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.batches_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: batches_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.batches_id_seq OWNED BY public.batches.id;


--
-- Name: class_sessions; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.class_sessions (
    id integer NOT NULL,
    batch_id integer NOT NULL,
    date date NOT NULL,
    label character varying(200)
);


ALTER TABLE public.class_sessions OWNER TO tutor_track_ai_user;

--
-- Name: class_sessions_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.class_sessions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.class_sessions_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: class_sessions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.class_sessions_id_seq OWNED BY public.class_sessions.id;


--
-- Name: course_classes; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.course_classes (
    id integer NOT NULL,
    grade_level integer NOT NULL,
    subject character varying(100) NOT NULL,
    user_id integer NOT NULL,
    monthly_fee integer DEFAULT 0,
    class_code character varying(6)
);


ALTER TABLE public.course_classes OWNER TO tutor_track_ai_user;

--
-- Name: course_classes_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.course_classes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.course_classes_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: course_classes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.course_classes_id_seq OWNED BY public.course_classes.id;


--
-- Name: enrollments; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.enrollments (
    id integer NOT NULL,
    student_id integer NOT NULL,
    class_id integer NOT NULL,
    status character varying(20)
);


ALTER TABLE public.enrollments OWNER TO tutor_track_ai_user;

--
-- Name: enrollments_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.enrollments_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.enrollments_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: enrollments_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.enrollments_id_seq OWNED BY public.enrollments.id;


--
-- Name: exams; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.exams (
    id integer NOT NULL,
    batch_id integer NOT NULL,
    name character varying(200) NOT NULL,
    date date NOT NULL,
    total_marks integer NOT NULL
);


ALTER TABLE public.exams OWNER TO tutor_track_ai_user;

--
-- Name: exams_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.exams_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.exams_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: exams_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.exams_id_seq OWNED BY public.exams.id;


--
-- Name: fee_ledger; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.fee_ledger (
    id integer NOT NULL,
    student_id integer NOT NULL,
    class_id integer NOT NULL,
    month_year character varying(20) NOT NULL,
    amount_due integer NOT NULL,
    status character varying(20),
    created_at timestamp without time zone
);


ALTER TABLE public.fee_ledger OWNER TO tutor_track_ai_user;

--
-- Name: fee_ledger_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.fee_ledger_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.fee_ledger_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: fee_ledger_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.fee_ledger_id_seq OWNED BY public.fee_ledger.id;


--
-- Name: homework_statuses; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.homework_statuses (
    id integer NOT NULL,
    homework_id integer NOT NULL,
    student_id integer NOT NULL,
    is_completed boolean NOT NULL
);


ALTER TABLE public.homework_statuses OWNER TO tutor_track_ai_user;

--
-- Name: homework_statuses_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.homework_statuses_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.homework_statuses_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: homework_statuses_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.homework_statuses_id_seq OWNED BY public.homework_statuses.id;


--
-- Name: homeworks; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.homeworks (
    id integer NOT NULL,
    batch_id integer NOT NULL,
    title character varying(200) NOT NULL,
    description text,
    due_date date NOT NULL
);


ALTER TABLE public.homeworks OWNER TO tutor_track_ai_user;

--
-- Name: homeworks_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.homeworks_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.homeworks_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: homeworks_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.homeworks_id_seq OWNED BY public.homeworks.id;


--
-- Name: master_syllabus; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.master_syllabus (
    id integer NOT NULL,
    grade_level integer NOT NULL,
    subject character varying(100) NOT NULL,
    topic_name character varying(200) NOT NULL
);


ALTER TABLE public.master_syllabus OWNER TO tutor_track_ai_user;

--
-- Name: master_syllabus_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.master_syllabus_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.master_syllabus_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: master_syllabus_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.master_syllabus_id_seq OWNED BY public.master_syllabus.id;


--
-- Name: migration_log; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.migration_log (
    id integer NOT NULL,
    migration_key character varying(100) NOT NULL,
    ran_at timestamp without time zone
);


ALTER TABLE public.migration_log OWNER TO tutor_track_ai_user;

--
-- Name: migration_log_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.migration_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.migration_log_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: migration_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.migration_log_id_seq OWNED BY public.migration_log.id;


--
-- Name: scores; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.scores (
    id integer NOT NULL,
    exam_id integer NOT NULL,
    student_id integer NOT NULL,
    marks_obtained double precision NOT NULL,
    drafted_message text
);


ALTER TABLE public.scores OWNER TO tutor_track_ai_user;

--
-- Name: scores_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.scores_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.scores_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: scores_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.scores_id_seq OWNED BY public.scores.id;


--
-- Name: student_profiles; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.student_profiles (
    id integer NOT NULL,
    name character varying(150) NOT NULL,
    age integer,
    batch_id integer NOT NULL,
    parent_id integer,
    family_access_code character varying(20) NOT NULL,
    student_pin character varying(200),
    account_status character varying(20)
);


ALTER TABLE public.student_profiles OWNER TO tutor_track_ai_user;

--
-- Name: student_profiles_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.student_profiles_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.student_profiles_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: student_profiles_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.student_profiles_id_seq OWNED BY public.student_profiles.id;


--
-- Name: students; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.students (
    id integer NOT NULL,
    name character varying(150) NOT NULL,
    roll_number character varying(50),
    course_id integer NOT NULL,
    parent_phone character varying(20),
    fee_status boolean DEFAULT false
);


ALTER TABLE public.students OWNER TO tutor_track_ai_user;

--
-- Name: students_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.students_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.students_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: students_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.students_id_seq OWNED BY public.students.id;


--
-- Name: support_tickets; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.support_tickets (
    id integer NOT NULL,
    user_id integer NOT NULL,
    subject character varying(200) NOT NULL,
    message text NOT NULL,
    status character varying(20),
    created_at timestamp without time zone
);


ALTER TABLE public.support_tickets OWNER TO tutor_track_ai_user;

--
-- Name: support_tickets_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.support_tickets_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.support_tickets_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: support_tickets_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.support_tickets_id_seq OWNED BY public.support_tickets.id;


--
-- Name: test_records; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.test_records (
    id integer NOT NULL,
    student_id integer NOT NULL,
    topic_name character varying(200),
    marks_obtained integer NOT NULL,
    total_marks integer,
    test_date date NOT NULL
);


ALTER TABLE public.test_records OWNER TO tutor_track_ai_user;

--
-- Name: test_records_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.test_records_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.test_records_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: test_records_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.test_records_id_seq OWNED BY public.test_records.id;


--
-- Name: topics; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.topics (
    id integer NOT NULL,
    name character varying(200) NOT NULL,
    is_completed boolean,
    is_custom boolean,
    course_id integer NOT NULL
);


ALTER TABLE public.topics OWNER TO tutor_track_ai_user;

--
-- Name: topics_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.topics_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.topics_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: topics_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.topics_id_seq OWNED BY public.topics.id;


--
-- Name: users; Type: TABLE; Schema: public; Owner: tutor_track_ai_user
--

CREATE TABLE public.users (
    id integer NOT NULL,
    username character varying(100) NOT NULL,
    password_hash character varying(200) NOT NULL,
    role character varying(20),
    is_verified boolean,
    otp_code character varying(6),
    otp_expiry timestamp without time zone,
    is_superadmin boolean DEFAULT false,
    trial_ends_at timestamp without time zone,
    referral_code character varying(50),
    referred_by character varying(50),
    is_approved boolean DEFAULT false,
    is_suspended boolean DEFAULT false,
    account_status character varying(20) DEFAULT 'active'::character varying,
    upi_id character varying(100),
    institute_name character varying(150),
    teacher_id character varying(20),
    ai_credits integer DEFAULT 10,
    is_trial boolean DEFAULT true,
    has_completed_onboarding boolean DEFAULT false
);


ALTER TABLE public.users OWNER TO tutor_track_ai_user;

--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: tutor_track_ai_user
--

CREATE SEQUENCE public.users_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.users_id_seq OWNER TO tutor_track_ai_user;

--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: tutor_track_ai_user
--

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;


--
-- Name: attendance id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.attendance ALTER COLUMN id SET DEFAULT nextval('public.attendance_id_seq'::regclass);


--
-- Name: batches id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.batches ALTER COLUMN id SET DEFAULT nextval('public.batches_id_seq'::regclass);


--
-- Name: class_sessions id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.class_sessions ALTER COLUMN id SET DEFAULT nextval('public.class_sessions_id_seq'::regclass);


--
-- Name: course_classes id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.course_classes ALTER COLUMN id SET DEFAULT nextval('public.course_classes_id_seq'::regclass);


--
-- Name: enrollments id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.enrollments ALTER COLUMN id SET DEFAULT nextval('public.enrollments_id_seq'::regclass);


--
-- Name: exams id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.exams ALTER COLUMN id SET DEFAULT nextval('public.exams_id_seq'::regclass);


--
-- Name: fee_ledger id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.fee_ledger ALTER COLUMN id SET DEFAULT nextval('public.fee_ledger_id_seq'::regclass);


--
-- Name: homework_statuses id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.homework_statuses ALTER COLUMN id SET DEFAULT nextval('public.homework_statuses_id_seq'::regclass);


--
-- Name: homeworks id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.homeworks ALTER COLUMN id SET DEFAULT nextval('public.homeworks_id_seq'::regclass);


--
-- Name: master_syllabus id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.master_syllabus ALTER COLUMN id SET DEFAULT nextval('public.master_syllabus_id_seq'::regclass);


--
-- Name: migration_log id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.migration_log ALTER COLUMN id SET DEFAULT nextval('public.migration_log_id_seq'::regclass);


--
-- Name: scores id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.scores ALTER COLUMN id SET DEFAULT nextval('public.scores_id_seq'::regclass);


--
-- Name: student_profiles id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.student_profiles ALTER COLUMN id SET DEFAULT nextval('public.student_profiles_id_seq'::regclass);


--
-- Name: students id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.students ALTER COLUMN id SET DEFAULT nextval('public.students_id_seq'::regclass);


--
-- Name: support_tickets id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.support_tickets ALTER COLUMN id SET DEFAULT nextval('public.support_tickets_id_seq'::regclass);


--
-- Name: test_records id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.test_records ALTER COLUMN id SET DEFAULT nextval('public.test_records_id_seq'::regclass);


--
-- Name: topics id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.topics ALTER COLUMN id SET DEFAULT nextval('public.topics_id_seq'::regclass);


--
-- Name: users id; Type: DEFAULT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);


--
-- Data for Name: attendance; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.attendance (id, session_id, student_id, is_present) FROM stdin;
\.


--
-- Data for Name: batches; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.batches (id, name, course_class_id) FROM stdin;
\.


--
-- Data for Name: class_sessions; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.class_sessions (id, batch_id, date, label) FROM stdin;
\.


--
-- Data for Name: course_classes; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.course_classes (id, grade_level, subject, user_id, monthly_fee, class_code) FROM stdin;
1	8	Math	1	0	\N
2	8	Math	3	0	Z8MQAQ
3	8	Math	4	0	DNTNGC
\.


--
-- Data for Name: enrollments; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.enrollments (id, student_id, class_id, status) FROM stdin;
\.


--
-- Data for Name: exams; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.exams (id, batch_id, name, date, total_marks) FROM stdin;
\.


--
-- Data for Name: fee_ledger; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.fee_ledger (id, student_id, class_id, month_year, amount_due, status, created_at) FROM stdin;
\.


--
-- Data for Name: homework_statuses; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.homework_statuses (id, homework_id, student_id, is_completed) FROM stdin;
\.


--
-- Data for Name: homeworks; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.homeworks (id, batch_id, title, description, due_date) FROM stdin;
\.


--
-- Data for Name: master_syllabus; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.master_syllabus (id, grade_level, subject, topic_name) FROM stdin;
1	8	Math	Rational Numbers
2	8	Math	Linear Equations in One Variable
3	8	Math	Understanding Quadrilaterals
4	8	Math	Data Handling
5	8	Math	Squares and Square Roots
6	8	Math	Cubes and Cube Roots
7	8	Math	Comparing Quantities
8	8	Math	Algebraic Expressions and Identities
9	8	Math	Mensuration
10	8	Math	Exponents and Powers
11	8	Math	Direct and Inverse Proportions
12	8	Math	Factorisation
13	8	Math	Introduction to Graphs
14	9	Math	Number Systems
15	9	Math	Polynomials
16	9	Math	Coordinate Geometry
17	9	Math	Linear Equations in Two Variables
18	9	Math	Introduction to Euclid's Geometry
19	9	Math	Lines and Angles
20	9	Math	Triangles
21	9	Math	Quadrilaterals
22	9	Math	Circles
23	9	Math	Heron's Formula
24	9	Math	Surface Areas and Volumes
25	9	Math	Statistics
26	10	Math	Real Numbers
27	10	Math	Polynomials
28	10	Math	Pair of Linear Equations in Two Variables
29	10	Math	Quadratic Equations
30	10	Math	Arithmetic Progressions
31	10	Math	Triangles
32	10	Math	Coordinate Geometry
33	10	Math	Introduction to Trigonometry
34	10	Math	Some Applications of Trigonometry
35	10	Math	Circles
36	10	Math	Areas Related to Circles
37	10	Math	Surface Areas and Volumes
38	10	Math	Statistics
39	10	Math	Probability
40	11	Math	Sets
41	11	Math	Relations and Functions
42	11	Math	Trigonometric Functions
43	11	Math	Complex Numbers and Quadratic Equations
44	11	Math	Linear Inequalities
45	11	Math	Permutations and Combinations
46	11	Math	Binomial Theorem
47	11	Math	Sequences and Series
48	11	Math	Straight Lines
49	11	Math	Conic Sections
50	11	Math	Introduction to Three Dimensional Geometry
51	11	Math	Limits and Derivatives
52	11	Math	Statistics
53	11	Math	Probability
54	12	Math	Relations and Functions
55	12	Math	Inverse Trigonometric Functions
56	12	Math	Matrices
57	12	Math	Determinants
58	12	Math	Continuity and Differentiability
59	12	Math	Application of Derivatives
60	12	Math	Integrals
61	12	Math	Application of Integrals
62	12	Math	Differential Equations
63	12	Math	Vector Algebra
64	12	Math	Three Dimensional Geometry
65	12	Math	Linear Programming
66	12	Math	Probability
67	8	Science	Crop Production and Management
68	8	Science	Microorganisms: Friend and Foe
69	8	Science	Synthetic Fibres and Plastics
70	8	Science	Materials: Metals and Non-Metals
71	8	Science	Coal and Petroleum
72	8	Science	Combustion and Flame
73	8	Science	Conservation of Plants and Animals
74	8	Science	Cell - Structure and Functions
75	8	Science	Reproduction in Animals
76	8	Science	Reaching the Age of Adolescence
77	8	Science	Force and Pressure
78	8	Science	Friction
79	8	Science	Sound
80	8	Science	Chemical Effects of Electric Current
81	8	Science	Some Natural Phenomena
82	8	Science	Light
83	8	Science	Stars and the Solar System
84	8	Science	Pollution of Air and Water
85	9	Science	Matter in Our Surroundings
86	9	Science	Is Matter Around Us Pure
87	9	Science	Atoms and Molecules
88	9	Science	Structure of the Atom
89	9	Science	The Fundamental Unit of Life
90	9	Science	Tissues
91	9	Science	Diversity in Living Organisms
92	9	Science	Motion
93	9	Science	Force and Laws of Motion
94	9	Science	Gravitation
95	9	Science	Work and Energy
96	9	Science	Sound
97	9	Science	Why Do We Fall Ill
98	9	Science	Natural Resources
99	9	Science	Improvement in Food Resources
100	10	Science	Chemical Reactions and Equations
101	10	Science	Acids, Bases and Salts
102	10	Science	Metals and Non-metals
103	10	Science	Carbon and its Compounds
104	10	Science	Periodic Classification of Elements
105	10	Science	Life Processes
106	10	Science	Control and Coordination
107	10	Science	How do Organisms Reproduce?
108	10	Science	Heredity and Evolution
109	10	Science	Light - Reflection and Refraction
110	10	Science	The Human Eye and the Colourful World
111	10	Science	Electricity
112	10	Science	Magnetic Effects of Electric Current
113	10	Science	Sources of Energy
114	10	Science	Our Environment
115	10	Science	Sustainable Management of Natural Resources
116	11	Science	Some Basic Concepts of Chemistry
117	11	Science	Structure of Atom
118	11	Science	Classification of Elements
119	11	Science	Chemical Bonding
120	11	Science	States of Matter
121	11	Science	Thermodynamics
122	11	Science	Equilibrium
123	11	Science	Redox Reactions
124	11	Science	Hydrogen
125	11	Science	The s-Block Elements
126	11	Science	The p-Block Elements
127	11	Science	Organic Chemistry - Basic Principles
128	11	Science	Hydrocarbons
129	11	Science	Environmental Chemistry
130	11	Science	Physical World
131	11	Science	Units and Measurements
132	11	Science	Motion in a Straight Line
133	11	Science	Motion in a Plane
134	11	Science	Laws of Motion
135	11	Science	Work, Energy and Power
136	11	Science	System of Particles and Rotational Motion
137	11	Science	Gravitation
138	11	Science	Mechanical Properties of Solids
139	11	Science	Mechanical Properties of Fluids
140	11	Science	Thermal Properties of Matter
141	11	Science	Thermodynamics
142	11	Science	Kinetic Theory
143	11	Science	Oscillations
144	11	Science	Waves
145	11	Science	The Living World
146	11	Science	Biological Classification
147	11	Science	Plant Kingdom
148	11	Science	Animal Kingdom
149	11	Science	Morphology of Flowering Plants
150	11	Science	Anatomy of Flowering Plants
151	11	Science	Structural Organisation in Animals
152	11	Science	Cell: The Unit of Life
153	11	Science	Biomolecules
154	11	Science	Cell Cycle and Cell Division
155	11	Science	Transport in Plants
156	11	Science	Mineral Nutrition
157	11	Science	Photosynthesis in Higher Plants
158	11	Science	Respiration in Plants
159	11	Science	Plant Growth and Development
160	11	Science	Digestion and Absorption
161	11	Science	Breathing and Exchange of Gases
162	11	Science	Body Fluids and Circulation
163	11	Science	Excretory Products and their Elimination
164	11	Science	Locomotion and Movement
165	11	Science	Neural Control and Coordination
166	11	Science	Chemical Coordination and Integration
167	12	Science	Electric Charges and Fields
168	12	Science	Electrostatic Potential and Capacitance
169	12	Science	Current Electricity
170	12	Science	Moving Charges and Magnetism
171	12	Science	Magnetism and Matter
172	12	Science	Electromagnetic Induction
173	12	Science	Alternating Current
174	12	Science	Electromagnetic Waves
175	12	Science	Ray Optics and Optical Instruments
176	12	Science	Wave Optics
177	12	Science	Dual Nature of Radiation and Matter
178	12	Science	Atoms
179	12	Science	Nuclei
180	12	Science	Semiconductor Electronics
181	12	Science	Solid State
182	12	Science	Solutions
183	12	Science	Electrochemistry
184	12	Science	Chemical Kinetics
185	12	Science	Surface Chemistry
186	12	Science	General Principles of Isolation of Elements
187	12	Science	The p-Block Elements
188	12	Science	The d- and f-Block Elements
189	12	Science	Coordination Compounds
190	12	Science	Haloalkanes and Haloarenes
191	12	Science	Alcohols, Phenols and Ethers
192	12	Science	Aldehydes, Ketones and Carboxylic Acids
193	12	Science	Amines
194	12	Science	Biomolecules
195	12	Science	Polymers
196	12	Science	Chemistry in Everyday Life
197	12	Science	Reproduction in Organisms
198	12	Science	Sexual Reproduction in Flowering Plants
199	12	Science	Human Reproduction
200	12	Science	Reproductive Health
201	12	Science	Principles of Inheritance and Variation
202	12	Science	Molecular Basis of Inheritance
203	12	Science	Evolution
204	12	Science	Human Health and Disease
205	12	Science	Strategies for Enhancement in Food Production
206	12	Science	Microbes in Human Welfare
207	12	Science	Biotechnology: Principles and Processes
208	12	Science	Biotechnology and its Applications
209	12	Science	Organisms and Populations
210	12	Science	Ecosystem
211	12	Science	Biodiversity and Conservation
212	12	Science	Environmental Issues
\.


--
-- Data for Name: migration_log; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.migration_log (id, migration_key, ran_at) FROM stdin;
1	initial_user_verification	2026-04-27 06:24:15.305571
\.


--
-- Data for Name: scores; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.scores (id, exam_id, student_id, marks_obtained, drafted_message) FROM stdin;
\.


--
-- Data for Name: student_profiles; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.student_profiles (id, name, age, batch_id, parent_id, family_access_code, student_pin, account_status) FROM stdin;
\.


--
-- Data for Name: students; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.students (id, name, roll_number, course_id, parent_phone, fee_status) FROM stdin;
1	Anashwara Jayaram	1	1	\N	f
2	A	1	2	1234	f
3	Anashwara Jayaram	1	3	8281284662	f
\.


--
-- Data for Name: support_tickets; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.support_tickets (id, user_id, subject, message, status, created_at) FROM stdin;
\.


--
-- Data for Name: test_records; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.test_records (id, student_id, topic_name, marks_obtained, total_marks, test_date) FROM stdin;
\.


--
-- Data for Name: topics; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.topics (id, name, is_completed, is_custom, course_id) FROM stdin;
1	Rational Numbers	f	f	1
2	Linear Equations in One Variable	f	f	1
3	Understanding Quadrilaterals	f	f	1
4	Data Handling	f	f	1
5	Squares and Square Roots	f	f	1
6	Cubes and Cube Roots	f	f	1
7	Comparing Quantities	f	f	1
8	Algebraic Expressions and Identities	f	f	1
9	Mensuration	f	f	1
10	Exponents and Powers	f	f	1
11	Direct and Inverse Proportions	f	f	1
12	Factorisation	f	f	1
13	Introduction to Graphs	f	f	1
14	Rational Numbers	f	f	2
15	Linear Equations in One Variable	f	f	2
16	Understanding Quadrilaterals	f	f	2
17	Data Handling	f	f	2
18	Squares and Square Roots	f	f	2
19	Cubes and Cube Roots	f	f	2
20	Comparing Quantities	f	f	2
21	Algebraic Expressions and Identities	f	f	2
22	Mensuration	f	f	2
23	Exponents and Powers	f	f	2
24	Direct and Inverse Proportions	f	f	2
25	Factorisation	f	f	2
26	Introduction to Graphs	f	f	2
27	Rational Numbers	f	f	3
28	Linear Equations in One Variable	f	f	3
29	Understanding Quadrilaterals	f	f	3
30	Data Handling	f	f	3
31	Squares and Square Roots	f	f	3
32	Cubes and Cube Roots	f	f	3
33	Comparing Quantities	f	f	3
34	Algebraic Expressions and Identities	f	f	3
35	Mensuration	f	f	3
36	Exponents and Powers	f	f	3
37	Direct and Inverse Proportions	f	f	3
38	Factorisation	f	f	3
39	Introduction to Graphs	f	f	3
\.


--
-- Data for Name: users; Type: TABLE DATA; Schema: public; Owner: tutor_track_ai_user
--

COPY public.users (id, username, password_hash, role, is_verified, otp_code, otp_expiry, is_superadmin, trial_ends_at, referral_code, referred_by, is_approved, is_suspended, account_status, upi_id, institute_name, teacher_id, ai_credits, is_trial, has_completed_onboarding) FROM stdin;
1	kavitham123@gmail.com	scrypt:32768:8:1$2YR5ZXhmbLgmXLiR$dedd7fd1460e3cf81a25f17bbe52ccfe2a9dc35d6d6d3ec949bd7ca2dd6526f09fc6c095bde242935566512fe40723ea553d34fbda3d757e7ea639b6c95b0c21	tutor	t	\N	\N	f	\N	\N	\N	t	f	active	\N	\N	\N	10	t	f
2	tutortrackerai@gmail.com	scrypt:32768:8:1$qpQxVBRWqaRr5scZ$9790d40ce8f2b0702bc0d876c62a9a97c23e9115c9c1bdb70dc5d2f71dfe0da4ee7e6d3fec40d044054307a1a49b5d45179df61848e749309b0b0f2e3b2f9dec	admin	t	\N	\N	t	\N	\N	\N	t	f	active	\N	\N	\N	10	t	f
3	anandonit.92@gmail.com	pbkdf2:sha256:1000000$tOQof7BQYjfIxtlo$811952fe229e11b63cf012fcfb4c9bfb4349114c636cd0d6864722a49d03f889	teacher	t	\N	\N	f	\N	TCH-SYUXTD		t	f	active	\N	\N	\N	10	t	f
4	matharcade2025@gmail.com	pbkdf2:sha256:1000000$9CHrt0b4xXLhP8RM$73767154144d88a96b98f93361fe946475e7470fee224956b0062e120661d8f5	teacher	t	\N	\N	f	\N	TCH-VQG8IQ		t	f	active	\N	\N	\N	10	t	f
\.


--
-- Name: attendance_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.attendance_id_seq', 1, false);


--
-- Name: batches_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.batches_id_seq', 1, false);


--
-- Name: class_sessions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.class_sessions_id_seq', 1, false);


--
-- Name: course_classes_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.course_classes_id_seq', 3, true);


--
-- Name: enrollments_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.enrollments_id_seq', 1, false);


--
-- Name: exams_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.exams_id_seq', 1, false);


--
-- Name: fee_ledger_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.fee_ledger_id_seq', 1, false);


--
-- Name: homework_statuses_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.homework_statuses_id_seq', 1, false);


--
-- Name: homeworks_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.homeworks_id_seq', 1, false);


--
-- Name: master_syllabus_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.master_syllabus_id_seq', 212, true);


--
-- Name: migration_log_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.migration_log_id_seq', 1, true);


--
-- Name: scores_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.scores_id_seq', 1, false);


--
-- Name: student_profiles_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.student_profiles_id_seq', 1, false);


--
-- Name: students_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.students_id_seq', 3, true);


--
-- Name: support_tickets_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.support_tickets_id_seq', 1, false);


--
-- Name: test_records_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.test_records_id_seq', 1, false);


--
-- Name: topics_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.topics_id_seq', 39, true);


--
-- Name: users_id_seq; Type: SEQUENCE SET; Schema: public; Owner: tutor_track_ai_user
--

SELECT pg_catalog.setval('public.users_id_seq', 4, true);


--
-- Name: attendance attendance_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT attendance_pkey PRIMARY KEY (id);


--
-- Name: batches batches_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.batches
    ADD CONSTRAINT batches_pkey PRIMARY KEY (id);


--
-- Name: class_sessions class_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.class_sessions
    ADD CONSTRAINT class_sessions_pkey PRIMARY KEY (id);


--
-- Name: course_classes course_classes_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.course_classes
    ADD CONSTRAINT course_classes_pkey PRIMARY KEY (id);


--
-- Name: enrollments enrollments_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.enrollments
    ADD CONSTRAINT enrollments_pkey PRIMARY KEY (id);


--
-- Name: exams exams_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.exams
    ADD CONSTRAINT exams_pkey PRIMARY KEY (id);


--
-- Name: fee_ledger fee_ledger_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.fee_ledger
    ADD CONSTRAINT fee_ledger_pkey PRIMARY KEY (id);


--
-- Name: homework_statuses homework_statuses_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.homework_statuses
    ADD CONSTRAINT homework_statuses_pkey PRIMARY KEY (id);


--
-- Name: homeworks homeworks_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.homeworks
    ADD CONSTRAINT homeworks_pkey PRIMARY KEY (id);


--
-- Name: master_syllabus master_syllabus_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.master_syllabus
    ADD CONSTRAINT master_syllabus_pkey PRIMARY KEY (id);


--
-- Name: migration_log migration_log_migration_key_key; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.migration_log
    ADD CONSTRAINT migration_log_migration_key_key UNIQUE (migration_key);


--
-- Name: migration_log migration_log_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.migration_log
    ADD CONSTRAINT migration_log_pkey PRIMARY KEY (id);


--
-- Name: scores scores_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.scores
    ADD CONSTRAINT scores_pkey PRIMARY KEY (id);


--
-- Name: student_profiles student_profiles_family_access_code_key; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.student_profiles
    ADD CONSTRAINT student_profiles_family_access_code_key UNIQUE (family_access_code);


--
-- Name: student_profiles student_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.student_profiles
    ADD CONSTRAINT student_profiles_pkey PRIMARY KEY (id);


--
-- Name: students students_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.students
    ADD CONSTRAINT students_pkey PRIMARY KEY (id);


--
-- Name: support_tickets support_tickets_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.support_tickets
    ADD CONSTRAINT support_tickets_pkey PRIMARY KEY (id);


--
-- Name: test_records test_records_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.test_records
    ADD CONSTRAINT test_records_pkey PRIMARY KEY (id);


--
-- Name: topics topics_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.topics
    ADD CONSTRAINT topics_pkey PRIMARY KEY (id);


--
-- Name: scores uq_exam_student; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.scores
    ADD CONSTRAINT uq_exam_student UNIQUE (exam_id, student_id);


--
-- Name: homework_statuses uq_homework_student; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.homework_statuses
    ADD CONSTRAINT uq_homework_student UNIQUE (homework_id, student_id);


--
-- Name: attendance uq_session_student; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT uq_session_student UNIQUE (session_id, student_id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: users users_username_key; Type: CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- Name: attendance attendance_session_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT attendance_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.class_sessions(id);


--
-- Name: attendance attendance_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT attendance_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(id);


--
-- Name: batches batches_course_class_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.batches
    ADD CONSTRAINT batches_course_class_id_fkey FOREIGN KEY (course_class_id) REFERENCES public.course_classes(id);


--
-- Name: class_sessions class_sessions_batch_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.class_sessions
    ADD CONSTRAINT class_sessions_batch_id_fkey FOREIGN KEY (batch_id) REFERENCES public.batches(id);


--
-- Name: course_classes course_classes_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.course_classes
    ADD CONSTRAINT course_classes_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: enrollments enrollments_class_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.enrollments
    ADD CONSTRAINT enrollments_class_id_fkey FOREIGN KEY (class_id) REFERENCES public.course_classes(id);


--
-- Name: enrollments enrollments_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.enrollments
    ADD CONSTRAINT enrollments_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.users(id);


--
-- Name: exams exams_batch_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.exams
    ADD CONSTRAINT exams_batch_id_fkey FOREIGN KEY (batch_id) REFERENCES public.batches(id);


--
-- Name: fee_ledger fee_ledger_class_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.fee_ledger
    ADD CONSTRAINT fee_ledger_class_id_fkey FOREIGN KEY (class_id) REFERENCES public.course_classes(id);


--
-- Name: fee_ledger fee_ledger_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.fee_ledger
    ADD CONSTRAINT fee_ledger_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.users(id);


--
-- Name: homework_statuses homework_statuses_homework_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.homework_statuses
    ADD CONSTRAINT homework_statuses_homework_id_fkey FOREIGN KEY (homework_id) REFERENCES public.homeworks(id);


--
-- Name: homework_statuses homework_statuses_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.homework_statuses
    ADD CONSTRAINT homework_statuses_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(id);


--
-- Name: homeworks homeworks_batch_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.homeworks
    ADD CONSTRAINT homeworks_batch_id_fkey FOREIGN KEY (batch_id) REFERENCES public.batches(id);


--
-- Name: scores scores_exam_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.scores
    ADD CONSTRAINT scores_exam_id_fkey FOREIGN KEY (exam_id) REFERENCES public.exams(id);


--
-- Name: scores scores_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.scores
    ADD CONSTRAINT scores_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(id);


--
-- Name: student_profiles student_profiles_batch_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.student_profiles
    ADD CONSTRAINT student_profiles_batch_id_fkey FOREIGN KEY (batch_id) REFERENCES public.batches(id);


--
-- Name: student_profiles student_profiles_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.student_profiles
    ADD CONSTRAINT student_profiles_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.users(id);


--
-- Name: students students_course_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.students
    ADD CONSTRAINT students_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.course_classes(id);


--
-- Name: support_tickets support_tickets_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.support_tickets
    ADD CONSTRAINT support_tickets_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: test_records test_records_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.test_records
    ADD CONSTRAINT test_records_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.students(id);


--
-- Name: topics topics_course_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: tutor_track_ai_user
--

ALTER TABLE ONLY public.topics
    ADD CONSTRAINT topics_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.course_classes(id);


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: -; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres GRANT ALL ON SEQUENCES TO tutor_track_ai_user;


--
-- Name: DEFAULT PRIVILEGES FOR TYPES; Type: DEFAULT ACL; Schema: -; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres GRANT ALL ON TYPES TO tutor_track_ai_user;


--
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: -; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres GRANT ALL ON FUNCTIONS TO tutor_track_ai_user;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: -; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres GRANT ALL ON TABLES TO tutor_track_ai_user;


--
-- PostgreSQL database dump complete
--

\unrestrict fAJX5A6xRr08UkN7sZE6HtrgRiG0MQYdKdBwQhNcxvkIRXMUVFcV5MR5297xSC5

