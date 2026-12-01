/**
 * MedBridge AI — shared types.
 *
 * This file MIRRORS backend/models/. If you change a Pydantic model, change
 * this file in the SAME commit. These types are the contract between three
 * developers working in parallel — silent drift here causes runtime errors
 * that are painful to trace.
 *
 * All datetimes are ISO 8601 strings over the wire.
 */

// ---------------------------------------------------------------------------
// Enums
// ---------------------------------------------------------------------------

export type Gender = 'male' | 'female' | 'other'
export type AuthProvider = 'google' | 'email'
export type VerificationStatus = 'pending' | 'verified' | 'rejected'

/** Patient card output languages. */
export type Language = 'en' | 'hi' | 'kn' | 'ta' | 'te' | 'ml'

/** Consultation input pairs. kn-en and hi-en are formally evaluated. */
export type LanguagePair = 'kn-en' | 'hi-en' | 'ta-en' | 'te-en' | 'ml-en' | 'en'

export type SessionStatus =
  | 'recording'
  | 'processing'
  | 'ready'
  | 'confirmed'
  | 'failed'

export const LANGUAGE_LABELS: Record<Language, string> = {
  en: 'English',
  hi: 'हिन्दी',
  kn: 'ಕನ್ನಡ',
  ta: 'தமிழ்',
  te: 'తెలుగు',
  ml: 'മലയാളం',
}

export const LANGUAGE_PAIR_LABELS: Record<LanguagePair, string> = {
  'kn-en': 'Kannada + English',
  'hi-en': 'Hindi + English',
  'ta-en': 'Tamil + English',
  'te-en': 'Telugu + English',
  'ml-en': 'Malayalam + English',
  en: 'English only',
}

// ---------------------------------------------------------------------------
// Core primitive
// ---------------------------------------------------------------------------

export interface ExtractedField {
  text: string
  confidence: number // 0.0 – 1.0
  transcript_offset: [number, number] | null
  edited_by_doctor: boolean
}

export type ConfidenceLevel = 'high' | 'medium' | 'low'

export function confidenceLevel(c: number): ConfidenceLevel {
  if (c >= 0.85) return 'high'
  if (c >= 0.6) return 'medium'
  return 'low'
}

// ---------------------------------------------------------------------------
// Doctor
// ---------------------------------------------------------------------------

export interface DoctorPublic {
  id: string
  email: string
  full_name: string
  qualification: string | null
  specialization: string | null
  registration_number: string | null
  state_medical_council: string | null
  clinic_name: string | null
  verification_status: VerificationStatus
  profile_complete: boolean
  created_at: string
  bio?: string | null
  avatar?: string | null
}

export interface DoctorProfileInput {
  qualification: string
  specialization: string
  registration_number: string
  state_medical_council: string
  year_of_registration: number
  clinic_name?: string
  clinic_address?: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  doctor: DoctorPublic
}

// ---------------------------------------------------------------------------
// Receptionist
// ---------------------------------------------------------------------------

export interface ReceptionistPublic {
  id: string
  email: string
  full_name: string
  created_at: string
  bio?: string | null
  avatar?: string | null
}

export interface ReceptionistTokenResponse {
  access_token: string
  token_type: string
  receptionist: ReceptionistPublic
}

export interface DoctorForRouting {
  id: string
  full_name: string
  specialization: string | null
  qualification: string | null
}

export interface ReceptionistPatientCreate {
  full_name: string
  age: number
  gender: Gender
  phone: string
  email: string
  abha_id?: string
  preferred_language: Language
  chief_complaint?: string
  doctor_id: string
  allergies?: string[]
}

export interface ReceptionistPatientSummary {
  id: string
  short_id: string
  full_name: string
  age: number
  gender: Gender
  doctor_id: string
  doctor_name: string | null
  doctor_specialization: string | null
  intake_chief_complaint: string | null
  latest_session_status: SessionStatus | null
  next_followup_at: string | null
  registered_at: string | null
}

// ---------------------------------------------------------------------------
// Patient
// ---------------------------------------------------------------------------

export interface PatientCreate {
  full_name: string
  age: number
  gender: Gender
  phone?: string
  email?: string
  abha_id?: string
  preferred_language: Language
  allergies?: string[]
}

export interface PatientUpdate {
  full_name?: string
  age?: number
  gender?: Gender
  phone?: string
  email?: string
  abha_id?: string
  preferred_language?: Language
  allergies?: string[]
}


export interface Patient {
  id: string
  doctor_id: string
  short_id: string
  full_name: string
  age: number
  gender: Gender
  phone: string | null
  email: string | null
  abha_id: string | null
  preferred_language: Language
  allergies?: string[]
  created_at: string
}

