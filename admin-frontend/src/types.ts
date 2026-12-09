// Formatos das respostas da API NASC usados pelo painel.

export interface User {
  id: string;
  email: string;
  is_active: boolean;
}

export type Sex = "male" | "female";
export type RaceColor = "white" | "black" | "brown" | "yellow" | "indigenous";
export type PatientRelationship = "self" | "child" | "sibling" | "grandchild" | "nephew_niece" | "ward";

export interface Patient {
  id: string;
  name: string;
  nickname: string | null;
  birth_date: string;
  sex: Sex | null;
  race_color: RaceColor | null;
}

// Paciente visto a partir de um usuário, com o vínculo do usuário com ele.
export interface LinkedPatient extends Patient {
  relationship: PatientRelationship;
}

// Usuário visto a partir de um paciente, com o vínculo dele com o paciente.
export interface LinkedUser extends User {
  relationship: PatientRelationship;
}

export interface UserChannel {
  id: string;
  channel: string;
  external_user_id: string;
  created_at: string;
}

export interface ChannelLink {
  link: string;
  expires_in_seconds: number;
}

export interface ConditionCategory {
  id: string;
  slug: string;
  name: string;
}

export interface ClinicalCondition {
  id: string;
  system: string;
  code: string;
  name: string;
  abbreviation: string | null;
  category_id: string;
  guidance: string | null;
  guidance_source: string | null;
  is_active: boolean;
}

export interface ChatResponse {
  response: string;
  conversation_id: string;
}

export interface ChannelMessageResponse extends ChatResponse {
  response_type: "text" | "voice";
}

export interface ChannelMessagePayload {
  channel: string;
  external_user_id: string;
  external_chat_id: string;
  external_message_id: string;
  message_date: number;
  message_type: string;
  message: string;
}

export interface PatientCondition {
  condition: ClinicalCondition;
  created_by: User | null;
  created_at: string;
}
