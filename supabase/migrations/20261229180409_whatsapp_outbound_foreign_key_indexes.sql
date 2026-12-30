-- Cover composite tenant foreign keys used by WhatsApp outbound records.
create index if not exists whatsapp_outbound_conversation_tenant_fk_idx on public.whatsapp_outbound_messages(conversation_id,tenant_id);
create index if not exists whatsapp_outbound_phone_tenant_fk_idx on public.whatsapp_outbound_messages(phone_number_id,tenant_id);
create index if not exists whatsapp_templates_phone_tenant_fk_idx on public.whatsapp_templates(phone_number_id,tenant_id);
