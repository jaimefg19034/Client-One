export type Json =
  | string
  | number
  | boolean
  | null
  | { [key: string]: Json | undefined }
  | Json[]

export type Database = {
  // Allows to automatically instantiate createClient with right options
  // instead of createClient<Database, { PostgrestVersion: 'XX' }>(URL, KEY)
  __InternalSupabase: {
    PostgrestVersion: "17.2"
  }
  public: {
    Tables: {
      appointments: {
        Row: {
          buffer_after_minutes: number
          buffer_before_minutes: number
          call_id: string | null
          contact_id: string | null
          created_at: string
          duration_minutes: number | null
          ends_at: string
          id: string
          idempotency_key: string | null
          notes: string | null
          occupied_end: string
          occupied_start: string
          resource_id: string | null
          service_id: string | null
          service_name: string
          starts_at: string
          status: string
          tenant_id: string
          updated_at: string
        }
        ComputedFields: never
        Insert: {
          buffer_after_minutes?: number
          buffer_before_minutes?: number
          call_id?: string | null
          contact_id?: string | null
          created_at?: string
          duration_minutes?: number | null
          ends_at: string
          id?: string
          idempotency_key?: string | null
          notes?: string | null
          occupied_end: string
          occupied_start: string
          resource_id?: string | null
          service_id?: string | null
          service_name: string
          starts_at: string
          status?: string
          tenant_id: string
          updated_at?: string
        }
        Update: {
          buffer_after_minutes?: number
          buffer_before_minutes?: number
          call_id?: string | null
          contact_id?: string | null
          created_at?: string
          duration_minutes?: number | null
          ends_at?: string
          id?: string
          idempotency_key?: string | null
          notes?: string | null
          occupied_end?: string
          occupied_start?: string
          resource_id?: string | null
          service_id?: string | null
          service_name?: string
          starts_at?: string
          status?: string
          tenant_id?: string
          updated_at?: string
        }
        Relationships: [
          {
            foreignKeyName: "appointments_call_id_tenant_id_fkey"
            columns: ["call_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "calls"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "appointments_call_id_tenant_id_fkey"
            columns: ["call_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "calls_with_contacts"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "appointments_contact_id_tenant_id_fkey"
            columns: ["contact_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "contacts"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "appointments_resource_id_tenant_id_fkey"
            columns: ["resource_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "schedulable_resources"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "appointments_service_id_tenant_id_fkey"
            columns: ["service_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "service_catalog"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "appointments_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      business_profiles: {
        Row: {
          after_hours_message: string
          assistant_name: string
          greeting: string
          language: string
          opening_hours: NonNullable<Json>
          public_address: string
          public_email: string
          public_phone: string | null
          sector: string
          service_area: string
          services: NonNullable<Json>
          special_instructions: string
          tenant_id: string
          timezone: string
          tone: string
          updated_at: string
          website: string
        }
        ComputedFields: never
        Insert: {
          after_hours_message?: string
          assistant_name?: string
          greeting?: string
          language?: string
          opening_hours?: NonNullable<Json>
          public_address?: string
          public_email?: string
          public_phone?: string | null
          sector?: string
          service_area?: string
          services?: NonNullable<Json>
          special_instructions?: string
          tenant_id: string
          timezone?: string
          tone?: string
          updated_at?: string
          website?: string
        }
        Update: {
          after_hours_message?: string
          assistant_name?: string
          greeting?: string
          language?: string
          opening_hours?: NonNullable<Json>
          public_address?: string
          public_email?: string
          public_phone?: string | null
          sector?: string
          service_area?: string
          services?: NonNullable<Json>
          special_instructions?: string
          tenant_id?: string
          timezone?: string
          tone?: string
          updated_at?: string
          website?: string
        }
        Relationships: [
          {
            foreignKeyName: "business_profiles_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: true
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      calendar_exceptions: {
        Row: {
          created_at: string
          created_by: string
          exception_date: string
          intervals: NonNullable<Json>
          label: string | null
          tenant_id: string
          updated_at: string
          updated_by: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          created_by: string
          exception_date: string
          intervals?: NonNullable<Json>
          label?: string | null
          tenant_id: string
          updated_at?: string
          updated_by: string
        }
        Update: {
          created_at?: string
          created_by?: string
          exception_date?: string
          intervals?: NonNullable<Json>
          label?: string | null
          tenant_id?: string
          updated_at?: string
          updated_by?: string
        }
        Relationships: [
          {
            foreignKeyName: "calendar_exceptions_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      calls: {
        Row: {
          agent_context: Json | null
          agent_context_updated_at: string | null
          agent_job_id: string | null
          agent_job_state_updated_at: number | null
          agent_job_status: string | null
          agent_results: Json | null
          contact_id: string | null
          created_at: string
          ended_at: string | null
          id: string
          livekit_room_id: string | null
          outcome: string
          started_at: string
          summary: string | null
          tenant_id: string
        }
        ComputedFields: never
        Insert: {
          agent_context?: Json | null
          agent_context_updated_at?: string | null
          agent_job_id?: string | null
          agent_job_state_updated_at?: number | null
          agent_job_status?: string | null
          agent_results?: Json | null
          contact_id?: string | null
          created_at?: string
          ended_at?: string | null
          id?: string
          livekit_room_id?: string | null
          outcome?: string
          started_at?: string
          summary?: string | null
          tenant_id: string
        }
        Update: {
          agent_context?: Json | null
          agent_context_updated_at?: string | null
          agent_job_id?: string | null
          agent_job_state_updated_at?: number | null
          agent_job_status?: string | null
          agent_results?: Json | null
          contact_id?: string | null
          created_at?: string
          ended_at?: string | null
          id?: string
          livekit_room_id?: string | null
          outcome?: string
          started_at?: string
          summary?: string | null
          tenant_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "calls_contact_id_tenant_id_fkey"
            columns: ["contact_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "contacts"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "calls_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      contacts: {
        Row: {
          created_at: string
          display_name: string | null
          email: string | null
          id: string
          phone: string | null
          source: string
          tenant_id: string
          updated_at: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          display_name?: string | null
          email?: string | null
          id?: string
          phone?: string | null
          source?: string
          tenant_id: string
          updated_at?: string
        }
        Update: {
          created_at?: string
          display_name?: string | null
          email?: string | null
          id?: string
          phone?: string | null
          source?: string
          tenant_id?: string
          updated_at?: string
        }
        Relationships: [
          {
            foreignKeyName: "contacts_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      livekit_tool_events: {
        Row: {
          call_id: string
          created_at: string
          id: string
          outcome: string
          summary: NonNullable<Json>
          tenant_id: string
          tool_name: string
        }
        ComputedFields: never
        Insert: {
          call_id: string
          created_at?: string
          id?: string
          outcome: string
          summary?: NonNullable<Json>
          tenant_id: string
          tool_name: string
        }
        Update: {
          call_id?: string
          created_at?: string
          id?: string
          outcome?: string
          summary?: NonNullable<Json>
          tenant_id?: string
          tool_name?: string
        }
        Relationships: [
          {
            foreignKeyName: "livekit_tool_events_call_id_tenant_id_fkey"
            columns: ["call_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "calls"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "livekit_tool_events_call_id_tenant_id_fkey"
            columns: ["call_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "calls_with_contacts"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "livekit_tool_events_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      memberships: {
        Row: {
          created_at: string
          role: string
          tenant_id: string
          user_id: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          role: string
          tenant_id: string
          user_id: string
        }
        Update: {
          created_at?: string
          role?: string
          tenant_id?: string
          user_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "memberships_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      organizations: {
        Row: {
          created_at: string
          created_by: string
          id: string
          name: string
          slug: string
          updated_at: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          created_by: string
          id?: string
          name: string
          slug: string
          updated_at?: string
        }
        Update: {
          created_at?: string
          created_by?: string
          id?: string
          name?: string
          slug?: string
          updated_at?: string
        }
        Relationships: []
      }
      schedulable_resources: {
        Row: {
          active: boolean
          created_at: string
          created_by: string
          description: string | null
          id: string
          kind: string
          name: string
          tenant_id: string
          updated_at: string
          updated_by: string
        }
        ComputedFields: never
        Insert: {
          active?: boolean
          created_at?: string
          created_by: string
          description?: string | null
          id?: string
          kind: string
          name: string
          tenant_id: string
          updated_at?: string
          updated_by: string
        }
        Update: {
          active?: boolean
          created_at?: string
          created_by?: string
          description?: string | null
          id?: string
          kind?: string
          name?: string
          tenant_id?: string
          updated_at?: string
          updated_by?: string
        }
        Relationships: [
          {
            foreignKeyName: "schedulable_resources_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      service_catalog: {
        Row: {
          active: boolean
          buffer_after_minutes: number
          buffer_before_minutes: number
          created_at: string
          created_by: string
          description: string | null
          duration_minutes: number
          id: string
          name: string
          tenant_id: string
          updated_at: string
          updated_by: string
        }
        ComputedFields: never
        Insert: {
          active?: boolean
          buffer_after_minutes?: number
          buffer_before_minutes?: number
          created_at?: string
          created_by: string
          description?: string | null
          duration_minutes: number
          id?: string
          name: string
          tenant_id: string
          updated_at?: string
          updated_by: string
        }
        Update: {
          active?: boolean
          buffer_after_minutes?: number
          buffer_before_minutes?: number
          created_at?: string
          created_by?: string
          description?: string | null
          duration_minutes?: number
          id?: string
          name?: string
          tenant_id?: string
          updated_at?: string
          updated_by?: string
        }
        Relationships: [
          {
            foreignKeyName: "service_catalog_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      service_requests: {
        Row: {
          call_id: string | null
          category: string
          contact_id: string | null
          created_at: string
          description: string
          id: string
          idempotency_key: string | null
          preferred_contact_time: string | null
          status: string
          tenant_id: string
          updated_at: string
          urgency: string
        }
        ComputedFields: never
        Insert: {
          call_id?: string | null
          category: string
          contact_id?: string | null
          created_at?: string
          description: string
          id?: string
          idempotency_key?: string | null
          preferred_contact_time?: string | null
          status?: string
          tenant_id: string
          updated_at?: string
          urgency?: string
        }
        Update: {
          call_id?: string | null
          category?: string
          contact_id?: string | null
          created_at?: string
          description?: string
          id?: string
          idempotency_key?: string | null
          preferred_contact_time?: string | null
          status?: string
          tenant_id?: string
          updated_at?: string
          urgency?: string
        }
        Relationships: [
          {
            foreignKeyName: "service_requests_call_id_tenant_id_fkey"
            columns: ["call_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "calls"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "service_requests_call_id_tenant_id_fkey"
            columns: ["call_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "calls_with_contacts"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "service_requests_contact_id_tenant_id_fkey"
            columns: ["contact_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "contacts"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "service_requests_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      service_resource_eligibility: {
        Row: {
          created_at: string
          created_by: string
          resource_id: string
          service_id: string
          tenant_id: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          created_by: string
          resource_id: string
          service_id: string
          tenant_id: string
        }
        Update: {
          created_at?: string
          created_by?: string
          resource_id?: string
          service_id?: string
          tenant_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "service_resource_eligibility_resource_id_tenant_id_fkey"
            columns: ["resource_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "schedulable_resources"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "service_resource_eligibility_service_id_tenant_id_fkey"
            columns: ["service_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "service_catalog"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "service_resource_eligibility_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      user_profiles: {
        Row: {
          created_at: string
          display_name: string | null
          updated_at: string
          user_id: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          display_name?: string | null
          updated_at?: string
          user_id: string
        }
        Update: {
          created_at?: string
          display_name?: string | null
          updated_at?: string
          user_id?: string
        }
        Relationships: []
      }
    }
    Views: {
      appointments_with_context: {
        Row: {
          buffer_after_minutes: number | null
          buffer_before_minutes: number | null
          call_id: string | null
          call_summary: string | null
          contact_id: string | null
          contact_name: string | null
          contact_phone: string | null
          created_at: string | null
          duration_minutes: number | null
          ends_at: string | null
          id: string | null
          idempotency_key: string | null
          notes: string | null
          occupied_end: string | null
          occupied_start: string | null
          resource_id: string | null
          service_id: string | null
          service_name: string | null
          starts_at: string | null
          status: string | null
          tenant_id: string | null
          updated_at: string | null
        }
        ComputedFields: never
        Relationships: [
          {
            foreignKeyName: "appointments_call_id_tenant_id_fkey"
            columns: ["call_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "calls"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "appointments_call_id_tenant_id_fkey"
            columns: ["call_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "calls_with_contacts"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "appointments_contact_id_tenant_id_fkey"
            columns: ["contact_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "contacts"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "appointments_resource_id_tenant_id_fkey"
            columns: ["resource_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "schedulable_resources"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "appointments_service_id_tenant_id_fkey"
            columns: ["service_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "service_catalog"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "appointments_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      calls_with_contacts: {
        Row: {
          agent_context: Json | null
          agent_context_updated_at: string | null
          agent_job_id: string | null
          agent_job_state_updated_at: number | null
          agent_job_status: string | null
          agent_results: Json | null
          contact_id: string | null
          contact_name: string | null
          contact_phone: string | null
          created_at: string | null
          ended_at: string | null
          id: string | null
          livekit_room_id: string | null
          outcome: string | null
          started_at: string | null
          summary: string | null
          tenant_id: string | null
        }
        ComputedFields: never
        Relationships: [
          {
            foreignKeyName: "calls_contact_id_tenant_id_fkey"
            columns: ["contact_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "contacts"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "calls_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      service_requests_with_context: {
        Row: {
          call_id: string | null
          call_summary: string | null
          category: string | null
          contact_id: string | null
          contact_name: string | null
          contact_phone: string | null
          created_at: string | null
          description: string | null
          id: string | null
          idempotency_key: string | null
          preferred_contact_time: string | null
          status: string | null
          tenant_id: string | null
          updated_at: string | null
          urgency: string | null
        }
        ComputedFields: never
        Relationships: [
          {
            foreignKeyName: "service_requests_call_id_tenant_id_fkey"
            columns: ["call_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "calls"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "service_requests_call_id_tenant_id_fkey"
            columns: ["call_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "calls_with_contacts"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "service_requests_contact_id_tenant_id_fkey"
            columns: ["contact_id", "tenant_id"]
            isOneToOne: false
            referencedRelation: "contacts"
            referencedColumns: ["id", "tenant_id"]
          },
          {
            foreignKeyName: "service_requests_tenant_id_fkey"
            columns: ["tenant_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
    }
    Functions: {
      cancel_appointment: {
        Args: { p_appointment_id: string; p_tenant_id: string }
        Returns: {
          buffer_after_minutes: number
          buffer_before_minutes: number
          call_id: string | null
          contact_id: string | null
          created_at: string
          duration_minutes: number | null
          ends_at: string
          id: string
          idempotency_key: string | null
          notes: string | null
          occupied_end: string
          occupied_start: string
          resource_id: string | null
          service_id: string | null
          service_name: string
          starts_at: string
          status: string
          tenant_id: string
          updated_at: string
        }
        SetofOptions: {
          from: "*"
          to: "appointments"
          isOneToOne: true
          isSetofReturn: false
        }
      }
      claim_automation_events: {
        Args: {
          p_lease_seconds?: number
          p_limit?: number
          p_max_attempts?: number
        }
        Returns: {
          attempts: number
          event_type: string
          id: string
          locked_at: string
          payload: Json
          tenant_id: string
        }[]
      }
      client_one_livekit_confirm_contact: {
        Args: {
          p_caller_confirmed: boolean
          p_contact_id: string
          p_room_name: string
        }
        Returns: Json
      }
      client_one_livekit_create_appointment: {
        Args: {
          p_caller_confirmed: boolean
          p_idempotency_key: string
          p_notes: string
          p_room_name: string
          p_service_id: string
          p_starts_at: string
        }
        Returns: Json
      }
      client_one_livekit_create_call: {
        Args: { p_room_name: string; p_tenant_id: string }
        Returns: Json
      }
      client_one_livekit_create_contact: {
        Args: {
          p_caller_consented: boolean
          p_display_name: string
          p_email: string
          p_phone: string
          p_room_name: string
        }
        Returns: Json
      }
      client_one_livekit_create_request: {
        Args: {
          p_caller_authorized: boolean
          p_category: string
          p_description: string
          p_idempotency_key: string
          p_preferred_contact_time: string
          p_room_name: string
          p_urgency: string
        }
        Returns: Json
      }
      client_one_livekit_finish_call: {
        Args: { p_outcome: string; p_room_name: string; p_summary?: string }
        Returns: Json
      }
      client_one_livekit_get_context: {
        Args: { p_room_name: string }
        Returns: Json
      }
      client_one_livekit_lookup_contact: {
        Args: { p_phone: string; p_room_name: string }
        Returns: Json
      }
      client_one_livekit_process_webhook: {
        Args: {
          p_event_id: string
          p_event_type: string
          p_job_id?: string
          p_job_state_updated_at?: number
          p_job_status?: string
          p_room_name: string
        }
        Returns: Json
      }
      client_one_livekit_record_report: {
        Args: {
          p_ended_at: string
          p_job_id: string
          p_results: Json
          p_room_name: string
          p_started_at: string
          p_summary: string
        }
        Returns: Json
      }
      client_one_livekit_record_tool_event: {
        Args: {
          p_outcome: string
          p_room_name: string
          p_summary?: Json
          p_tool_name: string
        }
        Returns: string
      }
      client_one_livekit_save_context: {
        Args: { p_context: Json; p_room_name: string }
        Returns: boolean
      }
      complete_automation_event: {
        Args: {
          p_delivery_ref?: string
          p_event_id: string
          p_locked_at: string
        }
        Returns: boolean
      }
      create_appointment: {
        Args: {
          p_call_id?: string
          p_contact_id?: string
          p_ends_at: string
          p_idempotency_key?: string
          p_notes?: string
          p_service_id?: string
          p_service_name: string
          p_starts_at: string
          p_tenant_id: string
        }
        Returns: {
          buffer_after_minutes: number
          buffer_before_minutes: number
          call_id: string | null
          contact_id: string | null
          created_at: string
          duration_minutes: number | null
          ends_at: string
          id: string
          idempotency_key: string | null
          notes: string | null
          occupied_end: string
          occupied_start: string
          resource_id: string | null
          service_id: string | null
          service_name: string
          starts_at: string
          status: string
          tenant_id: string
          updated_at: string
        }
        SetofOptions: {
          from: "*"
          to: "appointments"
          isOneToOne: true
          isSetofReturn: false
        }
      }
      create_organization: {
        Args: {
          p_name: string
          p_sector?: string
          p_slug: string
          p_timezone?: string
        }
        Returns: {
          id: string
          name: string
          role: string
          slug: string
        }[]
      }
      create_service_request: {
        Args: {
          p_call_id?: string
          p_category: string
          p_contact_id?: string
          p_description: string
          p_idempotency_key?: string
          p_preferred_contact_time?: string
          p_tenant_id: string
          p_urgency?: string
        }
        Returns: {
          call_id: string | null
          category: string
          contact_id: string | null
          created_at: string
          description: string
          id: string
          idempotency_key: string | null
          preferred_contact_time: string | null
          status: string
          tenant_id: string
          updated_at: string
          urgency: string
        }
        SetofOptions: {
          from: "*"
          to: "service_requests"
          isOneToOne: true
          isSetofReturn: false
        }
      }
      fail_automation_event: {
        Args: {
          p_error_code: string
          p_event_id: string
          p_locked_at: string
          p_max_attempts?: number
          p_retry_delay_seconds?: number
        }
        Returns: boolean
      }
      get_automation_events: {
        Args: { p_limit?: number; p_tenant_id: string }
        Returns: {
          attempts: number
          available_at: string
          created_at: string
          event_type: string
          id: string
          last_error: string
          status: string
          updated_at: string
        }[]
      }
      get_my_organizations: {
        Args: Record<PropertyKey, never>
        Returns: {
          created_at: string
          id: string
          name: string
          role: string
          slug: string
        }[]
      }
      purge_automation_events: {
        Args: { p_retention_days?: number }
        Returns: number
      }
      reschedule_appointment: {
        Args: {
          p_appointment_id: string
          p_ends_at: string
          p_notes?: string
          p_starts_at: string
          p_tenant_id: string
        }
        Returns: {
          buffer_after_minutes: number
          buffer_before_minutes: number
          call_id: string | null
          contact_id: string | null
          created_at: string
          duration_minutes: number | null
          ends_at: string
          id: string
          idempotency_key: string | null
          notes: string | null
          occupied_end: string
          occupied_start: string
          resource_id: string | null
          service_id: string | null
          service_name: string
          starts_at: string
          status: string
          tenant_id: string
          updated_at: string
        }
        SetofOptions: {
          from: "*"
          to: "appointments"
          isOneToOne: true
          isSetofReturn: false
        }
      }
      set_service_resource_eligibility: {
        Args: {
          p_resource_ids: string[]
          p_service_id: string
          p_tenant_id: string
        }
        Returns: string[]
      }
      update_service_request_status: {
        Args: { p_request_id: string; p_status: string; p_tenant_id: string }
        Returns: {
          call_id: string | null
          category: string
          contact_id: string | null
          created_at: string
          description: string
          id: string
          idempotency_key: string | null
          preferred_contact_time: string | null
          status: string
          tenant_id: string
          updated_at: string
          urgency: string
        }
        SetofOptions: {
          from: "*"
          to: "service_requests"
          isOneToOne: true
          isSetofReturn: false
        }
      }
    }
    Enums: {
      [_ in never]: never
    }
    CompositeTypes: {
      [_ in never]: never
    }
  }
}

type DatabaseWithoutInternals = Omit<Database, "__InternalSupabase">

type DefaultSchema = DatabaseWithoutInternals[Extract<keyof Database, "public">]

export type Tables<
  DefaultSchemaTableNameOrOptions extends
    | keyof (DefaultSchema["Tables"] & DefaultSchema["Views"])
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
        DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
      DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])[TableName] extends {
      Row: infer R
    }
    ? R
    : never
  : DefaultSchemaTableNameOrOptions extends keyof (DefaultSchema["Tables"] &
        DefaultSchema["Views"])
    ? (DefaultSchema["Tables"] &
        DefaultSchema["Views"])[DefaultSchemaTableNameOrOptions] extends {
        Row: infer R
      }
      ? R
      : never
    : never

export type TablesInsert<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Insert: infer I
    }
    ? I
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Insert: infer I
      }
      ? I
      : never
    : never

export type TablesUpdate<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Update: infer U
    }
    ? U
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Update: infer U
      }
      ? U
      : never
    : never

export type Enums<
  DefaultSchemaEnumNameOrOptions extends
    | keyof DefaultSchema["Enums"]
    | { schema: keyof DatabaseWithoutInternals },
  EnumName extends (DefaultSchemaEnumNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"]
    : never) = never,
> = DefaultSchemaEnumNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"][EnumName]
  : DefaultSchemaEnumNameOrOptions extends keyof DefaultSchema["Enums"]
    ? DefaultSchema["Enums"][DefaultSchemaEnumNameOrOptions]
    : never

export type CompositeTypes<
  PublicCompositeTypeNameOrOptions extends
    | keyof DefaultSchema["CompositeTypes"]
    | { schema: keyof DatabaseWithoutInternals },
  CompositeTypeName extends (PublicCompositeTypeNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"]
    : never) = never,
> = PublicCompositeTypeNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"][CompositeTypeName]
  : PublicCompositeTypeNameOrOptions extends keyof DefaultSchema["CompositeTypes"]
    ? DefaultSchema["CompositeTypes"][PublicCompositeTypeNameOrOptions]
    : never

export const Constants = {
  public: {
    Enums: {},
  },
} as const