export interface PatientSummary {
  id: string
  short_id: string
  full_name: string
  age: number
  gender: Gender
  preferred_language: Language
  last_visit: string | null
  visit_count: number
}

// ---------------------------------------------------------------------------
// Session
// ---------------------------------------------------------------------------

export interface SessionCreate {
  patient_id: string
  language_pair: LanguagePair
}

export interface Session {
  id: string
  doctor_id: string
  patient_id: string
  language_pair: LanguagePair
  status: SessionStatus
  transcript: string
  audio_duration_sec: number
  consent_given: boolean
  consent_timestamp: string | null
  encounter_start: string
  encounter_end: string | null
  report_generated_at: string | null
  confirmed_at: string | null
}

export interface ConsentConfirm {
  confirmed: boolean
}

export interface TranscriptSegment {
  text: string
  start_sec: number
  end_sec: number
  char_offset: [number, number]
}

// ---------------------------------------------------------------------------
// WebSocket events  (/ws/session/{id})
//
// Client sends raw PCM audio. Server sends these.
// PARTIAL rewrites itself as audio arrives — render grey/italic.
// FINAL is settled — render solid and append.
// ---------------------------------------------------------------------------

export interface PartialEvent {
  type: 'partial'
  text: string
}

export interface FinalEvent {
  type: 'final'
  segment: TranscriptSegment
}

export interface StatusEvent {
  type: 'status'
  status: SessionStatus
}

export interface ErrorEvent {
  type: 'error'
  message: string
}

export type TranscriptEvent =
  | PartialEvent
  | FinalEvent
  | StatusEvent
  | ErrorEvent

// ---------------------------------------------------------------------------
// Report
// ---------------------------------------------------------------------------

export interface Medication {
  name: ExtractedField
  dosage: ExtractedField | null
  frequency: ExtractedField | null
  duration: ExtractedField | null
  instructions: ExtractedField | null
}

export interface FollowUp {
  duration: ExtractedField | null
  instructions: ExtractedField | null
  referral: ExtractedField | null
}

export interface IcdCode {
  diagnosis_text: string
  code: string
  system: string
  display: string
  verified: boolean
}

export interface InteractionWarning {
  drug_a: string
  drug_b: string
  severity: string // "high" or "moderate"
  description: string
}

export interface AllergyWarning {
  allergy: string
  medication: string
  message: string
}

export interface SafetyCheck {
  allergies_recorded: string[]
  allergy_warnings: AllergyWarning[]
  interaction_warnings: InteractionWarning[]
}

export interface Report {
  id: string
  session_id: string
  doctor_id: string
  patient_id: string
  chief_complaint: ExtractedField | null
  symptoms: ExtractedField[]
  diagnosis: ExtractedField[]
  family_history: ExtractedField[]
  icd_codes: IcdCode[]
  interaction_warnings: InteractionWarning[]
  medications: Medication[]
  followup: FollowUp
  notes: string
  generated_at: string
  confirmed: boolean
  confirmed_at: string | null
  delivery?: DeliveryStatus | null
}

export interface DeliveryStatus {
  status: "sent" | "failed" | "skipped"
  to: string | null
  at: string | null
  error: string | null
}

export interface ReportUpdate {
  chief_complaint?: ExtractedField
  symptoms?: ExtractedField[]
  diagnosis?: ExtractedField[]
  family_history?: ExtractedField[]
  medications?: Medication[]
  followup?: FollowUp
  notes?: string
}

// ---------------------------------------------------------------------------
// Referral summary
// ---------------------------------------------------------------------------

export interface ReferralCreate {
  specialist_name?: string
  department?: string
  reason?: string
}

export interface ReferralSummary {
  id: string
  session_id: string
  specialist_name: string | null
  department: string | null
  reason: string
  chief_complaint: string | null
  diagnosis: string[]
  icd_codes: string[]
  medications: string[]
  generated_at: string
}

/** Logistics-only referral view for the receptionist — deliberately has
 * none of ReferralSummary's clinical fields (diagnosis/icd_codes/
 * medications). See backend/models/report.py ReceptionistReferralNotice. */
export interface ReceptionistReferralNotice {
  id: string
  patient_id: string
  patient_name: string
  patient_short_id: string
  specialist_name: string | null
  department: string | null
  reason: string
  generated_at: string
}

// ---------------------------------------------------------------------------
// Patient card
// ---------------------------------------------------------------------------

export interface PatientCard {
  id: string
  session_id: string
  language: Language
  greeting: string
  condition_explanation: string
  medication_instructions: string[]
  followup_instructions: string
  warning_signs: string[]
  generated_at: string
}