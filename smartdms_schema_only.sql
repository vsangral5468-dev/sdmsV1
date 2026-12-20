--
-- PostgreSQL database dump
--

\restrict mZ8LgcAO7JcyEt7y9T14gFmcuPiSaXRkyuLpXCIkYCtHwbJTHjbfLSQHQXIWepf

-- Dumped from database version 16.15
-- Dumped by pg_dump version 16.15

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: pgcrypto; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;


--
-- Name: EXTENSION pgcrypto; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION pgcrypto IS 'cryptographic functions';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: app_permissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.app_permissions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    permission_code character varying(120) NOT NULL,
    permission_name character varying(180) NOT NULL,
    description text,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: app_roles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.app_roles (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    role_code character varying(80) NOT NULL,
    role_name character varying(150) NOT NULL,
    description text,
    is_system_role boolean DEFAULT false NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: approval_routes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.approval_routes (
    id text DEFAULT gen_random_uuid() NOT NULL,
    route_name character varying(200) NOT NULL,
    unit_id text,
    draft_nature character varying(30),
    category_id text,
    step_number integer NOT NULL,
    approver_post_id text NOT NULL,
    required_action character varying(30) NOT NULL,
    is_mandatory boolean NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: central_documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.central_documents (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    original_filename character varying(255) NOT NULL,
    system_filename character varying(255) NOT NULL,
    file_path text NOT NULL,
    mime_type character varying(100) NOT NULL,
    file_size_bytes bigint NOT NULL,
    section_id text,
    category_id uuid,
    subcategory_id uuid,
    pertains_to_id text,
    subject text,
    tags text[],
    year integer,
    context_type character varying(50),
    context_id text,
    es_index_status character varying(20) DEFAULT 'PENDING'::character varying,
    es_error_message text,
    uploaded_by_user_id uuid,
    version_number integer DEFAULT 1,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    office_file_id uuid,
    retention_type character varying(10) DEFAULT 'PERM'::character varying NOT NULL,
    attachment_role character varying(40),
    sha256_hash character varying(64),
    file_extension character varying(20),
    page_count integer
);


--
-- Name: communication_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.communication_types (
    id text DEFAULT gen_random_uuid() NOT NULL,
    type_name character varying(100) NOT NULL,
    code character varying(30),
    is_active boolean NOT NULL
);


--
-- Name: contacts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.contacts (
    id text DEFAULT gen_random_uuid() NOT NULL,
    sender_type_id text,
    contact_name character varying(200) NOT NULL,
    designation character varying(200),
    organization_id text,
    organization_name character varying(250),
    ministry_department character varying(250),
    workplace character varying(250),
    address_line_1 character varying(250),
    address_line_2 character varying(250),
    state character varying(100),
    division character varying(100),
    district character varying(100),
    police_station character varying(150),
    postal_code character varying(20),
    country character varying(100),
    email character varying(254),
    mobile_number character varying(30),
    telephone_number character varying(30),
    fax_number character varying(30),
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_by_user_id text NOT NULL,
    contact_rank character varying(200),
    contact_type character varying(100),
    organization character varying(250),
    address text,
    phone character varying(50),
    updated_at timestamp with time zone DEFAULT now(),
    rank_id uuid,
    identity_scope character varying(20) DEFAULT 'EXTERNAL'::character varying NOT NULL,
    organization_unit_id text
);


--
-- Name: delivery_modes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.delivery_modes (
    id text DEFAULT gen_random_uuid() NOT NULL,
    mode_name character varying(100) NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: departments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.departments (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    department_code character varying(50),
    name character varying(200) NOT NULL,
    parent_department_id uuid,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: designations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.designations (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    code character varying(50),
    name character varying(200) NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    designation_name character varying(150),
    designation_code character varying(50)
);


--
-- Name: dispatch_modes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dispatch_modes (
    id text DEFAULT gen_random_uuid() NOT NULL,
    mode_name character varying(50) NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: dispatch_recipients; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dispatch_recipients (
    id text DEFAULT gen_random_uuid() NOT NULL,
    dispatch_id text NOT NULL,
    draft_recipient_id text,
    recipient_name_snapshot character varying(200) NOT NULL,
    recipient_address_snapshot text,
    delivery_mode character varying(30) NOT NULL,
    tracking_number character varying(150),
    delivery_status character varying(30) NOT NULL,
    delivered_at timestamp with time zone,
    delivery_proof_asset_id text
);


--
-- Name: dispatches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dispatches (
    id text DEFAULT gen_random_uuid() NOT NULL,
    dispatch_number character varying(100) NOT NULL,
    draft_id text NOT NULL,
    draft_version_id text NOT NULL,
    issued_asset_id text NOT NULL,
    dispatch_mode character varying(20) NOT NULL,
    dispatch_clerk_user_id text,
    dispatched_by_user_id text NOT NULL,
    dispatched_by_post_id text,
    dispatched_at timestamp with time zone NOT NULL,
    delivery_mode_id text,
    dispatch_status character varying(30) NOT NULL,
    delivery_reference character varying(250),
    delivery_status character varying(30),
    delivery_remarks text,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: document_assets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_assets (
    id text DEFAULT gen_random_uuid() NOT NULL,
    original_filename character varying(255) NOT NULL,
    stored_filename character varying(255) NOT NULL,
    storage_key character varying(500) NOT NULL,
    mime_type character varying(150) NOT NULL,
    extension character varying(20),
    size_bytes bigint NOT NULL,
    sha256_hash character(64) NOT NULL,
    asset_kind character varying(40) NOT NULL,
    parent_asset_id text,
    created_by_user_id text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    malware_scan_status character varying(30) NOT NULL,
    integrity_status character varying(30) NOT NULL,
    source_type character varying(30) NOT NULL,
    section_id text,
    category_id text,
    subcategory_id text,
    es_document_id text,
    chunk_count integer DEFAULT 0,
    ocr_status text DEFAULT 'PENDING'::text NOT NULL,
    ocr_error text,
    os_document_id text,
    indexed_at timestamp with time zone,
    office_file_id text,
    pertains_to_type character varying(20),
    pertains_to_name_snapshot character varying(255),
    pertains_to_rank_snapshot character varying(255),
    pertains_to_org_snapshot character varying(255)
);


--
-- Name: document_categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_categories (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    category_name character varying(255) NOT NULL,
    category_code character varying(50) NOT NULL,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);


--
-- Name: document_chunks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_chunks (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    document_id uuid,
    chunk_index integer NOT NULL,
    page_or_sheet_info text,
    chunk_text text NOT NULL,
    created_at timestamp with time zone DEFAULT now()
);


--
-- Name: document_comments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_comments (
    id text DEFAULT gen_random_uuid() NOT NULL,
    target_type character varying(30) NOT NULL,
    target_id text NOT NULL,
    comment_text text NOT NULL,
    created_by_user_id text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    resolved_at timestamp with time zone,
    resolved_by_user_id text
);


--
-- Name: document_extractions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_extractions (
    id text DEFAULT gen_random_uuid() NOT NULL,
    attachment_id text NOT NULL,
    extraction_method character varying(30) NOT NULL,
    ocr_engine character varying(100),
    engine_version character varying(50),
    language_code character varying(20),
    extracted_text text,
    page_count integer,
    extraction_status character varying(30) NOT NULL,
    error_message text,
    processed_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: document_pages; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_pages (
    id text DEFAULT gen_random_uuid() NOT NULL,
    attachment_id text NOT NULL,
    page_number integer NOT NULL,
    page_text text,
    ocr_confidence numeric(5,2),
    language_code character varying(20),
    created_at timestamp with time zone NOT NULL
);


--
-- Name: document_receipts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_receipts (
    id text DEFAULT gen_random_uuid() NOT NULL,
    diary_number character varying(100) NOT NULL,
    nature_of_receipt character varying(20) DEFAULT 'Physical'::character varying NOT NULL,
    document_title character varying(500) NOT NULL,
    subject character varying(500) NOT NULL,
    subject_description text,
    letter_reference_number character varying(250),
    letter_date date,
    received_at timestamp with time zone DEFAULT now() NOT NULL,
    diary_received_date date DEFAULT CURRENT_DATE NOT NULL,
    due_date date,
    communication_type_id text,
    delivery_mode_id text,
    sender_contact_id text,
    sender_type_id text,
    sender_name_snapshot character varying(200),
    sender_designation_snapshot character varying(200),
    sender_organization_snapshot character varying(250),
    section_id text,
    created_for_user_id text,
    assigned_post_id uuid,
    office_file_id text,
    category_id text,
    subcategory_id text,
    security_classification_id text NOT NULL,
    language_id text,
    enclosure_details text,
    remarks text,
    receipt_status character varying(30) DEFAULT 'REGISTERED'::character varying NOT NULL,
    created_by_user_id text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_by_user_id text,
    record_version integer DEFAULT 1 NOT NULL,
    purpose character varying(50) DEFAULT 'FOR_INFORMATION'::character varying,
    sender_identity_type character varying(20),
    sender_unit_id text
);


--
-- Name: document_signatures; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_signatures (
    id text DEFAULT gen_random_uuid() NOT NULL,
    document_asset_id text NOT NULL,
    target_type character varying(30) NOT NULL,
    target_id text NOT NULL,
    signer_user_id text NOT NULL,
    signer_post_id text,
    signature_method character varying(30) NOT NULL,
    certificate_subject text,
    certificate_serial_number character varying(200),
    certificate_issuer text,
    signature_digest text,
    signed_at timestamp with time zone NOT NULL,
    verification_status character varying(30) NOT NULL,
    verification_details jsonb,
    signed_asset_sha256 character(64) NOT NULL,
    revocation_check_at timestamp with time zone
);


--
-- Name: document_stamp_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_stamp_events (
    id text DEFAULT gen_random_uuid() NOT NULL,
    document_asset_id text NOT NULL,
    stamp_id text NOT NULL,
    applied_by_user_id text NOT NULL,
    applied_at timestamp with time zone NOT NULL,
    page_number integer,
    position_x numeric(10,4),
    position_y numeric(10,4),
    stamp_reason text,
    result_asset_id text NOT NULL
);


--
-- Name: document_stamps; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_stamps (
    id text DEFAULT gen_random_uuid() NOT NULL,
    stamp_name character varying(150) NOT NULL,
    stamp_type character varying(30) NOT NULL,
    stamp_asset_id text,
    allowed_use character varying(50) NOT NULL,
    requires_authorization boolean NOT NULL,
    is_active boolean NOT NULL,
    created_by_user_id text NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: document_subcategories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_subcategories (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    category_id uuid NOT NULL,
    subcategory_name character varying(255) NOT NULL,
    subcategory_code character varying(50) NOT NULL,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);


--
-- Name: document_templates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_templates (
    id text DEFAULT gen_random_uuid() NOT NULL,
    template_name character varying(200) NOT NULL,
    template_type character varying(40) NOT NULL,
    template_asset_id text NOT NULL,
    version_number integer NOT NULL,
    placeholder_schema jsonb,
    is_active boolean NOT NULL,
    created_by_user_id text NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: document_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_types (
    id text DEFAULT gen_random_uuid() NOT NULL,
    extension character varying(20) NOT NULL,
    mime_type character varying(150),
    is_allowed boolean NOT NULL,
    max_size_bytes bigint,
    requires_conversion boolean NOT NULL,
    is_active boolean DEFAULT true
);


--
-- Name: draft_approvals; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.draft_approvals (
    id text DEFAULT gen_random_uuid() NOT NULL,
    draft_id text NOT NULL,
    draft_version_id text NOT NULL,
    approver_user_id text,
    approver_post_id text NOT NULL,
    approval_sequence integer NOT NULL,
    approval_status character varying(30) NOT NULL,
    decision_remarks text,
    assigned_at timestamp with time zone NOT NULL,
    decided_at timestamp with time zone,
    decision_hash character(64)
);


--
-- Name: draft_natures; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.draft_natures (
    id text DEFAULT gen_random_uuid() NOT NULL,
    nature_name character varying(50) NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: draft_recipients; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.draft_recipients (
    id text DEFAULT gen_random_uuid() NOT NULL,
    draft_id text NOT NULL,
    recipient_order integer NOT NULL,
    recipient_type_id text,
    contact_id text,
    organization_id text,
    recipient_name_snapshot character varying(200) NOT NULL,
    designation_snapshot character varying(200),
    address_snapshot text,
    email_snapshot character varying(254),
    mobile_snapshot character varying(30),
    recipient_role character varying(20) NOT NULL
);


--
-- Name: draft_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.draft_versions (
    id text DEFAULT gen_random_uuid() NOT NULL,
    draft_id text NOT NULL,
    version_number integer NOT NULL,
    draft_content text,
    asset_id text,
    content_hash character(64),
    created_by_user_id text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    version_status character varying(30) NOT NULL,
    change_summary text,
    submitted_at timestamp with time zone,
    document_asset_id text,
    content_html text,
    content_plain_text text,
    content_hash_sha256 character(64),
    approved_at timestamp with time zone,
    is_immutable boolean NOT NULL
);


--
-- Name: drafts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.drafts (
    id text DEFAULT gen_random_uuid() NOT NULL,
    draft_number character varying(100) NOT NULL,
    office_file_id text,
    source_receipt_id text,
    draft_nature character varying(20) NOT NULL,
    draft_title character varying(500) NOT NULL,
    reply_type_id text,
    communication_type_id text,
    language_id text,
    recipient_type_id text,
    created_by_user_id text NOT NULL,
    created_by_post_id text,
    created_at timestamp with time zone NOT NULL,
    current_version_id text,
    draft_status character varying(30) NOT NULL,
    enable_multi_sign boolean NOT NULL,
    draft_format character varying(30) NOT NULL,
    category_id text,
    updated_at timestamp with time zone NOT NULL,
    approval_required boolean NOT NULL,
    final_issued_version_id text,
    section_id text,
    subcategory_id text,
    priority_id text,
    subject text,
    reference_number text,
    reference_type text
);


--
-- Name: file_heads; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.file_heads (
    id text DEFAULT (gen_random_uuid())::text NOT NULL,
    head_code character varying(50) NOT NULL,
    head_name character varying(200) NOT NULL,
    level character varying(20) NOT NULL,
    parent_id text,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT now(),
    CONSTRAINT file_heads_level_check CHECK (((level)::text = ANY (ARRAY[('BASIC'::character varying)::text, ('SECONDARY'::character varying)::text, ('TERTIARY'::character varying)::text])))
);


--
-- Name: languages; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.languages (
    id text DEFAULT gen_random_uuid() NOT NULL,
    language_name character varying(100) NOT NULL,
    language_code character varying(20),
    is_active boolean NOT NULL
);


--
-- Name: master_data_audit; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.master_data_audit (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    actor_user_id uuid,
    entity_table character varying(150) NOT NULL,
    entity_id uuid,
    action character varying(40) NOT NULL,
    before_data jsonb,
    after_data jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: note_attachments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.note_attachments (
    id text DEFAULT gen_random_uuid() NOT NULL,
    note_id text NOT NULL,
    note_version_id text,
    document_asset_id text NOT NULL,
    attachment_role character varying(30) NOT NULL,
    display_order integer NOT NULL,
    description character varying(500),
    uploaded_by_user_id text NOT NULL,
    uploaded_at timestamp with time zone NOT NULL,
    is_required boolean NOT NULL
);


--
-- Name: note_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.note_types (
    id text DEFAULT gen_random_uuid() NOT NULL,
    type_name character varying(20) NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: note_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.note_versions (
    id text DEFAULT gen_random_uuid() NOT NULL,
    note_id text NOT NULL,
    version_number integer NOT NULL,
    content_html text,
    content_plain_text text,
    content_hash_sha256 character(64) NOT NULL,
    version_kind character varying(30) NOT NULL,
    created_by_user_id text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    change_summary text,
    is_finalized boolean NOT NULL,
    finalized_at timestamp with time zone,
    finalized_by_user_id text
);


--
-- Name: notifications; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notifications (
    id uuid NOT NULL,
    recipient_user_id uuid NOT NULL,
    task_id uuid,
    receipt_id text,
    notification_type character varying(50) NOT NULL,
    title character varying(240) NOT NULL,
    body text NOT NULL,
    dedupe_key character varying(300) NOT NULL,
    scheduled_at timestamp with time zone NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    read_at timestamp with time zone
);


--
-- Name: office_files; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.office_files (
    id text DEFAULT gen_random_uuid() NOT NULL,
    file_number character varying(100) NOT NULL,
    computer_number character varying(100),
    file_title character varying(500) NOT NULL,
    subject_category_id text,
    section_id text,
    created_by_user_id text NOT NULL,
    created_for_user_id text,
    responsible_post_id text,
    file_status character varying(30) NOT NULL,
    opened_on date NOT NULL,
    closed_on timestamp with time zone,
    closed_by_user_id text,
    closing_remarks text,
    retention_category_id text,
    file_type character varying(20) DEFAULT 'SFS'::character varying,
    department_code character varying(50),
    basic_head character varying(100),
    secondary_head character varying(100),
    section_code character varying(50),
    file_year integer,
    previous_reference character varying(100),
    later_reference character varying(100),
    basic_head_id text,
    secondary_head_id text,
    security_classification_id text,
    language_id text,
    file_remarks text,
    file_nature character varying(20) DEFAULT 'Physical'::character varying,
    pertains_to_contact_id uuid,
    subcategory_id uuid,
    section_code3 character varying(3),
    category_code3 character varying(3),
    subcategory_code3 character varying(3),
    pertains_to_organization_id uuid,
    pertains_to_name_snapshot character varying(250),
    pertains_to_rank_snapshot character varying(200),
    pertains_to_org_snapshot character varying(250),
    pertains_to_type character varying(20),
    pertains_to_unit_id text
);


--
-- Name: office_notes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.office_notes (
    id text DEFAULT gen_random_uuid() NOT NULL,
    office_file_id text NOT NULL,
    note_number integer NOT NULL,
    note_type character varying(20) NOT NULL,
    note_title character varying(300),
    current_version_id text,
    note_status character varying(30) NOT NULL,
    created_by_user_id text NOT NULL,
    created_by_post_id text,
    created_at timestamp with time zone NOT NULL,
    confirmed_at timestamp with time zone,
    confirmed_by_user_id text,
    sent_at timestamp with time zone,
    sent_by_user_id text,
    pulled_back_at timestamp with time zone,
    pull_back_reason text,
    security_classification_id text,
    record_version integer NOT NULL,
    CONSTRAINT office_notes_note_type_check CHECK ((lower((note_type)::text) = ANY (ARRAY['yellow'::text, 'green'::text])))
);


--
-- Name: organization_posts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.organization_posts (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    post_code character varying(100) NOT NULL,
    post_name character varying(200) NOT NULL,
    department_id uuid NOT NULL,
    designation_id uuid,
    parent_post_id uuid,
    current_employee_id uuid,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    unit_id text,
    reports_to_post_id text,
    marking_abbreviation character varying(30)
);


--
-- Name: organization_units; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.organization_units (
    id text DEFAULT gen_random_uuid() NOT NULL,
    unit_code character varying(50),
    unit_name character varying(200) NOT NULL,
    unit_type character varying(30) NOT NULL,
    parent_unit_id text,
    is_active boolean NOT NULL
);


--
-- Name: organizations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.organizations (
    id text DEFAULT gen_random_uuid() NOT NULL,
    organization_name character varying(250) NOT NULL,
    organization_type character varying(50),
    parent_organization_id text,
    is_active boolean,
    created_at timestamp with time zone,
    organization_code character varying(20)
);


--
-- Name: priority_levels; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.priority_levels (
    id text DEFAULT gen_random_uuid() NOT NULL,
    priority_name character varying(50) NOT NULL,
    sort_order smallint NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: ranks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ranks (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    rank_name character varying(200) NOT NULL,
    rank_code character varying(20),
    sort_order integer DEFAULT 100 NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: receipt_attachments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.receipt_attachments (
    id text DEFAULT gen_random_uuid() NOT NULL,
    receipt_id text NOT NULL,
    original_filename character varying(255) NOT NULL,
    stored_filename character varying(255) NOT NULL,
    storage_key character varying(500) NOT NULL,
    mime_type character varying(150) NOT NULL,
    file_extension character varying(20),
    file_size_bytes bigint NOT NULL,
    sha256_hash character(64) NOT NULL,
    attachment_role character varying(30) NOT NULL,
    is_primary boolean NOT NULL,
    page_count integer,
    uploaded_by_user_id text NOT NULL,
    uploaded_at timestamp with time zone NOT NULL,
    scan_status character varying(30) NOT NULL,
    ocr_status character varying(30) NOT NULL,
    detected_language character varying(50),
    integrity_status character varying(30) NOT NULL
);


--
-- Name: receipt_audit_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.receipt_audit_events (
    id text DEFAULT gen_random_uuid() NOT NULL,
    receipt_id text NOT NULL,
    event_type character varying(100) NOT NULL,
    actor_user_id text,
    actor_post_id text,
    event_at timestamp with time zone NOT NULL,
    before_data jsonb,
    after_data jsonb,
    reason text,
    client_ip text,
    event_hash character(64)
);


--
-- Name: receipt_movements; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.receipt_movements (
    id text DEFAULT gen_random_uuid() NOT NULL,
    receipt_id text NOT NULL,
    from_post_id text,
    to_post_id text NOT NULL,
    sent_by_user_id text NOT NULL,
    action_id text NOT NULL,
    priority_id text NOT NULL,
    assigned_at timestamp with time zone NOT NULL,
    due_at timestamp with time zone,
    instructions text,
    movement_status character varying(30) NOT NULL,
    received_by_user_id text,
    received_at timestamp with time zone,
    completed_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: receipt_references; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.receipt_references (
    id text DEFAULT gen_random_uuid() NOT NULL,
    receipt_id text NOT NULL,
    reference_type character varying(20) NOT NULL,
    reference_text character varying(250) NOT NULL,
    referenced_receipt_id text,
    referenced_office_file_id text,
    reference_date date,
    remarks text,
    created_by_user_id text NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: receipt_reminders; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.receipt_reminders (
    id text DEFAULT gen_random_uuid() NOT NULL,
    receipt_id text NOT NULL,
    remind_user_id text,
    remind_post_id text,
    reminder_at timestamp with time zone NOT NULL,
    reminder_type character varying(30) NOT NULL,
    channel character varying(20) NOT NULL,
    notification_status character varying(30) NOT NULL,
    sent_at timestamp with time zone,
    created_by_user_id text NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: receipt_tags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.receipt_tags (
    receipt_id text NOT NULL,
    tag_id text NOT NULL,
    added_by_user_id text NOT NULL,
    added_at timestamp with time zone NOT NULL
);


--
-- Name: recipient_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.recipient_types (
    id text DEFAULT gen_random_uuid() NOT NULL,
    type_name character varying(50) NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: reply_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.reply_types (
    id text DEFAULT gen_random_uuid() NOT NULL,
    type_name character varying(100) NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: retention_categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.retention_categories (
    id text DEFAULT gen_random_uuid() NOT NULL,
    category_code character varying(20) NOT NULL,
    category_name character varying(100) NOT NULL,
    retention_years integer,
    is_active boolean NOT NULL
);


--
-- Name: role_permissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.role_permissions (
    role_id uuid NOT NULL,
    permission_id uuid NOT NULL
);


--
-- Name: security_classifications; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.security_classifications (
    id text DEFAULT gen_random_uuid() NOT NULL,
    classification_name character varying(50) NOT NULL,
    sort_order smallint NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: sender_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sender_types (
    id text DEFAULT gen_random_uuid() NOT NULL,
    type_name character varying(100) NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: signature_methods; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.signature_methods (
    id text DEFAULT gen_random_uuid() NOT NULL,
    method_name character varying(50) NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: standalone_documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.standalone_documents (
    id text DEFAULT (gen_random_uuid())::text NOT NULL,
    document_title text NOT NULL,
    file_path text NOT NULL,
    file_size_bytes bigint NOT NULL,
    mime_type text,
    file_extension text,
    section_id text,
    category_id text,
    subcategory_id text,
    es_document_id text,
    chunk_count integer DEFAULT 0,
    uploaded_by_user_id uuid,
    uploaded_at timestamp with time zone DEFAULT now(),
    is_active boolean DEFAULT true,
    metadata jsonb DEFAULT '{}'::jsonb
);


--
-- Name: subject_categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.subject_categories (
    id text DEFAULT gen_random_uuid() NOT NULL,
    category_name character varying(200) NOT NULL,
    parent_category_id text,
    is_active boolean NOT NULL,
    sort_order integer NOT NULL,
    section_id uuid
);


--
-- Name: subject_subcategories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.subject_subcategories (
    id text DEFAULT (gen_random_uuid())::text NOT NULL,
    category_id text NOT NULL,
    subcategory_name character varying(255) NOT NULL,
    description text,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT now()
);


--
-- Name: tags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tags (
    id text DEFAULT gen_random_uuid() NOT NULL,
    tag_name character varying(100) NOT NULL,
    description text,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: task_attachments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_attachments (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    task_id uuid,
    note_id uuid,
    document_asset_id text,
    created_at timestamp with time zone DEFAULT now()
);


--
-- Name: user_accounts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_accounts (
    id text DEFAULT gen_random_uuid() NOT NULL,
    username character varying(100) NOT NULL,
    password_hash character varying(255) NOT NULL,
    full_name character varying(200) NOT NULL,
    designation_id text,
    primary_unit_id text,
    email character varying(254),
    mobile_number character varying(30),
    account_status character varying(20) NOT NULL,
    last_login_at timestamp with time zone
);


--
-- Name: user_post_assignments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_post_assignments (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid NOT NULL,
    post_id uuid NOT NULL,
    assignment_type character varying(30) DEFAULT 'PRIMARY'::character varying NOT NULL,
    valid_from timestamp with time zone DEFAULT now() NOT NULL,
    valid_to timestamp with time zone,
    assigned_by_user_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT user_post_assignments_assignment_type_check CHECK (((assignment_type)::text = ANY (ARRAY[('PRIMARY'::character varying)::text, ('ADDITIONAL_CHARGE'::character varying)::text, ('TEMPORARY'::character varying)::text]))),
    CONSTRAINT user_post_assignments_check CHECK (((valid_to IS NULL) OR (valid_to > valid_from)))
);


--
-- Name: user_roles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_roles (
    user_id uuid NOT NULL,
    role_id uuid NOT NULL,
    assigned_by_user_id uuid,
    assigned_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    username character varying(150) NOT NULL,
    email character varying(320) NOT NULL,
    password_hash character varying(255) NOT NULL,
    display_name character varying(200) NOT NULL,
    role character varying(50) DEFAULT 'clerk'::character varying NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    employee_code character varying(100),
    mobile_number character varying(30),
    failed_login_attempts integer DEFAULT 0 NOT NULL,
    locked_until timestamp with time zone,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT users_failed_login_attempts_check CHECK ((failed_login_attempts >= 0))
);


--
-- Name: work_task_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.work_task_events (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    task_id uuid NOT NULL,
    actor_user_id uuid NOT NULL,
    event_type character varying(40) NOT NULL,
    from_status character varying(24),
    to_status character varying(24),
    event_details jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: work_task_notes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.work_task_notes (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    task_id uuid NOT NULL,
    author_user_id uuid NOT NULL,
    note_text text NOT NULL,
    note_type character varying(20) DEFAULT 'PROGRESS'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT work_task_notes_note_text_check CHECK ((length(TRIM(BOTH FROM note_text)) > 0)),
    CONSTRAINT work_task_notes_note_type_check CHECK (((note_type)::text = ANY (ARRAY[('PROGRESS'::character varying)::text, ('QUESTION'::character varying)::text, ('BLOCKER'::character varying)::text, ('RESPONSE'::character varying)::text, ('REVIEW'::character varying)::text])))
);


--
-- Name: work_tasks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.work_tasks (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    task_number character varying(100) NOT NULL,
    receipt_id text,
    title character varying(300) NOT NULL,
    instructions text NOT NULL,
    priority character varying(20) DEFAULT 'NORMAL'::character varying NOT NULL,
    status character varying(24) DEFAULT 'ASSIGNED'::character varying NOT NULL,
    assigned_to_user_id uuid NOT NULL,
    assigned_by_user_id uuid NOT NULL,
    created_by_user_id uuid NOT NULL,
    due_at timestamp with time zone,
    submitted_at timestamp with time zone,
    reviewed_at timestamp with time zone,
    closed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    row_version integer DEFAULT 1 NOT NULL,
    CONSTRAINT work_tasks_priority_check CHECK (((priority)::text = ANY (ARRAY[('LOW'::character varying)::text, ('NORMAL'::character varying)::text, ('HIGH'::character varying)::text, ('URGENT'::character varying)::text]))),
    CONSTRAINT work_tasks_row_version_check CHECK ((row_version > 0)),
    CONSTRAINT work_tasks_status_check CHECK (((status)::text = ANY ((ARRAY['ASSIGNED'::character varying, 'ACKNOWLEDGED'::character varying, 'IN_PROGRESS'::character varying, 'BLOCKED'::character varying, 'SUBMITTED'::character varying, 'RETURNED'::character varying, 'APPROVED'::character varying, 'CLOSED'::character varying, 'REJECTED'::character varying])::text[])))
);


--
-- Name: workflow_actions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.workflow_actions (
    id text DEFAULT gen_random_uuid() NOT NULL,
    action_name character varying(100) NOT NULL,
    action_code character varying(50) NOT NULL,
    is_active boolean NOT NULL
);


--
-- Name: workflow_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.workflow_events (
    id text DEFAULT gen_random_uuid() NOT NULL,
    target_type character varying(30) NOT NULL,
    target_id text NOT NULL,
    event_type character varying(100) NOT NULL,
    actor_user_id text,
    actor_post_id text,
    event_at timestamp with time zone NOT NULL,
    before_data jsonb,
    after_data jsonb,
    reason text,
    event_hash character(64)
);


--
-- Name: workflow_tasks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.workflow_tasks (
    id text DEFAULT gen_random_uuid() NOT NULL,
    target_type character varying(30) NOT NULL,
    target_id text NOT NULL,
    task_type character varying(30) NOT NULL,
    assigned_to_user_id text,
    assigned_to_post_id uuid NOT NULL,
    assigned_by_user_id text NOT NULL,
    priority_id text,
    task_status character varying(30) NOT NULL,
    assigned_at timestamp with time zone NOT NULL,
    due_at timestamp with time zone,
    completed_at timestamp with time zone,
    task_remarks text
);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: app_permissions app_permissions_permission_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.app_permissions
    ADD CONSTRAINT app_permissions_permission_code_key UNIQUE (permission_code);


--
-- Name: app_permissions app_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.app_permissions
    ADD CONSTRAINT app_permissions_pkey PRIMARY KEY (id);


--
-- Name: app_roles app_roles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.app_roles
    ADD CONSTRAINT app_roles_pkey PRIMARY KEY (id);


--
-- Name: app_roles app_roles_role_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.app_roles
    ADD CONSTRAINT app_roles_role_code_key UNIQUE (role_code);


--
-- Name: app_roles app_roles_role_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.app_roles
    ADD CONSTRAINT app_roles_role_name_key UNIQUE (role_name);


--
-- Name: approval_routes approval_routes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.approval_routes
    ADD CONSTRAINT approval_routes_pkey PRIMARY KEY (id);


--
-- Name: central_documents central_documents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.central_documents
    ADD CONSTRAINT central_documents_pkey PRIMARY KEY (id);


--
-- Name: communication_types communication_types_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.communication_types
    ADD CONSTRAINT communication_types_code_key UNIQUE (code);


--
-- Name: communication_types communication_types_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.communication_types
    ADD CONSTRAINT communication_types_pkey PRIMARY KEY (id);


--
-- Name: communication_types communication_types_type_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.communication_types
    ADD CONSTRAINT communication_types_type_name_key UNIQUE (type_name);


--
-- Name: contacts contacts_contact_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contacts
    ADD CONSTRAINT contacts_contact_name_key UNIQUE (contact_name);


--
-- Name: contacts contacts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contacts
    ADD CONSTRAINT contacts_pkey PRIMARY KEY (id);


--
-- Name: delivery_modes delivery_modes_mode_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.delivery_modes
    ADD CONSTRAINT delivery_modes_mode_name_key UNIQUE (mode_name);


--
-- Name: delivery_modes delivery_modes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.delivery_modes
    ADD CONSTRAINT delivery_modes_pkey PRIMARY KEY (id);


--
-- Name: departments departments_department_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_department_code_key UNIQUE (department_code);


--
-- Name: departments departments_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_name_key UNIQUE (name);


--
-- Name: departments departments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_pkey PRIMARY KEY (id);


--
-- Name: designations designations_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.designations
    ADD CONSTRAINT designations_code_key UNIQUE (code);


--
-- Name: designations designations_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.designations
    ADD CONSTRAINT designations_name_key UNIQUE (name);


--
-- Name: designations designations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.designations
    ADD CONSTRAINT designations_pkey PRIMARY KEY (id);


--
-- Name: dispatch_modes dispatch_modes_mode_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dispatch_modes
    ADD CONSTRAINT dispatch_modes_mode_name_key UNIQUE (mode_name);


--
-- Name: dispatch_modes dispatch_modes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dispatch_modes
    ADD CONSTRAINT dispatch_modes_pkey PRIMARY KEY (id);


--
-- Name: dispatch_recipients dispatch_recipients_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dispatch_recipients
    ADD CONSTRAINT dispatch_recipients_pkey PRIMARY KEY (id);


--
-- Name: dispatches dispatches_dispatch_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dispatches
    ADD CONSTRAINT dispatches_dispatch_number_key UNIQUE (dispatch_number);


--
-- Name: dispatches dispatches_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dispatches
    ADD CONSTRAINT dispatches_pkey PRIMARY KEY (id);


--
-- Name: document_assets document_assets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_assets
    ADD CONSTRAINT document_assets_pkey PRIMARY KEY (id);


--
-- Name: document_assets document_assets_storage_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_assets
    ADD CONSTRAINT document_assets_storage_key_key UNIQUE (storage_key);


--
-- Name: document_categories document_categories_category_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_categories
    ADD CONSTRAINT document_categories_category_code_key UNIQUE (category_code);


--
-- Name: document_categories document_categories_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_categories
    ADD CONSTRAINT document_categories_pkey PRIMARY KEY (id);


--
-- Name: document_chunks document_chunks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_chunks
    ADD CONSTRAINT document_chunks_pkey PRIMARY KEY (id);


--
-- Name: document_comments document_comments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_comments
    ADD CONSTRAINT document_comments_pkey PRIMARY KEY (id);


--
-- Name: document_extractions document_extractions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_extractions
    ADD CONSTRAINT document_extractions_pkey PRIMARY KEY (id);


--
-- Name: document_pages document_pages_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_pages
    ADD CONSTRAINT document_pages_pkey PRIMARY KEY (id);


--
-- Name: document_receipts document_receipts_diary_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_receipts
    ADD CONSTRAINT document_receipts_diary_number_key UNIQUE (diary_number);


--
-- Name: document_receipts document_receipts_letter_reference_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_receipts
    ADD CONSTRAINT document_receipts_letter_reference_number_key UNIQUE (letter_reference_number);


--
-- Name: document_receipts document_receipts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_receipts
    ADD CONSTRAINT document_receipts_pkey PRIMARY KEY (id);


--
-- Name: document_signatures document_signatures_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_signatures
    ADD CONSTRAINT document_signatures_pkey PRIMARY KEY (id);


--
-- Name: document_stamp_events document_stamp_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_stamp_events
    ADD CONSTRAINT document_stamp_events_pkey PRIMARY KEY (id);


--
-- Name: document_stamps document_stamps_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_stamps
    ADD CONSTRAINT document_stamps_pkey PRIMARY KEY (id);


--
-- Name: document_subcategories document_subcategories_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_subcategories
    ADD CONSTRAINT document_subcategories_pkey PRIMARY KEY (id);


--
-- Name: document_subcategories document_subcategories_subcategory_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_subcategories
    ADD CONSTRAINT document_subcategories_subcategory_code_key UNIQUE (subcategory_code);


--
-- Name: document_templates document_templates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_templates
    ADD CONSTRAINT document_templates_pkey PRIMARY KEY (id);


--
-- Name: document_types document_types_extension_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_types
    ADD CONSTRAINT document_types_extension_key UNIQUE (extension);


--
-- Name: document_types document_types_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_types
    ADD CONSTRAINT document_types_pkey PRIMARY KEY (id);


--
-- Name: draft_approvals draft_approvals_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.draft_approvals
    ADD CONSTRAINT draft_approvals_pkey PRIMARY KEY (id);


--
-- Name: draft_natures draft_natures_nature_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.draft_natures
    ADD CONSTRAINT draft_natures_nature_name_key UNIQUE (nature_name);


--
-- Name: draft_natures draft_natures_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.draft_natures
    ADD CONSTRAINT draft_natures_pkey PRIMARY KEY (id);


--
-- Name: draft_recipients draft_recipients_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.draft_recipients
    ADD CONSTRAINT draft_recipients_pkey PRIMARY KEY (id);


--
-- Name: draft_versions draft_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.draft_versions
    ADD CONSTRAINT draft_versions_pkey PRIMARY KEY (id);


--
-- Name: drafts drafts_draft_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drafts
    ADD CONSTRAINT drafts_draft_number_key UNIQUE (draft_number);


--
-- Name: drafts drafts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drafts
    ADD CONSTRAINT drafts_pkey PRIMARY KEY (id);


--
-- Name: file_heads file_heads_head_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file_heads
    ADD CONSTRAINT file_heads_head_code_key UNIQUE (head_code);


--
-- Name: file_heads file_heads_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file_heads
    ADD CONSTRAINT file_heads_pkey PRIMARY KEY (id);


--
-- Name: languages languages_language_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.languages
    ADD CONSTRAINT languages_language_code_key UNIQUE (language_code);


--
-- Name: languages languages_language_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.languages
    ADD CONSTRAINT languages_language_name_key UNIQUE (language_name);


--
-- Name: languages languages_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.languages
    ADD CONSTRAINT languages_pkey PRIMARY KEY (id);


--
-- Name: master_data_audit master_data_audit_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.master_data_audit
    ADD CONSTRAINT master_data_audit_pkey PRIMARY KEY (id);


--
-- Name: note_attachments note_attachments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.note_attachments
    ADD CONSTRAINT note_attachments_pkey PRIMARY KEY (id);


--
-- Name: note_types note_types_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.note_types
    ADD CONSTRAINT note_types_pkey PRIMARY KEY (id);


--
-- Name: note_types note_types_type_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.note_types
    ADD CONSTRAINT note_types_type_name_key UNIQUE (type_name);


--
-- Name: note_versions note_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.note_versions
    ADD CONSTRAINT note_versions_pkey PRIMARY KEY (id);


--
-- Name: notifications notifications_dedupe_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_dedupe_key_key UNIQUE (dedupe_key);


--
-- Name: notifications notifications_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_pkey PRIMARY KEY (id);


--
-- Name: office_files office_files_computer_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.office_files
    ADD CONSTRAINT office_files_computer_number_key UNIQUE (computer_number);


--
-- Name: office_files office_files_file_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.office_files
    ADD CONSTRAINT office_files_file_number_key UNIQUE (file_number);


--
-- Name: office_files office_files_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.office_files
    ADD CONSTRAINT office_files_pkey PRIMARY KEY (id);


--
-- Name: office_notes office_notes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.office_notes
    ADD CONSTRAINT office_notes_pkey PRIMARY KEY (id);


--
-- Name: organization_posts organization_posts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_posts
    ADD CONSTRAINT organization_posts_pkey PRIMARY KEY (id);


--
-- Name: organization_posts organization_posts_post_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_posts
    ADD CONSTRAINT organization_posts_post_code_key UNIQUE (post_code);


--
-- Name: organization_units organization_units_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_units
    ADD CONSTRAINT organization_units_pkey PRIMARY KEY (id);


--
-- Name: organization_units organization_units_unit_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_units
    ADD CONSTRAINT organization_units_unit_code_key UNIQUE (unit_code);


--
-- Name: organizations organizations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organizations
    ADD CONSTRAINT organizations_pkey PRIMARY KEY (id);


--
-- Name: receipt_tags pk_receipt_tags; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_tags
    ADD CONSTRAINT pk_receipt_tags PRIMARY KEY (receipt_id, tag_id);


--
-- Name: priority_levels priority_levels_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.priority_levels
    ADD CONSTRAINT priority_levels_pkey PRIMARY KEY (id);


--
-- Name: priority_levels priority_levels_priority_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.priority_levels
    ADD CONSTRAINT priority_levels_priority_name_key UNIQUE (priority_name);


--
-- Name: priority_levels priority_levels_sort_order_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.priority_levels
    ADD CONSTRAINT priority_levels_sort_order_key UNIQUE (sort_order);


--
-- Name: ranks ranks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ranks
    ADD CONSTRAINT ranks_pkey PRIMARY KEY (id);


--
-- Name: receipt_attachments receipt_attachments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_attachments
    ADD CONSTRAINT receipt_attachments_pkey PRIMARY KEY (id);


--
-- Name: receipt_attachments receipt_attachments_storage_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_attachments
    ADD CONSTRAINT receipt_attachments_storage_key_key UNIQUE (storage_key);


--
-- Name: receipt_audit_events receipt_audit_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_audit_events
    ADD CONSTRAINT receipt_audit_events_pkey PRIMARY KEY (id);


--
-- Name: receipt_movements receipt_movements_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_movements
    ADD CONSTRAINT receipt_movements_pkey PRIMARY KEY (id);


--
-- Name: receipt_references receipt_references_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_references
    ADD CONSTRAINT receipt_references_pkey PRIMARY KEY (id);


--
-- Name: receipt_reminders receipt_reminders_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_reminders
    ADD CONSTRAINT receipt_reminders_pkey PRIMARY KEY (id);


--
-- Name: recipient_types recipient_types_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recipient_types
    ADD CONSTRAINT recipient_types_pkey PRIMARY KEY (id);


--
-- Name: recipient_types recipient_types_type_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recipient_types
    ADD CONSTRAINT recipient_types_type_name_key UNIQUE (type_name);


--
-- Name: reply_types reply_types_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reply_types
    ADD CONSTRAINT reply_types_pkey PRIMARY KEY (id);


--
-- Name: reply_types reply_types_type_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reply_types
    ADD CONSTRAINT reply_types_type_name_key UNIQUE (type_name);


--
-- Name: retention_categories retention_categories_category_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.retention_categories
    ADD CONSTRAINT retention_categories_category_code_key UNIQUE (category_code);


--
-- Name: retention_categories retention_categories_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.retention_categories
    ADD CONSTRAINT retention_categories_pkey PRIMARY KEY (id);


--
-- Name: role_permissions role_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT role_permissions_pkey PRIMARY KEY (role_id, permission_id);


--
-- Name: security_classifications security_classifications_classification_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.security_classifications
    ADD CONSTRAINT security_classifications_classification_name_key UNIQUE (classification_name);


--
-- Name: security_classifications security_classifications_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.security_classifications
    ADD CONSTRAINT security_classifications_pkey PRIMARY KEY (id);


--
-- Name: security_classifications security_classifications_sort_order_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.security_classifications
    ADD CONSTRAINT security_classifications_sort_order_key UNIQUE (sort_order);


--
-- Name: sender_types sender_types_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sender_types
    ADD CONSTRAINT sender_types_pkey PRIMARY KEY (id);


--
-- Name: sender_types sender_types_type_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sender_types
    ADD CONSTRAINT sender_types_type_name_key UNIQUE (type_name);


--
-- Name: signature_methods signature_methods_method_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signature_methods
    ADD CONSTRAINT signature_methods_method_name_key UNIQUE (method_name);


--
-- Name: signature_methods signature_methods_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signature_methods
    ADD CONSTRAINT signature_methods_pkey PRIMARY KEY (id);


--
-- Name: standalone_documents standalone_documents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.standalone_documents
    ADD CONSTRAINT standalone_documents_pkey PRIMARY KEY (id);


--
-- Name: subject_categories subject_categories_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subject_categories
    ADD CONSTRAINT subject_categories_pkey PRIMARY KEY (id);


--
-- Name: subject_subcategories subject_subcategories_category_id_subcategory_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subject_subcategories
    ADD CONSTRAINT subject_subcategories_category_id_subcategory_name_key UNIQUE (category_id, subcategory_name);


--
-- Name: subject_subcategories subject_subcategories_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subject_subcategories
    ADD CONSTRAINT subject_subcategories_pkey PRIMARY KEY (id);


--
-- Name: tags tags_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tags
    ADD CONSTRAINT tags_pkey PRIMARY KEY (id);


--
-- Name: tags tags_tag_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tags
    ADD CONSTRAINT tags_tag_name_key UNIQUE (tag_name);


--
-- Name: task_attachments task_attachments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_attachments
    ADD CONSTRAINT task_attachments_pkey PRIMARY KEY (id);


--
-- Name: organizations uq_organizations_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organizations
    ADD CONSTRAINT uq_organizations_code UNIQUE (organization_code);


--
-- Name: user_accounts user_accounts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_accounts
    ADD CONSTRAINT user_accounts_pkey PRIMARY KEY (id);


--
-- Name: user_accounts user_accounts_username_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_accounts
    ADD CONSTRAINT user_accounts_username_key UNIQUE (username);


--
-- Name: user_post_assignments user_post_assignments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_post_assignments
    ADD CONSTRAINT user_post_assignments_pkey PRIMARY KEY (id);


--
-- Name: user_roles user_roles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_pkey PRIMARY KEY (user_id, role_id);


--
-- Name: users users_email_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: users users_username_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- Name: work_task_events work_task_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_task_events
    ADD CONSTRAINT work_task_events_pkey PRIMARY KEY (id);


--
-- Name: work_task_notes work_task_notes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_task_notes
    ADD CONSTRAINT work_task_notes_pkey PRIMARY KEY (id);


--
-- Name: work_tasks work_tasks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_tasks
    ADD CONSTRAINT work_tasks_pkey PRIMARY KEY (id);


--
-- Name: work_tasks work_tasks_task_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_tasks
    ADD CONSTRAINT work_tasks_task_number_key UNIQUE (task_number);


--
-- Name: workflow_actions workflow_actions_action_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workflow_actions
    ADD CONSTRAINT workflow_actions_action_code_key UNIQUE (action_code);


--
-- Name: workflow_actions workflow_actions_action_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workflow_actions
    ADD CONSTRAINT workflow_actions_action_name_key UNIQUE (action_name);


--
-- Name: workflow_actions workflow_actions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workflow_actions
    ADD CONSTRAINT workflow_actions_pkey PRIMARY KEY (id);


--
-- Name: workflow_events workflow_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workflow_events
    ADD CONSTRAINT workflow_events_pkey PRIMARY KEY (id);


--
-- Name: workflow_tasks workflow_tasks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workflow_tasks
    ADD CONSTRAINT workflow_tasks_pkey PRIMARY KEY (id);


--
-- Name: idx_assets_ocr_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_assets_ocr_status ON public.document_assets USING btree (ocr_status);


--
-- Name: idx_central_doc_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_central_doc_category ON public.central_documents USING btree (category_id);


--
-- Name: idx_central_doc_context; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_central_doc_context ON public.central_documents USING btree (context_type, context_id);


--
-- Name: idx_central_doc_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_central_doc_status ON public.central_documents USING btree (es_index_status);


--
-- Name: idx_central_docs_file; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_central_docs_file ON public.central_documents USING btree (office_file_id, retention_type);


--
-- Name: idx_contacts_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_contacts_org ON public.contacts USING btree (organization_id);


--
-- Name: idx_contacts_rank; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_contacts_rank ON public.contacts USING btree (rank_id);


--
-- Name: idx_doc_cat_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_doc_cat_active ON public.document_categories USING btree (is_active);


--
-- Name: idx_doc_subcat_cat; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_doc_subcat_cat ON public.document_subcategories USING btree (category_id);


--
-- Name: idx_document_assets_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_document_assets_category ON public.document_assets USING btree (category_id);


--
-- Name: idx_document_assets_section; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_document_assets_section ON public.document_assets USING btree (section_id);


--
-- Name: idx_document_assets_subcategory; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_document_assets_subcategory ON public.document_assets USING btree (subcategory_id);


--
-- Name: idx_drafts_office_file; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_drafts_office_file ON public.drafts USING btree (office_file_id);


--
-- Name: idx_drafts_priority; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_drafts_priority ON public.drafts USING btree (priority_id);


--
-- Name: idx_drafts_section; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_drafts_section ON public.drafts USING btree (section_id);


--
-- Name: idx_drafts_source_receipt; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_drafts_source_receipt ON public.drafts USING btree (source_receipt_id);


--
-- Name: idx_office_files_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_office_files_scope ON public.office_files USING btree (section_id, subject_category_id, subcategory_id, file_status);


--
-- Name: idx_standalone_docs_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_standalone_docs_category ON public.standalone_documents USING btree (category_id);


--
-- Name: idx_standalone_docs_section; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_standalone_docs_section ON public.standalone_documents USING btree (section_id);


--
-- Name: idx_standalone_docs_uploaded_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_standalone_docs_uploaded_at ON public.standalone_documents USING btree (uploaded_at DESC);


--
-- Name: idx_standalone_docs_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_standalone_docs_user ON public.standalone_documents USING btree (uploaded_by_user_id);


--
-- Name: idx_subject_categories_section; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_subject_categories_section ON public.subject_categories USING btree (section_id);


--
-- Name: ix_approval_routes_approver_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_approval_routes_approver_post_id ON public.approval_routes USING btree (approver_post_id);


--
-- Name: ix_approval_routes_category_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_approval_routes_category_id ON public.approval_routes USING btree (category_id);


--
-- Name: ix_approval_routes_unit_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_approval_routes_unit_id ON public.approval_routes USING btree (unit_id);


--
-- Name: ix_contacts_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contacts_created_at ON public.contacts USING btree (created_at);


--
-- Name: ix_contacts_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contacts_created_by_user_id ON public.contacts USING btree (created_by_user_id);


--
-- Name: ix_contacts_identity_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contacts_identity_scope ON public.contacts USING btree (identity_scope);


--
-- Name: ix_contacts_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contacts_organization_id ON public.contacts USING btree (organization_id);


--
-- Name: ix_contacts_organization_unit_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contacts_organization_unit_id ON public.contacts USING btree (organization_unit_id);


--
-- Name: ix_contacts_sender_type_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contacts_sender_type_id ON public.contacts USING btree (sender_type_id);


--
-- Name: ix_departments_parent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_departments_parent ON public.departments USING btree (parent_department_id);


--
-- Name: ix_dispatch_recipients_delivery_proof_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dispatch_recipients_delivery_proof_asset_id ON public.dispatch_recipients USING btree (delivery_proof_asset_id);


--
-- Name: ix_dispatch_recipients_dispatch_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dispatch_recipients_dispatch_id ON public.dispatch_recipients USING btree (dispatch_id);


--
-- Name: ix_dispatch_recipients_draft_recipient_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dispatch_recipients_draft_recipient_id ON public.dispatch_recipients USING btree (draft_recipient_id);


--
-- Name: ix_dispatches_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dispatches_created_at ON public.dispatches USING btree (created_at);


--
-- Name: ix_dispatches_delivery_mode_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dispatches_delivery_mode_id ON public.dispatches USING btree (delivery_mode_id);


--
-- Name: ix_dispatches_dispatch_clerk_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dispatches_dispatch_clerk_user_id ON public.dispatches USING btree (dispatch_clerk_user_id);


--
-- Name: ix_dispatches_dispatched_by_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dispatches_dispatched_by_post_id ON public.dispatches USING btree (dispatched_by_post_id);


--
-- Name: ix_dispatches_dispatched_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dispatches_dispatched_by_user_id ON public.dispatches USING btree (dispatched_by_user_id);


--
-- Name: ix_dispatches_draft_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dispatches_draft_id ON public.dispatches USING btree (draft_id);


--
-- Name: ix_dispatches_draft_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dispatches_draft_version_id ON public.dispatches USING btree (draft_version_id);


--
-- Name: ix_dispatches_issued_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dispatches_issued_asset_id ON public.dispatches USING btree (issued_asset_id);


--
-- Name: ix_document_assets_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_assets_created_at ON public.document_assets USING btree (created_at);


--
-- Name: ix_document_assets_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_assets_created_by_user_id ON public.document_assets USING btree (created_by_user_id);


--
-- Name: ix_document_assets_office_file_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_assets_office_file_id ON public.document_assets USING btree (office_file_id);


--
-- Name: ix_document_assets_parent_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_assets_parent_asset_id ON public.document_assets USING btree (parent_asset_id);


--
-- Name: ix_document_comments_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_comments_created_at ON public.document_comments USING btree (created_at);


--
-- Name: ix_document_comments_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_comments_created_by_user_id ON public.document_comments USING btree (created_by_user_id);


--
-- Name: ix_document_comments_resolved_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_comments_resolved_by_user_id ON public.document_comments USING btree (resolved_by_user_id);


--
-- Name: ix_document_comments_target_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_comments_target_id ON public.document_comments USING btree (target_id);


--
-- Name: ix_document_extractions_attachment_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_extractions_attachment_id ON public.document_extractions USING btree (attachment_id);


--
-- Name: ix_document_extractions_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_extractions_created_at ON public.document_extractions USING btree (created_at);


--
-- Name: ix_document_pages_attachment_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_pages_attachment_id ON public.document_pages USING btree (attachment_id);


--
-- Name: ix_document_pages_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_pages_created_at ON public.document_pages USING btree (created_at);


--
-- Name: ix_document_receipts_assigned_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_assigned_post_id ON public.document_receipts USING btree (assigned_post_id);


--
-- Name: ix_document_receipts_category_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_category_id ON public.document_receipts USING btree (category_id);


--
-- Name: ix_document_receipts_communication_type_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_communication_type_id ON public.document_receipts USING btree (communication_type_id);


--
-- Name: ix_document_receipts_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_created_at ON public.document_receipts USING btree (created_at);


--
-- Name: ix_document_receipts_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_created_by_user_id ON public.document_receipts USING btree (created_by_user_id);


--
-- Name: ix_document_receipts_created_for_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_created_for_user_id ON public.document_receipts USING btree (created_for_user_id);


--
-- Name: ix_document_receipts_delivery_mode_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_delivery_mode_id ON public.document_receipts USING btree (delivery_mode_id);


--
-- Name: ix_document_receipts_diary_number; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_diary_number ON public.document_receipts USING btree (diary_number);


--
-- Name: ix_document_receipts_document_title; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_document_title ON public.document_receipts USING btree (document_title);


--
-- Name: ix_document_receipts_due_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_due_date ON public.document_receipts USING btree (due_date);


--
-- Name: ix_document_receipts_language_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_language_id ON public.document_receipts USING btree (language_id);


--
-- Name: ix_document_receipts_office_file_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_office_file_id ON public.document_receipts USING btree (office_file_id);


--
-- Name: ix_document_receipts_section_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_section_id ON public.document_receipts USING btree (section_id);


--
-- Name: ix_document_receipts_security_classification_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_security_classification_id ON public.document_receipts USING btree (security_classification_id);


--
-- Name: ix_document_receipts_sender_contact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_sender_contact_id ON public.document_receipts USING btree (sender_contact_id);


--
-- Name: ix_document_receipts_sender_type_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_sender_type_id ON public.document_receipts USING btree (sender_type_id);


--
-- Name: ix_document_receipts_sender_unit_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_sender_unit_id ON public.document_receipts USING btree (sender_unit_id);


--
-- Name: ix_document_receipts_subcategory_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_subcategory_id ON public.document_receipts USING btree (subcategory_id);


--
-- Name: ix_document_receipts_subject; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_subject ON public.document_receipts USING btree (subject);


--
-- Name: ix_document_receipts_updated_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_updated_at ON public.document_receipts USING btree (updated_at);


--
-- Name: ix_document_receipts_updated_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_receipts_updated_by_user_id ON public.document_receipts USING btree (updated_by_user_id);


--
-- Name: ix_document_signatures_document_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_signatures_document_asset_id ON public.document_signatures USING btree (document_asset_id);


--
-- Name: ix_document_signatures_signer_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_signatures_signer_post_id ON public.document_signatures USING btree (signer_post_id);


--
-- Name: ix_document_signatures_signer_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_signatures_signer_user_id ON public.document_signatures USING btree (signer_user_id);


--
-- Name: ix_document_signatures_target_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_signatures_target_id ON public.document_signatures USING btree (target_id);


--
-- Name: ix_document_stamp_events_applied_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_stamp_events_applied_by_user_id ON public.document_stamp_events USING btree (applied_by_user_id);


--
-- Name: ix_document_stamp_events_document_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_stamp_events_document_asset_id ON public.document_stamp_events USING btree (document_asset_id);


--
-- Name: ix_document_stamp_events_result_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_stamp_events_result_asset_id ON public.document_stamp_events USING btree (result_asset_id);


--
-- Name: ix_document_stamp_events_stamp_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_stamp_events_stamp_id ON public.document_stamp_events USING btree (stamp_id);


--
-- Name: ix_document_stamps_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_stamps_created_at ON public.document_stamps USING btree (created_at);


--
-- Name: ix_document_stamps_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_stamps_created_by_user_id ON public.document_stamps USING btree (created_by_user_id);


--
-- Name: ix_document_stamps_stamp_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_stamps_stamp_asset_id ON public.document_stamps USING btree (stamp_asset_id);


--
-- Name: ix_document_templates_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_templates_created_at ON public.document_templates USING btree (created_at);


--
-- Name: ix_document_templates_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_templates_created_by_user_id ON public.document_templates USING btree (created_by_user_id);


--
-- Name: ix_document_templates_template_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_templates_template_asset_id ON public.document_templates USING btree (template_asset_id);


--
-- Name: ix_draft_approvals_approver_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_approvals_approver_post_id ON public.draft_approvals USING btree (approver_post_id);


--
-- Name: ix_draft_approvals_approver_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_approvals_approver_user_id ON public.draft_approvals USING btree (approver_user_id);


--
-- Name: ix_draft_approvals_draft_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_approvals_draft_id ON public.draft_approvals USING btree (draft_id);


--
-- Name: ix_draft_approvals_draft_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_approvals_draft_version_id ON public.draft_approvals USING btree (draft_version_id);


--
-- Name: ix_draft_recipients_contact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_recipients_contact_id ON public.draft_recipients USING btree (contact_id);


--
-- Name: ix_draft_recipients_draft_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_recipients_draft_id ON public.draft_recipients USING btree (draft_id);


--
-- Name: ix_draft_recipients_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_recipients_organization_id ON public.draft_recipients USING btree (organization_id);


--
-- Name: ix_draft_recipients_recipient_type_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_recipients_recipient_type_id ON public.draft_recipients USING btree (recipient_type_id);


--
-- Name: ix_draft_versions_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_versions_asset_id ON public.draft_versions USING btree (asset_id);


--
-- Name: ix_draft_versions_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_versions_created_at ON public.draft_versions USING btree (created_at);


--
-- Name: ix_draft_versions_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_versions_created_by_user_id ON public.draft_versions USING btree (created_by_user_id);


--
-- Name: ix_draft_versions_document_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_versions_document_asset_id ON public.draft_versions USING btree (document_asset_id);


--
-- Name: ix_draft_versions_draft_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_draft_versions_draft_id ON public.draft_versions USING btree (draft_id);


--
-- Name: ix_drafts_category_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_category_id ON public.drafts USING btree (category_id);


--
-- Name: ix_drafts_communication_type_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_communication_type_id ON public.drafts USING btree (communication_type_id);


--
-- Name: ix_drafts_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_created_at ON public.drafts USING btree (created_at);


--
-- Name: ix_drafts_created_by_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_created_by_post_id ON public.drafts USING btree (created_by_post_id);


--
-- Name: ix_drafts_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_created_by_user_id ON public.drafts USING btree (created_by_user_id);


--
-- Name: ix_drafts_current_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_current_version_id ON public.drafts USING btree (current_version_id);


--
-- Name: ix_drafts_final_issued_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_final_issued_version_id ON public.drafts USING btree (final_issued_version_id);


--
-- Name: ix_drafts_language_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_language_id ON public.drafts USING btree (language_id);


--
-- Name: ix_drafts_office_file_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_office_file_id ON public.drafts USING btree (office_file_id);


--
-- Name: ix_drafts_recipient_type_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_recipient_type_id ON public.drafts USING btree (recipient_type_id);


--
-- Name: ix_drafts_reply_type_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_reply_type_id ON public.drafts USING btree (reply_type_id);


--
-- Name: ix_drafts_source_receipt_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_source_receipt_id ON public.drafts USING btree (source_receipt_id);


--
-- Name: ix_drafts_updated_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_updated_at ON public.drafts USING btree (updated_at);


--
-- Name: ix_note_attachments_document_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_note_attachments_document_asset_id ON public.note_attachments USING btree (document_asset_id);


--
-- Name: ix_note_attachments_note_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_note_attachments_note_id ON public.note_attachments USING btree (note_id);


--
-- Name: ix_note_attachments_note_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_note_attachments_note_version_id ON public.note_attachments USING btree (note_version_id);


--
-- Name: ix_note_attachments_uploaded_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_note_attachments_uploaded_by_user_id ON public.note_attachments USING btree (uploaded_by_user_id);


--
-- Name: ix_note_versions_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_note_versions_created_at ON public.note_versions USING btree (created_at);


--
-- Name: ix_note_versions_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_note_versions_created_by_user_id ON public.note_versions USING btree (created_by_user_id);


--
-- Name: ix_note_versions_finalized_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_note_versions_finalized_by_user_id ON public.note_versions USING btree (finalized_by_user_id);


--
-- Name: ix_note_versions_note_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_note_versions_note_id ON public.note_versions USING btree (note_id);


--
-- Name: ix_notifications_receipt; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notifications_receipt ON public.notifications USING btree (receipt_id);


--
-- Name: ix_notifications_recipient_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notifications_recipient_created ON public.notifications USING btree (recipient_user_id, created_at);


--
-- Name: ix_notifications_recipient_unread; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notifications_recipient_unread ON public.notifications USING btree (recipient_user_id, read_at);


--
-- Name: ix_notifications_task; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notifications_task ON public.notifications USING btree (task_id);


--
-- Name: ix_office_files_closed_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_files_closed_by_user_id ON public.office_files USING btree (closed_by_user_id);


--
-- Name: ix_office_files_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_files_created_by_user_id ON public.office_files USING btree (created_by_user_id);


--
-- Name: ix_office_files_created_for_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_files_created_for_user_id ON public.office_files USING btree (created_for_user_id);


--
-- Name: ix_office_files_pertains_to_contact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_files_pertains_to_contact_id ON public.office_files USING btree (pertains_to_contact_id);


--
-- Name: ix_office_files_pertains_to_unit_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_files_pertains_to_unit_id ON public.office_files USING btree (pertains_to_unit_id);


--
-- Name: ix_office_files_responsible_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_files_responsible_post_id ON public.office_files USING btree (responsible_post_id);


--
-- Name: ix_office_files_retention_category_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_files_retention_category_id ON public.office_files USING btree (retention_category_id);


--
-- Name: ix_office_files_section_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_files_section_id ON public.office_files USING btree (section_id);


--
-- Name: ix_office_files_subject_category_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_files_subject_category_id ON public.office_files USING btree (subject_category_id);


--
-- Name: ix_office_notes_confirmed_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_notes_confirmed_by_user_id ON public.office_notes USING btree (confirmed_by_user_id);


--
-- Name: ix_office_notes_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_notes_created_at ON public.office_notes USING btree (created_at);


--
-- Name: ix_office_notes_created_by_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_notes_created_by_post_id ON public.office_notes USING btree (created_by_post_id);


--
-- Name: ix_office_notes_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_notes_created_by_user_id ON public.office_notes USING btree (created_by_user_id);


--
-- Name: ix_office_notes_current_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_notes_current_version_id ON public.office_notes USING btree (current_version_id);


--
-- Name: ix_office_notes_note_number; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_notes_note_number ON public.office_notes USING btree (note_number);


--
-- Name: ix_office_notes_office_file_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_notes_office_file_id ON public.office_notes USING btree (office_file_id);


--
-- Name: ix_office_notes_security_classification_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_notes_security_classification_id ON public.office_notes USING btree (security_classification_id);


--
-- Name: ix_office_notes_sent_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_office_notes_sent_by_user_id ON public.office_notes USING btree (sent_by_user_id);


--
-- Name: ix_organization_posts_designation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_organization_posts_designation_id ON public.organization_posts USING btree (designation_id);


--
-- Name: ix_organization_posts_reports_to_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_organization_posts_reports_to_post_id ON public.organization_posts USING btree (reports_to_post_id);


--
-- Name: ix_organization_posts_unit_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_organization_posts_unit_id ON public.organization_posts USING btree (unit_id);


--
-- Name: ix_organization_units_parent_unit_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_organization_units_parent_unit_id ON public.organization_units USING btree (parent_unit_id);


--
-- Name: ix_organizations_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_organizations_created_at ON public.organizations USING btree (created_at);


--
-- Name: ix_organizations_parent_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_organizations_parent_organization_id ON public.organizations USING btree (parent_organization_id);


--
-- Name: ix_posts_department; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_posts_department ON public.organization_posts USING btree (department_id);


--
-- Name: ix_posts_parent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_posts_parent ON public.organization_posts USING btree (parent_post_id);


--
-- Name: ix_receipt_attachments_receipt_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_attachments_receipt_id ON public.receipt_attachments USING btree (receipt_id);


--
-- Name: ix_receipt_attachments_uploaded_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_attachments_uploaded_by_user_id ON public.receipt_attachments USING btree (uploaded_by_user_id);


--
-- Name: ix_receipt_audit_events_actor_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_audit_events_actor_post_id ON public.receipt_audit_events USING btree (actor_post_id);


--
-- Name: ix_receipt_audit_events_actor_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_audit_events_actor_user_id ON public.receipt_audit_events USING btree (actor_user_id);


--
-- Name: ix_receipt_audit_events_receipt_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_audit_events_receipt_id ON public.receipt_audit_events USING btree (receipt_id);


--
-- Name: ix_receipt_movements_action_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_movements_action_id ON public.receipt_movements USING btree (action_id);


--
-- Name: ix_receipt_movements_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_movements_created_at ON public.receipt_movements USING btree (created_at);


--
-- Name: ix_receipt_movements_from_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_movements_from_post_id ON public.receipt_movements USING btree (from_post_id);


--
-- Name: ix_receipt_movements_priority_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_movements_priority_id ON public.receipt_movements USING btree (priority_id);


--
-- Name: ix_receipt_movements_receipt_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_movements_receipt_id ON public.receipt_movements USING btree (receipt_id);


--
-- Name: ix_receipt_movements_received_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_movements_received_by_user_id ON public.receipt_movements USING btree (received_by_user_id);


--
-- Name: ix_receipt_movements_sent_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_movements_sent_by_user_id ON public.receipt_movements USING btree (sent_by_user_id);


--
-- Name: ix_receipt_movements_to_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_movements_to_post_id ON public.receipt_movements USING btree (to_post_id);


--
-- Name: ix_receipt_references_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_references_created_at ON public.receipt_references USING btree (created_at);


--
-- Name: ix_receipt_references_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_references_created_by_user_id ON public.receipt_references USING btree (created_by_user_id);


--
-- Name: ix_receipt_references_receipt_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_references_receipt_id ON public.receipt_references USING btree (receipt_id);


--
-- Name: ix_receipt_references_referenced_office_file_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_references_referenced_office_file_id ON public.receipt_references USING btree (referenced_office_file_id);


--
-- Name: ix_receipt_references_referenced_receipt_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_references_referenced_receipt_id ON public.receipt_references USING btree (referenced_receipt_id);


--
-- Name: ix_receipt_reminders_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_reminders_created_at ON public.receipt_reminders USING btree (created_at);


--
-- Name: ix_receipt_reminders_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_reminders_created_by_user_id ON public.receipt_reminders USING btree (created_by_user_id);


--
-- Name: ix_receipt_reminders_receipt_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_reminders_receipt_id ON public.receipt_reminders USING btree (receipt_id);


--
-- Name: ix_receipt_reminders_remind_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_reminders_remind_post_id ON public.receipt_reminders USING btree (remind_post_id);


--
-- Name: ix_receipt_reminders_remind_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_reminders_remind_user_id ON public.receipt_reminders USING btree (remind_user_id);


--
-- Name: ix_receipt_tags_added_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_tags_added_by_user_id ON public.receipt_tags USING btree (added_by_user_id);


--
-- Name: ix_receipt_tags_receipt_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_tags_receipt_id ON public.receipt_tags USING btree (receipt_id);


--
-- Name: ix_receipt_tags_tag_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_receipt_tags_tag_id ON public.receipt_tags USING btree (tag_id);


--
-- Name: ix_subject_categories_parent_category_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_subject_categories_parent_category_id ON public.subject_categories USING btree (parent_category_id);


--
-- Name: ix_tags_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_tags_created_at ON public.tags USING btree (created_at);


--
-- Name: ix_user_accounts_designation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_accounts_designation_id ON public.user_accounts USING btree (designation_id);


--
-- Name: ix_user_accounts_primary_unit_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_accounts_primary_unit_id ON public.user_accounts USING btree (primary_unit_id);


--
-- Name: ix_user_post_assignments_post; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_post_assignments_post ON public.user_post_assignments USING btree (post_id);


--
-- Name: ix_user_post_assignments_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_post_assignments_user ON public.user_post_assignments USING btree (user_id);


--
-- Name: ix_users_active_role; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_users_active_role ON public.users USING btree (is_active, role);


--
-- Name: ix_work_task_events_task_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_work_task_events_task_created ON public.work_task_events USING btree (task_id, created_at);


--
-- Name: ix_work_task_notes_task_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_work_task_notes_task_created ON public.work_task_notes USING btree (task_id, created_at);


--
-- Name: ix_work_tasks_assigned_by_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_work_tasks_assigned_by_status ON public.work_tasks USING btree (assigned_by_user_id, status);


--
-- Name: ix_work_tasks_assigned_to_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_work_tasks_assigned_to_status ON public.work_tasks USING btree (assigned_to_user_id, status);


--
-- Name: ix_work_tasks_due_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_work_tasks_due_at ON public.work_tasks USING btree (due_at) WHERE ((status)::text <> ALL (ARRAY[('APPROVED'::character varying)::text, ('CLOSED'::character varying)::text]));


--
-- Name: ix_work_tasks_due_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_work_tasks_due_status ON public.work_tasks USING btree (due_at, status);


--
-- Name: ix_work_tasks_receipt; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_work_tasks_receipt ON public.work_tasks USING btree (receipt_id);


--
-- Name: ix_workflow_events_actor_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_workflow_events_actor_post_id ON public.workflow_events USING btree (actor_post_id);


--
-- Name: ix_workflow_events_actor_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_workflow_events_actor_user_id ON public.workflow_events USING btree (actor_user_id);


--
-- Name: ix_workflow_events_target_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_workflow_events_target_id ON public.workflow_events USING btree (target_id);


--
-- Name: ix_workflow_tasks_assigned_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_workflow_tasks_assigned_by_user_id ON public.workflow_tasks USING btree (assigned_by_user_id);


--
-- Name: ix_workflow_tasks_assigned_to_post_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_workflow_tasks_assigned_to_post_id ON public.workflow_tasks USING btree (assigned_to_post_id);


--
-- Name: ix_workflow_tasks_assigned_to_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_workflow_tasks_assigned_to_user_id ON public.workflow_tasks USING btree (assigned_to_user_id);


--
-- Name: ix_workflow_tasks_priority_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_workflow_tasks_priority_id ON public.workflow_tasks USING btree (priority_id);


--
-- Name: ix_workflow_tasks_target_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_workflow_tasks_target_id ON public.workflow_tasks USING btree (target_id);


--
-- Name: uq_office_files_number_lower; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_office_files_number_lower ON public.office_files USING btree (lower(btrim((file_number)::text)));


--
-- Name: uq_ranks_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ranks_name ON public.ranks USING btree (lower(btrim((rank_name)::text)));


--
-- Name: uq_user_post_active_assignment; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_user_post_active_assignment ON public.user_post_assignments USING btree (user_id, post_id) WHERE (valid_to IS NULL);


--
-- Name: ux_document_receipts_diary_number_norm; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ux_document_receipts_diary_number_norm ON public.document_receipts USING btree (btrim((diary_number)::text)) WHERE (NULLIF(btrim((diary_number)::text), ''::text) IS NOT NULL);


--
-- Name: ux_drafts_draft_number_norm; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ux_drafts_draft_number_norm ON public.drafts USING btree (btrim((draft_number)::text)) WHERE (NULLIF(btrim((draft_number)::text), ''::text) IS NOT NULL);


--
-- Name: ux_office_files_file_number_norm; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ux_office_files_file_number_norm ON public.office_files USING btree (btrim((file_number)::text)) WHERE (NULLIF(btrim((file_number)::text), ''::text) IS NOT NULL);


--
-- Name: ux_receipt_attachments_one_primary_per_receipt; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ux_receipt_attachments_one_primary_per_receipt ON public.receipt_attachments USING btree (receipt_id) WHERE (is_primary IS TRUE);


--
-- Name: central_documents central_documents_category_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.central_documents
    ADD CONSTRAINT central_documents_category_id_fkey FOREIGN KEY (category_id) REFERENCES public.document_categories(id);


--
-- Name: central_documents central_documents_subcategory_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.central_documents
    ADD CONSTRAINT central_documents_subcategory_id_fkey FOREIGN KEY (subcategory_id) REFERENCES public.document_subcategories(id);


--
-- Name: central_documents central_documents_uploaded_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.central_documents
    ADD CONSTRAINT central_documents_uploaded_by_user_id_fkey FOREIGN KEY (uploaded_by_user_id) REFERENCES public.users(id);


--
-- Name: departments departments_parent_department_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_parent_department_id_fkey FOREIGN KEY (parent_department_id) REFERENCES public.departments(id) ON DELETE RESTRICT;


--
-- Name: document_chunks document_chunks_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_chunks
    ADD CONSTRAINT document_chunks_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.central_documents(id) ON DELETE CASCADE;


--
-- Name: document_subcategories document_subcategories_category_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_subcategories
    ADD CONSTRAINT document_subcategories_category_id_fkey FOREIGN KEY (category_id) REFERENCES public.document_categories(id) ON DELETE CASCADE;


--
-- Name: file_heads file_heads_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file_heads
    ADD CONSTRAINT file_heads_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.file_heads(id);


--
-- Name: dispatch_recipients fk_dispatch_recipients_dispatch_id_dispatches_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dispatch_recipients
    ADD CONSTRAINT fk_dispatch_recipients_dispatch_id_dispatches_id FOREIGN KEY (dispatch_id) REFERENCES public.dispatches(id);


--
-- Name: dispatches fk_dispatches_draft_id_drafts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dispatches
    ADD CONSTRAINT fk_dispatches_draft_id_drafts_id FOREIGN KEY (draft_id) REFERENCES public.drafts(id);


--
-- Name: dispatches fk_dispatches_draft_version_id_draft_versions_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dispatches
    ADD CONSTRAINT fk_dispatches_draft_version_id_draft_versions_id FOREIGN KEY (draft_version_id) REFERENCES public.draft_versions(id);


--
-- Name: dispatches fk_dispatches_issued_asset_id_document_assets_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dispatches
    ADD CONSTRAINT fk_dispatches_issued_asset_id_document_assets_id FOREIGN KEY (issued_asset_id) REFERENCES public.document_assets(id);


--
-- Name: document_extractions fk_document_extractions_attachment_id_receipt_attachments_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_extractions
    ADD CONSTRAINT fk_document_extractions_attachment_id_receipt_attachments_id FOREIGN KEY (attachment_id) REFERENCES public.receipt_attachments(id);


--
-- Name: document_pages fk_document_pages_attachment_id_receipt_attachments_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_pages
    ADD CONSTRAINT fk_document_pages_attachment_id_receipt_attachments_id FOREIGN KEY (attachment_id) REFERENCES public.receipt_attachments(id);


--
-- Name: document_receipts fk_document_receipts_assigned_post_id_organization_posts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_receipts
    ADD CONSTRAINT fk_document_receipts_assigned_post_id_organization_posts_id FOREIGN KEY (assigned_post_id) REFERENCES public.organization_posts(id);


--
-- Name: document_receipts fk_document_receipts_category_id_subject_categories; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_receipts
    ADD CONSTRAINT fk_document_receipts_category_id_subject_categories FOREIGN KEY (category_id) REFERENCES public.subject_categories(id) ON DELETE SET NULL;


--
-- Name: document_receipts fk_document_receipts_office_file_id_office_files_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_receipts
    ADD CONSTRAINT fk_document_receipts_office_file_id_office_files_id FOREIGN KEY (office_file_id) REFERENCES public.office_files(id);


--
-- Name: document_receipts fk_document_receipts_section_id_organization_units_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_receipts
    ADD CONSTRAINT fk_document_receipts_section_id_organization_units_id FOREIGN KEY (section_id) REFERENCES public.organization_units(id);


--
-- Name: document_receipts fk_document_receipts_sender_contact_id_contacts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_receipts
    ADD CONSTRAINT fk_document_receipts_sender_contact_id_contacts_id FOREIGN KEY (sender_contact_id) REFERENCES public.contacts(id);


--
-- Name: document_receipts fk_document_receipts_subcategory_id_subject_subcategories; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_receipts
    ADD CONSTRAINT fk_document_receipts_subcategory_id_subject_subcategories FOREIGN KEY (subcategory_id) REFERENCES public.subject_subcategories(id) ON DELETE SET NULL;


--
-- Name: document_signatures fk_document_signatures_document_asset_id_document_assets_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_signatures
    ADD CONSTRAINT fk_document_signatures_document_asset_id_document_assets_id FOREIGN KEY (document_asset_id) REFERENCES public.document_assets(id);


--
-- Name: document_stamp_events fk_document_stamp_events_document_asset_id_document_assets_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_stamp_events
    ADD CONSTRAINT fk_document_stamp_events_document_asset_id_document_assets_id FOREIGN KEY (document_asset_id) REFERENCES public.document_assets(id);


--
-- Name: draft_approvals fk_draft_approvals_draft_id_drafts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.draft_approvals
    ADD CONSTRAINT fk_draft_approvals_draft_id_drafts_id FOREIGN KEY (draft_id) REFERENCES public.drafts(id);


--
-- Name: draft_recipients fk_draft_recipients_draft_id_drafts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.draft_recipients
    ADD CONSTRAINT fk_draft_recipients_draft_id_drafts_id FOREIGN KEY (draft_id) REFERENCES public.drafts(id);


--
-- Name: draft_versions fk_draft_versions_document_asset_id_document_assets_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.draft_versions
    ADD CONSTRAINT fk_draft_versions_document_asset_id_document_assets_id FOREIGN KEY (document_asset_id) REFERENCES public.document_assets(id);


--
-- Name: draft_versions fk_draft_versions_draft_id_drafts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.draft_versions
    ADD CONSTRAINT fk_draft_versions_draft_id_drafts_id FOREIGN KEY (draft_id) REFERENCES public.drafts(id);


--
-- Name: drafts fk_drafts_office_file_id_office_files_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drafts
    ADD CONSTRAINT fk_drafts_office_file_id_office_files_id FOREIGN KEY (office_file_id) REFERENCES public.office_files(id);


--
-- Name: drafts fk_drafts_source_receipt_id_document_receipts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drafts
    ADD CONSTRAINT fk_drafts_source_receipt_id_document_receipts_id FOREIGN KEY (source_receipt_id) REFERENCES public.document_receipts(id);


--
-- Name: note_attachments fk_note_attachments_document_asset_id_document_assets_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.note_attachments
    ADD CONSTRAINT fk_note_attachments_document_asset_id_document_assets_id FOREIGN KEY (document_asset_id) REFERENCES public.document_assets(id);


--
-- Name: note_attachments fk_note_attachments_note_id_office_notes_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.note_attachments
    ADD CONSTRAINT fk_note_attachments_note_id_office_notes_id FOREIGN KEY (note_id) REFERENCES public.office_notes(id);


--
-- Name: note_versions fk_note_versions_note_id_office_notes_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.note_versions
    ADD CONSTRAINT fk_note_versions_note_id_office_notes_id FOREIGN KEY (note_id) REFERENCES public.office_notes(id);


--
-- Name: office_notes fk_office_notes_office_file_id_office_files_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.office_notes
    ADD CONSTRAINT fk_office_notes_office_file_id_office_files_id FOREIGN KEY (office_file_id) REFERENCES public.office_files(id);


--
-- Name: receipt_attachments fk_receipt_attachments_receipt_id_document_receipts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_attachments
    ADD CONSTRAINT fk_receipt_attachments_receipt_id_document_receipts_id FOREIGN KEY (receipt_id) REFERENCES public.document_receipts(id);


--
-- Name: receipt_audit_events fk_receipt_audit_events_receipt_id_document_receipts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_audit_events
    ADD CONSTRAINT fk_receipt_audit_events_receipt_id_document_receipts_id FOREIGN KEY (receipt_id) REFERENCES public.document_receipts(id);


--
-- Name: receipt_movements fk_receipt_movements_receipt_id_document_receipts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_movements
    ADD CONSTRAINT fk_receipt_movements_receipt_id_document_receipts_id FOREIGN KEY (receipt_id) REFERENCES public.document_receipts(id);


--
-- Name: receipt_references fk_receipt_references_receipt_id_document_receipts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_references
    ADD CONSTRAINT fk_receipt_references_receipt_id_document_receipts_id FOREIGN KEY (receipt_id) REFERENCES public.document_receipts(id);


--
-- Name: receipt_reminders fk_receipt_reminders_receipt_id_document_receipts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_reminders
    ADD CONSTRAINT fk_receipt_reminders_receipt_id_document_receipts_id FOREIGN KEY (receipt_id) REFERENCES public.document_receipts(id);


--
-- Name: receipt_tags fk_receipt_tags_receipt_id_document_receipts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_tags
    ADD CONSTRAINT fk_receipt_tags_receipt_id_document_receipts_id FOREIGN KEY (receipt_id) REFERENCES public.document_receipts(id);


--
-- Name: receipt_tags fk_receipt_tags_tag_id_tags_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.receipt_tags
    ADD CONSTRAINT fk_receipt_tags_tag_id_tags_id FOREIGN KEY (tag_id) REFERENCES public.tags(id);


--
-- Name: workflow_events fk_workflow_events_actor_user_id_user_accounts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workflow_events
    ADD CONSTRAINT fk_workflow_events_actor_user_id_user_accounts_id FOREIGN KEY (actor_user_id) REFERENCES public.user_accounts(id);


--
-- Name: workflow_tasks fk_workflow_tasks_assigned_to_post_id_organization_posts_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workflow_tasks
    ADD CONSTRAINT fk_workflow_tasks_assigned_to_post_id_organization_posts_id FOREIGN KEY (assigned_to_post_id) REFERENCES public.organization_posts(id);


--
-- Name: master_data_audit master_data_audit_actor_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.master_data_audit
    ADD CONSTRAINT master_data_audit_actor_user_id_fkey FOREIGN KEY (actor_user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: notifications notifications_recipient_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_recipient_user_id_fkey FOREIGN KEY (recipient_user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: notifications notifications_task_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_task_id_fkey FOREIGN KEY (task_id) REFERENCES public.work_tasks(id) ON DELETE CASCADE;


--
-- Name: office_files office_files_basic_head_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.office_files
    ADD CONSTRAINT office_files_basic_head_id_fkey FOREIGN KEY (basic_head_id) REFERENCES public.file_heads(id);


--
-- Name: office_files office_files_language_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.office_files
    ADD CONSTRAINT office_files_language_id_fkey FOREIGN KEY (language_id) REFERENCES public.languages(id);


--
-- Name: office_files office_files_secondary_head_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.office_files
    ADD CONSTRAINT office_files_secondary_head_id_fkey FOREIGN KEY (secondary_head_id) REFERENCES public.file_heads(id);


--
-- Name: office_files office_files_security_classification_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.office_files
    ADD CONSTRAINT office_files_security_classification_id_fkey FOREIGN KEY (security_classification_id) REFERENCES public.security_classifications(id);


--
-- Name: organization_posts organization_posts_current_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_posts
    ADD CONSTRAINT organization_posts_current_employee_id_fkey FOREIGN KEY (current_employee_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: organization_posts organization_posts_department_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_posts
    ADD CONSTRAINT organization_posts_department_id_fkey FOREIGN KEY (department_id) REFERENCES public.departments(id) ON DELETE RESTRICT;


--
-- Name: organization_posts organization_posts_designation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_posts
    ADD CONSTRAINT organization_posts_designation_id_fkey FOREIGN KEY (designation_id) REFERENCES public.designations(id) ON DELETE RESTRICT;


--
-- Name: organization_posts organization_posts_parent_post_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_posts
    ADD CONSTRAINT organization_posts_parent_post_id_fkey FOREIGN KEY (parent_post_id) REFERENCES public.organization_posts(id) ON DELETE RESTRICT;


--
-- Name: role_permissions role_permissions_permission_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT role_permissions_permission_id_fkey FOREIGN KEY (permission_id) REFERENCES public.app_permissions(id) ON DELETE RESTRICT;


--
-- Name: role_permissions role_permissions_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT role_permissions_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.app_roles(id) ON DELETE RESTRICT;


--
-- Name: standalone_documents standalone_documents_category_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.standalone_documents
    ADD CONSTRAINT standalone_documents_category_id_fkey FOREIGN KEY (category_id) REFERENCES public.subject_categories(id);


--
-- Name: standalone_documents standalone_documents_section_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.standalone_documents
    ADD CONSTRAINT standalone_documents_section_id_fkey FOREIGN KEY (section_id) REFERENCES public.organization_units(id);


--
-- Name: standalone_documents standalone_documents_subcategory_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.standalone_documents
    ADD CONSTRAINT standalone_documents_subcategory_id_fkey FOREIGN KEY (subcategory_id) REFERENCES public.subject_subcategories(id);


--
-- Name: subject_subcategories subject_subcategories_category_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subject_subcategories
    ADD CONSTRAINT subject_subcategories_category_id_fkey FOREIGN KEY (category_id) REFERENCES public.subject_categories(id) ON DELETE CASCADE;


--
-- Name: task_attachments task_attachments_document_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_attachments
    ADD CONSTRAINT task_attachments_document_asset_id_fkey FOREIGN KEY (document_asset_id) REFERENCES public.document_assets(id) ON DELETE CASCADE;


--
-- Name: task_attachments task_attachments_note_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_attachments
    ADD CONSTRAINT task_attachments_note_id_fkey FOREIGN KEY (note_id) REFERENCES public.work_task_notes(id) ON DELETE CASCADE;


--
-- Name: task_attachments task_attachments_task_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_attachments
    ADD CONSTRAINT task_attachments_task_id_fkey FOREIGN KEY (task_id) REFERENCES public.work_tasks(id) ON DELETE CASCADE;


--
-- Name: user_post_assignments user_post_assignments_assigned_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_post_assignments
    ADD CONSTRAINT user_post_assignments_assigned_by_user_id_fkey FOREIGN KEY (assigned_by_user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: user_post_assignments user_post_assignments_post_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_post_assignments
    ADD CONSTRAINT user_post_assignments_post_id_fkey FOREIGN KEY (post_id) REFERENCES public.organization_posts(id) ON DELETE RESTRICT;


--
-- Name: user_post_assignments user_post_assignments_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_post_assignments
    ADD CONSTRAINT user_post_assignments_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: user_roles user_roles_assigned_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_assigned_by_user_id_fkey FOREIGN KEY (assigned_by_user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: user_roles user_roles_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.app_roles(id) ON DELETE RESTRICT;


--
-- Name: user_roles user_roles_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: work_task_events work_task_events_actor_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_task_events
    ADD CONSTRAINT work_task_events_actor_user_id_fkey FOREIGN KEY (actor_user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: work_task_events work_task_events_task_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_task_events
    ADD CONSTRAINT work_task_events_task_id_fkey FOREIGN KEY (task_id) REFERENCES public.work_tasks(id) ON DELETE RESTRICT;


--
-- Name: work_task_notes work_task_notes_author_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_task_notes
    ADD CONSTRAINT work_task_notes_author_user_id_fkey FOREIGN KEY (author_user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: work_task_notes work_task_notes_task_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_task_notes
    ADD CONSTRAINT work_task_notes_task_id_fkey FOREIGN KEY (task_id) REFERENCES public.work_tasks(id) ON DELETE RESTRICT;


--
-- Name: work_tasks work_tasks_assigned_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_tasks
    ADD CONSTRAINT work_tasks_assigned_by_user_id_fkey FOREIGN KEY (assigned_by_user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: work_tasks work_tasks_assigned_to_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_tasks
    ADD CONSTRAINT work_tasks_assigned_to_user_id_fkey FOREIGN KEY (assigned_to_user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: work_tasks work_tasks_created_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_tasks
    ADD CONSTRAINT work_tasks_created_by_user_id_fkey FOREIGN KEY (created_by_user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: work_tasks work_tasks_receipt_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.work_tasks
    ADD CONSTRAINT work_tasks_receipt_id_fkey FOREIGN KEY (receipt_id) REFERENCES public.document_receipts(id) ON DELETE RESTRICT;


--
-- PostgreSQL database dump complete
--

\unrestrict mZ8LgcAO7JcyEt7y9T14gFmcuPiSaXRkyuLpXCIkYCtHwbJTHjbfLSQHQXIWepf

