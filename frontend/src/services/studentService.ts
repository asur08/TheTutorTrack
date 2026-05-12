import { supabase } from './supabaseClient';
import { type ParsedStudent } from '../utils/whatsappParser';

export interface OnboardingResult {
  success: boolean;
  count: number;
  error?: string;
}

/**
 * Automatically creates a default "Batch 1" and "Class 1" if none exist for the teacher,
 * then bulk inserts the students into the students table.
 * 
 * @param students List of students parsed from WhatsApp.
 */
export async function bulkOnboardStudents(students: ParsedStudent[]): Promise<OnboardingResult> {
  try {
    const { data: { user }, error: authError } = await supabase.auth.getUser();
    
    if (authError || !user) {
      return { success: false, count: 0, error: 'Authentication required. Please log in.' };
    }

    const teacherId = user.id;

    // 1. Check for existing batches
    const { data: existingBatches, error: batchFetchError } = await supabase
      .from('dashboard_batches')
      .select('id')
      .eq('teacher_id', teacherId)
      .limit(1);

    if (batchFetchError) {
      throw new Error(`Failed to check existing batches: ${batchFetchError.message}`);
    }

    let targetBatchId: number;

    if (!existingBatches || existingBatches.length === 0) {
      // 2. Create default "Batch 1" and "Class 1"
      // Assuming Batch 1 belongs to Class 1, or Class 1 is the subject
      const { data: newBatch, error: batchCreateError } = await supabase
        .from('dashboard_batches')
        .insert({
          teacher_id: teacherId,
          batch_name: 'Batch 1',
          subject: 'Class 1' // Defaulting subject to "Class 1" as per request
        })
        .select()
        .single();

      if (batchCreateError) {
        throw new Error(`Failed to create default batch: ${batchCreateError.message}`);
      }
      targetBatchId = newBatch.id;
    } else {
      targetBatchId = existingBatches[0].id;
    }

    // 3. Bulk upsert students
    const studentsToInsert = students.map(s => ({
      name: s.name,
      parent_phone: s.phone,
      batch_id: targetBatchId,
      teacher_id: teacherId, // Assuming students table has teacher_id for RLS
      created_at: new Date().toISOString()
    }));

    const { error: insertError } = await supabase
      .from('students')
      .upsert(studentsToInsert, { onConflict: 'parent_phone, batch_id' }); // Assuming unique constraint on phone+batch

    if (insertError) {
      throw new Error(`Failed to bulk insert students: ${insertError.message}`);
    }

    return { success: true, count: students.length };
  } catch (err) {
    return { 
      success: false, 
      count: 0, 
      error: err instanceof Error ? err.message : 'An unknown error occurred during onboarding.' 
    };
  }
}
